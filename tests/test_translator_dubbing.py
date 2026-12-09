"""TRADUCTOR, T2 part D: the Spanish voice, phrase by phrase, in its place."""

from array import array
import json
import math
from pathlib import Path
import shutil
import subprocess
import wave

import pytest

from app.modules.translator import dubbing
from app.modules.translator.dubbing import (
    DubbedPhrase,
    Dubber,
    DubbingRules,
    DubTimeline,
    place,
    plan_speeds,
    wav_seconds,
)
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.translation import TranslatedPhrase
from app.shared.operational_error import OperationalError, create_operational_error


HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg no está instalado")

VOICE_RATE = 24000
WORK_RATE = 16000
TONE_HZ = 440.0


def _phrase(index, start, spanish="frase"):
    return TranslatedPhrase(index, start, start + 1.0, f"phrase {index}", spanish, 1)


# --- placement (pure) ---------------------------------------------------------------


def test_a_phrase_that_fits_its_gap_keeps_its_speed_and_place():
    assert plan_speeds([0.0, 3.0], [2.0, 1.0], 5.0, 1.25) == (1.0, 1.0)


def test_a_phrase_longer_than_its_gap_is_sped_up_just_enough():
    speeds = plan_speeds([0.0, 2.0], [2.2, 1.0], 5.0, 1.25)
    assert speeds[0] == pytest.approx(1.1)
    assert speeds[1] == 1.0


def test_a_sped_up_phrase_leaves_the_next_one_its_whole_gap():
    # The first one, sped up 1.1 times, ends at 2.0: the second has 2.0-3.0.
    assert plan_speeds([0.0, 2.0, 3.0], [2.2, 1.0, 1.0], 5.0, 1.25) == pytest.approx((1.1, 1.0, 1.0))


def test_the_speed_never_goes_over_the_maximum():
    assert plan_speeds([0.0, 1.0], [3.0, 1.0], 5.0, 1.25)[0] == 1.25


def test_the_last_phrase_has_until_the_end_of_the_video():
    assert plan_speeds([0.0, 4.0], [1.0, 1.1], 5.0, 1.25)[1] == pytest.approx(1.1)
    assert plan_speeds([0.0, 4.0], [1.0, 1.0], 5.0, 1.25)[1] == 1.0


def test_a_phrase_pushed_past_the_next_start_goes_at_the_maximum():
    # The first one ends at 2.4 (3.0 / 1.25); the second one's gap has ended (2.0).
    speeds = plan_speeds([0.0, 1.0, 2.0], [3.0, 0.5, 0.5], 9.0, 1.25)
    assert speeds[:2] == (1.25, 1.25)


def test_a_millisecond_over_the_gap_is_not_sped_up():
    assert plan_speeds([0.0, 2.0], [2.0005, 1.0], 5.0, 1.25)[0] == 1.0
    assert plan_speeds([0.0, 2.0], [2.002, 1.0], 5.0, 1.25)[0] > 1.0


def test_place_pushes_a_phrase_that_does_not_fit_and_never_overlaps():
    translated = (_phrase(1, 0.0), _phrase(2, 1.0), _phrase(3, 5.0))
    timeline = place(translated, [2.4, 1.0, 1.0], [1.25, 1.0, 1.0], 6.0)
    starts = [(phrase.start, phrase.end) for phrase in timeline.phrases]
    assert starts == [(0.0, 2.4), (2.4, 3.4), (5.0, 6.0)]
    assert (timeline.accelerated, timeline.displaced, timeline.added_seconds) == (1, 1, 0.0)
    for before, after in zip(timeline.phrases, timeline.phrases[1:]):
        assert after.start >= before.end


def test_a_voice_that_ends_after_the_video_makes_it_longer():
    timeline = place((_phrase(1, 4.0),), [2.5], [1.25], 5.0)
    assert timeline.duration == 6.5
    assert timeline.added_seconds == pytest.approx(1.5)


