"""Coordination for manual DESIGN execution."""

import json
import time
from pathlib import Path

from app.core.pipeline_telemetry import (
    PipelineTelemetry,
    PipelineTelemetryArtifacts,
)
from app.managers.pipeline_summary import PipelineSummary
from app.managers.project_manager import ProjectManager
from app.modules.images import (
    ImageDesignPreparationService,
    ImageDesignVisualTruthAdapter,
)
from app.modules.images.image_builder import ImageBuilder
from app.modules.images.image_quality import add_image_quality_detail
from app.modules.video_component import (
    VideoComponentBuilder,
    VideoDesignPreparationService,
    VideoDesignVisualTruthAdapter,
)
from app.modules.video_component import clip_batch
from app.shared.config_manager import ConfigManager
from app.modules.visual_design import VisualDesignInterpreter


class DesignExecutionCoordinator:
    """Coordinate DESIGN routes through existing capabilities."""

    def __init__(
        self,
        pipeline_telemetry=None,
        summary_factory=None,
        project_factory=None,
    ):
        self._pipeline_telemetry = (
            pipeline_telemetry
            or PipelineTelemetry()
        )
        self._summary_factory = (
            summary_factory
            or PipelineSummary
        )
        self._project_factory = (
            project_factory
            or ProjectManager
        )

    def run_image(
        self,
        pipeline_start=None,
        project=None,
        input_design_path=None,
        preparation_service=None,
        visual_truth_adapter=None,
        image_builder=None,
        profile=None,
        ai_config=None,
        image_quality=None,
    ):
        if pipeline_start is None:
            pipeline_start = time.perf_counter()

        project = (
            project
            or self._project_factory()
        )
        summary = self._summary_factory(
            project.project_name
        )

        if preparation_service is None:
            preparation_service = ImageDesignPreparationService(
                visual_interpreter=VisualDesignInterpreter(
                    ai_config=ai_config,
                    profile=profile,
                )
            )
        visual_truth_adapter = (
            visual_truth_adapter
            or ImageDesignVisualTruthAdapter()
        )
        image_builder = image_builder or ImageBuilder(
            profile=profile,
            project=project,
            image_quality=image_quality,
        )

        prepared_design = preparation_service.prepare(
            input_path=(
                input_design_path
                or Path("input/guion_imagen.txt")
            )
        )
        scenes = visual_truth_adapter.adapt(
            prepared_design
        )

        self.ensure_single_design_scene(
            scenes
        )
        storyboard_path = self.persist_storyboard(
            project=project,
            scenes=scenes,
        )

        images_manifest_path, images_elapsed = (
            self._pipeline_telemetry.measure_stage(
                image_builder.build,
                storyboard_path=storyboard_path,
                output_dir=project.images_dir(),
            )
        )

        self.ensure_single_design_image(
            images_manifest_path
        )
        add_image_quality_detail(summary, image_builder)

        self._pipeline_telemetry.complete(
            summary=summary,
            stage_times={
                "Imágenes": images_elapsed,
            },
            pipeline_start=pipeline_start,
            artifacts=self._telemetry_artifacts(
                project
            ),
        )

        return images_manifest_path

    def run_video(
        self,
        pipeline_start=None,
        project=None,
        input_design_path=None,
        preparation_service=None,
        visual_truth_adapter=None,
        image_builder=None,
        video_builder=None,
        profile=None,
        profile_key=None,
        config_manager=None,
        ai_config=None,
        image_quality=None,
    ):
        if pipeline_start is None:
            pipeline_start = time.perf_counter()

        project = (
            project
            or self._project_factory()
        )
        summary = self._summary_factory(
            project.project_name
        )

        if profile is None:
            config = config_manager or ConfigManager()
            profile = config.get_profile_config()
            if profile_key is None:
                profile_key = config.get_operational_profile_key()
            if ai_config is None:
                ai_config = config.get_ai_config()

        if preparation_service is None:
            preparation_service = VideoDesignPreparationService(
                visual_interpreter=VisualDesignInterpreter(
                    ai_config=ai_config,
                    profile=profile,
                )
            )
        visual_truth_adapter = (
            visual_truth_adapter
            or VideoDesignVisualTruthAdapter()
        )
        image_builder = image_builder or ImageBuilder(
            profile=profile,
            project=project,
            image_quality=image_quality,
        )
        video_builder = (
            video_builder
            or VideoComponentBuilder()
        )
        prepared_design = preparation_service.prepare(
            input_path=(
                input_design_path
                or Path("input/guion_video.txt")
            )
        )
        scenes = visual_truth_adapter.adapt(
            prepared_design
        )

        self.ensure_single_video_design_scene(
            scenes
        )
        storyboard_path = self.persist_storyboard(
            project=project,
            scenes=scenes,
        )

        images_manifest_path, images_elapsed = (
            self._pipeline_telemetry.measure_stage(
                image_builder.build,
                storyboard_path=storyboard_path,
                output_dir=project.images_dir(),
            )
        )

        self.ensure_single_design_image(
            images_manifest_path
        )
        add_image_quality_detail(summary, image_builder)

        video_clips_manifest_path, video_elapsed = (
            self._pipeline_telemetry.measure_stage(
                clip_batch.generate_video_clips,
                storyboard_path=storyboard_path,
                images_manifest_path=images_manifest_path,
                project=project,
                video_builder=video_builder,
                profile_key=profile_key,
            )
        )

        output_clip = self.ensure_single_video_design_clip(
            video_clips_manifest_path,
            scene_clip_identity=clip_batch.scene_clip_identity,
        )

        self._pipeline_telemetry.complete(
            summary=summary,
            stage_times={
                "Imágenes": images_elapsed,
                "Clips de vídeo": video_elapsed,
            },
            pipeline_start=pipeline_start,
            artifacts=self._telemetry_artifacts(
                project
            ),
        )

        return output_clip

    @staticmethod
    def persist_storyboard(
        project,
        scenes,
    ):
        storyboard_path = project.storyboard_path()
        storyboard_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        storyboard_path.write_text(
            json.dumps(
                scenes,
                ensure_ascii=False,
                indent=4,
            ),
            encoding="utf-8",
        )
        return storyboard_path

    @staticmethod
    def ensure_single_design_scene(
        scenes,
    ):
        if not isinstance(
            scenes,
            list,
        ):
            raise ValueError(
                "El diseño visual debe producir una lista "
                "de escenas."
            )

        if len(
            scenes,
        ) != 1:
            raise ValueError(
                "El diseño visual debe producir exactamente "
                "una escena."
            )

    @staticmethod
    def ensure_single_design_image(
        images_manifest_path,
    ):
        manifest_path = Path(
            images_manifest_path
        )
        manifest = json.loads(
            manifest_path.read_text(
                encoding="utf-8",
            )
        )

        if not isinstance(
            manifest,
            list,
        ):
            raise ValueError(
                "El manifiesto de diseño debe contener "
                "una lista de imágenes."
            )

        if len(
            manifest,
        ) != 1:
            raise ValueError(
                "El diseño visual debe generar exactamente "
                "una imagen."
            )

        image_name = Path(
            str(
                manifest[0].get(
                    "image",
                    "",
                )
            )
        ).name

        if image_name != "scene_001.png":
            raise ValueError(
                "La imagen de diseño debe corresponder a "
                "scene_001.png."
            )

    @classmethod
    def ensure_single_video_design_scene(
        cls,
        scenes,
    ):
        cls.ensure_single_design_scene(
            scenes
        )

        scene = scenes[0]
        if not isinstance(
            scene,
            dict,
        ):
            raise ValueError(
                "El diseño de vídeo debe producir una escena válida."
            )

        if int(
            scene.get(
                "scene",
                0,
            )
        ) != 1:
            raise ValueError(
                "El diseño de vídeo debe producir scene 1."
            )

    @staticmethod
    def ensure_single_video_design_clip(
        video_clips_manifest_path,
        scene_clip_identity,
    ):
        manifest_path = Path(
            video_clips_manifest_path
        )
        manifest = json.loads(
            manifest_path.read_text(
                encoding="utf-8",
            )
        )

        if not isinstance(
            manifest,
            list,
        ):
            raise ValueError(
                "El manifiesto de diseño de vídeo debe "
                "contener una lista de clips."
            )

        if len(
            manifest,
        ) != 1:
            raise ValueError(
                "El diseño de vídeo debe generar exactamente "
                "un clip."
            )

        try:
            scene_number = int(
                manifest[0][
                    "scene"
                ]
            )
        except (
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            raise ValueError(
                "El clip de diseño de vídeo debe declarar scene 1."
            ) from error

        if scene_number != 1:
            raise ValueError(
                "El clip de diseño de vídeo debe corresponder "
                "a scene 1."
            )

        output_clip = Path(
            str(
                manifest[0].get(
                    "output_clip",
                    "",
                )
            )
        )

        expected_identity = scene_clip_identity(
            scene_number
        )
        if output_clip.stem != expected_identity:
            raise ValueError(
                "El clip de diseño de vídeo debe corresponder "
                f"a {expected_identity}."
            )

        if not output_clip.exists():
            raise FileNotFoundError(
                "No existe el clip de diseño de vídeo: "
                f"{output_clip}"
            )

        return output_clip

    @staticmethod
    def _telemetry_artifacts(
        project,
    ):
        return PipelineTelemetryArtifacts(
            storyboard_path=project.storyboard_path(),
            images_manifest_path=project.images_manifest_path(),
            final_audio_path=project.final_audio_path(),
            audio_path=project.audio_path(),
        )
