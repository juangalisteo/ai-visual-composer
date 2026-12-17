"""TRADUCTOR, T2 part E: subtitles (if asked for) and the final video with STUDIO's render."""

from array import array
import dataclasses
import json
import math
from fractions import Fraction
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace
import wave

import pytest

from app.modules.studio.video_audio_srt import (
    StudioVideoAudioSrtPlan,
    StudioVideoAudioSrtService,
)
from app.modules.translator.dubbing import DubbedPhrase, DubTimeline
from app.modules.translator.final_video import (
    FinalVideoMaker,
    FinalVideoProfiles,
    resolve_profiles,
)
from app.modules.translator.settings import TranslatorOutputProfiles, TranslatorSettings
from app.shared.operational_error import OperationalError


HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg no está instalado")
REAL = TranslatorSettings()

TIMELINE = DubTimeline(
    (
        DubbedPhrase(1, 0.0, 0.2, 1.4, 1.0, "Hola qué tal"),
        DubbedPhrase(2, 1.5, 1.6, 3.0, 1.18, "adiós amigo"),
    ),
    2.0,
)


# --- profiles -------------------------------------------------------------------------


def test_the_real_formats_use_the_studio_profiles_and_the_fixed_subtitles():
    assert REAL.output_profiles("vertical") == TranslatorOutputProfiles(
        "studio_vertical", "estandar", "subtitulo_studio_vertical_palabra_por_palabra"
    )
    assert REAL.output_profiles("horizontal") == TranslatorOutputProfiles(
        "studio_horizontal", "estandar", "subtitulo_studio_horizontal_linea_unica"
    )
    vertical = resolve_profiles(REAL, "vertical", True)
    assert (vertical.profile.width, vertical.profile.height) == (1080, 1920)
    assert vertical.subtitle_profile.display_name == "Palabra única"
    assert vertical.subtitle_profile.cue_policy["mode"] == "word_by_word"
    horizontal = resolve_profiles(REAL, "horizontal", True)
    assert (horizontal.profile.width, horizontal.profile.height) == (1920, 1080)
    assert horizontal.subtitle_profile.display_name == "Línea única"
    assert horizontal.subtitle_profile.cue_policy["mode"] == "single_line"


def test_the_subtitle_family_comes_from_the_settings(tmp_path):
    entry = {
        **GOOD_ENTRY,
        "subtitle_profile": {
            "family": "design",
            "profile_id": "modo_conciencia_palabra_unica",
        },
    }
    profiles = resolve_profiles(_settings(tmp_path, entry), "vertical", True)
    assert profiles.subtitle_profile.key.family == "design"


def test_the_render_paints_the_srt_of_the_profile_not_the_phrases(tmp_path):
    rendered = []

    class Service:
        def render(self, plan, output_path, profile, subtitle_profile=None):
            rendered.append((plan, subtitle_profile))
            return output_path, 3.0, ("ffmpeg",)

    profiles = resolve_profiles(REAL, "vertical", True)
    output = tmp_path / "output" / "p" / "video" / "p.mp4"
    work = tmp_path / "work"
    work.mkdir()
    result = FinalVideoMaker(service=Service()).make(
        profiles, TIMELINE, tmp_path / "v.mp4", tmp_path / "mix.wav", output, work
    )
    plan, subtitle_profile = rendered[0]
    assert plan.subtitle_path == result.painted_subtitle_path
    assert plan.subtitle_path.name == "p_word_by_word.srt"
    assert plan.freeze_last_frame is True
    assert plan.audio_path == tmp_path / "mix.wav"
    assert subtitle_profile is profiles.subtitle_profile


def test_without_subtitles_no_subtitle_profile_is_loaded():
    calls = []
    resolver = SimpleNamespace(load=lambda key: calls.append(key))
    profiles = resolve_profiles(REAL, "vertical", False, subtitle_resolver=resolver)
    assert profiles.subtitle_profile is None
    assert calls == []


