"""The video stream of the final video lasts as long as its audio (J1).

With scenes of different durations, each still image used to enter FFmpeg
with the average duration while the motion and the transitions used the
duration of its own scene: the video stream stopped at the first long scene
and the file still lasted as long as the audio.
"""

import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.modules.video.ffmpeg.command_builder import CommandBuilder
from app.modules.video.ffmpeg.graphs.graph_context import GraphContext
from app.modules.video.ffmpeg.graphs.motion_graph_builder import (
    MotionGraphBuilder,
)
from app.modules.video.ffmpeg.graphs.transition_graph_builder import (
    TransitionGraphBuilder,
)
from app.modules.video.config.validation_config import ValidationConfig
from app.modules.video.media.timeline_builder import VideoTimeline
from app.modules.video.transitions.transition_builder import TransitionBuilder
from app.modules.video.video_render_service import VideoRenderService
from app.modules.video.video_validator import VideoValidator
from app.shared.media_probe import MediaInfo, MediaProbe
from app.shared.operational_error import OperationalError


SCENES = (3.0, 2.0, 1.0)
FPS = 24
TRANSITION = 0.4

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg no disponible",
)


class _StillMotion:

    def build(self, width, height, fps, **kwargs):
        return {"filter": f"scale={width}:{height}"}


def _ffmpeg(*arguments):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, arguments)],
        check=True,
        capture_output=True,
    )


def _stream_durations(path):
    info = MediaProbe.inspect(path)
    return info.video_duration, info.audio_duration


def _build_context(root):
    images = []
    for number, color in enumerate(("red", "green", "blue"), start=1):
        image = root / f"scene_{number}.png"
        _ffmpeg(
            "-f", "lavfi", "-i", f"color=c={color}:s=160x90",
            "-frames:v", "1", image,
        )
        images.append(image)
    audio = root / "voz.wav"
    _ffmpeg(
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={sum(SCENES)}",
        audio,
    )
    return SimpleNamespace(
        config=SimpleNamespace(
            codec="libx264",
            preset="ultrafast",
            crf=30,
            fps=FPS,
            width=160,
            height=90,
            pixel_format="yuv420p",
            audio_codec="aac",
            audio_bitrate="96k",
            movflags="+faststart",
            transitions=SimpleNamespace(
                enabled=True,
                duration=TRANSITION,
                selection="random",
                avoid_repeats=False,
                types=("fade",),
                weights={"fade": 1},
            ),
            overlays=SimpleNamespace(loop_file=True),
            visual_effects=SimpleNamespace(loop_file=True),
            validation=SimpleNamespace(
                max_duration_difference=0.2,
                max_stream_duration_difference=0.25,
            ),
        ),
        media=SimpleNamespace(
            image_paths=tuple(images),
            media_types=("image",) * 3,
            media_durations=(None,) * 3,
            audio_path=audio,
            output_path=root / "final.mp4",
        ),
        timeline=VideoTimeline(
            audio_duration=sum(SCENES),
            image_duration=sum(SCENES) / 3,
            subtitle_path=None,
            scene_durations=SCENES,
        ),
    )


def _filter(build_context):
    graph = GraphContext(context=build_context, filter_parts=[])
    motion = MotionGraphBuilder(_StillMotion()).build(graph)
    graph = GraphContext(
        context=build_context,
        filter_parts=motion.parts,
        current_stream=motion.current_stream,
        video_streams=motion.video_streams,
    )
    transitions = TransitionGraphBuilder(TransitionBuilder()).build(graph)
    return ";".join(
        (*transitions.parts, f"{transitions.current_stream}null[vout]")
    )


def _components():
    return SimpleNamespace(
        motion_builder=None,
        transition_builder=None,
        overlay_builder=SimpleNamespace(inputs=()),
        visual_effect_builder=SimpleNamespace(inputs=()),
    )


def _render(build_context):
    with patch(
        "app.modules.video.video_render_service.FilterBuilder"
    ) as filter_builder:
        filter_builder.return_value.build.return_value = _filter(
            build_context
        )
        artifacts = VideoRenderService().build_artifacts(
            build_context=build_context,
            filter_context=None,
            components=_components(),
        )
    subprocess.run(
        artifacts.command,
        check=True,
        capture_output=True,
    )
    return artifacts


@needs_ffmpeg
def test_scenes_of_different_durations_fill_the_whole_audio(tmp_path):
    build_context = _build_context(tmp_path)

    artifacts = _render(build_context)

    # Each image enters with its own scene (plus the transition).
    inputs = artifacts.command[
        :artifacts.command.index("-filter_complex")
    ]
    assert [
        inputs[index + 1]
        for index, value in enumerate(inputs)
        if value == "-t"
    ] == ["3.400000", "2.400000", "1.000000"]
    video_duration, audio_duration = _stream_durations(
        artifacts.render_output_path
    )
    assert video_duration == pytest.approx(sum(SCENES), abs=0.1)
    assert audio_duration == pytest.approx(sum(SCENES), abs=0.1)
    assert VideoRenderService().validate(
        build_context,
        output_path=artifacts.render_output_path,
    ) == pytest.approx(sum(SCENES), abs=0.1)


