import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, patch

import main as app_main

from app.core import start
from app.core.execution_request import (
    ApplicationExecutionRequest,
    StandardExecutionRequest,
)
from app.modules.script import (
    PreparedScript,
)
from app.modules.video.intro_outro import (
    IntroOutroPlan,
    IntroOutroSelection,
)
from app.modules.images.protagonist import load_protagonist
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.subtitle_profile_identity import SubtitleProfileKey


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class FakeConfigManager:

    subtitle_profile = object()
    script_operational_key = OperationalProfileKey(
        ProfileComponent.GUION,
        "test_format",
        "test_profile",
    )
    subtitle_profile_key = SubtitleProfileKey(
        component=ProfileComponent.GUION,
        format="test_format",
        family="test_family",
        profile_id="test_profile",
    )

    def __init__(
        self,
        operational_profile_key=None,
        voice_config_id=None,
    ):
        self._operational_profile_key = operational_profile_key
        self._voice_config_id = voice_config_id

    def get_operational_profile_key(self):
        return (
            self._operational_profile_key
            or self.script_operational_key
        )

    def get_tts_voice_configuration(self):
        return SimpleNamespace(
            display_name="Voz de prueba",
            voice=SimpleNamespace(voice_id="test_voice"),
        )

    def get_ai_config(
        self
    ):
        return {
            "model": "test-model",
        }

    def get_profile_config(
        self
    ):
        return {
            "tone": "modo_conciencia",
            "format": "horizontal",
            "duration": 10,
            "images": {"seed_mode": "fixed", "seed": 1000},
            "builders": {
                "script": True,
                "voice": True,
                "subtitles": True,
                "storyboard": True,
                "images": True,
                "video": True,
            },
            "video_style": {
                "fps": 30,
            },
        }

    def get_subtitle_profile_by_key(
        self,
        subtitle_profile_key,
    ):
        if subtitle_profile_key != self.subtitle_profile_key:
            raise AssertionError(
                "La prueba debe transportar la SubtitleProfileKey completa."
            )
        return self.subtitle_profile


def _standard_request(
    *,
    project_name,
    pipeline_mode,
    subtitle_profile_key=None,
):
    return ApplicationExecutionRequest(
        project_name=project_name,
        overwrite_project=False,
        operational_profile_key=FakeConfigManager.script_operational_key,
        subtitle_profile_key=subtitle_profile_key,
        route=StandardExecutionRequest(
            pipeline_mode=pipeline_mode,
            voice_config_id="test_voice",
        ),
    )


class FakeVoiceBuilder:
    received_scripts = []

    def __init__(self, config_manager=None):
        self.config_manager = config_manager

    def build(
        self,
        script,
        output_path=None,
    ):
        self.received_scripts.append(
            script
        )
        return Path(output_path) if output_path is not None else Path(
            "output/full test/audio/voz.mp3"
        )


def fake_script_execute(
    *,
    output_script_path,
    **_
):
    text = (
        "Este es el guion entregado al flujo productivo "
        "normal del sistema."
    )
    output_script_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )
    output_script_path.write_text(
        text,
        encoding="utf-8"
    )
    return PreparedScript(
        text=text,
        source="manual",
        path=output_script_path,
        word_count=10
    )


