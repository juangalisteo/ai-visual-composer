import math
import re
from functools import lru_cache

from app.modules.subtitles.modes.base import BaseSubtitleModel
from app.modules.subtitles.policies.punctuation import PunctuationPolicy
from app.modules.subtitles.policies.sentence_breaks import (
    sentence_break_settings,
)
from app.modules.subtitles.policies.timing import (
    approximate_word_timings,
    stretch_zero_duration_cues,
    text_joiner,
)
from app.shared.config_contract import (
    require_bool,
    require_float,
    require_int,
)
from app.shared.number_word_settings import number_word_settings
from app.shared.number_words import number_cuts


class SingleLineModel(BaseSubtitleModel):
    """One line at a time, cut by sense.

    With ``cue_policy.sentence_breaks`` (MC-L2) the lines follow the
    sentences, across the Whisper segments: see ``_split_by_sentences``.

    A number in words («dos mil veintisiete») that fits in a line is not cut
    in two if there is another way (NUM1).
    """

    WEAK_STARTS = {
        "a",
        "al",
        "ante",
        "bajo",
        "con",
        "contra",
        "de",
        "del",
        "desde",
        "durante",
        "en",
        "entre",
        "hacia",
        "hasta",
        "mediante",
        "para",
        "por",
        "según",
        "sin",
        "sobre",
        "tras",
        "y",
        "e",
        "o",
        "u",
        "el",
        "la",
        "los",
        "las",
        "un",
        "una",
        "unos",
        "unas",
        "que",
    }

    WEAK_ENDS = {
        "a",
        "ante",
        "bajo",
        "con",
        "contra",
        "de",
        "desde",
        "durante",
        "en",
        "entre",
        "hacia",
        "hasta",
        "mediante",
        "para",
        "por",
        "según",
        "sin",
        "sobre",
        "tras",
        "y",
        "e",
        "o",
        "u",
        "que",
    }

    NATURAL_ENDINGS = {
        "a la",
        "a las",
        "a los",
        "al",
        "de la",
        "de las",
        "de los",
        "del",
        "en la",
        "en las",
        "en los",
        "en el",
        "para la",
        "para las",
        "para los",
        "para el",
        "por la",
        "por las",
        "por los",
        "por el",
        "con la",
        "con las",
        "con los",
        "con el",
    }

    def __init__(self, config):
        self.punctuation = PunctuationPolicy(config)
        self.max_chars_per_line = require_int(
            config, "max_chars_per_line", "cue_policy.max_chars_per_line"
        )

        self.min_duration = require_float(
            config, "min_duration", "cue_policy.min_duration"
        )

        self.max_duration = require_float(
            config, "max_duration", "cue_policy.max_duration"
        )

        self.significant_gap_threshold = require_float(
            config, "significant_gap_threshold", "cue_policy.significant_gap_threshold"
        )

        if self.max_chars_per_line <= 0:
            raise ValueError("cue_policy.max_chars_per_line debe ser superior a cero.")
        if self.min_duration <= 0 or self.max_duration <= 0:
            raise ValueError(
                "Las duraciones de cue_policy deben ser superiores a cero."
            )
        if self.max_duration < self.min_duration:
            raise ValueError(
                "cue_policy.max_duration no puede ser menor "
                "que cue_policy.min_duration."
            )
        if self.significant_gap_threshold <= 0:
            raise ValueError(
                "cue_policy.significant_gap_threshold debe ser superior a cero."
            )

        self.sentence_breaks = (
            sentence_break_settings()
            if "sentence_breaks" in config
            and require_bool(config, "sentence_breaks", "cue_policy.sentence_breaks")
            else None
        )

    def optimize(self, blocks, timing=None):
        if self.sentence_breaks is not None:
            words = (
                timing.words
                if timing is not None and timing.is_usable()
                else self._approximate_words(blocks)
            )

            return self._timed_blocks(
                self._split_by_sentences(words),
                min_duration=self.min_duration,
            )

        if timing is not None and timing.is_usable():
            optimized_blocks = self._optimize_with_timing(timing)

            if optimized_blocks:
                return optimized_blocks

        optimized_blocks = []
        new_index = 1

        for block in blocks:
            parsed = self._parse_block(block)

            if not parsed:
                continue

            start_ms, end_ms, text = parsed
            duration_ms = end_ms - start_ms

            if duration_ms <= 0:
                continue

            chunks = self._split_text_by_sense(text)
            chunks = self._avoid_orphan_words(chunks)

            time_ranges = self._distribute_time_by_text_length(
                start_ms=start_ms, end_ms=end_ms, chunks=chunks
            )

            for chunk, (chunk_start, chunk_end) in zip(chunks, time_ranges):
                optimized_blocks.append(
                    f"{new_index}\n"
                    f"{self._ms_to_time(chunk_start)} --> "
                    f"{self._ms_to_time(chunk_end)}\n"
                    f"{self.punctuation.apply(chunk)}"
                )

                new_index += 1

        return optimized_blocks

    def _optimize_with_timing(self, timing):
        return self._timed_blocks(
            chunk_words
            for segment in timing.segments
            for word_group in self._split_words_by_gap(segment.words)
            for chunk_words in self._split_timed_words_by_sense(word_group)
        )

    def _timed_blocks(self, lines, min_duration=0):
        """The SRT blocks of ``lines``: each one lasts what its words last,
        or up to ``min_duration`` if there is silence after it."""
        lines = list(lines)
        timed_cues = []

        for position, line_words in enumerate(lines):
            text = self._format_timed_words(line_words)

            if text:
                next_start = (
                    lines[position + 1][0].start if position + 1 < len(lines) else None
                )
                end = self._screen_end(line_words, next_start, min_duration)
                timed_cues.append((line_words[0].start, end, line_words, text))

        return [
            f"{new_index}\n"
            f"{self._seconds_to_time(start)} --> "
            f"{self._seconds_to_time(end)}\n"
            f"{text}"
            for new_index, (start, end, text) in enumerate(
                stretch_zero_duration_cues(
                    timed_cues,
                    self.significant_gap_threshold,
                    text_joiner(self._format_timed_words),
                ),
                start=1,
            )
        ]

    @staticmethod
    def _screen_end(line, next_start, min_duration):
        """When ``line`` leaves the screen: with its last word or, if it has
        lasted less than ``min_duration``, later, but never after
        ``next_start``, the start of the next line (``None`` if it is the
        last one)."""
        wanted = line[0].start + min_duration

        if next_start is not None:
            wanted = min(wanted, next_start)

        return max(line[-1].end, wanted)

    def _approximate_words(self, blocks):
        """The words of an SRT without word times, each with its share of
        the time of its block."""
        words = []

        for block in blocks:
            parsed = self._parse_block(block)

            if not parsed or parsed[1] <= parsed[0]:
                continue

            start_ms, end_ms, text = parsed
            words.extend(
                approximate_word_timings(start_ms / 1000, end_ms / 1000, text.split())
            )

        return tuple(words)

    def _split_by_sentences(self, words):
        """The lines of ``words`` that best keep these rules, the first ones
        first:

        1. No line lasts more than ``max_duration``.
        2. The end of a sentence is not joined to a part of the next one,
           unless the line starts with whole sentences too brief to be alone
           (rule 4) and takes two words or more of the next one.
        3. No line ends in a word left hanging (a short one or one that
           opens an idea) nor inside a number that fits in a line: it goes to
           the next line.
        4. No whole sentence is alone on screen less than ``min_duration``,
           counting the silence after it (``_screen_end``): it goes with the
           start of the next sentence or, if that does not fit, with the last
           part of the one before it.
        5. A line that can reach the end of its sentence does reach it.
        6. No line of one word, nor any other on screen less than
           ``min_duration``.
        7. After a comma, a line reaches another sign (``pause_signs``).
        8. The balance and the natural cuts of ``_score_chunk``, and the time
           that a line of rule 6 lacks: one point each hundredth of a second.

        ``max_chars_per_line`` is never exceeded, except by a longer word. A
        pause still opens a line, except after words left hanging: they go
        with what is said after the pause.
        """
        count = len(words)
        number_cut = number_cuts(words, self.max_chars_per_line)
        # best[i]: cost of the lines from word i on, and where the first ends.
        best = [None] * count + [((0,) * 9, count)]

        for start in range(count - 1, -1, -1):
            ends = self._line_ends(words, start)
            sentence_end = next(
                (
                    end
                    for end in ends
                    if self._closes_sentence(words[end - 1])
                    and not self._is_too_long(words[start:end])
                ),
                None,
            )
            sentence_start = self._sentence_start(words, start)
            target_length = self._target_length(words, start)
            best[start] = min(
                (
                    tuple(
                        own + following
                        for own, following in zip(
                            self._line_cost(
                                words,
                                start,
                                end,
                                sentence_start,
                                sentence_end,
                                target_length,
                                end in number_cut,
                            ),
                            best[end][0],
                        )
                    ),
                    end,
                )
                for end in ends
            )

        lines = []
        start = 0

        while start < count:
            end = best[start][1]
            lines.append(tuple(words[start:end]))
            start = end

        return lines

    def _line_ends(self, words, start):
        """Where a line that starts at ``start`` may end (exclusive)."""
        ends = [start + 1]
        length = len(words[start].text)
        only_hanging = self._is_left_hanging(words[start])

        for index in range(start + 1, len(words)):
            word = words[index]
            length += 1 + len(word.text)
            pause = word.start - words[index - 1].end >= self.significant_gap_threshold

            if length > self.max_chars_per_line or (pause and not only_hanging):
                break

            only_hanging = only_hanging and self._is_left_hanging(word)
            ends.append(index + 1)

        return ends

    def _line_cost(
        self,
        words,
        start,
        end,
        sentence_start,
        sentence_end,
        target_length,
        cuts_number,
    ):
        line = words[start:end]
        closes = self._closes_sentence(line[-1])
        is_last = end == len(words)
        next_start = None if is_last else words[end].start
        missing_ms = self._missing_ms(line, next_start)

        return (
            self._is_too_long(line),
            not closes
            and any(map(self._closes_sentence, line[:-1]))
            and not self._joins_brief_opening(words, start, end),
            not is_last and (cuts_number or self._is_left_hanging(line[-1])),
            # From the start of the sentence: cutting it does not help.
            closes and self._missing_ms(words[sentence_start:end], next_start) > 0,
            sentence_end is not None and end < sentence_end,
            len(line) == 1,
            missing_ms > 0,
            not closes
            and not self._marks_pause(line[-1])
            and any(map(self._marks_pause, line[:-1])),
            self._score_chunk(
                chunk=" ".join(word.text for word in line),
                next_chunk=None if is_last else words[end].text,
                target_length=target_length,
                is_last=is_last,
            )
            + missing_ms / 10,
        )

    def _sentence_start(self, words, index):
        """Where the sentence of the word ``index`` starts."""
        while index > 0 and not self._closes_sentence(words[index - 1]):
            index -= 1

        return index

    def _joins_brief_opening(self, words, start, end):
        brief_end = self._brief_opening_end(words, start, end)
        return brief_end is not None and end - brief_end > 1

    def _brief_opening_end(self, words, start, end):
        """Where the whole sentences that open ``words[start:end]`` end, if
        together they are too brief to be alone on screen; if not, ``None``.
        The last word is not looked at: something has to follow them."""
        if self._sentence_start(words, start) != start:
            return None

        brief_end = None

        for index in range(start + 1, end):
            if self._closes_sentence(words[index - 1]):
                if not self._missing_ms(words[start:index], words[index].start):
                    break
                brief_end = index

        return brief_end

    def _target_length(self, words, start):
        """The length of each line if what is left of the sentence is cut in
        equal lines. A sentence too brief to be alone counts with the next."""
        length = -1
        brief_end = self._brief_opening_end(words, start, len(words)) or 0

        for index in range(start, len(words)):
            length += 1 + len(words[index].text)

            if index >= brief_end and self._closes_sentence(words[index]):
                break

        return length / math.ceil(length / self.max_chars_per_line)

    def _is_too_long(self, line):
        return line[-1].end - line[0].start > self.max_duration

    def _missing_ms(self, line, next_start):
        """What ``line`` lacks on screen to last ``min_duration``. In whole
        milliseconds, as in the SRT: 3.4 - 2.4 is less than 1.0."""
        end = self._screen_end(line, next_start, self.min_duration)
        return max(0, round((self.min_duration - (end - line[0].start)) * 1000))

    def _closes_sentence(self, word):
        return self.sentence_breaks.closes_sentence(word.text)

    def _marks_pause(self, word):
        return self.sentence_breaks.marks_pause(word.text)

    def _is_left_hanging(self, word):
        return self.sentence_breaks.is_left_hanging(word.text)

    def _format_timed_words(self, words):
        return self.punctuation.apply(
            self._clean_text(" ".join(word.text for word in words))
        )

    def _split_words_by_gap(self, words):
        groups = []
        current_group = []

        for word in words:
            if (
                current_group
                and word.start - current_group[-1].end >= self.significant_gap_threshold
            ):
                groups.append(tuple(current_group))
                current_group = []

            current_group.append(word)

        if current_group:
            groups.append(tuple(current_group))

        return groups

    def _split_timed_words_by_sense(self, words):
        text = self._clean_text(" ".join(word.text for word in words))

        if not text:
            return []

        chunks = self._split_text_by_sense(text)
        chunks = self._avoid_orphan_words(chunks)

        timed_chunks = []
        cursor = 0

        for chunk in chunks:
            word_count = len(chunk.split())

            if word_count <= 0:
                continue

            chunk_words = tuple(words[cursor : cursor + word_count])

            if chunk_words:
                timed_chunks.append(chunk_words)

            cursor += word_count

        if cursor < len(words):
            remaining = tuple(words[cursor:])

            if remaining:
                timed_chunks.append(remaining)

        return timed_chunks

    def _split_text_by_sense(self, text):
        text = self._clean_text(text)

        if not text:
            return []

        if len(text) <= self.max_chars_per_line:
            return [text]

        return self._find_best_segmentation(text)

    def _find_best_segmentation(self, text):
        words = text.split()

        if not words:
            return []

        minimum_chunks = max(1, math.ceil(len(text) / self.max_chars_per_line))

        maximum_chunks = min(len(words), minimum_chunks + 2)

        best_chunks = None
        best_score = float("inf")

        for chunk_count in range(minimum_chunks, maximum_chunks + 1):
            result = self._optimize_for_chunk_count(
                words=words, chunk_count=chunk_count
            )

            if result is None:
                continue

            score, chunks = result

            # Se favorece usar el menor número posible de bloques,
            # salvo que añadir uno mejore claramente la lectura.
            extra_chunks = chunk_count - minimum_chunks
            score += extra_chunks * 8

            if score < best_score:
                best_score = score
                best_chunks = chunks

        if best_chunks:
            return best_chunks

        return self._fallback_split(words)

    def _optimize_for_chunk_count(self, words, chunk_count):
        total_characters = len(" ".join(words))

        target_length = total_characters / chunk_count
        number_cut = number_cuts(words, self.max_chars_per_line)

        @lru_cache(maxsize=None)
        def solve(start_index, remaining_chunks):
            remaining_words = len(words) - start_index

            if remaining_words < remaining_chunks:
                return None

            if remaining_chunks == 1:
                final_chunk = " ".join(words[start_index:])

                if not final_chunk or len(final_chunk) > self.max_chars_per_line:
                    return None

                score = self._score_chunk(
                    chunk=final_chunk,
                    next_chunk=None,
                    target_length=target_length,
                    is_last=True,
                )

                return score, [final_chunk]

            best_result = None
            best_score = float("inf")

            maximum_end = len(words) - remaining_chunks + 1

            for end_index in range(start_index + 1, maximum_end + 1):
                chunk = " ".join(words[start_index:end_index])

                if len(chunk) > self.max_chars_per_line:
                    break

                next_word = words[end_index]

                following_result = solve(end_index, remaining_chunks - 1)

                if following_result is None:
                    continue

                following_score, following_chunks = following_result

                next_chunk_preview = next_word

                local_score = self._score_chunk(
                    chunk=chunk,
                    next_chunk=next_chunk_preview,
                    target_length=target_length,
                    is_last=False,
                )

                if end_index in number_cut:
                    local_score += number_word_settings().subtitle_split_penalty

                total_score = local_score + following_score

                if total_score < best_score:
                    best_score = total_score
                    best_result = (total_score, [chunk] + following_chunks)

            return best_result

        return solve(0, chunk_count)

    def _score_chunk(self, chunk, next_chunk, target_length, is_last):
        words = chunk.split()

        if not words:
            return float("inf")

        chunk_length = len(chunk)

        # Equilibrio general respecto a la longitud ideal.
        difference = abs(chunk_length - target_length)

        score = difference * 1.15

        score += (difference * difference / max(1, target_length)) * 0.65

        minimum_desirable_length = max(12, int(self.max_chars_per_line * 0.38))

        # Penalización fuerte para líneas excesivamente cortas.
        if chunk_length < minimum_desirable_length:
            score += (minimum_desirable_length - chunk_length) * 2.2

        if len(words) == 1:
            score += 45

        if len(words) == 2:
            score += 10

        if not is_last:
            score += self._score_boundary(chunk=chunk, next_chunk=next_chunk)

        return score

    def _score_boundary(self, chunk, next_chunk):
        score = 0

        stripped_chunk = chunk.strip()

        normalized_chunk = stripped_chunk.lower().rstrip("¿¡.,;:!?")

        last_word = stripped_chunk.split()[-1].lower().strip("¿¡.,;:!?")

        next_word = ""

        if next_chunk:
            next_word = next_chunk.split()[0].lower().strip("¿¡.,;:!?")

        # Prioridad de los cortes naturales.
        if re.search(r"[.!?]$", stripped_chunk):
            score -= 22

        elif re.search(r"[;:]$", stripped_chunk):
            score -= 16

        elif re.search(r",$", stripped_chunk):
            score -= 13

        # No se castigan expresiones naturales como:
        # "a la", "de la", "en el", "para los"...
        if any(normalized_chunk.endswith(ending) for ending in self.NATURAL_ENDINGS):
            score -= 3

        elif last_word in self.WEAK_ENDS:
            score += 13

        # Empezar con artículo o preposición no es incorrecto,
        # pero se penaliza ligeramente cuando existe otra opción.
        if next_word in self.WEAK_STARTS:
            score += 4

        # Se penalizan cortes que separen negaciones.
        if last_word in {"no", "ni", "nunca", "jamás"}:
            score += 18

        # Se penalizan cortes justo después de auxiliares
        # o verbos copulativos frecuentes.
        if last_word in {
            "es",
            "son",
            "era",
            "eran",
            "está",
            "están",
            "fue",
            "fueron",
            "ha",
            "han",
            "he",
            "hemos",
            "puede",
            "pueden",
            "debe",
            "deben",
        }:
            score += 12

        return score

    def _fallback_split(self, words):
        chunks = []
        current = ""

        for word in words:
            candidate = f"{current} {word}".strip()

            if len(candidate) <= self.max_chars_per_line:
                current = candidate
            else:
                if current:
                    chunks.append(current)

                current = word

        if current:
            chunks.append(current)

        return chunks

    def _avoid_orphan_words(self, chunks):
        if len(chunks) <= 1:
            return chunks

        fixed = chunks.copy()

        if len(fixed[-1].split()) != 1:
            return fixed

        orphan = fixed[-1]
        previous = fixed[-2]

        candidate = f"{previous} {orphan}".strip()

        if len(candidate) <= self.max_chars_per_line:
            fixed[-2] = candidate
            fixed.pop()

        return fixed

    def _distribute_time_by_text_length(self, start_ms, end_ms, chunks):
        duration_ms = end_ms - start_ms

        if not chunks:
            return []

        if len(chunks) == 1:
            return [(start_ms, end_ms)]

        weights = [max(1, len(chunk)) for chunk in chunks]

        total_weight = sum(weights)

        min_ms = int(self.min_duration * 1000)

        max_ms = int(self.max_duration * 1000)

        durations = []

        for weight in weights:
            chunk_duration = int(duration_ms * (weight / total_weight))

            chunk_duration = max(min_ms, chunk_duration)

            chunk_duration = min(max_ms, chunk_duration)

            durations.append(chunk_duration)

        total_duration = sum(durations)

        if total_duration != duration_ms:
            factor = duration_ms / total_duration

            durations = [int(duration * factor) for duration in durations]

        diff = duration_ms - sum(durations)

        if durations:
            durations[-1] += diff

        ranges = []
        current_start = start_ms

        for duration in durations:
            current_end = current_start + duration

            if current_end > end_ms:
                current_end = end_ms

            ranges.append((current_start, current_end))

            current_start = current_end

        if ranges:
            ranges[-1] = (ranges[-1][0], end_ms)

        return ranges

    def _parse_block(self, block):
        lines = block.strip().splitlines()

        if len(lines) < 3:
            return None

        timestamp = lines[1].strip()

        text = self._clean_text(" ".join(lines[2:]))

        match = re.match(
            r"(\d{2}:\d{2}:\d{2},\d{3})"
            r"\s*-->\s*"
            r"(\d{2}:\d{2}:\d{2},\d{3})",
            timestamp,
        )

        if not match:
            return None

        start_ms = self._time_to_ms(match.group(1))

        end_ms = self._time_to_ms(match.group(2))

        return (start_ms, end_ms, text)

    def _clean_text(self, text):
        return " ".join(text.split()).strip()

    def _time_to_ms(self, time_text):
        hours, minutes, rest = time_text.split(":")

        seconds, milliseconds = rest.split(",")

        return (
            int(hours) * 3600000
            + int(minutes) * 60000
            + int(seconds) * 1000
            + int(milliseconds)
        )

    def _ms_to_time(self, total_ms):
        total_ms = max(0, int(total_ms))

        hours = total_ms // 3600000
        total_ms %= 3600000

        minutes = total_ms // 60000
        total_ms %= 60000

        seconds = total_ms // 1000
        milliseconds = total_ms % 1000

        return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"

    def _seconds_to_time(self, seconds):
        return self._ms_to_time(round(float(seconds) * 1000))