@needs_ffmpeg
def test_the_average_duration_cuts_the_video_stream_and_validation_sees_it(
    tmp_path,
):
    # The montage before J1: every image enters with the average duration.
    build_context = _build_context(tmp_path)
    average = sum(SCENES) / 3
    command = CommandBuilder().build(
        images=build_context.media.image_paths,
        audio_path=build_context.media.audio_path,
        output_path=tmp_path / "cortado.mp4",
        filter_complex=_filter(build_context),
        codec="libx264",
        preset="ultrafast",
        crf=30,
        fps=FPS,
        pixel_format="yuv420p",
        audio_codec="aac",
        audio_bitrate="96k",
        movflags="+faststart",
        audio_duration=sum(SCENES),
        transition_duration=TRANSITION,
        scene_durations=(average,) * 3,
    )
    subprocess.run(command, check=True, capture_output=True)
    output = tmp_path / "cortado.mp4"

    video_duration, _ = _stream_durations(output)
    assert video_duration < sum(SCENES) - 1.0
    # The file lasts as long as the audio: the old check let it through.
    assert VideoValidator().validate(
        output_path=output,
        expected_duration=sum(SCENES),
        max_duration_difference=0.2,
    ) == pytest.approx(sum(SCENES), abs=0.1)

    with pytest.raises(OperationalError) as error:
        VideoValidator().validate(
            output_path=output,
            expected_duration=sum(SCENES),
            max_duration_difference=0.2,
            max_stream_duration_difference=0.25,
        )

    context = error.value.context
    assert context.family == "VALIDATION"
    assert context.user_message.startswith(
        "La pista de vídeo del vídeo generado dura "
    )
    assert "debía durar 6,00 s." in context.user_message


def _info(video_duration, audio_duration):
    return MediaInfo(
        duration=10.0,
        width=160,
        height=90,
        fps=24.0,
        pixel_format="yuv420p",
        video_codec="h264",
        audio_codec=None if audio_duration is None else "aac",
        audio_sample_rate=None,
        audio_channels=None,
        video_duration=video_duration,
        audio_duration=audio_duration,
    )


def _validate_with(info, tolerance=0.25, tmp_path=None):
    output = tmp_path / "final.mp4"
    output.write_bytes(b"mp4")
    with patch(
        "app.modules.video.video_validator.MediaProbe.get_duration",
        return_value=10.0,
    ), patch(
        "app.modules.video.video_validator.MediaProbe.inspect",
        return_value=info,
    ) as inspect:
        result = VideoValidator().validate(
            output_path=output,
            expected_duration=10.0,
            max_duration_difference=0.2,
            max_stream_duration_difference=tolerance,
        )
    return result, inspect


def test_streams_within_the_tolerance_pass(tmp_path):
    result, inspect = _validate_with(
        _info(9.75, 10.25), tmp_path=tmp_path
    )

    assert result == 10.0
    inspect.assert_called_once()


def test_a_short_audio_stream_is_an_error(tmp_path):
    with pytest.raises(OperationalError) as error:
        _validate_with(_info(10.0, 9.7), tmp_path=tmp_path)

    assert error.value.context.user_message == (
        "La pista de audio del vídeo generado dura 9,70 s y debía durar "
        "10,00 s."
    )
    assert error.value.context.technical_metadata["stream"] == "audio"


def test_a_long_video_stream_is_an_error(tmp_path):
    with pytest.raises(OperationalError) as error:
        _validate_with(_info(10.3, 10.0), tmp_path=tmp_path)

    assert "pista de vídeo" in error.value.context.user_message


def test_a_video_without_audio_only_checks_the_video_stream(tmp_path):
    result, _ = _validate_with(_info(10.0, None), tmp_path=tmp_path)

    assert result == 10.0


def test_without_a_stream_tolerance_the_streams_are_not_probed(tmp_path):
    output = tmp_path / "clip.mp4"
    output.write_bytes(b"mp4")
    with patch(
        "app.modules.video.video_validator.MediaProbe.get_duration",
        return_value=10.0,
    ), patch(
        "app.modules.video.video_validator.MediaProbe.inspect",
    ) as inspect:
        VideoValidator().validate(
            output_path=output,
            expected_duration=10.0,
            max_duration_difference=0.2,
        )

    inspect.assert_not_called()


def test_a_negative_stream_tolerance_is_rejected():
    assert ValidationConfig(0.2, 0.0).max_stream_duration_difference == 0.0
    with pytest.raises(ValueError, match="no puede ser negativa"):
        ValidationConfig(
            max_duration_difference=0.2,
            max_stream_duration_difference=-0.01,
        )
