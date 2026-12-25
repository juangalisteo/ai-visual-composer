"""STUDIO keeps the original sound and the picture rules its length (S1).

A downloaded or phone video can have more or less sound than picture. Since
J1 the final video's streams are checked against the expected length, so such
a video used to stop STUDIO with an error. Now, when the picture and the sound
of the input last the same within the profile's stream tolerance, nothing
changes; otherwise the output lasts as long as the picture: the missing sound
is filled with silence, the extra sound is cut at the end, and a video that
could be copied without encoding is encoded instead.
"""

import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.studio import StudioProfileLoader
from app.modules.studio.montage import (
    StudioMontageClip,
    StudioMontagePlan,
    StudioMontageService,
)
from app.modules.studio.render_service import StudioRenderService
from app.modules.studio.video_audio_srt import (
    StudioVideoAudioSrtPlan,
    StudioVideoAudioSrtService,
)
from app.modules.translator.translation import TranslatedPhrase
from app.modules.video.intro_outro import (
    IntroOutroComposer,
    IntroOutroMediaProbe,
    IntroOutroPlan,
    IntroOutroSelection,
)
from app.shared.media_probe import MediaInfo, MediaProbe
from app.shared.profile_identity import OperationalProfileKey
from app.shared.profile_resolver import ProfileResolver
from tests.test_translator_output import _run as run_translator
from tests.translator_fakes import FakeProbe


KEY = OperationalProfileKey("studio", "vertical", "studio_vertical")
TOLERANCE = 0.25
# A frame and an AAC frame of margin for the length of an encoded stream.
STREAM_MARGIN = 0.05

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg no disponible",
)


def _profile():
    """The vertical STUDIO profile, small and fast for the tests."""
    profile = StudioProfileLoader().load(ProfileResolver().load_operational(KEY), KEY)
    return replace(profile, width=180, height=320, preset="ultrafast")


def _info(duration, video_duration=None, audio_duration=None, audio=True):
    return MediaInfo(
        duration=duration,
        width=180,
        height=320,
        fps=30.0,
        pixel_format="yuv420p",
        video_codec="h264",
        audio_codec="aac" if audio else None,
        audio_sample_rate=48000 if audio else None,
        audio_channels=2 if audio else None,
        video_duration=video_duration,
        audio_duration=audio_duration,
    )


def _complete_info(**changes):
    """A clip with every field the montage contract reads."""
    return replace(
        _info(1.0),
        nominal_fps=30.0,
        sample_aspect_ratio="1:1",
        time_base="1/15360",
        audio_channel_layout="stereo",
        **changes,
    )


