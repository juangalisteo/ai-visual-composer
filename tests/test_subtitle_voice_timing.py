"""SUB-T: Whisper's word times fitted to the voice, and groups without loose
short words. Simulated times and a fake detector: the Silero model
(models/vad/silero_vad.onnx) is not needed."""

import json
from pathlib import Path

import pytest

from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.io.voice_activity import (
    SileroVoiceDetector,
    speech_regions,
)
from app.modules.subtitles.io.voice_settings import (
    VoiceDetectorSettings,
    VoiceTimingSettings,
    voice_detector_settings,
    voice_timing_settings,
)
from app.modules.subtitles.io.whisper_transcription_config import (
    WhisperTranscriptionConfig,
)
from app.modules.subtitles.io.whisper_voice_correction import (
    WhisperVoiceCorrection,
)
from app.modules.subtitles.modes.three_two_words import ThreeTwoWordsModel
from app.modules.subtitles.policies.short_words import (
    ShortWordSettings,
    short_word_settings,
)
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.subtitles.policies.voice_timing import fit_segments_to_voice
from app.shared.operational_error import OperationalError


SETTINGS = VoiceTimingSettings(
    word_start_lead_seconds=0.05,
    word_end_margin_seconds=0.15,
    bridge_max_gap_seconds=0.5,
    bridge_max_silence_seconds=0.25,
    invented_phrases=("Subtítulos realizados por la comunidad de Amara.org",),
)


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


def _times(segments):
    return [
        (word["word"].strip(), round(word["start"], 3), round(word["end"], 3))
        for segment in segments
        for word in segment["words"]
    ]


# --- 1 to 6: times after Whisper --------------------------------------------


def test_1_no_word_starts_before_the_voice_begins():
    segments, removed = fit_segments_to_voice(
        [_segment(("Dame", 0.0, 0.9), ("un", 0.9, 1.04))],
        [(0.6, 2.0)],
        SETTINGS,
    )

    assert _times(segments)[0] == ("Dame", 0.55, 0.9)
    assert segments[0]["start"] == pytest.approx(0.55)
    assert segments[0]["words"][0]["whisper_start"] == 0.0
    assert removed == []


def test_2_a_word_stretched_back_over_a_silence_starts_with_its_voice():
    # «y» spans the silence 5.79-6.30 and has more voice after it.
    segments, _ = fit_segments_to_voice(
        [_segment(("meses", 5.28, 5.70), ("y", 5.70, 6.42), ("soy", 6.42, 6.60))],
        [(4.6, 5.79), (6.30, 7.4)],
        SETTINGS,
    )

    assert _times(segments) == [
        ("meses", 5.28, 5.70),
        ("y", 6.25, 6.42),
        ("soy", 6.42, 6.60),
    ]


def test_2_a_word_wholly_inside_a_silence_goes_to_the_voice_after_it():
    segments, _ = fit_segments_to_voice(
        [_segment(("Y", 45.22, 45.56), ("tú", 45.56, 45.70), ("no", 45.70, 45.90))],
        [(37.4, 38.7), (45.85, 46.9)],
        SETTINGS,
    )

    assert [start for _, start, _ in _times(segments)] == [45.8, 45.8, 45.8]
    assert _times(segments)[-1] == ("no", 45.8, 45.9)


def test_3_no_word_ends_long_after_the_voice_stops():
    segments, _ = fit_segments_to_voice(
        [_segment(("del", 20.66, 21.02), ("saco.", 21.02, 21.86))],
        [(17.5, 21.25)],
        SETTINGS,
    )

    assert _times(segments)[-1] == ("saco.", 21.02, 21.4)


def test_4_a_short_gap_while_the_voice_goes_on_is_closed():
    segments, _ = fit_segments_to_voice(
        [_segment(("bueno,", 1.74, 2.14), ("dame", 2.46, 2.64))],
        [(0.6, 2.05), (2.2, 4.0)],
        SETTINGS,
    )

    assert _times(segments)[0] == ("bueno,", 1.74, 2.46)


