"""Each word of Whisper at the moment its letters sound (SUB-T2).

Whisper gets right what is said, but it may place a word up to a second late
or with no length. A voice detector cannot fix that: it hears a voice, not
which word it is. Here the letters of the words, in their order, are matched
with what a speech model hears in each frame of the audio (CTC forced
alignment): ``log_probabilities`` is frames x symbols, the natural logarithm
of the probability of each symbol.

Between two words any sound that Whisper did not write may go by (a word it
missed, a laugh, an effect): a frame of it costs ``unwritten_sound_penalty``
less than the best letter heard there, so it never pushes the next word.

A word is trusted when its letters are really heard (a mean score of at least
``min_word_score``; 0 is certain). One that is not trusted (a swallowed
syllable, a word Whisper made up, a number in digits) only follows the
alignment when it moves at most ``max_unsure_shift_seconds``; otherwise it
keeps Whisper's time, between its neighbours.
"""

from dataclasses import dataclass
import math
import unicodedata

import numpy as np


_UNREACHABLE = -1e9


@dataclass(frozen=True)
class AlignmentVocabulary:
    """The symbols of the model: one index per letter, the CTC blank and the
    separator between words."""

    letters: dict[str, int]
    blank: int
    separator: int

    @classmethod
    def from_symbols(cls, symbols, blank="<pad>", separator="|"):
        return cls(
            letters={
                symbol: index
                for symbol, index in symbols.items()
                if len(symbol) == 1 and symbol.isalpha()
            },
            blank=symbols[blank],
            separator=symbols[separator],
        )

    def spell(self, text):
        """The letters of ``text``; empty if any of it cannot be spelled."""
        spelled = []
        for character in unicodedata.normalize("NFC", str(text).casefold()):
            if not character.isalnum():
                continue
            if character in self.letters:
                spelled.append(self.letters[character])
                continue
            # A letter with a sign the model does not know, without it.
            plain = unicodedata.normalize("NFD", character)[0]
            if plain not in self.letters:
                return ()
            spelled.append(self.letters[plain])
        return tuple(spelled)


@dataclass(frozen=True)
class AlignedWord:
    start: float
    end: float
    # Mean log-probability of its letters; -inf when it has none to hear.
    score: float


def align_words(log_probabilities, texts, vocabulary, frame_seconds, penalty):
    """One ``AlignedWord`` per text, or None when they do not fit."""
    if not texts:
        return ()
    frames = len(log_probabilities)
    sounds = np.delete(
        log_probabilities, [vocabulary.blank, vocabulary.separator], axis=1
    )
    unwritten = sounds.max(axis=1) - penalty if frames else np.empty(0)
    blank = log_probabilities[:, vocabulary.blank]
    between = np.maximum(
        np.maximum(blank, log_probabilities[:, vocabulary.separator]), unwritten
    )

    # States: what is between words, then each word as letter, blank, letter…
    emissions = [between]
    symbols = [None]
    spans = []
    for text in texts:
        letters = vocabulary.spell(text) or (None,)
        first = len(emissions)
        for position, letter in enumerate(letters):
            emissions.append(
                unwritten if letter is None else log_probabilities[:, letter]
            )
            symbols.append(letter)
            closes = position == len(letters) - 1
            emissions.append(between if closes else blank)
            symbols.append(None)
        spans.append((first, len(emissions) - 2, letters != (None,)))

    path = _best_path(np.stack(emissions, axis=1), symbols)
    if path is None:
        return None
    aligned = []
    for first, last, spelled in spans:
        inside = np.flatnonzero((path >= first) & (path <= last))
        score = -math.inf
        if spelled:
            score = float(
                np.mean(
                    [
                        emissions[state][path == state].max()
                        for state in range(first, last + 1, 2)
                    ]
                )
            )
        aligned.append(
            AlignedWord(
                start=float(inside[0]) * frame_seconds,
                end=float(inside[-1] + 1) * frame_seconds,
                score=score,
            )
        )
    return tuple(aligned)


def _best_path(emissions, symbols):
    """The state of each frame on the most likely path, or None."""
    frames, states = emissions.shape
    # A letter may follow the one before directly, unless it is the same one.
    skips = np.zeros(states, dtype=bool)
    for state in range(3, states, 2):
        skips[state] = symbols[state] != symbols[state - 2]
    if frames == 0:
        return None
    best = np.full(states, _UNREACHABLE)
    best[:2] = emissions[0, :2]
    steps = np.zeros((frames, states), dtype=np.int8)
    options = np.full((3, states), _UNREACHABLE)
    columns = np.arange(states)
    for frame in range(1, frames):
        options[0] = best
        options[1, 1:] = best[:-1]
        options[2, 2:] = np.where(skips[2:], best[:-2], _UNREACHABLE)
        steps[frame] = options.argmax(axis=0)
        best = options[steps[frame], columns] + emissions[frame]
    state = states - 1 if best[-1] >= best[-2] else states - 2
    if best[state] <= _UNREACHABLE / 2:
        return None
    path = np.empty(frames, dtype=np.int64)
    for frame in range(frames - 1, -1, -1):
        path[frame] = state
        state -= int(steps[frame, state])
    return path


def place_words(words, aligned, regions, min_score, max_unsure_shift):
    """``(times, heard)``: the ``(start, end)`` of each word and the
    stretches where a trusted word was heard.

    ``words`` are Whisper's ``(start, end)``. A word lasts what the alignment
    says, or until Whisper's end if it is later, but never past the voice
    (``regions``) its last letter is in nor past the next word.
    """
    accepted = [
        item.score >= min_score
        or (math.isfinite(item.score) and abs(item.start - start) <= max_unsure_shift)
        for (start, _), item in zip(words, aligned)
    ]
    limits = [math.inf] * len(words)
    following = math.inf
    for index in range(len(words) - 1, -1, -1):
        limits[index] = following
        if accepted[index]:
            following = aligned[index].start
    times = []
    previous_end = 0.0
    for (start, end), item, use, limit in zip(words, aligned, accepted, limits):
        if use:
            start, end = item.start, item.end
        else:
            start = min(max(start, previous_end), limit)
            end = min(max(end, start), limit)
        times.append((start, end))
        previous_end = end
    for index, (start, end) in enumerate(times):
        if not accepted[index]:
            continue
        voice_end = next(
            (
                region_end
                for region_start, region_end in regions
                if region_start <= end <= region_end
            ),
            end,
        )
        limit = times[index + 1][0] if index + 1 < len(times) else math.inf
        times[index] = (start, max(end, min(words[index][1], voice_end, limit)))
    heard = tuple((item.start, item.end) for item in aligned if item.score >= min_score)
    return times, heard


def merge_regions(*groups):
    """The stretches of all ``groups``, ordered, the ones that touch joined."""
    merged = []
    for start, end in sorted(region for group in groups for region in group):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)
