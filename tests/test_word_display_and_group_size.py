"""SUB-T2: no word on screen too short to be read («Palabra única») and no
group of ``three_two_words`` over the maximum when there is a clean cut."""

import json
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.subtitles.modes.three_two_words import ThreeTwoWordsModel
from app.modules.subtitles.modes.word_by_word import WordByWordModel
from app.modules.subtitles.pipeline.cue_transformer import SubtitleCueTransformer
from app.modules.subtitles.policies.short_words import short_word_settings
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.subtitles.policies.word_display import MinWordDisplay
from app.shared.operational_error import OperationalError


DISPLAY = MinWordDisplay(seconds=0.2, max_delay_seconds=0.15)
PROFILE = "config/profiles/{}/vertical/design/subtitulos/{}.json"
SINGLE_WORD = "modo_conciencia_palabra_unica"


def _words(*entries):
    return tuple(WordTiming(text, start, end) for text, start, end in entries)


def _shown(cues):
    return [
        (" ".join(word.text for word in words), round(start, 3), round(end, 3))
        for start, end, words in cues
    ]


def _policy(component, name=SINGLE_WORD):
    path = Path(PROFILE.format(component, name))
    return json.loads(path.read_text(encoding="utf-8"))["cue_policy"]


# --- B: single words -----------------------------------------------------------


def test_a_short_word_takes_the_silence_after_it():
    cues = DISPLAY.cues(_words(("a", 1.0, 1.06), ("lo", 1.5, 1.9)))

    assert _shown(cues) == [("a", 1.0, 1.2), ("lo", 1.5, 1.9)]


def test_a_short_word_takes_time_from_the_next_one():
    cues = DISPLAY.cues(_words(("la", 1.0, 1.1), ("puerta", 1.1, 1.6)))

    assert _shown(cues) == [("la", 1.0, 1.2), ("puerta", 1.2, 1.6)]


def test_words_too_fast_to_be_read_share_the_screen():
    cues = DISPLAY.cues(
        _words(
            ("lo", 1.0, 1.06),
            ("único", 1.06, 1.24),
            ("que", 1.24, 1.36),
            ("te", 1.36, 1.44),
            ("está", 1.44, 1.52),
            ("diciendo", 1.52, 1.8),
        )
    )

    assert all(end - start >= 0.2 - 1e-9 for start, end, _ in cues)
    assert all(one[1] <= two[0] for one, two in zip(cues, cues[1:]))
    for start, _, words in cues:
        # Never before its voice, nor later than max_delay_seconds.
        assert 0 <= start - words[0].start <= 0.15 + 1e-9
    assert max(len(words) for *_, words in cues) == 2


def test_words_do_not_share_the_screen_across_a_sign_if_it_can_be_avoided():
    cues = DISPLAY.cues(
        _words(
            ("del", 1.0, 1.14),
            ("templo,", 1.08, 1.34),
            ("es", 1.34, 1.38),
            ("decir", 1.38, 1.9),
        )
    )

    assert "templo, es" not in [text for text, *_ in _shown(cues)]


def test_words_of_no_length_at_the_same_time_are_shown():
    cues = DISPLAY.cues(_words(("con", 1.1, 1.1), ("pensar", 1.1, 1.1)))

    assert sum(len(words) for *_, words in cues) == 2
    assert all(end - start >= 0.2 - 1e-9 for start, end, _ in cues)


@pytest.mark.parametrize("component", ["studio", "guion", "imagen", "video"])
def test_the_four_single_word_styles_have_the_minimum(component):
    policy = _policy(component)

    assert policy["min_word_display"] == {"seconds": 0.2, "max_delay_seconds": 0.15}
    words = _words(*((f"p{i}", i / 10, (i + 1) / 10) for i in range(30)))
    timing = SubtitleTiming("whisper", (SpeechSegment(0.0, 3.0, words),))
    text = " ".join(word.text for word in words)
    srt = SubtitleCueTransformer(SimpleNamespace(cue_policy=policy), 30).transform(
        f"1\n00:00:00,000 --> 00:00:03,000\n{text}\n", timing=timing
    )
    times = [line.split(" --> ") for line in srt.splitlines() if "-->" in line]
    assert times and all(
        int(end[-6:].replace(",", "")) - int(start[-6:].replace(",", "")) >= 200
        for start, end in times
    )


