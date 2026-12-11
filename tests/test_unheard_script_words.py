"""CV1e: script words the final audio does not say are warned about.

With a script, the SRT puts the script's words on Whisper's times. Words with
no heard word at all are glued to their neighbours (the subtitles stay as
they are: owner's decision); the run warns in the terminal and the record.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.modules.subtitles.pipeline.cue_transformer import SubtitleCueTransformer
from app.modules.subtitles.pipeline.srt_optimizer import SrtOptimizer
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.subtitles.policies.unheard_words import (
    UNHEARD_WORDS_PATH,
    load_unheard_word_texts,
    unheard_script_words,
    warn_unheard_script_words,
)
from app.shared.operational_error import OperationalError


SCRIPT = (
    "Uno dos tres.\n\n"
    "Cuatro cinco seis. Siete ocho nueve diez. Once doce trece.\n\n"
    "Catorce quince."
)
SKIPPED = "Siete ocho nueve diez. Once doce trece."
CUE_POLICY = {
    "mode": "word_by_word",
    "min_duration": 0.3,
    "max_duration": 1.2,
    "significant_gap_threshold": 0.35,
    "micro_cues": {
        "enabled": True,
        "min_frames": 1,
        "min_display_seconds": 0.05,
        "merge_preference": "next",
    },
    "text_case": "uppercase",
    "punctuation": {
        key: False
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
    },
}


def _timing(text):
    """Whisper heard ``text``: one word every 0.4 s, one segment."""
    words = tuple(
        WordTiming(word.strip(".").lower(), index * 0.4, index * 0.4 + 0.35)
        for index, word in enumerate(text.split())
    )
    return SubtitleTiming(
        source="whisper",
        segments=(SpeechSegment(start=words[0].start, end=words[-1].end, words=words),),
    )


HEARD_ALL = _timing(SCRIPT.replace("\n", " "))
HEARD_SKIPPING = _timing(SCRIPT.replace("\n", " ").replace(SKIPPED + " ", ""))


def _texts_file(tmp_path, **changes):
    document = json.loads(UNHEARD_WORDS_PATH.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if value is None:
            del document[key]
        else:
            document[key] = value
    path = tmp_path / "unheard_script_words.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_finds_the_sentences_the_audio_does_not_say():
    assert unheard_script_words(SCRIPT, HEARD_SKIPPING) == (
        ("Siete", "ocho", "nueve", "diez.", "Once", "doce", "trece."),
    )


def test_nothing_is_missing_when_every_word_is_heard():
    assert unheard_script_words(SCRIPT, HEARD_ALL) == ()
    assert unheard_script_words("", HEARD_ALL) == ()
    assert unheard_script_words(SCRIPT, None) == ()


def test_separate_groups_are_kept_apart():
    heard = _timing(
        "uno tres cuatro cinco seis siete ocho nueve diez once doce trece catorce"
    )

    assert unheard_script_words(SCRIPT, heard) == (("dos",), ("quince.",))


def test_warning_counts_the_words_and_shows_the_phrase(run_log_text, capsys):
    count = warn_unheard_script_words(SCRIPT, HEARD_SKIPPING)

    warning = (
        "AVISO: el audio no dice 7 palabras del guion: "
        "«Siete ocho nueve diez. Once doce trece.»"
    )
    assert count == 7
    assert warning in capsys.readouterr().out
    record = run_log_text()
    assert warning in record
    assert "Siete ocho nueve diez. Once doce trece." in record.split(warning)[1]


def test_no_warning_when_every_word_is_heard(run_log_text, capsys):
    assert warn_unheard_script_words(SCRIPT, HEARD_ALL) == 0
    assert "AVISO" not in capsys.readouterr().out
    assert "AVISO" not in run_log_text()


def test_long_phrase_is_cut_and_one_word_is_singular(tmp_path):
    texts = load_unheard_word_texts(_texts_file(tmp_path, phrase_max_words=3))

    assert texts.warning((("Siete", "ocho", "nueve", "diez."), ("Once",))) == (
        "AVISO: el audio no dice 5 palabras del guion: «Siete ocho nueve…»"
    )
    assert texts.warning((("uno",), ("dos",))) == (
        "AVISO: el audio no dice 2 palabras del guion: «uno … dos»"
    )
    assert texts.warning((("dos",),)) == (
        "AVISO: el audio no dice 1 palabra del guion: «dos»"
    )


def test_optimizer_warns_and_keeps_the_subtitles_as_they_were(
    tmp_path, run_log_text, capsys
):
    source = tmp_path / "subtitulos.srt"
    source.write_text("1\n00:00:00,000 --> 00:00:05,000\nuno dos\n", encoding="utf-8")
    output = tmp_path / "final.srt"
    project = SimpleNamespace(audio_path=lambda: tmp_path / "voz.mp3")
    expected = SubtitleCueTransformer(
        subtitle_profile=SimpleNamespace(cue_policy=CUE_POLICY), render_fps=30
    ).transform(
        source.read_text(encoding="utf-8"),
        timing=HEARD_SKIPPING,
        canonical_content=SCRIPT,
    )

    with patch(
        "app.modules.subtitles.pipeline.srt_optimizer.SubtitleTimingResolver.resolve",
        return_value=HEARD_SKIPPING,
    ):
        SrtOptimizer(
            subtitle_profile=SimpleNamespace(cue_policy=CUE_POLICY),
            render_fps=30,
            project=project,
        ).optimize(input_path=source, output_path=output, canonical_content=SCRIPT)

    assert output.read_text(encoding="utf-8") == expected
    assert "AVISO: el audio no dice 7 palabras del guion" in capsys.readouterr().out
    assert "AVISO: el audio no dice 7 palabras del guion" in run_log_text()


def test_optimizer_without_a_script_never_warns(tmp_path, capsys):
    source = tmp_path / "subtitulos.srt"
    source.write_text("1\n00:00:00,000 --> 00:00:05,000\nuno dos\n", encoding="utf-8")
    project = SimpleNamespace(audio_path=lambda: tmp_path / "voz.mp3")

    with patch(
        "app.modules.subtitles.pipeline.srt_optimizer.SubtitleTimingResolver.resolve",
        return_value=HEARD_SKIPPING,
    ):
        SrtOptimizer(
            subtitle_profile=SimpleNamespace(cue_policy=CUE_POLICY),
            render_fps=30,
            project=project,
        ).optimize(input_path=source, output_path=tmp_path / "final.srt")

    assert "AVISO" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "changes, expected",
    (
        ({"warning_many": None}, "falta «warning_many»"),
        ({"warning_many": "AVISO: faltan palabras"}, "con {count}, {phrase}"),
        ({"warning_one": "AVISO: {palabra}"}, "sin más campos entre llaves que"),
        ({"detail": "{words} {count}"}, "«detail»"),
        ({"phrase_max_words": 0}, "«phrase_max_words» debe ser un número entero"),
        ({"phrase_max_words": True}, "«phrase_max_words» debe ser un número entero"),
        ({"extra": "x"}, "no admite «extra»"),
    ),
)
def test_broken_texts_are_a_config_error(tmp_path, changes, expected):
    with pytest.raises(OperationalError) as caught:
        load_unheard_word_texts(_texts_file(tmp_path, **changes))

    context = caught.value.context
    assert context.family == "CONFIG"
    assert expected in context.user_message
    assert context.resource == "config/unheard_script_words.json"


def test_missing_file_is_a_config_error_even_when_every_word_is_heard(tmp_path):
    with pytest.raises(OperationalError) as caught:
        warn_unheard_script_words(SCRIPT, HEARD_ALL, path=Path(tmp_path / "no.json"))

    assert caught.value.context.family == "CONFIG"