def test_a_phrase_a_millisecond_late_is_not_counted_as_pushed():
    timeline = DubTimeline(
        (DubbedPhrase(1, 1.0, 1.0005, 2.0, 1.0, "a"), DubbedPhrase(2, 2.0, 2.002, 3.0, 1.0, "b")),
        5.0,
    )
    assert timeline.displaced == 1


def test_an_empty_timeline_lasts_as_the_video():
    timeline = DubTimeline((), 4.0)
    assert (timeline.duration, timeline.accelerated, timeline.displaced, timeline.added_seconds) == (
        4.0, 0, 0, 0.0
    )


# --- settings -------------------------------------------------------------------------


def test_the_real_dubbing_rules():
    assert TranslatorSettings().dubbing_rules() == DubbingRules(1.25, 0.08, 48000)


def _settings(tmp_path, dubbing):
    path = tmp_path / "config" / "translator.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"dubbing": dubbing}), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


@pytest.mark.parametrize(
    "changes, key",
    [
        ({"max_speed": 1}, "dubbing.max_speed"),
        ({"max_speed": 2.5}, "dubbing.max_speed"),
        ({"max_speed": "1.2"}, "dubbing.max_speed"),
        ({"background_volume": -0.1}, "dubbing.background_volume"),
        ({"background_volume": 1.5}, "dubbing.background_volume"),
        ({"sample_rate_hz": 7999}, "dubbing.sample_rate_hz"),
        ({"sample_rate_hz": 48000.0}, "dubbing.sample_rate_hz"),
    ],
)
def test_each_wrong_dubbing_rule_is_a_config_error(tmp_path, changes, key):
    document = {"max_speed": 1.25, "background_volume": 0.08, "sample_rate_hz": 48000}
    document.update(changes)
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, document).dubbing_rules()
    assert caught.value.context.family == "CONFIG"
    assert f"«{key}»" in caught.value.context.user_message


@pytest.mark.parametrize("missing", ["max_speed", "background_volume", "sample_rate_hz"])
def test_each_missing_dubbing_rule_is_a_config_error(tmp_path, missing):
    document = {"max_speed": 1.25, "background_volume": 0.08, "sample_rate_hz": 48000}
    del document[missing]
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, document).dubbing_rules()
    assert f"«dubbing.{missing}»" in caught.value.context.user_message


def test_a_volume_of_zero_and_two_times_are_valid(tmp_path):
    rules = _settings(
        tmp_path, {"max_speed": 2, "background_volume": 0, "sample_rate_hz": 8000}
    ).dubbing_rules()
    assert rules == DubbingRules(2.0, 0.0, 8000)


# --- real FFmpeg -----------------------------------------------------------------------


def _tone(path, seconds, rate=VOICE_RATE, hz=TONE_HZ, amplitude=0.5):
    frames = round(seconds * rate)
    samples = array(
        "h",
        (int(amplitude * 32767 * math.sin(2 * math.pi * hz * n / rate)) for n in range(frames)),
    )
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(samples.tobytes())
    return path


class FakeVoiceBuilder:
    """Reads each text as a tone of the seconds given for it."""

    def __init__(self, seconds_by_text, fail_on=None):
        self.seconds_by_text = seconds_by_text
        self.fail_on = fail_on
        self.calls = []

    def build(self, text, output_path=None, announce=True):
        self.calls.append((text, Path(output_path).name, announce))
        if text == self.fail_on:
            raise create_operational_error(
                family="TTS",
                user_message="La voz elegida no pudo leer el texto.",
                recommended_action="Revisa la voz.",
                operation="Generar voz",
            )
        return _tone(Path(output_path), self.seconds_by_text[text])

    def build_many(self, texts, output_paths, on_text_read=None):
        self.batches = getattr(self, "batches", 0) + 1
        paths = []
        for number, (text, path) in enumerate(zip(texts, output_paths), start=1):
            paths.append(self.build(text, output_path=path, announce=False))
            on_text_read(number)
        return tuple(paths)


def _video(tmp_path, seconds, audio=True):
    path = tmp_path / "source.mp4"
    command = [
        "ffmpeg", "-nostdin", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=gray:s=64x128:d={seconds}",
    ]
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}:sample_rate=44100"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        command += ["-c:a", "aac", "-shortest"]
    command.append(str(path))
    subprocess.run(command, check=True, capture_output=True)
    return path


