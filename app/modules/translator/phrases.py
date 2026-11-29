"""Whisper's English words joined into phrases, each with its start and end.

A phrase ends after a word that closes a sentence (it ends with one of the
``end_marks``, maybe followed by ``closing_marks`` such as a quote) unless the
word is one of the ``no_cut_words`` (``Mr.``…), or after a word followed by a
silence of ``pause_seconds`` or more, or at the last word. The phrase starts
where its first word starts and ends where its last word ends.

The phrase is the unit that is translated, and the one TRADUCTOR dubs in its
place (T2).

A phrase longer than ``max_seconds`` (``LongPhraseRules``, T2) is split in
two before it is translated: after the word that ends with one of the
``split_marks`` (a comma...) or is followed by a silence of ``pause_seconds``
whose cut is nearest to the middle of the phrase, with Whisper's times. No
part is left shorter than ``min_part_seconds``; without such a cut the phrase
stays whole. Each part longer than ``max_seconds`` is split again the same way.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PhraseRules:
    end_marks: tuple[str, ...]
    closing_marks: tuple[str, ...]
    no_cut_words: frozenset[str]
    pause_seconds: float


@dataclass(frozen=True)
class Phrase:
    """One English phrase: its number (from 1), times in seconds and text."""

    index: int
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class LongPhraseRules:
    max_seconds: float
    min_part_seconds: float
    split_marks: tuple[str, ...]
    pause_seconds: float


@dataclass(frozen=True)
class PhraseBuild:
    """The phrases and how many long phrases were split to make them."""

    phrases: tuple[Phrase, ...]
    split_count: int


def build_phrases(words, rules: PhraseRules) -> tuple[Phrase, ...]:
    """The phrases of ``words`` (timed words in order), numbered from 1."""
    return _numbered(_word_groups(words, rules))


def build_split_phrases(
    words, rules: PhraseRules, long_rules: LongPhraseRules
) -> PhraseBuild:
    """Like ``build_phrases``, with each too long phrase split (see above)."""
    groups = []
    split_count = 0
    for group in _word_groups(words, rules):
        parts = _split_long(group, rules, long_rules)
        split_count += len(parts) > 1
        groups.extend(parts)
    return PhraseBuild(phrases=_numbered(groups), split_count=split_count)


def _word_groups(words, rules):
    groups = []
    current = []
    words = tuple(words)
    for position, word in enumerate(words):
        current.append(word)
        following = words[position + 1] if position + 1 < len(words) else None
        if (
            following is None
            or _ends_sentence(word.text, rules)
            or following.start - word.end >= rules.pause_seconds
        ):
            groups.append(tuple(current))
            current = []
    return groups


def _numbered(groups):
    return tuple(
        Phrase(
            index=number,
            start=group[0].start,
            end=group[-1].end,
            text=" ".join(item.text for item in group),
        )
        for number, group in enumerate(groups, start=1)
    )


def _split_long(group, rules, long_rules):
    start, end = group[0].start, group[-1].end
    if end - start <= long_rules.max_seconds:
        return [group]
    middle = (start + end) / 2
    best = None
    for position in range(len(group) - 1):
        word, following = group[position], group[position + 1]
        if not (
            _without_closing(word.text, rules).endswith(long_rules.split_marks)
            or following.start - word.end >= long_rules.pause_seconds
        ):
            continue
        if (
            word.end - start < long_rules.min_part_seconds
            or end - following.start < long_rules.min_part_seconds
        ):
            continue
        distance = abs((word.end + following.start) / 2 - middle)
        if best is None or distance < best[0]:
            best = (distance, position)
    if best is None:
        return [group]
    cut = best[1] + 1
    return (
        _split_long(group[:cut], rules, long_rules)
        + _split_long(group[cut:], rules, long_rules)
    )


def _ends_sentence(text, rules):
    if text.lower() in rules.no_cut_words:
        return False
    return _without_closing(text, rules).endswith(rules.end_marks)


def _without_closing(text, rules):
    """``text`` without the closing marks (quotes, brackets) at its end."""
    closing = next((mark for mark in rules.closing_marks if text.endswith(mark)), None)
    while closing is not None:
        text = text[: -len(closing)]
        closing = next((mark for mark in rules.closing_marks if text.endswith(mark)), None)
    return text
