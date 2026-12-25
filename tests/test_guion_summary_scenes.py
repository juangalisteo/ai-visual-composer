"""GUION summary: real order and Spanish names (A2, fallo 12)."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.pipeline_telemetry import PipelineTelemetry
from app.managers.pipeline_summary import PipelineSummary
from app.modules.video.video_build_context_factory import VideoBuildContextFactory


FACTORY = "app.modules.video.video_build_context_factory"


def test_stage_order_is_the_order_of_execution_with_spanish_names():
    assert PipelineTelemetry.STAGE_ORDER == (
        "Guion",
        "Protagonista",
        "Voz",
        "Audio",
        "Subtítulos",
        "Storyboard",
        "Imágenes",
        "Vídeo final",
    )


def test_complete_lists_the_stages_in_execution_order():
    summary = PipelineSummary("test_project")
    stage_times = {name: 1.0 for name in reversed(PipelineTelemetry.STAGE_ORDER)}
    with patch.object(summary, "print"):
        PipelineTelemetry(clock=lambda: 0.0).complete(
            summary=summary,
            stage_times=stage_times,
            pipeline_start=0.0,
        )
    assert tuple(summary.stage_times) == PipelineTelemetry.STAGE_ORDER


def test_the_summary_shows_the_images_and_their_seconds():
    summary = PipelineSummary("test_project")
    summary.set_scene_count(3)
    summary.set_image_count(3)
    summary.set_media_duration(18.0)
    rendered = summary.render()
    assert "Imágenes................... 3" in rendered
    assert "Segundos por imagen........ 6,00" in rendered


def _factory_messages(**build_options):
    project = SimpleNamespace(
        subtitle_path=lambda: Path("project.srt"),
        storyboard_path=lambda: Path("project_storyboard.json"),
        images_manifest_path=lambda: Path("project_images.json"),
        video_path=lambda: Path("project.mp4"),
    )
    config = SimpleNamespace(
        subtitle_offset=0.0,
        transitions=SimpleNamespace(duration=0.4),
        width=640,
        height=360,
        fps=24,
    )
    media = SimpleNamespace(
        audio_path=Path("audio.mp3"),
        subtitle_path=None,
        output_path=Path("out.mp4"),
        image_paths=(Path("one"), Path("two")),
        scene_durations=(6.6, 7.4),
    )
    timeline = SimpleNamespace(
        audio_duration=14.0,
        image_duration=7.0,
        scene_durations=(6.6, 7.4),
    )
    messages = []
    with (
        patch(f"{FACTORY}.ProjectManager", return_value=project),
        patch(f"{FACTORY}.AudioResolver") as audio_resolver,
        patch(f"{FACTORY}.VideoConfigLoader") as config_loader,
        patch(f"{FACTORY}.MediaLoader") as media_loader,
        patch(f"{FACTORY}.TimelineBuilder") as timeline_builder,
        patch(
            f"{FACTORY}.ProgressLogger.detail",
            side_effect=lambda message, **_: messages.append(message),
        ),
    ):
        audio_resolver.return_value.resolve.return_value = Path("audio.mp3")
        config_loader.return_value.load.return_value = config
        media_loader.return_value.load.return_value = media
        timeline_builder.return_value.build.return_value = timeline
        VideoBuildContextFactory().build(
            audio_path="audio.mp3",
            output_path="out.mp4",
            render_subtitles=False,
            **build_options,
        )
    return messages


def test_final_video_talks_about_images():
    messages = _factory_messages(images_manifest_path="images.json")
    assert "Imágenes: 2" in messages
    assert "Duración por imagen: de 6.60 a 7.40 segundos (storyboard)" in messages
