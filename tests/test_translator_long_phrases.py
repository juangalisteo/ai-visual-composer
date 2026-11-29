"""TRADUCTOR, T2 part B: a too long English phrase is split before translating."""

import json

import pytest

from app.modules.subtitles.policies.timing import WordTiming
from app.modules.translator.phrases import (
    LongPhraseRules,
    Phrase,
    PhraseRules,
    build_phrases,
    build_split_phrases,
)
from app.modules.translator.settings import TranslatorSettings
from app.shared.operational_error import OperationalError


RULES = PhraseRules((".", "?", "!"), ('"',), frozenset({"mr."}), 0.8)
LONG = LongPhraseRules(max_seconds=8.0, min_part_seconds=2.0, split_marks=(",", ";"), pause_seconds=0.3)


def _even_words(texts, start=0.0, step=0.5, length=0.4):
    """One word every ``step`` seconds, each ``length`` long (gaps of 0.1 s)."""
    return tuple(
        WordTiming(text, start + position * step, start + position * step + length)
        for position, text in enumerate(texts)
    )


def _texts(build):
    return [phrase.text for phrase in build.phrases]


def test_a_short_phrase_stays_whole():
    words = _even_words(["one", "two,", "three", "four."])
    build = build_split_phrases(words, RULES, LONG)
    assert _texts(build) == ["one two, three four."]
    assert build.split_count == 0


def test_a_long_phrase_is_split_at_the_comma_nearest_to_its_middle():
    # 20 words, 0.0-9.9 s (middle 4.95 s): commas after word 4 (cut 1.95 s),
    # word 10 (cut 4.95 s) and word 16 (cut 7.95 s).
    texts = [f"w{n}" for n in range(1, 21)]
    for position in (3, 9, 15):
        texts[position] += ","
    words = _even_words(texts)
    build = build_split_phrases(words, RULES, LONG)
    assert _texts(build) == [" ".join(texts[:10]), " ".join(texts[10:])]
    assert build.split_count == 1
    first, second = build.phrases
    assert (first.index, first.start, first.end) == (1, 0.0, words[9].end)
    assert (second.index, second.start, second.end) == (2, words[10].start, words[-1].end)


def test_a_pause_is_also_a_place_to_cut():
    first = _even_words([f"a{n}" for n in range(1, 11)])  # 0.0-4.9 s
    second = _even_words([f"b{n}" for n in range(1, 11)], start=5.4)  # pause 0.5 s
    build = build_split_phrases(first + second, RULES, LONG)
    assert _texts(build) == [
        " ".join(f"a{n}" for n in range(1, 11)),
        " ".join(f"b{n}" for n in range(1, 11)),
    ]
    assert build.split_count == 1


def test_a_shorter_pause_is_not_a_place_to_cut():
    words = _even_words([f"w{n}" for n in range(1, 21)])  # gaps of 0.1 s, no commas
    build = build_split_phrases(words, RULES, LONG)
    assert len(build.phrases) == 1
    assert build.split_count == 0


def test_without_a_comma_or_a_pause_the_long_phrase_stays_whole():
    words = _even_words([f"w{n}" for n in range(1, 30)] + ["end."])
    build = build_split_phrases(words, RULES, LONG)
    assert len(build.phrases) == 1 and build.split_count == 0


def test_a_cut_that_leaves_a_part_shorter_than_the_minimum_is_not_used():
    # The only comma is after word 2 (first part 0.9 s < 2 s): it stays whole.
    texts = [f"w{n}" for n in range(1, 21)]
    texts[1] += ","
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert len(build.phrases) == 1 and build.split_count == 0


def test_the_nearest_allowed_cut_wins_over_a_nearer_forbidden_one():
    texts = [f"w{n}" for n in range(1, 21)]
    texts[1] += ","  # cut at 0.95 s: first part 0.9 s, too short
    texts[14] += ","  # cut at 7.45 s: parts 7.4 s and 2.4 s
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert _texts(build) == [" ".join(texts[:15]), " ".join(texts[15:])]


def test_a_part_still_too_long_is_split_again_and_counts_once():
    # 40 words, 0.0-19.9 s; commas every 10 words.
    texts = [f"w{n}" for n in range(1, 41)]
    for position in (9, 19, 29):
        texts[position] += ","
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert _texts(build) == [" ".join(texts[i:i + 10]) for i in (0, 10, 20, 30)]
    assert [phrase.index for phrase in build.phrases] == [1, 2, 3, 4]
    assert build.split_count == 1


def test_a_comma_inside_closing_marks_is_a_place_to_cut():
    texts = [f"w{n}" for n in range(1, 21)]
    texts[9] += ',"'
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert len(build.phrases) == 2


