"""SUB-T2: each word of Whisper where its letters sound. Simulated sounds:
the alignment model (models/alignment/) is not needed."""

import json
from pathlib import Path

import numpy as np
import pytest

from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.io.voice_settings import voice_timing_settings
from app.modules.subtitles.io.whisper_transcription_config import (
    WhisperTranscriptionConfig,
)
from app.modules.subtitles.io.whisper_voice_correction import (
    WhisperVoiceCorrection,
)
from app.modules.subtitles.io.word_aligner import CtcWordAligner
from app.modules.subtitles.io.word_alignment_settings import (
    AlignmentModel,
    WordAlignmentSettings,
    word_alignment_settings,
)
from app.modules.subtitles.policies.word_alignment import (
    AlignmentVocabulary,
    align_words,
    merge_regions,
)
from app.shared.operational_error import OperationalError


SYMBOLS = {
    symbol: index
    for index, symbol in enumerate(["<pad>", "|", *"abcdefghijklmnñopqrstuvwxyzáéíóú"])
}
VOCABULARY = AlignmentVocabulary.from_symbols(SYMBOLS)
FRAME = 0.02


def _settings(tmp_path=Path("missing_folder"), **changes):
    values = {
        "languages": {
            "spanish": AlignmentModel(
                model_path=tmp_path / "missing.onnx",
                vocab_path=tmp_path / "missing.json",
            )
        },
        "threads": 1,
        "sample_rate": 16000,
        "frame_samples": 320,
        "window_seconds": 10.0,
        "window_margin_seconds": 1.0,
        "chunk_seconds": 60.0,
        "chunk_margin_seconds": 1.0,
        "unwritten_sound_penalty": 2.0,
        "min_word_score": -3.0,
        "max_unsure_shift_seconds": 0.2,
    }
    return WordAlignmentSettings(**{**values, **changes})


def _sound(seconds, *spoken):
    """What the model would hear: each ``(text, start, end)`` letter by
    letter, and the blank everywhere else."""
    frames = round(seconds / FRAME)
    chances = np.full((frames, len(SYMBOLS)), 1e-6)
    chances[:, SYMBOLS["<pad>"]] = 1.0
    for text, start, end in spoken:
        for position, letter in enumerate(text):
            frame = round((start + (end - start) * position / len(text)) / FRAME)
            chances[frame] = 1e-6
            chances[frame, SYMBOLS[letter]] = 1.0
    return np.log(chances / chances.sum(axis=1, keepdims=True))


def _segment(*words):
    return {
        "start": words[0][1],
        "end": words[-1][2],
        "text": "".join(f" {text}" for text, _, _ in words),
        "words": [
            {"word": f" {text}", "start": start, "end": end}
            for text, start, end in words
        ],
    }


def _starts(segments):
    return {
        word["word"].strip(): round(word["start"], 3)
        for segment in segments
        for word in segment["words"]
    }


def _align(sound, regions, *segments, **changes):
    return CtcWordAligner(_settings(**changes)).align_segments(
        sound, segments, regions, VOCABULARY
    )


# --- The three measured cases (times moved to the start of the audio) ---------


def test_compromiso_comes_out_when_it_is_said_not_0_7_s_later():
    # An effect at 0.7-1.4 that is no word; the voice, from 1.8.
    sound = _sound(
        5, ("rectitud", 0.0, 0.4), ("compromiso", 1.8, 2.5), ("tenacidad", 3.7, 4.3)
    )
    segments, heard = _align(
        sound,
        [(0.0, 0.25), (1.77, 3.14), (3.6, 4.5)],
        _segment(("rectitud.", 0.0, 0.4)),
        _segment(("Compromiso", 2.5, 3.14), ("tenacidad.", 3.78, 4.1)),
    )

    assert _starts(segments)["Compromiso"] == 1.8
    compromiso = segments[1]["words"][0]
    assert compromiso["whisper_start"] == 2.5
    assert len(heard) == 3


def test_con_is_not_put_on_a_word_whisper_did_not_write():
    # «vale» is said at 0.62-0.86 and Whisper left it out; «con» had 0 s.
    sound = _sound(
        3,
        ("revisarlo", 0.0, 0.5),
        ("vale", 0.62, 0.86),
        ("con", 0.98, 1.06),
        ("pensamiento", 1.12, 1.6),
    )
    segments, _ = _align(
        sound,
        [(0.0, 3.0)],
        _segment(
            ("revisarlo,", 0.06, 0.56), ("con", 1.1, 1.1), ("pensamiento", 1.1, 1.64)
        ),
    )

    con = segments[0]["words"][1]
    assert con["start"] == pytest.approx(0.98)
    assert con["end"] > con["start"]