def test_a_style_without_the_minimum_is_as_before():
    policy = {
        key: value
        for key, value in _policy("studio").items()
        if key != "min_word_display"
    }
    words = _words(("que", 1.0, 1.1), ("se", 1.1, 1.2))
    timing = SubtitleTiming("whisper", (SpeechSegment(1.0, 1.2, words),))

    cues = WordByWordModel({**policy, "render_fps": 30}).optimize([], timing=timing)

    assert [cue.splitlines()[2] for cue in cues] == ["que", "se"]
    assert "00:00:01,000 --> 00:00:01,100" in cues[0]


@pytest.mark.parametrize(
    "declared",
    [0.2, {}, {"seconds": 0.2}, {"seconds": 0, "max_delay_seconds": 0.1}],
)
def test_a_wrong_minimum_is_a_config_error(declared):
    with pytest.raises(OperationalError) as caught:
        WordByWordModel(
            {**_policy("studio"), "render_fps": 30, "min_word_display": declared}
        )

    assert caught.value.context.family == "CONFIG"
    assert "min_word_display" in caught.value.context.user_message


# --- C: groups of three words at most --------------------------------------------


def _groups(text):
    model = ThreeTwoWordsModel(_policy("studio", "modo_conciencia_podcast"))
    return [" ".join(group) for group in model._partition_words(text.split())]


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        ("lo único que te está", ["lo único", "que te está"]),
        ("nada más que hablar.", ["nada más", "que hablar."]),
        ("para hacer el mal.", ["para hacer", "el mal."]),
    ],
)
def test_a_long_group_is_cut_where_no_short_word_is_left(text, groups):
    assert _groups(text) == groups


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        # «que» and «ya» may close a piece.
        ("y que el resto", ["y que", "el resto"]),
        ("ya que el conocimiento", ["ya que", "el conocimiento"]),
        # No clean 2 + 2: three words and a normal one alone.
        ("ya se te revelará", ["ya se te", "revelará"]),
        ("y sin una iniciación", ["y sin una", "iniciación"]),
        ("ticlos y que pueden", ["ticlos y que", "pueden"]),
        # Short words before a word in «-mente».
        ("y de la simplemente", ["y de la", "simplemente"]),
    ],
)
def test_no_group_of_four_words_is_left(text, groups):
    assert _groups(text) == groups


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        # A cut after «que» or «ya» would leave the last short word alone.
        ("dice y que la", ["dice y que la"]),
        ("casa y ya se", ["casa y ya se"]),
        # They may close a piece, but not be one.
        ("casa de la que", ["casa de la que"]),
        ("que de la casa", ["que de la", "casa"]),
    ],
)
def test_que_and_ya_never_leave_a_short_word_alone(text, groups):
    model = ThreeTwoWordsModel(_policy("studio", "modo_conciencia_podcast"))
    pieces = model._cut_long_group(tuple(text.split()))

    assert [" ".join(piece) for piece in pieces] == groups


def test_every_cut_follows_the_rules():
    model = ThreeTwoWordsModel(_policy("studio", "modo_conciencia_podcast"))
    short = short_word_settings()
    for size in range(4, 8):
        for words in product(("casa", "la", "que"), repeat=size):
            pieces = model._cut_long_group(words)
            assert sum(pieces, ()) == words
            if len(pieces) == 1:
                # Kept whole: no 2 + 2 and the last word cannot go alone.
                assert short.is_short(words[-1]) or size > 4
                continue
            assert not any(
                len(piece) == 1 and short.is_short(piece[0]) for piece in pieces
            )
            for piece, following in zip(pieces, pieces[1:]):
                assert short.can_close(piece[-1]) or (
                    len(piece) == 3 and len(following) == 1
                )
            if size == 4:
                clean = short.can_close(words[1])
                assert [len(piece) for piece in pieces] == ([2, 2] if clean else [3, 1])


@pytest.mark.parametrize("value", ["que", [1], [""]])
def test_a_wrong_list_of_closing_words_is_a_config_error(tmp_path, value):
    document = json.loads(
        Path("config/three_two_words.json").read_text(encoding="utf-8")
    )
    path = tmp_path / "three_two_words.json"
    path.write_text(
        json.dumps({**document, "can_close_group": value}), encoding="utf-8"
    )

    with pytest.raises(OperationalError) as caught:
        short_word_settings(path)

    assert caught.value.context.family == "CONFIG"
    assert "«can_close_group»" in caught.value.context.user_message


def test_the_maximum_comes_from_the_config():
    assert short_word_settings().max_group_words == 3
