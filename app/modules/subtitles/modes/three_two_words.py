from dataclasses import dataclass
import re

from app.modules.subtitles.modes.base import BaseSubtitleModel
from app.modules.subtitles.policies.punctuation import PunctuationPolicy
from app.modules.subtitles.policies.short_words import short_word_settings
from app.modules.subtitles.policies.timing import (
    stretch_zero_duration_cues,
    text_joiner,
)
from app.shared.config_contract import require_float, require_int
from app.shared.number_words import number_groups


@dataclass(frozen=True)
class _WholeNumber:
    """A number of several words, which the groups take as one (NUM1)."""

    words: tuple

    @property
    def text(self):
        return " ".join(ThreeTwoWordsModel._word_text(word) for word in self.words)


class ThreeTwoWordsModel(BaseSubtitleModel):
    """Build one-line cues with a 3/2 rhythm or fixed word chunks.

    SUB-T: a short word (``config/three_two_words.json``, such as «y»
    or «de») never goes alone nor closes a group: it goes with the word
    after it, even if the group passes ``max_chars_per_line`` by up to
    ``extra_chars``. When not even that fits, the short word moves to the
    next group; a group of short words only takes the next word anyway, and
    the group is noted in ``short_word_overflows``. A last group of one word
    joins the one before when both fit in the limit plus ``extra_chars``.
    With word times, ``min_duration`` never moves a group: groups keep the
    times of their words.

    SUB-T2: no group holds more than ``max_group_words`` words: a longer one
    is cut where no short word is left alone nor closing a group (the ones in
    ``can_close_group``, such as «que», may close it), four words in 2 + 2.
    SUB-T2b: without such a cut, four words go in 3 + 1 if the last one is
    not short («y sin una / iniciación»); only then may any short word close
    the piece of three. If that one is short too, the group stays as it is.

    NUM1: a number in words («dos mil veintisiete») counts as one word, here
    and in the fixed chunks, if it fits in ``max_chars_per_line`` plus
    ``extra_chars``: it is never cut between two groups.
    """

    _PATTERN = (3, 2)

    # Punctuation that forces a visual cue boundary.
    # The boundary is detected on the original word, before PunctuationPolicy
    # removes or preserves the sign for rendering.
    _BOUNDARY_MARKS = ".,;:!?…"
    _CLOSING_WRAPPERS = "\"'”’»)]}"

    # Characters stripped only for detecting words that end in "-mente".
    # This does not modify the rendered subtitle text.
    _ADVERB_SUFFIX_TRAILING_CHARS = ".,;:!?…¿¡-—\"'“”‘’«»()[]{}"

    def __init__(self, config, short_words=None):
        self.punctuation = PunctuationPolicy(config)
        self._short_words = short_words
        # Groups that had to pass the limit plus extra_chars (SUB-T).
        self.short_word_overflows = []

        self.max_chars_per_line = require_int(
            config,
            "max_chars_per_line",
            "cue_policy.max_chars_per_line",
        )
        self.min_duration = require_float(
            config,
            "min_duration",
            "cue_policy.min_duration",
        )
        self.max_duration = require_float(
            config,
            "max_duration",
            "cue_policy.max_duration",
        )
        self.significant_gap_threshold = require_float(
            config,
            "significant_gap_threshold",
            "cue_policy.significant_gap_threshold",
        )
        self.fixed_chunk_size = (
            require_int(
                config,
                "fixed_chunk_size",
                "cue_policy.fixed_chunk_size",
            )
            if "fixed_chunk_size" in config
            else None
        )

        if self.max_chars_per_line <= 0:
            raise ValueError("cue_policy.max_chars_per_line debe ser superior a cero.")
        if self.min_duration <= 0 or self.max_duration <= 0:
            raise ValueError(
                "Las duraciones de cue_policy deben ser superiores a cero."
            )
        if self.max_duration < self.min_duration:
            raise ValueError(
                "cue_policy.max_duration no puede ser menor que "
                "cue_policy.min_duration."
            )
        if self.significant_gap_threshold <= 0:
            raise ValueError(
                "cue_policy.significant_gap_threshold debe ser superior a cero."
            )
        if self.fixed_chunk_size is not None and self.fixed_chunk_size <= 0:
            raise ValueError("cue_policy.fixed_chunk_size debe ser superior a cero.")

    @property
    def short_words(self):
        if self._short_words is None:
            self._short_words = short_word_settings()
        return self._short_words

    def optimize(self, blocks, timing=None):
        self.short_word_overflows = []
        if timing is not None and timing.is_usable():
            return self._optimize_with_timing(timing)

        return self._optimize_without_timing(blocks)

    def _optimize_with_timing(self, timing):
        groups = [
            cue_words
            for segment_words in self._segments_without_short_ends(timing.segments)
            for word_group in self._split_words_by_gap(segment_words)
            for cue_words in self._partition_words(word_group)
        ]
        groups = self._join_unreadable_groups(groups)
        timed_cues = [
            (start, end, cue_words, self._format_words(cue_words))
            for cue_words, (start, end) in zip(groups, self._readable_times(groups))
        ]

        return [
            self._format_block(
                index=index,
                start=self._seconds_to_time(start),
                end=self._seconds_to_time(end),
                text=text,
            )
            for index, (start, end, text) in enumerate(
                stretch_zero_duration_cues(
                    timed_cues,
                    self.significant_gap_threshold,
                    # Joined words go in front on a single line.
                    text_joiner(self._format_line_words),
                ),
                start=1,
            )
        ]

    def _optimize_without_timing(self, blocks):
        optimized = []
        index = 1

        for block in blocks:
            parsed = self._parse_block(block)
            if parsed is None:
                continue

            start_ms, end_ms, words = parsed
            chunks = self._partition_words(words)
            time_ranges = self._distribute_time_by_text_length(
                start_ms,
                end_ms,
                chunks,
            )

            for chunk, (chunk_start, chunk_end) in zip(chunks, time_ranges):
                optimized.append(
                    self._format_block(
                        index=index,
                        start=self._ms_to_time(chunk_start),
                        end=self._ms_to_time(chunk_end),
                        text=self._format_words(chunk),
                    )
                )
                index += 1

        return optimized

    def _partition_words(self, words):
        """
        Partition words while preserving two hard linguistic boundaries:

        1. A word ending in punctuation closes the current cue. The following
           word must start a new cue.
        2. Any word ending in "-mente" is always rendered as a cue by itself
           (with the short words right before it, which never go alone).

        These rules are evaluated on the original word text, before
        PunctuationPolicy changes the visible punctuation.
        """
        words = self._with_whole_numbers(words)
        if not words:
            return []

        chunks = []
        regular_group = []

        for word in words:
            if self._ends_with_adverb_suffix(word):
                # Short words before it go with it, never alone (SUB-T).
                leading = []
                while regular_group and self._is_short(regular_group[-1]):
                    leading.insert(0, regular_group.pop())
                if regular_group:
                    chunks.extend(self._partition_regular_group(tuple(regular_group)))
                    regular_group = []

                chunks.extend(self._cut_long_group((*leading, word)))
                continue

            regular_group.append(word)

            if self._ends_with_boundary_punctuation(word):
                chunks.extend(self._partition_regular_group(tuple(regular_group)))
                regular_group = []

        if regular_group:
            chunks.extend(self._partition_regular_group(tuple(regular_group)))

        return [self._without_whole_numbers(chunk) for chunk in chunks]

    def _with_whole_numbers(self, words):
        limit = self.max_chars_per_line + self.short_words.extra_chars
        return tuple(
            group[0] if len(group) == 1 else _WholeNumber(group)
            for group in number_groups(words, limit)
        )

    @staticmethod
    def _without_whole_numbers(chunk):
        return tuple(
            word
            for item in chunk
            for word in (item.words if isinstance(item, _WholeNumber) else (item,))
        )

    def _partition_regular_group(self, words):
        """
        Apply either a fixed configured chunk size or the original 3/2 pattern,
        always honoring the max-char limit inside one regular linguistic group.

        Hard boundaries are resolved before entering this method, so orphan
        correction can never merge across punctuation or an isolated -mente
        word.
        """
        words = tuple(words)
        if not words:
            return []

        chunks = []
        cursor = 0
        pattern_index = 0

        while cursor < len(words):
            target_size = (
                self.fixed_chunk_size
                if self.fixed_chunk_size is not None
                else self._PATTERN[pattern_index % len(self._PATTERN)]
            )
            chunk = []

            for word in words[cursor : cursor + target_size]:
                candidate = " ".join([self._word_text(item) for item in (*chunk, word)])
                if len(candidate) > self.max_chars_per_line:
                    break

                chunk.append(word)

            if not chunk:
                # A word longer than the limit goes alone in its cue.
                chunk.append(words[cursor])

            chunk = self._keep_short_words_with_next(words, cursor, chunk)
            chunks.append(tuple(chunk))
            cursor += len(chunk)
            pattern_index += 1

        if self.fixed_chunk_size is None:
            chunks = self._avoid_final_orphan(chunks)
        return [piece for chunk in chunks for piece in self._cut_long_group(chunk)]

    def _cut_long_group(self, words):
        """``words`` in groups of at most ``max_group_words``, if the cuts
        allowed (see the class) are enough; otherwise the least long groups."""
        maximum = self.short_words.max_group_words
        total = len(words)
        if total <= maximum:
            return [words]
        short = [self._is_short(word) for word in words]
        # forced[i]: the cut before words[i] leaves in front a short word that
        # may not close a group: only valid after a full group and before a
        # normal word alone.
        forced = [False] * (total + 1)
        for cut in range(1, total):
            forced[cut] = not self.short_words.can_close(
                self._word_text(words[cut - 1])
            )
        # best[i]: (words over the maximum, forced cuts, words alone, groups,
        # groups closed by a short word that may), cut points.
        best = [None] * (total + 1)
        best[0] = ((0, 0, 0, 0, 0), ())
        for end in range(1, total + 1):
            for start in range(end):
                size = end - start
                if (
                    best[start] is None
                    or (forced[end] and size != maximum)
                    or (forced[start] and size != 1)
                    or (size == 1 and short[start])
                    # Four words go in 3 + 1, never in 1 + 3.
                    or (size == 1 and total == maximum + 1 and end < total)
                ):
                    continue
                cost, cuts = best[start]
                candidate = (
                    (
                        cost[0] + max(0, size - maximum),
                        cost[1] + forced[end],
                        cost[2] + (size == 1),
                        cost[3] + 1,
                        cost[4] + (end < total and short[end - 1] and not forced[end]),
                    ),
                    (*cuts, end),
                )
                if best[end] is None or candidate < best[end]:
                    best[end] = candidate
        cuts = best[total][1]
        return [words[start:end] for start, end in zip((0, *cuts), cuts)]

    def _ends_with_adverb_suffix(self, word):
        text = self._word_text(word).strip().lower()

        if not text:
            return False

        normalized = text.rstrip(self._ADVERB_SUFFIX_TRAILING_CHARS)

        return normalized.endswith("mente")

    def _ends_with_boundary_punctuation(self, word):
        text = self._word_text(word).strip()

        if not text:
            return False

        # Allow punctuation followed by closing quotes/brackets, e.g.
        # `conciencia."` or `correcto?)`.
        while text and text[-1] in self._CLOSING_WRAPPERS:
            text = text[:-1].rstrip()

        if not text:
            return False

        return text[-1] in self._BOUNDARY_MARKS

    def _keep_short_words_with_next(self, words, cursor, chunk):
        """``chunk`` grown or shrunk so it does not end in a short word."""
        chunk = list(chunk)
        limit = self.max_chars_per_line + self.short_words.extra_chars
        while self._is_short(chunk[-1]) and cursor + len(chunk) < len(words):
            candidate = [*chunk, words[cursor + len(chunk)]]
            if self._fits(candidate, limit):
                chunk = candidate
                continue
            kept = list(chunk)
            while kept and self._is_short(kept[-1]):
                kept.pop()
            if kept:
                # The short words start the next group, with their word.
                return kept
            self.short_word_overflows.append(self._format_line_words(candidate))
            chunk = candidate
        return chunk

    def _segments_without_short_ends(self, segments):
        """The words of each segment; one that ends in a short word goes on
        with the next segment, so the short word keeps its word."""
        pending = ()
        for segment in segments:
            words = pending + tuple(segment.words)
            if words and self._is_short(words[-1]):
                pending = words
                continue
            pending = ()
            if words:
                yield words
        if pending:
            yield pending

    def _is_short(self, word):
        return self.short_words.is_short(self._word_text(word))

    def _join_unreadable_groups(self, groups):
        """Timed groups shorter than ``min_group_seconds`` joined to a neighbour.

        Such a group (a word Whisper placed far from its voice, moved next to
        it) flashes too fast to be read. It joins the next group, or the one
        before when it closes a sentence, if they follow each other (a gap
        under ``significant_gap_threshold``), no sentence ends between them,
        neither holds a word in -mente and together they fit in
        ``max_chars_per_line`` plus ``extra_chars`` and in
        ``max_group_words``. Groups of no length (words
        of 0 s) join the same way (PN3); the ones that cannot join get their
        time in ``_readable_times``.
        """
        groups = list(groups)
        if self.fixed_chunk_size is not None:
            # Fixed chunks keep their size, as with the final orphan.
            return groups
        minimum = self.short_words.min_group_seconds
        limit = self.max_chars_per_line + self.short_words.extra_chars
        index = 0
        while index < len(groups):
            group = groups[index]
            if not group[-1].end - group[0].start < minimum:
                index += 1
                continue
            following = groups[index + 1] if index + 1 < len(groups) else None
            previous = groups[index - 1] if index > 0 else None
            if following is not None and self._joinable(group, following, limit):
                groups[index : index + 2] = [group + following]
            elif previous is not None and self._joinable(previous, group, limit):
                groups[index - 1 : index + 1] = [previous + group]
                index -= 1
            else:
                index += 1
        return groups

    def _readable_times(self, groups):
        """``(start, end)`` of each group, none shorter than ``min_group_seconds``.

        A group still shorter after ``_join_unreadable_groups`` (it could not
        join: together they do not fit, or a sentence ends) lasts the minimum
        (PN3): it first takes the silence after it, then the time the next
        group has over the minimum, then the silence before it and then the
        time the group before has over the minimum. Groups never overlap.
        A group of no length is left to ``stretch_zero_duration_cues`` when
        that already shows it long enough (silence after it of at least the
        minimum) or joins it to the next group (no silence after it).
        Fixed chunks keep the times of their words.
        """
        times = [[group[0].start, group[-1].end] for group in groups]
        if self.fixed_chunk_size is not None:
            return [tuple(item) for item in times]
        minimum = self.short_words.min_group_seconds
        stretched_enough = self.significant_gap_threshold >= minimum
        for index, current in enumerate(times):
            missing = minimum - (current[1] - current[0])
            if missing <= 0:
                continue
            following = times[index + 1] if index + 1 < len(times) else None
            previous = times[index - 1] if index > 0 else None
            if current[1] <= current[0]:
                silence = following[0] - current[1] if following is not None else None
                if (silence is not None and silence <= 0) or (
                    stretched_enough and (silence is None or silence >= minimum)
                ):
                    continue
            if following is None:
                # The last group: nothing after it to overlap.
                current[1] += missing
                continue
            taken = min(missing, max(0.0, following[0] - current[1]))
            current[1] += taken
            missing -= taken
            taken = min(missing, max(0.0, following[1] - following[0] - minimum))
            current[1] += taken
            following[0] += taken
            missing -= taken
            earliest = previous[1] if previous is not None else 0.0
            taken = min(missing, max(0.0, current[0] - earliest))
            current[0] -= taken
            missing -= taken
            if previous is not None:
                taken = min(missing, max(0.0, previous[1] - previous[0] - minimum))
                current[0] -= taken
                previous[1] -= taken
        return [(round(start, 6), round(end, 6)) for start, end in times]

    def _joinable(self, first, second, limit):
        return (
            second[0].start - first[-1].end < self.significant_gap_threshold
            and not self._ends_with_boundary_punctuation(first[-1])
            and not any(
                self._ends_with_adverb_suffix(word) for word in (*first, *second)
            )
            and len(first) + len(second) <= self.short_words.max_group_words
            and self._fits(first + second, limit)
        )

    def _avoid_final_orphan(self, chunks):
        if len(chunks) < 2 or len(chunks[-1]) != 1:
            return chunks

        result = list(chunks)
        previous = result[-2]
        orphan = result[-1]

        combined = previous + orphan
        if self._fits(
            combined,
            self.max_chars_per_line + self.short_words.extra_chars,
        ):
            result[-2] = combined
            result.pop()
            return result

        # The last word of the group before goes with the orphan, with the
        # short words right before it (SUB-T), which may pass the limit by
        # extra_chars as everywhere.
        size = 1
        while size < len(previous) and self._is_short(previous[-size - 1]):
            size += 1
        if size < len(previous):
            moved = previous[-size:]
            candidate_previous = previous[:-size]
            candidate_last = moved + orphan
            last_limit = (
                self.max_chars_per_line + self.short_words.extra_chars
                if size > 1
                else self.max_chars_per_line
            )

            if (
                self._fits(candidate_previous)
                and self._fits(candidate_last, last_limit)
                and not self._is_short(candidate_previous[-1])
            ):
                result[-2] = candidate_previous
                result[-1] = candidate_last

        return result

    def _split_words_by_gap(self, words):
        groups = []
        current = []

        for word in words:
            if (
                current
                and word.start - current[-1].end >= self.significant_gap_threshold
                # A short word stays with the word after it (SUB-T).
                and not self._is_short(current[-1])
            ):
                groups.append(tuple(current))
                current = []

            current.append(word)

        if current:
            groups.append(tuple(current))

        return groups

    def _distribute_time_by_text_length(
        self,
        start_ms,
        end_ms,
        chunks,
    ):
        if not chunks:
            return []

        if len(chunks) == 1:
            return [(start_ms, end_ms)]

        duration_ms = end_ms - start_ms

        weights = [
            max(
                1,
                len(" ".join(self._word_text(word) for word in chunk)),
            )
            for chunk in chunks
        ]

        total_weight = sum(weights)

        min_ms = int(self.min_duration * 1000)
        max_ms = int(self.max_duration * 1000)

        durations = [
            min(
                max_ms,
                max(
                    min_ms,
                    int(duration_ms * weight / total_weight),
                ),
            )
            for weight in weights
        ]

        total_duration = sum(durations)

        if total_duration:
            durations = [
                int(value * duration_ms / total_duration) for value in durations
            ]

        durations[-1] += duration_ms - sum(durations)

        ranges = []
        current_start = start_ms

        for duration in durations:
            current_end = min(
                end_ms,
                current_start + duration,
            )
            ranges.append(
                (
                    current_start,
                    current_end,
                )
            )
            current_start = current_end

        ranges[-1] = (
            ranges[-1][0],
            end_ms,
        )

        return ranges

    def _parse_block(self, block):
        lines = str(block).strip().splitlines()

        if len(lines) < 3:
            return None

        match = re.match(
            r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*"
            r"(\d{2}:\d{2}:\d{2},\d{3})",
            lines[1].strip(),
        )

        if not match:
            return None

        start_ms = self._time_to_ms(match.group(1))
        end_ms = self._time_to_ms(match.group(2))

        if end_ms <= start_ms:
            return None

        words = tuple(" ".join(lines[2:]).split())

        if not words:
            return None

        return start_ms, end_ms, words

    def _fits(self, words, limit=None):
        text = " ".join(self._word_text(word) for word in words)

        return len(text) <= (self.max_chars_per_line if limit is None else limit)

    def _format_words(self, words):
        return self._format_line_words(words)

    def _format_line_words(self, words):
        text = " ".join(self._word_text(word) for word in words)

        return self.punctuation.apply(text)

    @staticmethod
    def _word_text(word):
        return word.text if hasattr(word, "text") else str(word)

    @staticmethod
    def _format_block(
        index,
        start,
        end,
        text,
    ):
        return f"{index}\n{start} --> {end}\n{text}"

    @staticmethod
    def _time_to_ms(value):
        hours, minutes, rest = value.split(":")
        seconds, milliseconds = rest.split(",")

        return (
            int(hours) * 3_600_000
            + int(minutes) * 60_000
            + int(seconds) * 1_000
            + int(milliseconds)
        )

    @staticmethod
    def _ms_to_time(total_ms):
        total_ms = max(
            0,
            int(total_ms),
        )

        hours, total_ms = divmod(
            total_ms,
            3_600_000,
        )
        minutes, total_ms = divmod(
            total_ms,
            60_000,
        )
        seconds, milliseconds = divmod(
            total_ms,
            1_000,
        )

        return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"

    def _seconds_to_time(self, seconds):
        return self._ms_to_time(round(float(seconds) * 1_000))