def test_entonces_with_no_length_goes_to_its_voice():
    sound = _sound(
        4, ("aceptas", 0.3, 0.7), ("entonces", 0.8, 1.28), ("primero", 1.62, 2.1)
    )
    segments, _ = _align(
        sound,
        [(0.0, 1.43), (1.59, 3.0)],
        _segment(
            ("aceptas,", 0.3, 0.86), ("entonces", 1.56, 1.56), ("primero", 1.56, 2.1)
        ),
    )

    assert _starts(segments) == {"aceptas,": 0.3, "entonces": 0.8, "primero": 1.62}
    words = segments[0]["words"]
    assert all(one["end"] <= two["start"] for one, two in zip(words, words[1:]))


# --- What is not trusted -------------------------------------------------------


def test_a_word_nobody_says_keeps_the_time_of_whisper():
    sound = _sound(5, ("hola", 0.5, 0.9), ("mundo", 4.0, 4.4))
    segments, heard = _align(
        sound,
        [(0.5, 4.5)],
        _segment(("hola", 0.5, 0.9), ("gracias", 2.0, 2.4), ("mundo", 4.0, 4.4)),
    )

    gracias = segments[0]["words"][1]
    assert (gracias["start"], gracias["end"]) == (2.0, 2.4)
    assert len(heard) == 2


def test_a_number_in_digits_keeps_the_time_of_whisper():
    sound = _sound(3, ("mateo", 0.2, 0.6), ("trece", 1.0, 1.4), ("por", 2.0, 2.2))
    segments, _ = _align(
        sound,
        [(0.2, 2.5)],
        _segment(("Mateo", 0.2, 0.6), ("13.", 1.0, 1.4), ("¿Por", 2.0, 2.2)),
    )

    assert segments[0]["words"][1]["start"] == 1.0
    assert segments[0]["words"][1]["end"] == 1.4


def test_more_letters_than_sound_keep_the_times_of_whisper():
    segments, heard = _align(
        _sound(0.1), [(0.0, 0.1)], _segment(("otorrinolaringólogo", 0.0, 0.1))
    )

    assert segments[0]["words"][0]["start"] == 0.0
    assert heard == ()


def test_a_long_transcription_is_aligned_in_chunks():
    said = [(f"palabra{'abcdefgh'[i]}", 10 * i + 1.0, 10 * i + 1.6) for i in range(8)]
    sound = _sound(80, *said)
    written = [_segment((text, start + 0.5, end + 0.5)) for text, start, end in said]

    segments, heard = _align(sound, [(0.0, 80.0)], *written, chunk_seconds=15.0)

    assert list(_starts(segments).values()) == [start for _, start, _ in said]
    assert len(heard) == 8


def test_the_two_equal_letters_of_a_word_need_a_blank_between():
    aligned = align_words(
        _sound(1, ("llaman", 0.2, 0.6)), ["llaman"], VOCABULARY, FRAME, 2.0
    )

    assert aligned[0].start == pytest.approx(0.2)


def test_letters_with_signs_the_model_does_not_know_lose_them():
    assert VOCABULARY.spell("¡Pingüè!") == VOCABULARY.spell("pingue")
    assert VOCABULARY.spell("13.") == ()


def test_merged_regions_are_ordered_and_joined():
    assert merge_regions([(1.0, 2.0), (4.0, 5.0)], [(1.5, 2.5), (3.0, 3.2)]) == (
        (1.0, 2.5),
        (3.0, 3.2),
        (4.0, 5.0),
    )


# --- The model, read in stretches ----------------------------------------------


def test_the_audio_is_read_in_stretches_that_fit_together(monkeypatch):
    seen = []

    class FakeSession:
        def __init__(self, path, options, providers):
            assert providers == ["CPUExecutionProvider"]

        def get_inputs(self):
            return [type("Input", (), {"name": "audio"})()]

        def run(self, outputs, feed):
            samples = feed["audio"]
            frames = samples.shape[1] // 320
            seen.append(frames)
            logits = np.zeros((1, frames, 3), dtype=np.float32)
            logits[0, :, 1] = samples[0, ::320][:frames]
            return [logits]

    monkeypatch.setattr("onnxruntime.InferenceSession", FakeSession)
    samples = np.arange(320 * 1234, dtype=np.float32)

    result = CtcWordAligner(_settings()).log_probabilities(samples, "dummy.onnx")

    assert result.shape == (1234, 3)
    assert max(seen) == 500
    assert np.allclose(np.exp(result).sum(axis=1), 1.0)


# --- With the rest of the correction --------------------------------------------


class _FakeDetector:
    def __init__(self, regions):
        self.regions = regions

    def ensure_available(self):
        return None

    def voice_regions(self, audio_path):
        return self.regions


