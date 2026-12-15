import re

from app.modules.subtitles.modes.base import BaseSubtitleModel
from app.modules.subtitles.modes.letter_timing import distribute_by_letters
from app.modules.subtitles.policies.micro_cues import MicroCuePolicy
from app.modules.subtitles.policies.punctuation import PunctuationPolicy
from app.modules.subtitles.policies.word_display import MinWordDisplay
from app.shared.config_contract import (
    require_bool,
    require_float,
    require_mapping,
    require_text,
)


class WordByWordModel(BaseSubtitleModel):

    def __init__(self, config):
        self.min_duration = require_float(
            config,
            "min_duration",
            "cue_policy.min_duration"
        )
        self.max_duration = require_float(
            config,
            "max_duration",
            "cue_policy.max_duration"
        )
        self.punctuation = PunctuationPolicy(config)
        self.significant_gap_threshold = require_float(
            config,
            "significant_gap_threshold",
            "cue_policy.significant_gap_threshold"
        )
        self.render_fps = require_float(
            config,
            "render_fps",
            "cue_policy.render_fps"
        )
        micro_cues = require_mapping(
            config,
            "micro_cues",
            "cue_policy.micro_cues"
        )
        self.micro_cues = {
            "enabled": require_bool(
                micro_cues,
                "enabled",
                "cue_policy.micro_cues.enabled"
            ),
            "min_frames": require_float(
                micro_cues,
                "min_frames",
                "cue_policy.micro_cues.min_frames"
            ),
            "min_display_seconds": require_float(
                micro_cues,
                "min_display_seconds",
                "cue_policy.micro_cues.min_display_seconds"
            ),
            "merge_preference": require_text(
                micro_cues,
                "merge_preference",
                "cue_policy.micro_cues.merge_preference"
            ),
        }

        if self.min_duration <= 0 or self.max_duration <= 0:
            raise ValueError(
                "Las duraciones de cue_policy deben ser "
                "superiores a cero."
            )
        if self.max_duration < self.min_duration:
            raise ValueError(
                "cue_policy.max_duration no puede ser menor "
                "que cue_policy.min_duration."
            )
        if self.significant_gap_threshold <= 0:
            raise ValueError(
                "cue_policy.significant_gap_threshold debe ser "
                "superior a cero."
            )
        if self.render_fps <= 0:
            raise ValueError(
                "cue_policy.render_fps debe ser superior a cero."
            )
        self.min_word_display = MinWordDisplay.from_cue_policy(config)
        self.last_micro_cue_stats = None

    def optimize(self, blocks, timing=None):
        if timing is not None and timing.is_usable():
            return self._optimize_with_timing(
                timing
            )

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

            words = self._split_words(text)

            if not words:
                continue

            time_ranges = self._distribute_time(
                start_ms=start_ms,
                end_ms=end_ms,
                words=words
            )

            for word, (word_start, word_end) in zip(words, time_ranges):
                optimized_blocks.append(
                    f"{new_index}\n"
                    f"{self._ms_to_time(word_start)} --> {self._ms_to_time(word_end)}\n"
                    f"{word}"
                )

                new_index += 1

        return optimized_blocks

    def _optimize_with_timing(self, timing):
        if self.min_word_display is not None:
            return self._optimize_with_min_display(timing)

        optimized_blocks = []
        new_index = 1
        policy = self._micro_cue_policy()
        result = policy.apply(
            timing.words,
            formatter=self._format_word
        )
        self.last_micro_cue_stats = result.stats

        for cue in result.cues:
            optimized_blocks.append(
                f"{new_index}\n"
                f"{self._seconds_to_time(cue.start)} --> "
                f"{self._seconds_to_time(cue.end)}\n"
                f"{cue.text}"
            )

            new_index += 1

        return optimized_blocks

    def _optimize_with_min_display(self, timing):
        """No word shorter than ``min_word_display`` (SUB-T2); it also covers
        what ``micro_cues`` does, so that policy is not applied."""
        words = tuple(word for word in timing.words if self._format_word(word.text))
        return [
            f"{index}\n"
            f"{self._seconds_to_time(start)} --> {self._seconds_to_time(end)}\n"
            f"{' '.join(self._format_word(word.text) for word in shown)}"
            for index, (start, end, shown) in enumerate(
                self.min_word_display.cues(words), start=1
            )
        ]

    def _micro_cue_policy(self):
        return MicroCuePolicy(
            enabled=self.micro_cues["enabled"],
            fps=self.render_fps,
            min_frames=self.micro_cues["min_frames"],
            min_display_seconds=self.micro_cues[
                "min_display_seconds"
            ],
            significant_gap_threshold=self.significant_gap_threshold,
            merge_preference=self.micro_cues["merge_preference"]
        )

    def _split_words(self, text):
        text = self._clean_text(text)

        text = self.punctuation.apply(text)

        words = text.split()

        return words

    def _format_word(self, text):
        text = self._clean_text(
            text
        )

        text = self.punctuation.apply(text)

        return text


    def _distribute_time(self, start_ms, end_ms, words):
        # No time per word: the block's time is shared by letters (estimate).
        return list(distribute_by_letters(start_ms, end_ms, words))

    def _parse_block(self, block):
        lines = block.strip().splitlines()

        if len(lines) < 3:
            return None

        timestamp = lines[1].strip()
        text = self._clean_text(" ".join(lines[2:]))

        match = re.match(
            r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})",
            timestamp
        )

        if not match:
            return None

        start_ms = self._time_to_ms(match.group(1))
        end_ms = self._time_to_ms(match.group(2))

        return start_ms, end_ms, text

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
        return self._ms_to_time(
            round(
                float(seconds)
                * 1000
            )
        )
