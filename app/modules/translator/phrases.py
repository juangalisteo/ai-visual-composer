"""Whisper's English words joined into phrases, each with its start and end.

A phrase ends after a word that closes a sentence (it ends with one of the
``end_marks``, maybe followed by ``closing_marks`` such as a quote) unless the
word is one of the ``no_cut_words`` (``Mr.``…), or after a word followed by a
silence of ``pause_seconds`` or more, or at the last word. The phrase starts
where its first word starts and ends where its last word ends.

The phrase is the unit that is translated, and the one TRADUCTOR dubs in its
place (T2).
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


def build_phrases(words, rules: PhraseRules) -> tuple[Phrase, ...]:
    """The phrases of ``words`` (timed words in order), numbered from 1."""
    phrases = []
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
            phrases.append(
                Phrase(
                    index=len(phrases) + 1,
                    start=current[0].start,
                    end=current[-1].end,
                    text=" ".join(item.text for item in current),
                )
            )
            current = []
    return tuple(phrases)


def _ends_sentence(text, rules):
    if text.lower() in rules.no_cut_words:
        return False
    closing = next((mark for mark in rules.closing_marks if text.endswith(mark)), None)
    while closing is not None:
        text = text[: -len(closing)]
        closing = next((mark for mark in rules.closing_marks if text.endswith(mark)), None)
    return text.endswith(rules.end_marks)