def test_4_a_real_pause_stays_empty():
    segments, _ = fit_segments_to_voice(
        [_segment(("meses", 5.28, 5.70), ("soy", 6.30, 6.60))],
        [(4.6, 5.79), (6.25, 7.4)],
        SETTINGS,
    )

    assert _times(segments) == [("meses", 5.28, 5.70), ("soy", 6.30, 6.60)]


def test_5_and_6_a_segment_over_music_without_voice_is_removed():
    segments, removed = fit_segments_to_voice(
        [
            _segment(("Hola", 1.0, 1.4)),
            _segment(("Gracias", 9.0, 9.5), ("por", 9.5, 9.7), ("ver", 9.7, 10.0)),
        ],
        [(0.9, 1.5)],
        SETTINGS,
    )

    assert _times(segments) == [("Hola", 1.0, 1.4)]
    assert removed == ["Gracias por ver"]


def test_6_a_known_invented_phrase_is_always_removed():
    invented = [
        ("Subtítulos", 3.0, 3.4),
        ("realizados", 3.4, 3.8),
        ("por", 3.8, 3.9),
        ("la", 3.9, 4.0),
        ("comunidad", 4.0, 4.4),
        ("de", 4.4, 4.5),
        ("Amara.org", 4.5, 5.0),
    ]
    segments, removed = fit_segments_to_voice(
        [_segment(("Hola.", 1.0, 1.4), *invented)],
        [(0.9, 6.0)],
        SETTINGS,
    )

    assert _times(segments) == [("Hola.", 1.0, 1.4)]
    assert segments[0]["text"].strip() == "Hola."
    assert removed == ["Subtítulos realizados por la comunidad de Amara.org"]


def test_words_keep_their_order_without_overlap():
    segments, _ = fit_segments_to_voice(
        [_segment(("a", 0.0, 0.3), ("b", 0.3, 0.6), ("c", 0.6, 2.0))],
        [(1.0, 1.5)],
        SETTINGS,
    )
    times = _times(segments)

    assert all(start <= end for _, start, end in times)
    assert all(
        times[index][2] <= times[index + 1][1] for index in range(len(times) - 1)
    )


# --- The voice detector -------------------------------------------------------


DETECTOR = VoiceDetectorSettings(
    model_path=Path("missing_vad.onnx"),
    sample_rate=100,
    window_samples=10,
    context_samples=2,
    speech_threshold=0.5,
    silence_threshold=0.35,
    min_speech_seconds=0.25,
    min_silence_seconds=0.1,
    speech_pad_seconds=0.0,
)


def test_5_only_voice_probability_makes_voice_not_sound_alone():
    # Windows of 0.1 s: music (0.2), then voice (0.9) with a dip, then music.
    probabilities = [0.2] * 5 + [0.9] * 4 + [0.4] + [0.9] * 3 + [0.1] * 5

    assert speech_regions(probabilities, DETECTOR) == ((0.5, 1.3),)


def test_a_too_short_voice_is_not_voice():
    assert speech_regions([0.1, 0.9, 0.1, 0.1], DETECTOR) == ()


def test_without_the_model_the_detector_stops_with_a_clear_error(tmp_path):
    detector = SileroVoiceDetector(DETECTOR)

    with pytest.raises(OperationalError) as caught:
        detector.voice_regions(tmp_path / "audio.wav")

    message = caught.value.context.user_message
    assert "Falta el detector de voz" in message
    assert "missing_vad.onnx" in message
    assert "docs/INSTALL.md" in caught.value.context.recommended_action


@pytest.mark.real_voice_detection
def test_the_builder_checks_the_detector_before_whisper(tmp_path, monkeypatch):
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
            detector=SileroVoiceDetector(DETECTOR),
            settings=SETTINGS,
            aligner=_NoAligner(),
        ),
        model_dir=tmp_path / "models",
    )

    with pytest.raises(OperationalError) as caught:
        builder.build(audio_path=audio, output_path=tmp_path / "voz.srt")

    assert "Falta el detector de voz" in caught.value.context.user_message