def _settings(tmp_path, entry):
    path = tmp_path / "translator.json"
    path.write_text(json.dumps({"formats": {"vertical": entry}}), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


GOOD_ENTRY = {
    "display_name": "Vertical",
    "studio_profile": "studio_vertical",
    "subtitle_profile": {
        "family": "estandar",
        "profile_id": "subtitulo_studio_vertical_palabra_por_palabra",
    },
}


@pytest.mark.parametrize(
    "entry, key",
    [
        (
            {**GOOD_ENTRY, "studio_profile": "dummy_profile"},
            "formats.vertical.studio_profile",
        ),
        (
            {
                **GOOD_ENTRY,
                "subtitle_profile": {
                    "family": "estandar",
                    "profile_id": "dummy_profile",
                },
            },
            "formats.vertical.subtitle_profile",
        ),
        (
            {
                **GOOD_ENTRY,
                "subtitle_profile": {
                    "family": "test_family",
                    "profile_id": "dummy_profile",
                },
            },
            "formats.vertical.subtitle_profile",
        ),
    ],
)
def test_a_profile_that_does_not_exist_is_a_config_error_naming_its_key(
    tmp_path, entry, key
):
    with pytest.raises(OperationalError) as caught:
        resolve_profiles(_settings(tmp_path, entry), "vertical", True)
    assert caught.value.context.family == "CONFIG"
    assert f"«{key}»" in caught.value.context.user_message
    assert "config/translator.json" in caught.value.context.user_message


@pytest.mark.parametrize(
    "missing, key",
    [
        ("studio_profile", "formats.vertical.studio_profile"),
        ("subtitle_profile", "formats.vertical.subtitle_profile"),
    ],
)
def test_a_missing_profile_key_is_a_config_error(tmp_path, missing, key):
    entry = {name: value for name, value in GOOD_ENTRY.items() if name != missing}
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, entry).output_profiles("vertical")
    assert caught.value.context.family == "CONFIG"
    assert f"«{key}»" in caught.value.context.user_message


# --- real render -------------------------------------------------------------------------