class ScriptOnlyModeTest(unittest.TestCase):

    def setUp(self):
        # Each test runs from an empty folder: the real PROTAGONISTA texts
        # (summary) and no ComfyUI cleanup (main.py) come from here.
        catalog = load_protagonist(REPOSITORY_ROOT / "config" / "protagonist.json")
        for target, options in (
            (
                "app.modules.standard.execution_coordinator.load_protagonist",
                {"return_value": catalog},
            ),
            ("main._clean_pending_comfyui_files", {}),
        ):
            patcher = patch(target, **options)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_main_script_component_does_not_generate_from_topic(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(
                temp_dir
            )
            previous_cwd = Path.cwd()

            try:
                os.chdir(
                    root
                )
                input_dir = root / "input"
                input_dir.mkdir()
                (
                    input_dir
                    / "tema.txt"
                ).write_text(
                    "conciencia",
                    encoding="utf-8"
                )

                with patch(
                    "app.core.start.ConfigManager",
                    FakeConfigManager
                ):
                    with self.assertRaisesRegex(
                        OperationalError,
                        "No existe input/guion.txt."
                    ):
                        start.run_application(
                            request=_standard_request(
                                project_name="guion component",
                                pipeline_mode="audio",
                            ),
                        )

                self.assertFalse(
                    (
                        root
                        / "output"
                        / "guion component"
                        / "scripts"
                        / "guion.txt"
                    ).exists()
                )
            finally:
                os.chdir(
                    previous_cwd
                )

    def test_main_script_to_image_persists_manual_script_after_output_reset(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(
                temp_dir
            )
            previous_cwd = Path.cwd()

            try:
                os.chdir(
                    root
                )
                input_dir = root / "input"
                input_dir.mkdir()
                (
                    input_dir
                    / "guion.txt"
                ).write_text(
                    "Guion manual persistido tras reset.",
                    encoding="utf-8"
                )
                (
                    input_dir
                    / "tema.txt"
                ).write_text(
                    "tema que no debe usarse",
                    encoding="utf-8"
                )
                stale_path = (
                    root
                    / "output"
                    / "guion component"
                    / "stale.txt"
                )
                stale_path.parent.mkdir(
                    parents=True
                )
                stale_path.write_text(
                    "stale",
                    encoding="utf-8"
                )

                FakeVoiceBuilder.received_scripts = []
                intro_outro_selection = IntroOutroPlan(
                    intro=IntroOutroSelection(
                        Path("assets/videos/intro.mp4"),
                        "intro",
                    )
                )

                with patch(
                    "main.RunController"
                ) as run_controller, patch(
                    "app.core.start.ConfigManager",
                    FakeConfigManager
                ), patch(
                    "app.modules.standard.execution_coordinator.VoiceBuilder",
                    FakeVoiceBuilder
                ), patch(
                    "app.modules.standard.execution_coordinator.MusicSelector",
                    side_effect=AssertionError(
                        "MusicSelector must not run without music"
                    )
                ), patch(
                    "app.modules.standard.execution_coordinator.AudioMixer"
                ) as audio_mixer, patch(
                    "app.modules.standard.execution_coordinator.SubtitleBuilder"
                ) as subtitle_builder, patch(
                    "app.modules.standard.execution_coordinator.SrtOptimizer"
                ) as srt_optimizer, patch(
                    "app.modules.standard.execution_coordinator.StoryboardBuilder"
                ) as storyboard_builder, patch(
                    "app.modules.standard.execution_coordinator.ImageBuilder"
                ) as image_builder, patch(
                    "app.modules.standard.execution_coordinator.VideoBuilder"
                ) as video_builder, patch(
                    "app.shared.media_probe.MediaProbe.get_duration",
                    return_value=None
                ), patch.dict(
                    os.environ,
                    {},
                    clear=False
                ):
                    run_controller.return_value.run.return_value = (
                        ApplicationExecutionRequest(
                            project_name="guion component",
                            overwrite_project=True,
                            operational_profile_key=None,
                            subtitle_profile_key=(
                                FakeConfigManager.subtitle_profile_key
                            ),
                            route=StandardExecutionRequest(
                                pipeline_mode="full",
                                voice_config_id="masculina",
                                music_category=None,
                                overlays_mode="on",
                                intro_outro_plan=intro_outro_selection,
                            ),
                        )
                    )
                    audio_mixer.return_value.build.return_value = Path(
                        "output/guion component/audio/audio_final.mp3"
                    )
                    subtitle_builder.return_value.build.return_value = Path(
                        "output/guion component/subtitles/subtitulos.srt"
                    )
                    srt_optimizer.return_value.optimize.return_value = Path(
                        "output/guion component/subtitles/subtitulos.srt"
                    )
                    storyboard_builder.return_value.build.return_value = Path(
                        "output/guion component/storyboard/storyboard.json"
                    )
                    image_builder.return_value.build.return_value = Path(
                        "output/guion component/images/images_manifest.json"
                    )
                    video_builder.return_value.build.return_value = Path(
                        "output/guion component/video/guion component.mp4"
                    )

                    app_main.main()

                script_path = (
                    root
                    / "output"
                    / "guion component"
                    / "scripts"
                    / "guion.txt"
                )
                self.assertFalse(
                    stale_path.exists()
                )
                self.assertEqual(
                    "Guion manual persistido tras reset.",
                    script_path.read_text(
                        encoding="utf-8"
                    )
                )
                self.assertEqual(
                    [
                        "Guion manual persistido tras reset."
                    ],
                    FakeVoiceBuilder.received_scripts
                )
                video_builder.return_value.build.assert_called_once()
                video_builder.assert_called_once()
                self.assertIs(
                    FakeConfigManager.subtitle_profile,
                    video_builder.call_args.kwargs["subtitle_profile"],
                )
                self.assertNotIn(
                    "warnings",
                    video_builder.call_args.kwargs,
                )
                self.assertEqual(
                    intro_outro_selection,
                    video_builder.call_args.kwargs["intro_outro_selection"],
                )
                self.assertIsInstance(
                    video_builder.call_args.kwargs["config_manager"],
                    FakeConfigManager,
                )
                image_builder.return_value.build.assert_called_once()
                storyboard_builder.return_value.build.assert_called_once()
                subtitle_builder.return_value.build.assert_called_once()
                audio_mixer.return_value.build.assert_called_once()
            finally:
                os.chdir(
                    previous_cwd
                )

    def test_full_without_subtitles_skips_srt_and_renders_once(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            previous_cwd = Path.cwd()

            try:
                os.chdir(root)
                input_dir = root / "input"
                input_dir.mkdir()
                (input_dir / "tema.txt").write_text(
                    "conciencia",
                    encoding="utf-8",
                )

                with patch(
                    "app.core.start.ConfigManager",
                    FakeConfigManager,
                ), patch.object(
                    FakeConfigManager,
                    "get_subtitle_profile_by_key",
                    side_effect=AssertionError(
                        "Subtitle profile must not be resolved"
                    ),
                ), patch(
                    "app.modules.standard.execution_coordinator.ScriptOperation.execute",
                    side_effect=fake_script_execute,
                ), patch(
                    "app.modules.standard.execution_coordinator.VoiceBuilder",
                    FakeVoiceBuilder,
                ), patch(
                    "app.modules.standard.execution_coordinator.MusicSelector",
                    side_effect=AssertionError(
                        "MusicSelector must not run without music"
                    ),
                ), patch(
                    "app.modules.standard.execution_coordinator.AudioMixer"
                ) as audio_mixer, patch(
                    "app.modules.standard.execution_coordinator.SubtitleBuilder"
                ) as subtitle_builder, patch(
                    "app.modules.standard.execution_coordinator.SrtOptimizer"
                ) as srt_optimizer, patch(
                    "app.modules.standard.execution_coordinator.StoryboardBuilder"
                ) as storyboard_builder, patch(
                    "app.modules.standard.execution_coordinator.ImageBuilder"
                ) as image_builder, patch(
                    "app.modules.standard.execution_coordinator.VideoBuilder"
                ) as video_builder, patch(
                    "app.shared.media_probe.MediaProbe.get_duration",
                    return_value=10.0,
                ):
                    final_video = Path(
                        "output/full without subtitles/video/"
                        "full without subtitles.mp4"
                    )
                    audio_mixer.return_value.build.return_value = Path(
                        "output/full without subtitles/audio/audio_final.mp3"
                    )
                    storyboard_builder.return_value.build.return_value = Path(
                        "output/full without subtitles/storyboard/storyboard.json"
                    )
                    image_builder.return_value.build.return_value = Path(
                        "output/full without subtitles/images/images_manifest.json"
                    )
                    video_builder.return_value.build.return_value = final_video

                    result = start.run_application(
                        request=_standard_request(
                            project_name="full without subtitles",
                            pipeline_mode="full_without_subtitles",
                        ),
                    )

                self.assertEqual(final_video, result)
                subtitle_builder.assert_not_called()
                srt_optimizer.assert_not_called()
                video_builder.assert_called_once_with(
                    subtitle_profile=None,
                    overlays_mode=None,
                    render_subtitles=False,
                    config_manager=ANY,
                    project=ANY,
                )
                video_builder.return_value.build.assert_called_once_with()
                self.assertFalse(
                    (root / "output/full without subtitles/subtitles/subtitulos.srt")
                    .exists()
                )
                self.assertNotIn("_sin_subtitulos", str(result))
            finally:
                os.chdir(previous_cwd)

    def test_full_mode_reuses_script_operation_and_continues_with_prepared_text(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(
                temp_dir
            )
            previous_cwd = Path.cwd()

            try:
                os.chdir(
                    root
                )
                input_dir = root / "input"
                input_dir.mkdir()
                (
                    input_dir
                    / "tema.txt"
                ).write_text(
                    "conciencia",
                    encoding="utf-8"
                )

                FakeVoiceBuilder.received_scripts = []

                with patch(
                    "app.core.start.ConfigManager",
                    FakeConfigManager
                ), patch(
                    "app.modules.standard.execution_coordinator.ScriptOperation.execute",
                    side_effect=fake_script_execute
                ) as script_operation, patch(
                    "app.modules.standard.execution_coordinator.VoiceBuilder",
                    FakeVoiceBuilder
                ), patch(
                    "app.modules.standard.execution_coordinator.MusicSelector",
                    side_effect=AssertionError(
                        "MusicSelector must not run without music"
                    )
                ), patch(
                    "app.modules.standard.execution_coordinator.AudioMixer"
                ) as audio_mixer, patch(
                    "app.modules.standard.execution_coordinator.SubtitleBuilder"
                ) as subtitle_builder, patch(
                    "app.modules.standard.execution_coordinator.SrtOptimizer"
                ) as srt_optimizer, patch(
                    "app.modules.standard.execution_coordinator.StoryboardBuilder"
                ) as storyboard_builder, patch(
                    "app.modules.standard.execution_coordinator.ImageBuilder"
                ) as image_builder, patch(
                    "app.modules.standard.execution_coordinator.VideoBuilder"
                ) as video_builder, patch(
                    "app.shared.media_probe.MediaProbe.get_duration",
                    return_value=10.0
                ):
                    audio_mixer.return_value.build.return_value = Path(
                        "output/full test/audio/audio_final.mp3"
                    )
                    subtitle_builder.return_value.build.return_value = Path(
                        "output/full test/subtitles/subtitulos.srt"
                    )
                    srt_optimizer.return_value.optimize.return_value = Path(
                        "output/full test/subtitles/subtitulos.srt"
                    )
                    storyboard_builder.return_value.build.return_value = Path(
                        "output/full test/storyboard/storyboard.json"
                    )
                    image_builder.return_value.build.return_value = Path(
                        "output/full test/images/images_manifest.json"
                    )
                    video_builder.return_value.build.return_value = Path(
                        "output/full test/video/full test.mp4"
                    )

                    result = start.run_application(
                        request=_standard_request(
                            project_name="full test",
                            pipeline_mode="full",
                            subtitle_profile_key=FakeConfigManager.subtitle_profile_key,
                        ),
                    )

                self.assertEqual(
                    1,
                    script_operation.call_count
                )
                self.assertEqual(
                    [
                        "Este es el guion entregado al flujo productivo "
                        "normal del sistema."
                    ],
                    FakeVoiceBuilder.received_scripts
                )
                self.assertEqual(
                    Path(
                        "output/full test/video/full test.mp4"
                    ),
                    result
                )
            finally:
                os.chdir(
                    previous_cwd
                )

if __name__ == "__main__":
    unittest.main()