class _NoAligner:
    """No word alignment (SUB-T2): its tests are in test_word_alignment.py."""

    def supports(self, language):
        return False

    def ensure_available(self, language):
        return None


class _FakeDetector:
    def __init__(self, regions):
        self.regions = regions

    def ensure_available(self):
        return None

    def voice_regions(self, audio_path):
        return self.regions


def test_the_correction_rewrites_whisper_json_and_srt(tmp_path):
    srt = tmp_path / "voz.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,040\nDame un\n\n"
        "2\n00:00:08,000 --> 00:00:09,000\nGracias por ver\n\n",
        encoding="utf-8",
    )
    timing = tmp_path / "voz_whisper.json"
    timing.write_text(
        json.dumps(
            {
                "segments": [
                    _segment(("Dame", 0.0, 0.9), ("un", 0.9, 1.04)),
                    _segment(
                        ("Gracias", 8.0, 8.4), ("por", 8.4, 8.6), ("ver", 8.6, 9.0)
                    ),
                ]
            }
        ),
        encoding="utf-8",
    )

    removed = WhisperVoiceCorrection(
        detector=_FakeDetector(((0.6, 2.0),)), settings=SETTINGS, aligner=_NoAligner()
    ).apply(srt, timing, tmp_path / "voz.wav", "Spanish")

    data = json.loads(timing.read_text(encoding="utf-8"))
    assert removed == ["Gracias por ver"]
    assert data["voice_regions"] == [{"start": 0.6, "end": 2.0}]
    assert [segment["start"] for segment in data["segments"]] == [pytest.approx(0.55)]
    assert srt.read_text(encoding="utf-8") == (
        "1\n00:00:00,550 --> 00:00:01,040\nDame un\n\n"
    )


@pytest.mark.real_voice_detection
def test_the_builder_warns_about_text_without_voice(tmp_path, monkeypatch, capsys):
    audio = tmp_path / "voz.wav"
    audio.write_bytes(b"audio")

    def fake_whisper(command, **kwargs):
        output = Path(command[command.index("--output_dir") + 1])
        (output / "voz.srt").write_text(
            "1\n00:00:01,000 --> 00:00:01,400\nHola\n\n"
            "2\n00:00:09,000 --> 00:00:09,500\nGracias\n\n",
            encoding="utf-8",
        )
        (output / "voz.json").write_text(
            json.dumps(
                {
                    "segments": [
                        _segment(("Hola", 1.0, 1.4)),
                        _segment(("Gracias", 9.0, 9.5)),
                    ]
                }
            ),
            encoding="utf-8",
        )

        class Completed:
            stdout = ""

        return Completed()

    monkeypatch.setattr(
        "app.modules.subtitles.io.subtitle_builder.subprocess.run", fake_whisper
    )
    output = SubtitleBuilder(
        transcription_config=WhisperTranscriptionConfig(
            model="dummy_model", device="cpu", language="Spanish"
        ),
        voice_correction=WhisperVoiceCorrection(
            detector=_FakeDetector(((0.9, 1.5),)),
            settings=SETTINGS,
            aligner=_NoAligner(),
        ),
        model_dir=tmp_path / "models",
    ).build(audio_path=audio, output_path=tmp_path / "out" / "voz.srt")

    assert "AVISO: se ha quitado texto sin voz: «Gracias»" in capsys.readouterr().out
    assert "Gracias" not in output.read_text(encoding="utf-8")


# --- Config -------------------------------------------------------------------


def test_the_project_config_declares_every_value():
    timing = voice_timing_settings()
    detector = voice_detector_settings()
    short = short_word_settings()

    assert timing.invented_phrases
    assert detector.model_path.name == "silero_vad.onnx"
    assert short.is_short("Y,") and not short.is_short("hora")


@pytest.mark.parametrize(
    ("loader", "key"),
    [
        (voice_timing_settings, "word_start_lead_seconds"),
        (voice_timing_settings, "invented_phrases"),
        (voice_detector_settings, "model_path"),
        (voice_detector_settings, "speech_threshold"),
    ],
)
def test_a_missing_voice_key_is_a_config_error(tmp_path, loader, key):
    document = json.loads(
        Path("config/voice_detection.json").read_text(encoding="utf-8")
    )
    del document[key]
    path = tmp_path / "voice_detection.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        loader(path)

    assert caught.value.context.family == "CONFIG"
    assert f"no declara «{key}»" in caught.value.context.user_message