def _samples(path):
    with wave.open(str(path), "rb") as audio:
        rate = audio.getframerate()
        channels = audio.getnchannels()
        data = array("h", audio.readframes(audio.getnframes()))
    if channels == 2:
        data = data[0::2]
    return data, rate


def _rms(data, rate, start, end):
    part = data[round(start * rate):round(end * rate)]
    if not part:
        return 0.0
    return math.sqrt(sum(value * value for value in part) / len(part))


def _frequency(data, rate, start, end):
    part = data[round(start * rate):round(end * rate)]
    crossings = sum(1 for a, b in zip(part, part[1:]) if a < 0 <= b)
    return crossings / ((end - start))


@needs_ffmpeg
def test_the_phrases_are_placed_sped_up_without_changing_the_pitch_and_mixed(tmp_path):
    video = _video(tmp_path, 4.0)
    translated = (_phrase(1, 0.0, "uno"), _phrase(2, 1.5, "dos"), _phrase(3, 3.0, "tres"))
    builder = FakeVoiceBuilder({"uno": 1.2, "dos": 1.0, "tres": 0.6})
    work = tmp_path / "work"
    work.mkdir()
    rules = DubbingRules(max_speed=1.25, background_volume=0.0, sample_rate_hz=WORK_RATE)
    result = Dubber(rules, builder).dub(translated, video, 4.0, work, tmp_path / "out" / "voz.mp3")

    assert [call[2] for call in builder.calls] == [False, False, False]
    timeline = result.timeline
    first, second, third = timeline.phrases
    # 1: 1.2 s fits before 1.5. 2: 1.0 s in a gap of 1.5. 3: 0.6 s before the end.
    assert [phrase.speed for phrase in timeline.phrases] == [1.0, 1.0, 1.0]
    assert (first.start, second.start, third.start) == (0.0, 1.5, 3.0)

    voice, rate = _samples(work / "voz_colocada.wav")
    assert rate == WORK_RATE
    assert len(voice) == round(4.0 * WORK_RATE)
    assert _rms(voice, rate, 0.1, 1.1) > 5000
    assert _rms(voice, rate, 1.25, 1.45) == 0
    assert _rms(voice, rate, 1.6, 2.4) > 5000
    assert _rms(voice, rate, 2.55, 2.95) == 0
    assert _rms(voice, rate, 3.65, 4.0) == 0
    assert (tmp_path / "out" / "voz.mp3").is_file()
    mix, _ = _samples(result.mix_path)
    assert len(mix) == len(voice)
    # Without background the mix is the voice.
    assert _rms(mix, rate, 1.25, 1.45) == 0


@needs_ffmpeg
def test_a_long_phrase_is_sped_up_with_atempo_and_keeps_its_pitch(tmp_path):
    video = _video(tmp_path, 5.0)
    translated = (_phrase(1, 0.0, "larga"), _phrase(2, 2.0, "corta"))
    builder = FakeVoiceBuilder({"larga": 2.4, "corta": 0.5})
    work = tmp_path / "work"
    work.mkdir()
    rules = DubbingRules(max_speed=1.25, background_volume=0.0, sample_rate_hz=WORK_RATE)
    result = Dubber(rules, builder).dub(translated, video, 5.0, work, tmp_path / "voz.mp3")
    first, second = result.timeline.phrases
    assert first.speed == pytest.approx(1.2)
    assert first.end - first.start == pytest.approx(2.0, abs=0.03)
    assert second.start == pytest.approx(2.0, abs=0.03)
    assert result.timeline.accelerated == 1
    voice, rate = _samples(work / "voz_colocada.wav")
    assert _frequency(voice, rate, 0.2, 1.8) == pytest.approx(TONE_HZ, rel=0.02)


