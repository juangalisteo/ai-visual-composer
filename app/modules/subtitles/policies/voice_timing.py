"""Whisper's word times fitted to where the voice really is (SUB-T).

Whisper gets right what is said but not when a word starts after a silence:
the word is stretched back into the silence (or the music) before it, or
forward into the one after it. With the stretches of voice a detector found
(``SileroVoiceDetector``), ``fit_segments_to_voice`` corrects the segments
of a Whisper JSON, in one place, after Whisper:

1. Text without voice: a segment none of whose words touches the voice, and
   any phrase of ``invented_phrases`` (such as the Amara.org credit), are
   removed and returned, so the caller can warn. A single word outside the
   voice inside a segment with voice is not removed: Whisper often places a
   real word a little off; it is moved next to the voice instead.
2. No word starts more than ``word_start_lead_seconds`` before the voice
   that holds it, nor ends more than ``word_end_margin_seconds`` after it.
   A word that starts in a silence starts where the voice comes back; one
   that ends in a silence ends where the voice stopped; one that spans a
   silence keeps the side with more voice (on a tie, the one after: Whisper
   stretches words back); one wholly inside a silence goes, with no length,
   to the nearer edge of it.
3. Gaps between two words shorter than ``bridge_max_gap_seconds`` with less
   than ``bridge_max_silence_seconds`` of silence inside are closed: the
   earlier word lasts until the next one starts, so the subtitles do not
   blink while the voice goes on. Real pauses stay empty.

Words keep their order and never overlap; every segment spans its words.
The original Whisper times of a moved word stay in ``whisper_start`` and
``whisper_end``.
"""

import math


def fit_segments_to_voice(segments, regions, settings):
    """``(segments, removed_texts)``: the fitted copy and the text taken out."""
    regions = tuple(sorted((float(start), float(end)) for start, end in regions))
    silences = _silences(regions)
    removed = []
    kept = []
    invented = tuple(
        words
        for words in (_normalized_words(phrase) for phrase in settings.invented_phrases)
        if words
    )
    for segment in segments:
        words = [dict(word) for word in segment.get("words") or ()]
        if not words:
            continue
        words, invented_texts = _without_invented(words, invented)
        removed.extend(invented_texts)
        if not words:
            continue
        if not any(_has_voice(word, regions) for word in words):
            removed.append(_text_of(words))
            continue
        kept.append((segment, words))

    all_words = [word for _, words in kept for word in words]
    for word in all_words:
        start, end = _fit_word(
            float(word["start"]),
            float(word["end"]),
            silences,
            regions,
            settings.word_start_lead_seconds,
            settings.word_end_margin_seconds,
        )
        _move(word, start, end)
    previous_end = None
    for word in all_words:
        if previous_end is not None and float(word["start"]) < previous_end:
            _move(word, previous_end, max(float(word["end"]), previous_end))
        previous_end = float(word["end"])
    for word, following in zip(all_words, all_words[1:]):
        gap = float(following["start"]) - float(word["end"])
        if (
            0 < gap < settings.bridge_max_gap_seconds
            and _overlap(float(word["end"]), float(following["start"]), silences)
            < settings.bridge_max_silence_seconds
        ):
            _move(word, float(word["start"]), float(following["start"]))

    fitted = []
    for segment, words in kept:
        copy = dict(segment)
        copy["words"] = words
        copy["start"] = float(words[0]["start"])
        copy["end"] = float(words[-1]["end"])
        if len(words) != len(segment.get("words") or ()):
            copy["text"] = _text_of(words, keep_space=True)
        fitted.append(copy)
    return fitted, removed


def _silences(regions):
    """The stretches without voice, the first and last ones open."""
    silences = []
    cursor = -math.inf
    for start, end in regions:
        if start > cursor:
            silences.append((cursor, start))
        cursor = max(cursor, end)
    silences.append((cursor, math.inf))
    return silences


def _fit_word(start, end, silences, regions, lead, margin):
    for silence_start, silence_end in silences:
        # A word may go into a silence up to the margin after the voice
        # stops and up to the lead before it comes back.
        low = silence_start + margin
        high = silence_end - lead
        if low >= high or end <= low or start >= high:
            continue
        if start >= low and end <= high:
            to_low = start - low
            to_high = high - end
            edge = (
                low
                if math.isinf(high) or (not math.isinf(low) and to_low <= to_high)
                else high
            )
            start = end = edge
        elif start >= low:
            start = high
        elif end <= high:
            end = low
        elif _overlap(silence_end, end, regions) >= _overlap(
            start, silence_start, regions
        ):
            start = high
        else:
            end = low
    return start, max(start, end)


def _overlap(start, end, stretches):
    """Seconds of ``stretches`` inside ``start``–``end``."""
    if end <= start:
        return 0.0
    total = 0.0
    for stretch_start, stretch_end in stretches:
        total += max(0.0, min(end, stretch_end) - max(start, stretch_start))
    return total


def _has_voice(word, regions):
    start = float(word["start"])
    end = float(word["end"])
    if end > start:
        return _overlap(start, end, regions) > 0
    return any(
        region_start <= start <= region_end for region_start, region_end in regions
    )


def _move(word, start, end):
    if (start, end) == (float(word["start"]), float(word["end"])):
        return
    word.setdefault("whisper_start", word["start"])
    word.setdefault("whisper_end", word["end"])
    word["start"] = start
    word["end"] = end


def _without_invented(words, invented):
    """The words without any run that is an invented phrase, and those runs."""
    if not invented:
        return words, []
    # Whisper may write a sign as a word of its own: only words with
    # letters or digits are compared.
    spoken = [
        (index, normalized)
        for index, normalized in (
            (index, _normalized_word(word.get("word", "")))
            for index, word in enumerate(words)
        )
        if normalized
    ]
    texts = tuple(normalized for _, normalized in spoken)
    drop = set()
    removed = []
    for phrase in invented:
        size = len(phrase)
        for begin in range(len(spoken) - size + 1):
            if texts[begin : begin + size] != phrase:
                continue
            run = range(spoken[begin][0], spoken[begin + size - 1][0] + 1)
            if drop.isdisjoint(run):
                drop.update(run)
                removed.append(_text_of([words[index] for index in run]))
    return [word for index, word in enumerate(words) if index not in drop], removed


def _normalized_words(text):
    return tuple(
        word for word in (_normalized_word(part) for part in str(text).split()) if word
    )


def _normalized_word(text):
    return "".join(
        character for character in str(text).casefold() if character.isalnum()
    )


def _text_of(words, keep_space=False):
    text = "".join(str(word.get("word", "")) for word in words)
    return text if keep_space else " ".join(text.split())