@pytest.mark.parametrize(
    "key",
    [
        "short_words",
        "can_close_group",
        "extra_chars",
        "max_group_words",
        "min_group_seconds",
    ],
)
def test_a_missing_short_word_key_is_a_config_error(tmp_path, key):
    document = json.loads(
        Path("config/three_two_words.json").read_text(encoding="utf-8")
    )
    del document[key]
    path = tmp_path / "three_two_words.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        short_word_settings(path)

    assert caught.value.context.family == "CONFIG"


def test_a_missing_config_file_is_a_config_error(tmp_path):
    with pytest.raises(OperationalError) as caught:
        voice_timing_settings(tmp_path / "missing.json")

    assert caught.value.context.family == "CONFIG"
    assert "Falta el archivo de configuración" in caught.value.context.user_message


# --- 7 to 9: groups of three_two_words ---------------------------------------


PUNCTUATION = {
    key: key == "remove_commas"
    for key in (
        "remove_commas",
        "remove_periods",
        "remove_colons",
        "remove_semicolons",
        "remove_question_marks",
        "remove_exclamation_marks",
        "remove_ellipsis",
        "remove_hyphens",
        "remove_em_dashes",
        "remove_double_quotes",
        "remove_single_quotes",
        "remove_parentheses",
    )
}

SHORT = ShortWordSettings(
    words=frozenset({"y", "a", "de", "una", "la", "un", "me"}),
    can_close_group=frozenset(),
    extra_chars=6,
    max_group_words=3,
    min_group_seconds=0.2,
)


def _model(max_chars=16, extra_chars=6):
    return ThreeTwoWordsModel(
        {
            "max_chars_per_line": max_chars,
            "min_duration": 1.0,
            "max_duration": 3.0,
            "significant_gap_threshold": 0.35,
            "punctuation": PUNCTUATION,
        },
        short_words=ShortWordSettings(
            words=SHORT.words,
            can_close_group=SHORT.can_close_group,
            extra_chars=extra_chars,
            max_group_words=3,
            min_group_seconds=0.2,
        ),
    )


def _timed(*segments):
    return SubtitleTiming(
        source="whisper",
        segments=tuple(
            SpeechSegment(
                start=words[0][1],
                end=words[-1][2],
                words=tuple(WordTiming(text, start, end) for text, start, end in words),
            )
            for words in segments
        ),
    )


def _groups(blocks):
    result = []
    for block in blocks:
        lines = block.splitlines()
        start, end = lines[1].split(" --> ")
        result.append((start, end, lines[2]))
    return result


def _texts(blocks):
    return [text for _, _, text in _groups(blocks)]


def test_7_a_short_word_never_goes_alone():
    words = [
        ("dame", 4.7, 4.9),
        ("seis", 4.9, 5.3),
        ("meses", 5.3, 5.7),
        ("y", 6.25, 6.42),
        ("soy", 6.42, 6.6),
        ("invencible.", 6.6, 7.0),
    ]

    texts = _texts(_model().optimize([], timing=_timed(words)))

    assert "y" not in texts
    assert texts == ["dame seis meses", "y soy invencible."]


def test_8_a_group_never_ends_in_a_short_word():
    words = [
        ("dame", 2.46, 2.64),
        ("una", 2.64, 2.88),
        ("hora", 2.88, 3.08),
        ("y", 3.08, 3.24),
        ("no", 3.24, 3.32),
        ("hay", 3.32, 3.48),
        ("quien", 3.48, 3.58),
        ("me", 3.58, 3.84),
        ("pare,", 3.84, 4.12),
    ]

    texts = _texts(_model(max_chars=8).optimize([], timing=_timed(words)))

    assert not any(text.split()[-1] in SHORT.words for text in texts[:-1])
    # «hay» (0,16 s) is too short to read: it joins the group before.
    assert texts == ["dame una hora", "y no hay", "quien me pare"]


