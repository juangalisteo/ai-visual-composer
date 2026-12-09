"""The time of each word of the Spanish subtitles (TRS).

With a subtitle profile that lights up the word that sounds (STUDIO's
``StudioWordTimes.lights_up_words``, such as PREMIUM «Negrita con
contorno»), the TRADUCTOR paints its SRT as STUDIO's SRT + VIDEO does: the
text as it is, with the words file beside it. That file is made here:

1. Whisper listens to the dubbed voice (``<proyecto>_voz_es.mp3``, each
   phrase already in its place) in ``voice_language`` of
   ``config/translator.json``.
2. Each phrase keeps its own words, those of the translation, never the ones
   Whisper wrote. Whisper's words inside the time of the phrase are matched
   to them in order (``difflib``, compared without case or accents, only
   letters and digits): a matched word takes Whisper's time; the others
   share by letters the time left between their neighbours. Every word stays
   inside its phrase, in whole milliseconds, and lasts at least one, so STUDIO
   lights up every line with them.

A phrase where Whisper heard nothing shares its whole time by letters, as
the TRADUCTOR always did; the terminal says how many words got Whisper's time.

Each phrase is its own segment of the timing (TRS2): the cue modes split
segment by segment, so a block of the profile never takes words of two
phrases and starts and ends inside its phrase.
"""

from dataclasses import dataclass
from difflib import SequenceMatcher
import time
import unicodedata

from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.translator.transcription import TranslatorTranscriber
from app.shared.progress_logger import ProgressLogger


@dataclass(frozen=True)
class PhraseWordTimes:
    """The words of the phrases with their times, and how many Whisper timed."""

    timing: SubtitleTiming
    heard: int
    total: int


class DubbedVoiceListener:
    """Whisper on the dubbed voice, in the language of the voice."""

    def __init__(self, settings, transcriber=None):
        self._transcriber = transcriber or TranslatorTranscriber(
            settings, language=settings.voice_language
        )

    def listen(self, voice_path, work_dir):
        """``(words, seconds)``: the timed words Whisper heard (none if it heard nothing)."""
        ProgressLogger.start("ESCUCHANDO LA VOZ EN ESPAÑOL (tiempos de las palabras)")
        start = time.perf_counter()
        try:
            prepared = self._transcriber.preparation_service().prepare(
                media_path=voice_path,
                working_directory=work_dir,
            )
            words = tuple(prepared.timing.words)
        except RuntimeError as error:
            # Whisper wrote no timed word: every phrase is shared by letters.
            if type(error) is not RuntimeError:
                raise
            words = ()
        elapsed = time.perf_counter() - start
        ProgressLogger.finish(f"VOZ ESCUCHADA: {len(words)} palabras", elapsed)
        return words, elapsed


def phrase_word_times(phrases, heard_words):
    """The words of each ``(start, end, text)`` phrase with their time.

    ``heard_words`` are Whisper's (``text``, ``start``, ``end``) on the same
    clock. See the module for how they are matched.
    """
    segments = []
    heard_count = 0
    for start, end, text in phrases:
        first_ms = _milliseconds(start)
        last_ms = _milliseconds(end)
        written = text.split()
        if not written:
            continue
        inside = [
            word
            for word in heard_words
            if first_ms <= _milliseconds((word.start + word.end) / 2) <= last_ms
        ]
        spans, matched = _phrase_spans(written, inside, first_ms, last_ms)
        heard_count += matched
        words = tuple(
            WordTiming(text=word, start=begin / 1000, end=finish / 1000, source="whisper")
            for word, (begin, finish) in zip(written, spans)
        )
        segments.append(
            SpeechSegment(start=words[0].start, end=words[-1].end, words=words)
        )
    if not segments:
        return None
    timing = SubtitleTiming(
        source="whisper",
        segments=tuple(segments),
        duration=segments[-1].end,
        reliability="secondary",
    )
    return PhraseWordTimes(
        timing=timing,
        heard=heard_count,
        total=len(timing.words),
    )


def _phrase_spans(written, heard, first_ms, last_ms):
    """``(spans, matched)``: ``(start_ms, end_ms)`` of each written word."""
    anchors = [None] * len(written)
    matcher = SequenceMatcher(
        None,
        [_normalized(word) for word in written],
        [_normalized(word.text) for word in heard],
        autojunk=False,
    )
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            word = heard[block.b + offset]
            if not _normalized(word.text):
                continue
            begin = min(max(_milliseconds(word.start), first_ms), last_ms)
            finish = min(max(_milliseconds(word.end), begin), last_ms)
            anchors[block.a + offset] = (begin, finish)
    anchors = _ordered(anchors)
    matched = sum(1 for anchor in anchors if anchor is not None)
    spans = list(anchors)
    position = 0
    while position < len(written):
        if spans[position] is not None:
            position += 1
            continue
        stop = position
        while stop < len(written) and spans[stop] is None:
            stop += 1
        begin = spans[position - 1][1] if position > 0 else first_ms
        finish = spans[stop][0] if stop < len(written) else last_ms
        spans[position:stop] = _by_letters(written[position:stop], begin, finish)
        position = stop
    return _at_least_one_millisecond(spans, first_ms, last_ms), matched


def _ordered(anchors):
    """Drop a matched time that starts before the one of a word before it."""
    result = []
    latest = None
    for anchor in anchors:
        if anchor is not None and latest is not None and anchor[0] < latest:
            anchor = None
        if anchor is not None:
            latest = anchor[0]
        result.append(anchor)
    return result


def _by_letters(words, begin, finish):
    """The time from ``begin`` to ``finish`` shared by the letters of ``words``."""
    weights = [max(1, len(_normalized(word))) for word in words]
    total = sum(weights)
    length = max(0, finish - begin)
    spans = []
    used = 0
    for weight in weights:
        start = begin + round(length * used / total)
        used += weight
        spans.append((start, begin + round(length * used / total)))
    return spans


def _at_least_one_millisecond(spans, first_ms, last_ms):
    """Every word inside the phrase, in order, lasting at least 1 ms.

    STUDIO only uses a line's word times when every word lasts something.
    """
    count = len(spans)
    result = []
    previous_end = first_ms
    for index, (begin, finish) in enumerate(spans):
        # Room kept for the words after this one, 1 ms each.
        reserved = count - index - 1
        begin = min(max(begin, previous_end), last_ms - reserved - 1)
        finish = min(max(finish, begin + 1), last_ms - reserved)
        result.append((begin, finish))
        previous_end = finish
    return result


def _normalized(text):
    """Only to match words: no case, no accents, only letters and digits."""
    decomposed = unicodedata.normalize("NFD", str(text).casefold())
    return "".join(
        character
        for character in decomposed
        if character.isalnum() and not unicodedata.combining(character)
    )


def _milliseconds(seconds):
    """Seconds as whole milliseconds, rounded as the TRADUCTOR's SRT writes them."""
    return max(0, int(round(float(seconds) * 1000)))