def _video(path, seconds):
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size=96x160:rate=30:duration={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=220:duration={seconds}:sample_rate=44100",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _mix(path, seconds, rate=48000):
    frames = round(seconds * rate)
    samples = array("h")
    for n in range(frames):
        value = int(8000 * math.sin(2 * math.pi * 440 * n / rate))
        samples.extend((value, value))
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(samples.tobytes())
    return path


def _small(profiles):
    """The real profile at a small size, so the test is quick."""
    return FinalVideoProfiles(
        profile=dataclasses.replace(
            profiles.profile, width=96, height=160, preset="ultrafast"
        ),
        subtitle_profile=profiles.subtitle_profile,
    )


def _frames(path):
    """``(seconds, md5)`` of each video frame."""
    output = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-f",
            "framemd5",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    time_base = Fraction(re.search(r"#tb 0: (\d+/\d+)", output).group(1))
    frames = []
    for line in output.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        parts = [part.strip() for part in line.split(",")]
        frames.append((float(int(parts[2]) * time_base), parts[5]))
    return frames


def _gray_frames(path, width=96, height=160):
    data = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    size = width * height
    return [data[start : start + size] for start in range(0, len(data), size)]


def _difference(first, second):
    return sum(abs(a - b) for a, b in zip(first, second)) / len(first)


def _assert_held_after(path, seconds, fps=30):
    """The frames after ``seconds`` are the same picture (up to coding noise)."""
    frames = _gray_frames(path)
    cut = round(seconds * fps)
    held = frames[cut + 1 :]
    assert held
    assert max(_difference(frames[cut], frame) for frame in held) < 1.0
    # Before, the test picture moves: consecutive frames differ much more.
    assert _difference(frames[0], frames[cut - 5]) > 5.0


def _black_frames(path):
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-i",
            str(path),
            "-vf",
            "blackdetect=d=0.03:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return re.findall(r"black_start:\S+", result.stderr)


@pytest.fixture
def render_inputs(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    return SimpleNamespace(
        video=_video(tmp_path / "source.mp4", 2.0),
        mix=_mix(work / "mix.wav", 3.0),
        work=work,
        output=tmp_path / "output" / "p" / "video" / "p.mp4",
    )


@needs_ffmpeg
def test_the_final_video_holds_its_last_frame_and_paints_one_word_at_a_time(
    render_inputs,
):
    profiles = _small(resolve_profiles(REAL, "vertical", True))
    result = FinalVideoMaker().make(
        profiles,
        TIMELINE,
        render_inputs.video,
        render_inputs.mix,
        render_inputs.output,
        render_inputs.work,
    )
    assert result.video_path == render_inputs.output
    assert result.duration == pytest.approx(3.0, abs=0.05)
    assert result.subtitle_profile_name == "Palabra única"
    subtitles = render_inputs.output.parent.parent / "subtitles"
    assert result.subtitle_path == subtitles / "p.srt"
    assert result.subtitle_path.read_text(encoding="utf-8") == (
        "1\n00:00:00,200 --> 00:00:01,400\nHola qué tal\n\n"
        "2\n00:00:01,600 --> 00:00:03,000\nadiós amigo\n"
    )
    painted = result.painted_subtitle_path.read_text(encoding="utf-8")
    cues = [block.splitlines()[2] for block in painted.strip().split("\n\n")]
    assert cues == ["Hola", "qué", "tal", "adiós", "amigo"]
    # The words share the time of their phrase (by letters): «Hola» starts it.
    assert painted.startswith("1\n00:00:00,200 --> ")
    frames = _frames(result.video_path)
    assert len(frames) == 90
    assert frames[-1][0] == pytest.approx(3.0 - 1 / 30, abs=0.04)
    assert _black_frames(result.video_path) == []


@needs_ffmpeg
def test_the_final_video_without_subtitles(render_inputs):
    profiles = _small(resolve_profiles(REAL, "horizontal", False))
    result = FinalVideoMaker().make(
        profiles,
        TIMELINE,
        render_inputs.video,
        render_inputs.mix,
        render_inputs.output,
        render_inputs.work,
    )
    assert (
        result.subtitle_path,
        result.painted_subtitle_path,
        result.subtitle_profile_name,
    ) == (None, None, None)
    assert not (render_inputs.output.parent.parent / "subtitles").exists()
    assert result.duration == pytest.approx(3.0, abs=0.05)
    # The video lasted 2 s: its last frame is held for the last second.
    _assert_held_after(result.video_path, 2.0)
    assert _black_frames(result.video_path) == []


@needs_ffmpeg
def test_studio_without_freeze_still_ends_with_the_video(render_inputs):
    profile = _small(resolve_profiles(REAL, "vertical", False)).profile
    plan = StudioVideoAudioSrtPlan(
        render_inputs.video, render_inputs.mix, audio_tail_mode="silence"
    )
    path, duration, command = StudioVideoAudioSrtService().render(
        plan, render_inputs.output, profile
    )
    assert duration == pytest.approx(2.0, abs=0.05)
    assert not any("tpad" in str(part) for part in command)


@needs_ffmpeg
def test_freeze_does_nothing_when_the_audio_is_not_longer(render_inputs, tmp_path):
    profile = _small(resolve_profiles(REAL, "vertical", False)).profile
    short_mix = _mix(tmp_path / "short.wav", 1.5)
    plan = StudioVideoAudioSrtPlan(
        render_inputs.video,
        short_mix,
        audio_tail_mode="silence",
        freeze_last_frame=True,
    )
    path, duration, command = StudioVideoAudioSrtService().render(
        plan, render_inputs.output, profile
    )
    assert duration == pytest.approx(2.0, abs=0.05)
    assert not any("tpad" in str(part) for part in command)


def test_the_plan_does_not_freeze_unless_asked():
    assert (
        StudioVideoAudioSrtPlan(Path("v.mp4"), Path("a.wav")).freeze_last_frame is False
    )


def test_a_wrong_profile_stops_the_run_before_whisper(tmp_path):
    from app.modules.translator.execution_coordinator import (
        TranslatorExecutionCoordinator,
    )
    from app.modules.translator.output import TranslatorOutputNames
    from app.modules.translator.phrases import LongPhraseRules, PhraseRules
    from app.modules.translator.settings import TranslationRules
    from app.modules.translator.video_input import TranslatorVideo
    from tests.translator_fakes import DUBBING_RULES, VOICE_CONFIG, FakeDubber

    calls = []
    settings = SimpleNamespace(
        phrase_rules=lambda: PhraseRules((".",), (), frozenset(), 0.8),
        long_phrase_rules=lambda: LongPhraseRules(8.0, 2.0, (",",), 0.3),
        output_names=lambda: TranslatorOutputNames(
            "_en.srt", "_es.srt", "_b.txt", "_v.mp3", "EN", "ES"
        ),
        dubbing_rules=lambda: DUBBING_RULES,
        work_dir=lambda: tmp_path / "work",
        translation_rules=lambda: TranslationRules(0, 1, 0.6, 2.5, 20),
        output_profiles=lambda profile_format: TranslatorOutputProfiles(
            "dummy_profile", "estandar", "subtitulo_studio_vertical_palabra_por_palabra"
        ),
    )
    coordinator = TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=lambda path: calls.append("whisper")),
        SimpleNamespace(prepare=lambda: calls.append("prepare")),
        dubber=FakeDubber(),
        voice_config=VOICE_CONFIG,
    )
    route = SimpleNamespace(
        video=TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0),
        voice_config_id="test_voice",
        profile_format="vertical",
        subtitles=True,
    )
    with pytest.raises(OperationalError) as caught:
        coordinator.run(
            route=route,
            project=SimpleNamespace(base_path=tmp_path / "out", project_name="p"),
        )
    assert caught.value.context.family == "CONFIG"
    assert "«formats.vertical.studio_profile»" in caught.value.context.user_message
    assert calls == ["prepare"]