def test_8_a_short_word_moves_to_the_next_group_when_it_cannot_take_its_word():
    model = _model(max_chars=10)

    texts = _texts(
        model.optimize(
            [],
            timing=_timed(
                [
                    ("antes", 0.0, 0.3),
                    ("de", 0.3, 0.4),
                    ("ayer", 0.4, 0.8),
                    ("extraordinariamente", 0.8, 1.6),
                    ("bien.", 1.6, 1.9),
                ]
            ),
        )
    )

    assert "antes de" not in texts
    assert texts[0] == "antes de ayer"
    assert model.short_word_overflows == []


def test_8_a_group_of_short_words_passes_the_limit_and_is_noted():
    model = _model(max_chars=4, extra_chars=1)

    texts = _texts(
        model.optimize(
            [],
            timing=_timed(
                [
                    ("de", 0.0, 0.2),
                    ("extraordinario.", 0.2, 1.0),
                ]
            ),
        )
    )

    assert texts == ["de extraordinario."]
    assert model.short_word_overflows == ["de extraordinario."]


def test_8_a_segment_that_ends_in_a_short_word_goes_on_with_the_next():
    texts = _texts(
        _model().optimize(
            [],
            timing=_timed(
                [("John", 37.4, 37.7), ("va", 37.7, 37.9), ("a", 37.9, 38.0)],
                [("venir.", 38.0, 38.4)],
            ),
        )
    )

    # Four words: 2 + 2 (SUB-T2).
    assert texts == ["John va", "a venir."]


def test_a_short_word_before_a_mente_word_goes_with_it():
    texts = _texts(
        _model().optimize(
            [],
            timing=_timed(
                [
                    ("La", 32.96, 33.08),
                    ("mente,", 33.08, 33.6),
                    ("en", 33.6, 33.8),
                    ("esencia.", 33.8, 34.24),
                ]
            ),
        )
    )

    assert texts[0] == "La mente"
    assert "La" not in texts


def test_9_a_last_word_alone_joins_the_group_before_within_the_margin():
    texts = _texts(
        _model().optimize(
            [],
            timing=_timed(
                [
                    ("dame", 0.0, 0.2),
                    ("seis", 0.2, 0.5),
                    ("meses", 0.5, 0.9),
                    ("soy", 0.9, 1.1),
                    ("invencible", 1.1, 1.5),
                    ("hoy.", 1.5, 1.7),
                ]
            ),
        )
    )

    assert texts == ["dame seis meses", "soy invencible hoy."]


def test_min_duration_never_moves_nor_overlaps_timed_groups():
    groups = _groups(
        _model().optimize(
            [],
            timing=_timed(
                [
                    ("Así.", 10.48, 10.60),
                    ("Ya.", 10.70, 10.90),
                ]
            ),
        )
    )

    # min_duration (1 s) moves nothing; «Así.» (0,12 s) reaches
    # min_group_seconds (0,2 s) in the silence after it (PN3), with no overlap.
    assert groups == [
        ("00:00:10,480", "00:00:10,680", "Así."),
        ("00:00:10,700", "00:00:10,900", "Ya."),
    ]


def test_the_gap_split_keeps_a_short_word_with_the_next():
    texts = _texts(
        _model().optimize(
            [],
            timing=_timed(
                [
                    ("meses", 5.28, 5.70),
                    ("y", 5.70, 5.80),
                    ("soy", 6.42, 6.60),
                    ("invencible.", 6.6, 7.0),
                ]
            ),
        )
    )

    assert "y" not in texts
    assert any(text.startswith("y soy") for text in texts)