def _clip(
    path, picture, sound, size="180x320", fps=30, sound_first=False, frequency=440
):
    """A clip whose picture and sound last what is asked, each on its own."""
    maps = (
        ["-map", "1:a:0", "-map", "0:v:0"]
        if sound_first
        else ["-map", "0:v:0", "-map", "1:a:0"]
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=blue:s={size}:r={fps}:d={picture}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={frequency}:sample_rate=48000:duration={sound}",
            *maps,
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return Path(path)


def _streams(path):
    info = MediaProbe.inspect(path)
    return info.video_duration, info.audio_duration


def _frames(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return int(result.stdout.strip())


def _max_volume(path, start):
    """Loudest level, in dB, of the sound from ``start`` seconds on."""
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-ss",
            str(start),
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"max_volume: (-?[0-9.]+|-inf) dB", result.stderr)
    assert match, result.stderr
    return float(match.group(1))


# MediaInfo: the length a video made from a file lasts.


def test_the_files_length_when_picture_and_sound_agree():
    info = _info(10.02, video_duration=10.0, audio_duration=10.02)

    assert info.streams_agree(TOLERANCE)
    assert info.output_duration(TOLERANCE) == 10.02


def test_the_tolerance_itself_still_agrees():
    info = _info(10.25, video_duration=10.0, audio_duration=10.25)

    assert info.streams_agree(TOLERANCE)
    assert info.output_duration(TOLERANCE) == 10.25
    assert not info.streams_agree(0.2)
    assert info.output_duration(0.2) == 10.0


@pytest.mark.parametrize(
    ("video_duration", "audio_duration"), ((10.0, 11.0), (11.0, 10.0))
)
def test_the_pictures_length_when_the_sound_does_not_agree(
    video_duration, audio_duration
):
    info = _info(11.0, video_duration=video_duration, audio_duration=audio_duration)

    assert not info.streams_agree(TOLERANCE)
    assert info.output_duration(TOLERANCE) == video_duration


def test_unknown_stream_lengths_are_the_files():
    info = _info(4.0)

    assert (info.picture_duration, info.sound_duration) == (4.0, 4.0)
    assert info.output_duration(TOLERANCE) == 4.0


def test_without_sound_the_pictures_length():
    info = _info(4.0, video_duration=3.0, audio=False)

    assert info.sound_duration is None
    assert not info.streams_agree(TOLERANCE)
    assert info.output_duration(TOLERANCE) == 3.0


@needs_ffmpeg
def test_ffprobe_gives_the_order_of_the_streams(tmp_path):
    picture_first = _clip(tmp_path / "picture_first.mp4", 1.0, 1.0)
    sound_first = _clip(tmp_path / "sound_first.mp4", 1.0, 1.0, sound_first=True)

    assert MediaProbe.inspect(picture_first).stream_types == ("video", "audio")
    assert MediaProbe.inspect(sound_first).stream_types == ("audio", "video")


# SRT + VIDEO, SOLO VIDEO and INTRO / OUTRO: StudioRenderService.


def _render(source, output, profile):
    return StudioRenderService().render(
        video_path=source,
        profile_key=KEY,
        profile=profile,
        output_path=output,
    )


@needs_ffmpeg
def test_a_longer_sound_is_cut_where_the_picture_ends(tmp_path):
    profile = _profile()
    source = _clip(tmp_path / "source.mp4", 2.0, 3.0, size="160x90")

    result = _render(source, tmp_path / "out.mp4", profile)

    video, audio = _streams(result.output_path)
    assert video == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert audio == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert result.expected_duration == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert _frames(result.output_path) == _frames(source)


@needs_ffmpeg
def test_a_shorter_sound_is_filled_with_silence(tmp_path):
    profile = _profile()
    source = _clip(tmp_path / "source.mp4", 3.0, 2.0, size="160x90")

    result = _render(source, tmp_path / "out.mp4", profile)

    video, audio = _streams(result.output_path)
    assert video == pytest.approx(3.0, abs=STREAM_MARGIN)
    assert audio == pytest.approx(3.0, abs=STREAM_MARGIN)
    assert _max_volume(result.output_path, 0.0) > -40
    assert _max_volume(result.output_path, 2.2) < -60


@needs_ffmpeg
def test_a_video_in_the_output_format_is_encoded_when_its_sound_does_not_agree(
    tmp_path,
):
    profile = _profile()
    source = _clip(tmp_path / "source.mp4", 3.0, 2.0)
    assert StudioRenderService.source_meets_output(
        replace(MediaProbe.inspect(source), audio_duration=None, video_duration=None),
        profile,
    )

    result = _render(source, tmp_path / "out.mp4", profile)

    assert "copy" not in result.command
    assert "-filter_complex" in result.command
    video, audio = _streams(result.output_path)
    assert video == pytest.approx(3.0, abs=STREAM_MARGIN)
    assert audio == pytest.approx(3.0, abs=STREAM_MARGIN)


@needs_ffmpeg
def test_a_video_in_the_output_format_whose_sound_agrees_is_still_copied(tmp_path):
    profile = _profile()
    source = _clip(tmp_path / "source.mp4", 2.0, 2.0)

    result = _render(source, tmp_path / "out.mp4", profile)

    assert "copy" in result.command
    assert "-filter_complex" not in result.command


# MONTAJE VÍDEOS.


@needs_ffmpeg
@pytest.mark.parametrize("transitions", (False, True))
def test_montage_joins_a_clip_with_more_sound_and_a_clip_with_its_sound_first(
    tmp_path, transitions
):
    profile = _profile()
    first = _clip(tmp_path / "first.mp4", 1.0, 2.0, size="160x90")
    second = _clip(tmp_path / "second.mp4", 1.0, 1.0, size="160x90", sound_first=True)
    clips = (
        StudioMontageClip(1, first, first.name),
        StudioMontageClip(2, second, second.name),
    )

    result = StudioMontageService().compose(
        StudioMontagePlan(KEY, transitions, clips),
        tmp_path / "montage.mp4",
        profile,
    )

    video, audio = _streams(result.output_path)
    assert video == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert audio == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert result.expected_duration == pytest.approx(2.0, abs=STREAM_MARGIN)


@needs_ffmpeg
def test_montage_still_copies_clips_that_agree_and_share_their_order(tmp_path):
    profile = _profile()
    first = _clip(tmp_path / "first.mp4", 1.0, 1.0, size="160x90", sound_first=True)
    second = _clip(tmp_path / "second.mp4", 1.0, 1.0, size="160x90", sound_first=True)
    clips = (
        StudioMontageClip(1, first, first.name),
        StudioMontageClip(2, second, second.name),
    )

    result = StudioMontageService().compose(
        StudioMontagePlan(KEY, False, clips),
        tmp_path / "montage.mp4",
        profile,
    )

    assert result.normalized_clip_count == 0
    assert "copy" in result.command


def test_montage_normalizes_a_clip_that_does_not_agree_or_has_its_sound_first():
    profile = _profile()
    service = StudioMontageService()
    contract = service._build_contract(((None, _complete_info()),), profile)

    assert not service._requires_normalization(_complete_info(), contract, profile)
    assert service._requires_normalization(
        _complete_info(duration=2.0, video_duration=1.0, audio_duration=2.0),
        contract,
        profile,
    )
    assert service._requires_normalization(
        _complete_info(stream_types=("audio", "video")), contract, profile
    )
    assert not service._requires_normalization(
        _complete_info(stream_types=("video", "audio")), contract, profile
    )


def test_montage_copies_only_clips_that_agree_and_share_their_order():
    profile = _profile()
    service = StudioMontageService()
    agree = _complete_info()
    clip = SimpleNamespace(original_name="clip.mp4")

    assert service._can_stream_copy(((clip, agree), (clip, agree)), profile)
    assert not service._can_stream_copy(
        ((clip, agree), (clip, replace(agree, audio_duration=2.0))), profile
    )
    assert not service._can_stream_copy(
        (
            (clip, replace(agree, stream_types=("video", "audio"))),
            (clip, replace(agree, stream_types=("audio", "video"))),
        ),
        profile,
    )


# INTRO / OUTRO resources.


@needs_ffmpeg
def test_an_outro_with_more_sound_is_prepared_to_its_picture(tmp_path):
    profile = _profile()
    main = _clip(tmp_path / "main.mp4", 1.0, 1.0)
    outro = _clip(tmp_path / "outro.mp4", 1.0, 2.0, frequency=880)
    assert IntroOutroMediaProbe().inspect(outro).video_duration == pytest.approx(
        1.0, abs=STREAM_MARGIN
    )

    composition = IntroOutroComposer().compose(
        main_path=main,
        final_path=tmp_path / "final.mp4",
        selection=IntroOutroPlan(outro=IntroOutroSelection(outro, "outro")),
        config=profile,
        expected_main_duration=MediaProbe.get_duration(main),
    )

    assert composition.normalized_positions == ("outro",)
    video, audio = _streams(composition.output_path)
    assert video == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert audio == pytest.approx(2.0, abs=STREAM_MARGIN)


# VIDEO + AUDIO | SRT: the video's own sound is not used.


@needs_ffmpeg
def test_video_audio_srt_lasts_the_picture_of_a_video_with_more_sound(tmp_path):
    profile = _profile()
    video = _clip(tmp_path / "video.mp4", 2.0, 3.0, size="160x90")
    new_audio = tmp_path / "nuevo.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:sample_rate=48000:duration=2.5",
            str(new_audio),
        ],
        check=True,
        capture_output=True,
    )

    output, duration, _command = StudioVideoAudioSrtService().render(
        StudioVideoAudioSrtPlan(video_path=video, audio_path=new_audio),
        tmp_path / "out.mp4",
        profile,
    )

    assert duration == pytest.approx(2.0, abs=STREAM_MARGIN)
    video_stream, audio_stream = _streams(output)
    assert video_stream == pytest.approx(2.0, abs=STREAM_MARGIN)
    assert audio_stream == pytest.approx(2.0, abs=STREAM_MARGIN)


