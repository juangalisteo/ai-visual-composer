"""The numbers Whisper writes in digits, in words and with their times (NUM1).

Whisper writes «2027» or «25%» where a Spanish voice says «dos mil
veintisiete» or «veinticinco por ciento», and may cut one number in several
words (« 10» «:30», « 25» «%»). Digits have no letters, so the alignment by
sound cannot place them. Here they become the words that are said
(``number_words``, the converter of the whole program), before anything is
aligned or grouped: the new words share the time of the ones they replace,
each by its letters.

Only a language of ``languages`` (``config/numbers_to_words.json``) is
converted: the English of the TRADUCTOR stays as Whisper writes it.
"""

from dataclasses import dataclass
import json
from pathlib import Path

from app.modules.subtitles.policies.timing import approximate_word_timings
from app.shared.number_word_settings import number_word_settings
from app.shared.number_words import number_spans
from app.shared.progress_logger import ProgressLogger


@dataclass(frozen=True)
class HeardNumber:
    """The words ``first`` to ``last`` (not included) are said ``words``."""

    first: int
    last: int
    written: str
    words: tuple[str, ...]


def heard_numbers(texts, settings=None):
    """The ``HeardNumber`` of each run of ``texts`` with numbers, in order.

    ``texts`` are the words as Whisper writes them, with the space in front
    of the ones that have it: without it, a word goes on with the one before.
    """
    text = "".join(texts)
    limits = [0]
    for word in texts:
        limits.append(limits[-1] + len(word))
    runs = []
    for span in number_spans(text, settings):
        first = next(i for i in range(len(texts)) if limits[i + 1] > span.start)
        last = next(i for i in range(first, len(texts)) if limits[i + 1] >= span.end)
        if runs and runs[-1][0][1] >= first:
            # Two numbers that share a word of Whisper's.
            (begin, _), spans = runs[-1]
            runs[-1] = ((begin, last), [*spans, span])
        else:
            runs.append(((first, last), [span]))
    heard = []
    for (first, last), spans in runs:
        pieces = []
        cursor = limits[first]
        for span in spans:
            pieces.extend((text[cursor : span.start], span.words))
            cursor = span.end
        pieces.append(text[cursor : limits[last + 1]])
        heard.append(
            HeardNumber(
                first=first,
                last=last + 1,
                written=text[limits[first] : limits[last + 1]].strip(),
                words=tuple("".join(pieces).split()),
            )
        )
    return tuple(heard)


def convert_heard_words(words, settings=None):
    """``words`` (Whisper's ``word``, ``start``, ``end``… of one audio) with
    the numbers in words; the others, the same objects.

    Returns ``(converted, numbers)``, ``converted`` as ``(word, origin)``
    pairs: ``origin`` is the position in ``words`` it comes from.
    """
    words = list(words)
    numbers = heard_numbers([str(word.get("word", "")) for word in words], settings)
    converted = []
    position = 0
    for number in numbers:
        converted.extend((words[i], i) for i in range(position, number.first))
        first = words[number.first]
        start = float(first["start"])
        end = max(start, float(words[number.last - 1]["end"]))
        timed = approximate_word_timings(start, end, number.words)
        converted.extend(
            (
                {
                    **first,
                    "word": f" {item.text}",
                    "start": round(item.start, 3),
                    "end": round(item.end, 3),
                },
                number.first,
            )
            for item in timed
        )
        position = number.last
    converted.extend((words[i], i) for i in range(position, len(words)))
    return converted, numbers


def convert_segments(segments, settings=None):
    """``(segments, numbers)`` of a Whisper JSON with the numbers in words.

    A number cut between two segments goes whole in the first one; a segment
    left without words goes away. The other segments are the same objects.
    """
    words = [
        (word, index)
        for index, segment in enumerate(segments)
        for word in segment.get("words") or ()
    ]
    converted, numbers = convert_heard_words([word for word, _ in words], settings)
    if not numbers:
        return segments, numbers
    touched = {
        words[position][1]
        for number in numbers
        for position in range(number.first, number.last)
    }
    by_segment = {index: [] for index in touched}
    for word, origin in converted:
        index = words[origin][1]
        if index in touched:
            by_segment[index].append(word)
    result = []
    for index, segment in enumerate(segments):
        if index not in touched:
            result.append(segment)
        elif by_segment[index]:
            result.append(
                {
                    **segment,
                    "words": by_segment[index],
                    "text": "".join(str(word["word"]) for word in by_segment[index]),
                }
            )
    return result, numbers


def convert_whisper_numbers(timing_path, language):
    """Rewrite Whisper's JSON with the numbers of ``language`` in words.

    Returns the segments, or None when nothing changes (no numbers, another
    language or no JSON); the record says what was converted.
    """
    timing_path = Path(timing_path)
    if not number_word_settings().converts(language) or not timing_path.is_file():
        return None
    data = json.loads(timing_path.read_text(encoding="utf-8"))
    segments, numbers = convert_segments(data.get("segments") or [])
    if not numbers:
        return None
    data["segments"] = segments
    data["text"] = "".join(str(segment.get("text", "")) for segment in segments)
    timing_path.write_text(json.dumps(data), encoding="utf-8")
    ProgressLogger.detail(
        "Números que escribe Whisper, en palabras: "
        + "; ".join(
            f"«{number.written}» → «{' '.join(number.words)}»" for number in numbers
        )
    )
    return segments
