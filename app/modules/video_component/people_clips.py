"""Scenes with people in Video (J2): WAN at a larger size, and plan B.

The WAN profile may declare ``video_component.people``:

- ``generation``: the ``width`` and ``height`` WAN uses in the scenes with
  people (a small face changes along the clip at the usual size).
- ``out_of_memory_fallback``: ``internal_scale``, ``zoom_amount`` and ``fps``
  of the still image with a soft zoom (FFmpeg ``zoompan``) that replaces the
  clip when WAN runs out of memory at that size.

Without ``people`` every scene keeps the size of ``generation`` and nothing
changes. A scene has people when the storyboard marked the protagonist in it
(``uses_protagonist``) or when its subject or its filmable image names a
person (``human_subject_cues`` of prompts/image/rules.json).
"""

from dataclasses import dataclass
import hashlib
from pathlib import Path

from app.modules.images.prompt_system import (
    load_human_subject_cues,
    mentions_human_subject,
)
from app.modules.video.config.motion_config import MotionConfig
from app.modules.video.ffmpeg.runner import Runner
from app.modules.video.motion.motion_builder import MotionBuilder
from app.modules.video_component.models import VideoClipGenerationResult
from app.modules.video_component.profile_parameters import (
    _required_float,
    _required_int,
)
from app.shared.operational_error import OperationalError


# Category of the WAN error when ComfyUI runs out of GPU memory.
OUT_OF_MEMORY_CATEGORY = "OUT_OF_MEMORY"
# Fields of a storyboard scene that say who is in it.
_PEOPLE_FIELDS = (
    "visible_subject",
    "filmable_interpretation",
)


@dataclass(frozen=True)
class StillZoomSettings:
    internal_scale: int
    zoom_amount: float
    fps: int


@dataclass(frozen=True)
class PeopleClipSettings:
    width: int
    height: int
    fallback: StillZoomSettings


def load_people_clip_settings(video_profile):
    """``video_component.people`` of the WAN profile; None if not declared."""
    video_component = video_profile.get("video_component", {})
    people = video_component.get("people")
    if people is None:
        return None
    if not isinstance(people, dict):
        raise ValueError(
            "Parámetro de vídeo inválido: people."
        )
    generation = people.get("generation")
    fallback = people.get("out_of_memory_fallback")
    if not isinstance(generation, dict):
        raise ValueError(
            "Parámetro de vídeo inválido: people.generation."
        )
    if not isinstance(fallback, dict):
        raise ValueError(
            "Parámetro de vídeo inválido: people.out_of_memory_fallback."
        )
    return PeopleClipSettings(
        width=_required_int(generation, "width", "people.generation.width"),
        height=_required_int(generation, "height", "people.generation.height"),
        fallback=StillZoomSettings(
            internal_scale=_required_int(
                fallback,
                "internal_scale",
                "people.out_of_memory_fallback.internal_scale",
            ),
            zoom_amount=_required_float(
                fallback,
                "zoom_amount",
                "people.out_of_memory_fallback.zoom_amount",
            ),
            fps=_required_int(
                fallback,
                "fps",
                "people.out_of_memory_fallback.fps",
            ),
        ),
    )


class PeopleClips:
    """Who is in each scene and the plan B of the clips with people."""

    def __init__(self, settings, cues=None, runner=None):
        self.settings = settings
        self.cues = load_human_subject_cues() if cues is None else tuple(cues)
        self.runner = runner or Runner()

    def shows_people(self, scene):
        if scene.get("uses_protagonist") is True:
            return True
        text = " ".join(
            str(scene.get(field_name, ""))
            for field_name in _PEOPLE_FIELDS
        ).lower()
        return mentions_human_subject(text, self.cues)

    def apply_size(self, overrides):
        """``overrides`` of WAN with the size of the scenes with people."""
        return {
            **overrides,
            "generation_width": self.settings.width,
            "generation_height": self.settings.height,
        }

    @staticmethod
    def is_out_of_memory(error):
        if not isinstance(error, OperationalError):
            return False
        metadata = error.context.technical_metadata or {}
        return metadata.get("category") == OUT_OF_MEMORY_CATEGORY

    def still_zoom_clip(
        self,
        source_image,
        output_path,
        image_size,
        overrides,
    ):
        """Plan B: the image with a soft zoom, as long as the WAN clip."""
        fallback = self.settings.fallback
        duration = overrides["frames"] / overrides["fps"]
        width, height = image_size
        motion = MotionBuilder(
            MotionConfig(
                enabled=True,
                internal_scale=fallback.internal_scale,
                base_zoom=0.0,
                zoom_amount=fallback.zoom_amount,
                pan_zoom_enabled=False,
                pan_zoom_start=0.0,
                selection="sequence",
                avoid_repeats=False,
                types=("zoom_in",),
                weights={},
            )
        ).build(
            image_index=0,
            image_count=1,
            image_path=source_image,
            duration=duration,
            width=width,
            height=height,
            fps=fallback.fps,
        )
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.runner.run([
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-loop",
            "1",
            "-i",
            str(source_image),
            "-vf",
            motion["filter"],
            "-frames:v",
            str(motion["frame_count"]),
            "-c:v",
            "libx264",
            "-crf",
            "12",
            "-pix_fmt",
            "yuv420p",
            str(output_path),
        ])
        return VideoClipGenerationResult(
            source_image=Path(source_image),
            output_clip=output_path,
            manifest_path=None,
            prompt_id="",
            backend="ffmpeg",
            model="zoompan",
            workflow="out_of_memory_fallback",
            seed=0,
            frames=motion["frame_count"],
            fps=float(fallback.fps),
            generation_width=width,
            generation_height=height,
            steps=0,
            cfg=0.0,
            sampler="",
            scheduler="",
            profile_name=overrides["profile_name"],
            duration_seconds=motion["frame_count"] / fallback.fps,
            fingerprint=_file_sha256(output_path),
            motion_summary="still image with a soft zoom in",
            camera_motion="zoom_in",
            motion_level="still",
        )


def _file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