@needs_ffmpeg
def test_a_phrase_that_still_does_not_fit_pushes_the_next_and_the_video_grows(tmp_path):
    video = _video(tmp_path, 3.0)
    translated = (_phrase(1, 0.0, "muy larga"), _phrase(2, 1.0, "otra"))
    builder = FakeVoiceBuilder({"muy larga": 2.5, "otra": 1.5})
    work = tmp_path / "work"
    work.mkdir()
    rules = DubbingRules(max_speed=1.25, background_volume=0.0, sample_rate_hz=WORK_RATE)
    result = Dubber(rules, builder).dub(translated, video, 3.0, work, tmp_path / "voz.mp3")
    first, second = result.timeline.phrases
    assert (first.speed, second.speed) == (1.25, 1.25)
    assert first.end == pytest.approx(2.0, abs=0.03)
    assert second.start == pytest.approx(first.end)
    assert second.end == pytest.approx(3.2, abs=0.05)
    assert result.timeline.displaced == 1
    assert result.timeline.added_seconds == pytest.approx(0.2, abs=0.05)
    voice, rate = _samples(work / "voz_colocada.wav")
    assert len(voice) / rate == pytest.approx(result.timeline.duration, abs=0.001)
    # The end of the second phrase is there: no word is cut.
    assert _rms(voice, rate, second.end - 0.15, second.end - 0.02) > 5000


@needs_ffmpeg
def test_the_original_audio_stays_under_the_voice_at_its_volume(tmp_path):
    video = _video(tmp_path, 3.0)
    translated = (_phrase(1, 0.5, "hola"),)
    builder = FakeVoiceBuilder({"hola": 1.0})
    loud, quiet = tmp_path / "loud", tmp_path / "quiet"
    loud.mkdir()
    quiet.mkdir()
    full = Dubber(DubbingRules(1.25, 1.0, WORK_RATE), builder).dub(
        translated, video, 3.0, loud, tmp_path / "a.mp3"
    )
    low = Dubber(DubbingRules(1.25, 0.1, WORK_RATE), builder).dub(
        translated, video, 3.0, quiet, tmp_path / "b.mp3"
    )
    full_mix, rate = _samples(full.mix_path)
    low_mix, _ = _samples(low.mix_path)
    # Where there is no voice, only the background is heard, ten times lower.
    full_level = _rms(full_mix, rate, 2.0, 2.9)
    low_level = _rms(low_mix, rate, 2.0, 2.9)
    assert full_level > 1000
    assert low_level == pytest.approx(full_level * 0.1, rel=0.05)
    # Where the voice is, the background is under it.
    assert _rms(low_mix, rate, 0.7, 1.3) > _rms(low_mix, rate, 2.0, 2.9) * 5


@needs_ffmpeg
def test_every_phrase_is_read_in_one_call_and_each_is_announced(tmp_path, capsys):
    video = _video(tmp_path, 3.0)
    translated = (_phrase(1, 0.0, "uno"), _phrase(2, 1.0, "dos"), _phrase(3, 2.0, "tres"))
    builder = FakeVoiceBuilder({"uno": 0.5, "dos": 0.5, "tres": 0.5})
    work = tmp_path / "work"
    work.mkdir()

    result = Dubber(DubbingRules(1.25, 0.0, WORK_RATE), builder).dub(
        translated, video, 3.0, work, tmp_path / "voz.mp3"
    )

    assert builder.batches == 1
    assert [call[:2] for call in builder.calls] == [
        ("uno", "voz_001.wav"),
        ("dos", "voz_002.wav"),
        ("tres", "voz_003.wav"),
    ]
    screen = capsys.readouterr().out
    assert "LEYENDO EL ESPAÑOL (3 frases)..." in screen
    for number in (1, 2, 3):
        assert f"Frase {number} de 3 leída (" in screen
    assert "VOZ EN ESPAÑOL TERMINADA (" in screen
    assert result.voice_seconds > 0


