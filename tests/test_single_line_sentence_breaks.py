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
    assert lines[0] == "Hasta entonces no hay nada más que hablar."
    # «¿Por qué?» is too brief to be alone.
    for line in lines:
        assert not any(sign in line[:-1].replace("¿Por qué?", "") for sign in ".?!")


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
    before = _words("Nadie sabe el como.", 0.0, 0.07)
    after = _words("Nadie lo dirá nunca jamás a los demás.", start=before[-1].end)

    assert _lines(_timing(before, after))[0] == "Nadie sabe el como."


def test_no_word_is_left_alone_when_there_is_another_cut():
    assert all(len(line.split()) > 1 for line in _lines(_timing(_words(SPEECH))))


# --- A sentence too brief to be alone -------------------------------------------


# The times of the owner's sample, where «¿Por qué?» lasts 0.34 s.
BRIEF = [
    ("Hasta", 38.26, 38.48),
    ("entonces", 38.48, 39.02),
    ("no", 39.02, 39.10),
    ("hay", 39.10, 39.22),
    ("nada", 39.22, 39.40),
    ("más", 39.40, 39.52),
    ("que", 39.52, 39.60),
    ("hablar.", 39.60, 39.92),
    ("¿Por", 39.92, 40.06),
    ("qué?", 40.06, 40.26),
]


def _brief_timing(silence, after="Porque no estás iniciado en nada de esto."):
    words = tuple(WordTiming(*word) for word in BRIEF)
    return _timing(words, _words(after, 40.26 + silence))


@pytest.mark.parametrize(
    "silence, end", [(0.66, "40,920"), (0.8, "40,920"), (3.0, "40,920")]
)
def test_a_brief_sentence_stays_on_screen_in_the_silence_after_it(silence, end):
    assert _cues(_brief_timing(silence))[:2] == [
        (
            "00:00:38,260 --> 00:00:39,920",
            "Hasta entonces no hay nada más que hablar.",
        ),
        (f"00:00:39,920 --> 00:00:{end}", "¿Por qué?"),
    ]


def test_without_silence_it_goes_with_the_start_of_the_next_line():
    words = [
        *BRIEF,
        ("Porque", 40.26, 40.52),
        ("no", 40.52, 40.62),
        ("estás", 40.62, 40.90),
        ("iniciado", 40.90, 41.42),
        ("y", 41.42, 41.50),
        ("sin", 41.50, 41.70),
        ("una", 41.70, 41.90),
        ("iniciación", 41.90, 42.50),
        ("previa.", 42.50, 42.90),
    ]

    assert _cues(_timing(tuple(WordTiming(*word) for word in words))) == [
        (
            "00:00:38,260 --> 00:00:39,920",
            "Hasta entonces no hay nada más que hablar.",
        ),
        ("00:00:39,920 --> 00:00:41,420", "¿Por qué? Porque no estás iniciado"),
        ("00:00:41,420 --> 00:00:42,900", "y sin una iniciación previa."),
    ]


def test_if_the_next_start_does_not_fit_it_goes_with_the_end_of_the_one_before():
    # Only one word of the next sentence fits in the 42 letters.
    after = "Electroencefalografistas internacionales lo dicen siempre."

    assert _cues(_brief_timing(0.0, after))[:2] == [
        ("00:00:38,260 --> 00:00:39,220", "Hasta entonces no hay"),
        ("00:00:39,220 --> 00:00:40,260", "nada más que hablar. ¿Por qué?"),
    ]


@pytest.mark.parametrize("silence", [0.36, 0.5, 0.65])
def test_a_pause_that_is_not_enough_sends_it_to_the_one_before(silence):
    lines = _lines(_brief_timing(silence))

    assert lines[1].endswith("que hablar. ¿Por qué?")
    assert lines[2].startswith("Porque")


def test_two_brief_sentences_in_a_row_are_not_alone():
    words = _words(
        "Hasta entonces no hay nada más que hablar. ¿No? No. Porque nadie "
        "abre la puerta de esta casa."
    )

    assert _lines(_timing(words))[:2] == [
        "Hasta entonces no hay nada más que hablar.",
        "¿No? No. Porque nadie abre",
    ]


def test_the_last_brief_sentence_stays_on_screen():
    words = _words("Nadie abre nunca la puerta de esta casa.", 0.0, 0.05)
    last = _words("¿Por qué?", start=words[-1].end + 0.1)

    start, end = _cues(_timing(words, last))[-1][0].split(" --> ")
    assert (start, end) == ("00:00:01,750", "00:00:02,750")


def test_a_brief_sentence_with_nothing_before_never_covers_the_next_line():
    # The pause does not let it go with the next line.
    first = _words("¿Por qué?")
    after = _words("Porque nadie abre la puerta de esta casa.", start=0.9)

    cues = _cues(_timing(first, after))
    assert cues[0] == ("00:00:00,000 --> 00:00:00,900", "¿Por qué?")
    assert cues[1][0].startswith("00:00:00,900")


# --- Limits and times -----------------------------------------------------------


@pytest.mark.parametrize("limit", [24, 30, 42])
def test_the_limit_of_letters(limit):
    lines = _lines(_timing(_words(SPEECH)), {**_policy(), "max_chars_per_line": limit})

    assert " ".join(lines) == SPEECH
    assert max(map(len, lines)) <= limit


def test_a_line_lasts_what_its_words_last():
    words = _words(
        "Nadie abre la puerta. Nadie tiene la llave de esta casa.", 1.0, 0.06
    )

    assert _cues(_timing(words)) == [
        ("00:00:01,000 --> 00:00:02,080", "Nadie abre la puerta."),
        ("00:00:02,080 --> 00:00:03,760", "Nadie tiene la llave de esta casa."),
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