def test_4_a_group_too_short_to_read_never_joins_past_the_maximum():
    # Whisper put «Y tú» 0,6 s before the voice: moved to it, «Y tú no»
    # would last 0,03 s. Joined, it would hold 6 words: it stays and lasts
    # the minimum (SUB-T2).
    groups = _groups(
        _model().optimize(
            [],
            timing=_timed(
                [
                    ("Y", 45.87, 45.87),
                    ("tú", 45.87, 45.87),
                    ("no", 45.87, 45.90),
                    ("vas", 45.90, 46.10),
                    ("a", 46.10, 46.20),
                    ("hacer", 46.20, 46.42),
                    ("nada", 46.42, 46.80),
                    ("porque", 46.80, 47.2),
                    ("no", 47.2, 47.4),
                    ("puedes.", 47.4, 47.8),
                ]
            ),
        )
    )

    assert groups[0] == ("00:00:45,870", "00:00:46,070", "Y tú no")


def test_a_group_too_short_never_joins_across_a_sentence():
    texts = _texts(
        _model().optimize(
            [],
            timing=_timed(
                [("Hola", 1.0, 1.4), ("amigos.", 1.4, 1.5), ("Vamos", 1.5, 2.0)]
            ),
        )
    )

    assert texts == ["Hola amigos.", "Vamos"]


# PN3, fix A: nothing on screen under min_group_seconds, also with words of 0 s.


def _seconds(srt_time):
    hours, minutes, rest = srt_time.split(":")
    seconds, milliseconds = rest.split(",")
    return (
        int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(milliseconds) / 1000
    )


def test_a_short_group_that_cannot_join_still_lasts_the_minimum():
    # PN2, «Sin interfaz» (12 letters): «Y» and «tú» of 0 s; «Y tú no vas a
    # hacer» does not fit in 12 + 6, so «Y tú no» lasted 0,03 s.
    groups = _groups(
        _model(max_chars=12).optimize(
            [],
            timing=_timed(
                [
                    ("Y", 45.872, 45.872),
                    ("tú", 45.872, 45.872),
                    ("no", 45.872, 45.90),
                    ("vas", 45.90, 46.10),
                    ("a", 46.10, 46.20),
                    ("hacer", 46.20, 46.42),
                ]
            ),
        )
    )

    # It takes the time the next group has over the minimum; no overlap.
    assert groups == [
        ("00:00:45,872", "00:00:46,072", "Y tú no"),
        ("00:00:46,072", "00:00:46,420", "vas a hacer"),
    ]


def test_a_group_of_words_of_zero_seconds_joins_the_next():
    groups = _groups(
        _model().optimize(
            [],
            timing=_timed([("Mira", 2.0, 2.0)], [("esto", 2.1, 2.5)]),
        )
    )

    # Before PN3 «Mira» was shown alone 0,1 s (up to «esto»).
    assert groups == [("00:00:02,000", "00:00:02,500", "Mira esto")]


def test_a_zero_second_group_that_closes_a_sentence_lasts_the_minimum():
    groups = _groups(
        _model().optimize(
            [],
            timing=_timed(
                [("Vale.", 1.0, 1.0)], [("Vamos", 1.1, 1.6)], [("ya.", 3.0, 3.0)]
            ),
        )
    )

    # «Vale.» would last 0,1 s (up to «Vamos»): it takes that silence and
    # what «Vamos» has over the minimum. «ya.», with silence after it, is
    # stretched as before (J3c).
    assert groups == [
        ("00:00:01,000", "00:00:01,200", "Vale."),
        ("00:00:01,200", "00:00:01,600", "Vamos"),
        ("00:00:03,000", "00:00:03,350", "ya."),
    ]
    assert all(
        round(_seconds(end) - _seconds(start), 3) >= 0.2 for start, end, _ in groups
    )


def test_a_short_group_takes_the_silence_before_it_when_there_is_no_other():
    groups = _groups(
        _model().optimize(
            [],
            timing=_timed(
                [("Hola.", 1.0, 1.5)],
                [("Vale.", 2.0, 2.05)],
                [("Vamos", 2.05, 2.2)],
            ),
        )
    )

    # No silence after «Vale.» and «Vamos» has nothing over the minimum.
    assert groups[1] == ("00:00:01,850", "00:00:02,050", "Vale.")
    assert all(
        round(_seconds(end) - _seconds(start), 3) >= 0.2 for start, end, _ in groups
    )