def test_each_phrase_shows_its_own_reading_time_and_its_number(tmp_path, capsys, monkeypatch):
    ticks = iter(range(100))
    monkeypatch.setattr(dubbing.time, "perf_counter", lambda: float(next(ticks)))
    translated = (_phrase(7, 0.0, "uno"), _phrase(8, 1.0, "dos"))
    builder = FakeVoiceBuilder({"uno": 0.1, "dos": 0.1})

    paths, elapsed = Dubber(DubbingRules(1.25, 0.0, WORK_RATE), builder)._read(
        translated, tmp_path
    )

    screen = capsys.readouterr().out.splitlines()
    # Clock: start 0, phrase 7 read at 1, phrase 8 read at 2, end at 3.
    assert "Frase 7 de 2 leída (1,00 s)" in screen
    assert "Frase 8 de 2 leída (1,00 s)" in screen
    assert elapsed == 3.0
    assert [path.name for path in paths] == ["voz_007.wav", "voz_008.wav"]


@needs_ffmpeg
def test_a_voice_that_fails_stops_the_dubbing_and_no_other_voice_is_tried(tmp_path):
    video = _video(tmp_path, 2.0)
    translated = (_phrase(1, 0.0, "uno"), _phrase(2, 1.0, "dos"))
    builder = FakeVoiceBuilder({"uno": 0.5, "dos": 0.5}, fail_on="dos")
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(OperationalError) as caught:
        Dubber(DubbingRules(1.25, 0.0, WORK_RATE), builder).dub(
            translated, video, 2.0, work, tmp_path / "voz.mp3"
        )
    assert caught.value.context.user_message == "La voz elegida no pudo leer el texto."
    assert [call[0] for call in builder.calls] == ["uno", "dos"]


@needs_ffmpeg
def test_an_ffmpeg_failure_is_a_clear_ffmpeg_error(tmp_path):
    translated = (_phrase(1, 0.0, "uno"),)
    builder = FakeVoiceBuilder({"uno": 0.5})
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(OperationalError) as caught:
        Dubber(DubbingRules(1.25, 0.1, WORK_RATE), builder).dub(
            translated, tmp_path / "missing.mp4", 2.0, work, tmp_path / "voz.mp3"
        )
    assert caught.value.context.family == "FFMPEG"
    assert "mezclar la voz con el audio original" in caught.value.context.user_message


def test_wav_seconds_counts_the_frames(tmp_path):
    assert wav_seconds(_tone(tmp_path / "t.wav", 0.75, rate=8000)) == 0.75


# --- coordinator ------------------------------------------------------------------------


def test_a_wrong_voice_document_is_a_config_error_before_whisper(tmp_path):
    from types import SimpleNamespace

    from app.modules.translator.execution_coordinator import TranslatorExecutionCoordinator
    from app.modules.translator.output import TranslatorOutputNames
    from app.modules.translator.phrases import LongPhraseRules, PhraseRules
    from app.modules.translator.settings import TranslationRules
    from app.modules.translator.video_input import TranslatorVideo

    calls = []

    def broken():
        raise ValueError("falta «backend»")

    settings = SimpleNamespace(
        phrase_rules=lambda: PhraseRules((".",), (), frozenset(), 0.8),
        long_phrase_rules=lambda: LongPhraseRules(8.0, 2.0, (",",), 0.3),
        output_names=lambda: TranslatorOutputNames("_en.srt", "_es.srt", "_b.txt", "_v.mp3", "EN", "ES"),
        dubbing_rules=lambda: DubbingRules(1.25, 0.08, 16000),
        work_dir=lambda: tmp_path / "work",
        translation_rules=lambda: TranslationRules(0, 1, 0.6, 2.5, 20),
    )
    coordinator = TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=lambda path: calls.append("whisper")),
        SimpleNamespace(prepare=lambda: calls.append("prepare")),
        voice_config=SimpleNamespace(get_tts_voice_configuration=broken),
    )
    with pytest.raises(OperationalError) as caught:
        coordinator.run(
            route=SimpleNamespace(
                video=TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0),
                voice_config_id="test_voice",
                cloned_voice=None,
            ),
            project=SimpleNamespace(base_path=tmp_path / "out", project_name="p"),
        )
    assert caught.value.context.family == "CONFIG"
    assert "«test_voice»" in caught.value.context.user_message
    assert calls == ["prepare"]