def test_the_split_counts_each_long_phrase_and_numbers_all_phrases_in_order():
    long_a = [f"a{n}" for n in range(1, 20)] + ["a20."]
    long_a[9] += ","
    short = ["short", "one."]
    words = _even_words(long_a + short + long_a)
    build = build_split_phrases(words, RULES, LONG)
    assert [phrase.index for phrase in build.phrases] == [1, 2, 3, 4, 5]
    assert build.phrases[2].text == "short one."
    assert build.split_count == 2


def test_exactly_the_maximum_stays_whole():
    words = (WordTiming("a,", 0.0, 4.0), WordTiming("b.", 4.5, 8.0))
    assert len(build_split_phrases(words, RULES, LONG).phrases) == 1
    longer = (WordTiming("a,", 0.0, 4.0), WordTiming("b.", 4.5, 8.01))
    assert len(build_split_phrases(longer, RULES, LONG).phrases) == 2


def test_build_phrases_does_not_split():
    texts = [f"w{n}" for n in range(1, 21)]
    texts[9] += ","
    words = _even_words(texts)
    assert build_phrases(words, RULES) == (Phrase(1, 0.0, words[-1].end, " ".join(texts)),)


# --- settings -------------------------------------------------------------------


def _settings(tmp_path, long_phrases):
    path = tmp_path / "config" / "translator.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"long_phrases": long_phrases}), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


def _document(**changes):
    document = {"max_seconds": 8, "min_part_seconds": 2, "split_marks": [",", ";"], "pause_seconds": 0.3}
    document.update(changes)
    return document


def test_the_real_settings_split_phrases_longer_than_8_seconds():
    assert TranslatorSettings().long_phrase_rules() == LongPhraseRules(8.0, 2.0, (",", ";", ":"), 0.3)


def test_the_long_phrase_rules_come_from_the_settings(tmp_path):
    assert _settings(tmp_path, _document()).long_phrase_rules() == LONG


@pytest.mark.parametrize(
    "changes, key",
    [
        ({"max_seconds": 0}, "long_phrases.max_seconds"),
        ({"max_seconds": "8"}, "long_phrases.max_seconds"),
        ({"min_part_seconds": 0}, "long_phrases.min_part_seconds"),
        ({"min_part_seconds": 4.5}, "long_phrases.min_part_seconds"),
        ({"split_marks": []}, "long_phrases.split_marks"),
        ({"split_marks": ","}, "long_phrases.split_marks"),
        ({"pause_seconds": 0}, "long_phrases.pause_seconds"),
        ({"pause_seconds": True}, "long_phrases.pause_seconds"),
    ],
)
def test_each_wrong_long_phrase_rule_is_a_config_error(tmp_path, changes, key):
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, _document(**changes)).long_phrase_rules()
    assert caught.value.context.family == "CONFIG"
    assert f"«{key}»" in caught.value.context.user_message


@pytest.mark.parametrize("missing", ["max_seconds", "min_part_seconds", "split_marks", "pause_seconds"])
def test_each_missing_long_phrase_rule_is_a_config_error(tmp_path, missing):
    document = _document()
    del document[missing]
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, document).long_phrase_rules()
    assert f"«long_phrases.{missing}»" in caught.value.context.user_message


def test_half_the_maximum_is_still_a_valid_minimum(tmp_path):
    assert _settings(tmp_path, _document(min_part_seconds=4)).long_phrase_rules().min_part_seconds == 4.0


def test_a_pause_of_exactly_the_minimum_is_a_place_to_cut():
    rules = LongPhraseRules(max_seconds=8.0, min_part_seconds=2.0, split_marks=(";",), pause_seconds=0.25)
    first = _even_words([f"a{n}" for n in range(1, 11)])  # ends at 4.9 s
    second = tuple(
        WordTiming(word.text.replace("a", "b"), word.start + 5.15, word.end + 5.15) for word in first
    )  # starts at 5.15 s: a gap of exactly 0.25 s
    assert second[0].start - first[-1].end == 0.25
    assert len(build_split_phrases(first + second, RULES, rules).phrases) == 2


def test_a_cut_that_leaves_the_second_part_too_short_is_not_used():
    # The only comma is after word 19: the second part would last 0.4 s.
    texts = [f"w{n}" for n in range(1, 21)]
    texts[18] += ","
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert len(build.phrases) == 1 and build.split_count == 0


def test_of_two_allowed_cuts_the_one_nearest_to_the_middle_wins():
    # 20 words, middle 4.95 s: commas after word 9 (cut 4.45 s) and word 13 (cut 6.45 s).
    texts = [f"w{n}" for n in range(1, 21)]
    texts[8] += ","
    texts[12] += ","
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert _texts(build) == [" ".join(texts[:9]), " ".join(texts[9:])]
    # And the other way round: the nearest is now the later one.
    texts = [f"w{n}" for n in range(1, 21)]
    texts[6] += ","  # cut 3.45 s
    texts[10] += ","  # cut 5.45 s
    build = build_split_phrases(_even_words(texts), RULES, LONG)
    assert _texts(build) == [" ".join(texts[:11]), " ".join(texts[11:])]
