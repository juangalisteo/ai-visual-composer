"""MC-L2: with ``cue_policy.sentence_breaks`` the lines of ``single_line``
follow the sentences and no word that goes with the next one is left hanging."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.subtitles.modes.single_line import SingleLineModel
from app.modules.subtitles.pipeline.cue_transformer import SubtitleCueTransformer
from app.modules.subtitles.policies.sentence_breaks import (
    SINGLE_LINE_SETTINGS_PATH,
    sentence_break_settings,
)
from app.modules.subtitles.policies.short_words import short_word_settings
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.shared.operational_error import OperationalError


COMPONENTS = ("studio", "guion", "imagen", "video")
STYLE = (
    "config/profiles/{}/horizontal/design/subtitulos/modo_conciencia_linea_unica.json"
)
SPEECH = (
    "Hasta entonces no hay nada más que hablar. ¿Por qué? Porque no estás "
    "iniciado y sin una iniciación previa, a lo mejor, quieres utilizar el "
    "conocimiento para hacer el mal. Y ahí ya os digo yo que ninguna puerta "
    "se va a abrir ya que el conocimiento universal solamente se abre."
)
# What the standard styles gave with commit 7ae79ef, before these rules.
STANDARD_LINES = [
    "Hasta entonces no hay nada más que hablar. ¿Por qué?",
    "Porque no estás iniciado y sin una iniciación previa, a lo",
    "mejor, quieres utilizar el conocimiento para hacer el mal.",
    "Y ahí ya os digo yo que ninguna puerta se va a abrir",
    "ya que el conocimiento universal solamente se abre.",
]


def _policy(component="studio"):
    path = Path(STYLE.format(component))
    return json.loads(path.read_text(encoding="utf-8"))["cue_policy"]


def _words(text, start=0.0, seconds_per_letter=0.05):
    words = []
    for word in text.split():
        end = start + len(word) * seconds_per_letter
        words.append(WordTiming(word, start, end))
        start = end
    return tuple(words)


def _timing(*segments):
    return SubtitleTiming(
        "whisper",
        tuple(
            SpeechSegment(words[0].start, words[-1].end, words) for words in segments
        ),
    )


def _cues(timing, policy=None):
    blocks = SingleLineModel(policy or _policy()).optimize([], timing=timing)
    return [tuple(block.split("\n")[1:]) for block in blocks]


def _lines(timing, policy=None):
    return [text for _, text in _cues(timing, policy)]


# --- The end of a sentence ------------------------------------------------------


def test_a_sentence_is_not_joined_to_a_part_of_the_next_one():
    lines = _lines(_timing(_words(SPEECH)))

    assert " ".join(lines) == SPEECH
    assert lines[:3] == [
        "Hasta entonces no hay nada más que hablar.",
        "¿Por qué?",
        "Porque no estás iniciado",
    ]
    for line in lines:
        assert not any(sign in line[:-1] for sign in ".?!")


def test_a_whole_short_sentence_may_share_the_line():
    lines = _lines(_timing(_words("No hay más que hablar. ¿Por qué?")))

    assert lines == ["No hay más que hablar. ¿Por qué?"]


def test_a_sentence_cut_by_whisper_in_two_segments_is_one_line():
    words = _words("Primero tienes que cuestionar la realidad.")

    assert _lines(_timing(words[:3], words[3:])) == [
        "Primero tienes que cuestionar la realidad."
    ]


# --- No word left hanging -------------------------------------------------------


@pytest.mark.parametrize("word", sorted(short_word_settings().words))
def test_no_line_ends_in_a_short_word(word):
    text = f"Esta puerta tan antigua se queda abierta {word} nadie vuelve mañana."
    lines = _lines(_timing(_words(text)))

    assert len(lines) > 1
    assert not any(line.split()[-1] == word for line in lines)


@pytest.mark.parametrize("word", sorted(sentence_break_settings().opening_words))
def test_no_line_ends_in_a_word_that_opens_an_idea(word):
    text = f"Esta puerta tan antigua se queda abierta {word} nadie vuelve mañana."
    lines = _lines(_timing(_words(text)))

    assert len(lines) > 1
    assert not any(line.split()[-1] == word for line in lines)


def test_a_hanging_word_goes_with_what_is_said_after_the_pause():
    before = _words("Nadie abre la puerta porque")
    after = _words("no tiene la llave.", start=before[-1].end + 0.6)

    assert _lines(_timing(before, after)) == [
        "Nadie abre la puerta",
        "porque no tiene la llave.",
    ]


def test_a_word_that_closes_its_sentence_is_not_hanging():
    before = _words("Nadie sabe el como.")
    after = _words("Nadie lo dirá nunca jamás a los demás.", start=before[-1].end)

    assert _lines(_timing(before, after))[0] == "Nadie sabe el como."


def test_no_word_is_left_alone_when_there_is_another_cut():
    assert all(len(line.split()) > 1 for line in _lines(_timing(_words(SPEECH))))


# --- Limits and times -----------------------------------------------------------


@pytest.mark.parametrize("limit", [24, 30, 42])
def test_the_limit_of_letters(limit):
    lines = _lines(_timing(_words(SPEECH)), {**_policy(), "max_chars_per_line": limit})

    assert " ".join(lines) == SPEECH
    assert max(map(len, lines)) <= limit


def test_a_line_lasts_what_its_words_last():
    words = _words("Nadie abre la puerta. Nadie tiene la llave de esta casa.", 1.0)

    assert _cues(_timing(words)) == [
        ("00:00:01,000 --> 00:00:01,900", "Nadie abre la puerta."),
        ("00:00:01,900 --> 00:00:03,300", "Nadie tiene la llave de esta casa."),
    ]


def test_no_line_lasts_more_than_the_maximum():
    # Slow speech: the sentence fits in 42 letters, but not in 3 seconds.
    words = _words("Nadie abre nunca esta puerta tan antigua.", 0.0, 0.1)
    lines = _lines(_timing(words))

    assert len(lines) == 2


def test_an_srt_without_word_times_follows_the_same_rules():
    blocks = [
        "1\n00:00:00,000 --> 00:00:03,000\nNadie abre la puerta. Nadie tiene la",
        "2\n00:00:03,000 --> 00:00:04,000\nllave de esta casa.",
    ]
    cues = SingleLineModel(_policy()).optimize(blocks)

    assert [cue.split("\n")[2] for cue in cues] == [
        "Nadie abre la puerta.",
        "Nadie tiene la llave de esta casa.",
    ]
    assert cues[0].split("\n")[1].startswith("00:00:00,000")
    assert cues[-1].split("\n")[1].endswith("00:00:04,000")


# --- Which styles have the rules ------------------------------------------------


def test_only_the_four_styles_have_the_rules():
    with_rules = {
        path.as_posix()
        for path in Path("config/profiles").glob("**/subtitulos/*.json")
        if "sentence_breaks"
        in json.loads(path.read_text(encoding="utf-8"))["cue_policy"]
    }

    assert with_rules == {STYLE.format(component) for component in COMPONENTS}
    assert all(
        _policy(component)["sentence_breaks"] is True for component in COMPONENTS
    )


@pytest.mark.parametrize("component", COMPONENTS)
def test_the_standard_styles_are_as_before(component):
    path = Path(
        f"config/profiles/{component}/horizontal/estandar/subtitulos/"
        f"subtitulo_{component}_horizontal_linea_unica.json"
    )
    policy = json.loads(path.read_text(encoding="utf-8"))["cue_policy"]
    srt = SubtitleCueTransformer(SimpleNamespace(cue_policy=policy), 30).transform(
        f"1\n00:00:00,000 --> 00:00:20,000\n{SPEECH}\n",
        timing=_timing(_words(SPEECH)),
    )

    assert srt.split("\n")[2::4] == STANDARD_LINES


@pytest.mark.parametrize("value", ["sí", 1, None])
def test_the_option_must_be_true_or_false(value):
    with pytest.raises(TypeError, match="cue_policy.sentence_breaks"):
        SingleLineModel({**_policy(), "sentence_breaks": value})


def test_false_is_the_same_as_not_declaring_it():
    policy = _policy()
    without = {key: value for key, value in policy.items() if key != "sentence_breaks"}
    timing = _timing(_words(SPEECH))

    assert _cues(timing, {**policy, "sentence_breaks": False}) == _cues(timing, without)


# --- config/single_line.json ----------------------------------------------------


@pytest.mark.parametrize(
    "key, value",
    [
        ("opening_words", None),
        ("opening_words", "porque"),
        ("opening_words", ["porque", 3]),
        ("sentence_end_signs", None),
        ("sentence_end_signs", []),
        ("sentence_end_signs", ["..."]),
        ("pause_signs", None),
        ("pause_signs", ["a"]),
    ],
)
def test_a_missing_or_wrong_key_is_a_config_error(tmp_path, key, value):
    document = json.loads(SINGLE_LINE_SETTINGS_PATH.read_text(encoding="utf-8"))
    if value is None:
        del document[key]
    else:
        document[key] = value
    path = tmp_path / "single_line.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        sentence_break_settings(path)

    assert caught.value.context.family == "CONFIG"
    assert f"«{key}»" in caught.value.context.user_message


def test_a_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(OperationalError) as caught:
        sentence_break_settings(tmp_path / "single_line.json")

    assert caught.value.context.family == "CONFIG"