def test_the_audio_tail_question_measures_the_picture_like_the_render():
    from unittest.mock import Mock

    from app.controllers.interaction.studio.video_audio_srt_selection import (
        StudioVideoAudioSrtSelection,
    )

    probe = Mock()
    probe.inspect.return_value = _info(11.0, video_duration=10.0, audio_duration=11.0)
    probe.get_duration.return_value = 10.5
    selector = Mock()
    selection = StudioVideoAudioSrtSelection(
        Mock(), Mock(), probe, Mock(), audio_tail_margin=Mock(return_value=0.1)
    )

    plan = selection.select_audio_tail(
        StudioVideoAudioSrtPlan(Path("v.mp4"), Path("a.mp3")),
        _profile(),
        writer=Mock(),
        selector=selector,
    )

    # 10.5 s of new audio is not shorter than the 10 s of picture: no question.
    selector.assert_not_called()
    assert plan.video_duration == 10.0


# TRADUCTOR: the dubbing starts from the same length.


def _translate(phrases):
    return tuple(
        TranslatedPhrase(
            item.index, item.start, item.end, item.text, f"ES {item.index}", 1
        )
        for item in phrases
    ), 0.5


def test_the_translator_dubs_to_the_picture_when_the_english_sound_is_longer(tmp_path):
    probe = FakeProbe(4.0, video_duration=3.0, audio_duration=4.0)

    result, _project = run_translator(tmp_path, _translate, probe=probe)

    assert result.dubbing.timeline.video_duration == 3.0
    assert probe.paths == [tmp_path / "v.mp4"]


def test_the_translator_keeps_the_files_length_when_the_sound_agrees(tmp_path):
    probe = FakeProbe(3.1, video_duration=3.0, audio_duration=3.1)

    result, _project = run_translator(tmp_path, _translate, probe=probe)

    assert result.dubbing.timeline.video_duration == 3.1