class _SimulatedAligner(CtcWordAligner):
    def __init__(self, sound):
        super().__init__(_settings())
        self.sound = sound

    def ensure_available(self, language):
        return None

    def align(self, audio_path, segments, regions, language):
        return self.align_segments(self.sound, segments, regions, VOCABULARY)


def _correct(tmp_path, sound, regions, language, *segments):
    srt = tmp_path / "voz.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n\n", encoding="utf-8")
    timing = tmp_path / "voz_whisper.json"
    timing.write_text(json.dumps({"segments": segments}), encoding="utf-8")
    removed = WhisperVoiceCorrection(
        detector=_FakeDetector(regions),
        settings=voice_timing_settings(),
        aligner=_SimulatedAligner(sound),
    ).apply(srt, timing, tmp_path / "voz.wav", language)
    return removed, json.loads(timing.read_text(encoding="utf-8"))


def test_a_word_heard_under_the_music_is_voice_too(tmp_path):
    # The detector only hears from 1.9; «y tú no» is said at 1.4-1.8.
    sound = _sound(4, ("y", 1.4, 1.44), ("tú", 1.5, 1.6), ("no", 1.7, 1.78))
    removed, data = _correct(
        tmp_path,
        sound,
        ((2.5, 3.0),),
        "Spanish",
        _segment(("Y", 1.2, 1.5), ("tú", 1.5, 1.7), ("no", 1.7, 1.9)),
    )

    assert removed == []
    assert _starts(data["segments"]) == {"Y": 1.4, "tú": 1.5, "no": 1.7}
    assert data["voice_regions"][0]["start"] == pytest.approx(1.4)


def test_a_language_without_a_model_only_fits_to_the_voice(tmp_path):
    sound = _sound(4, ("hello", 1.0, 1.4))
    _, data = _correct(
        tmp_path, sound, ((0.5, 3.0),), "English", _segment(("hello", 2.0, 2.4))
    )

    assert _starts(data["segments"]) == {"hello": 2.0}


@pytest.mark.real_voice_detection
def test_the_builder_checks_the_model_before_whisper(tmp_path, monkeypatch):
    audio = tmp_path / "voz.wav"
    audio.write_bytes(b"audio")

    def no_whisper(*args, **kwargs):
        raise AssertionError("Whisper must not run")

    monkeypatch.setattr("subprocess.run", no_whisper)
    builder = SubtitleBuilder(
        transcription_config=WhisperTranscriptionConfig(
            model="dummy_model", device="cpu", language="Spanish"
        ),
        voice_correction=WhisperVoiceCorrection(
            detector=_FakeDetector(()), aligner=CtcWordAligner(_settings(tmp_path))
        ),
        model_dir=tmp_path / "models",
    )

    with pytest.raises(OperationalError) as caught:
        builder.build(audio_path=audio, output_path=tmp_path / "voz.srt")

    assert "missing.onnx" in caught.value.context.user_message
    assert "docs/INSTALL.md" in caught.value.context.recommended_action


# --- Config -------------------------------------------------------------------


CONFIG = Path("config/word_alignment.json")


def _loaded(tmp_path, **changes):
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if value is None:
            del document[key]
        else:
            document[key] = value
    path = tmp_path / "word_alignment.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return word_alignment_settings(path)


def test_the_project_config_has_a_model_for_the_language_of_whisper():
    settings = word_alignment_settings()
    language = json.loads(Path("config/whisper.json").read_text(encoding="utf-8"))[
        "language"
    ]

    model = settings.languages[language.casefold()]
    assert model.model_path.is_relative_to(Path.cwd() / "models")
    assert settings.frame_seconds == pytest.approx(0.02)
    assert not CtcWordAligner(settings).supports("English")


@pytest.mark.parametrize("key", sorted(json.loads(CONFIG.read_text(encoding="utf-8"))))
def test_a_missing_key_is_a_config_error(tmp_path, key):
    with pytest.raises(OperationalError) as caught:
        _loaded(tmp_path, **{key: None})

    assert caught.value.context.family == "CONFIG"
    assert f"no declara «{key}»" in caught.value.context.user_message


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("languages", []),
        ("languages", {"Spanish": {"model_path": "../x.onnx", "vocab_path": "v"}}),
        ("window_margin_seconds", 5.0),
        ("window_seconds", 0),
        ("min_word_score", 1),
        ("unwritten_sound_penalty", "mucho"),
    ],
)
def test_a_wrong_value_is_a_config_error(tmp_path, key, value):
    with pytest.raises(OperationalError) as caught:
        _loaded(tmp_path, **{key: value})

    assert caught.value.context.family == "CONFIG"
