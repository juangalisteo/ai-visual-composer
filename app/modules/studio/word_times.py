"""The time of each word, saved beside a Whisper SRT for SRT + VIDEO (J3b).

When Whisper transcribes (SOLO VIDEO and EXPORTAR SRT · TRANSCRIBIR), the
time of every word it heard is saved beside each SRT it makes, in
``<SRT name without .srt><suffix>`` (``word_times.file_suffix`` of
``config/studio.json``). SRT + VIDEO paints its SRT as it is (AGENTS.md §8):
with that file beside it, the word that sounds, in the profiles that show it
(such as a highlighted word), lights up with those times. The text and the
times of each SRT line never change. A line whose words are no longer the
file's ones (the owner corrected the SRT) keeps the split by letters of
before, and a short warning says how many. Without the file, nothing
changes.
"""

import json
from dataclasses import replace
from pathlib import Path

from app.modules.studio.studio_settings import word_times_file_suffix
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.shared.progress_logger import ProgressLogger


class StudioWordTimes:

    def __init__(self, file_suffix=None, ass_builder=None, writer=None):
        self._file_suffix = file_suffix
        self.ass_builder = ass_builder or AssSubtitleBuilder()
        self.writer = writer if writer is not None else ProgressLogger.warning

    @property
    def file_suffix(self):
        if self._file_suffix is None:
            self._file_suffix = word_times_file_suffix()
        return self._file_suffix

    def path_for(self, subtitle_path):
        subtitle_path = Path(subtitle_path)
        return subtitle_path.with_name(f"{subtitle_path.stem}{self.file_suffix}")

    def save(self, timing, subtitle_path):
        """Write the words of ``timing`` beside ``subtitle_path``.

        Without usable word times nothing is written and None is returned.
        """
        if timing is None or not timing.is_usable():
            return None
        target = self.path_for(subtitle_path)
        document = {
            "source": timing.source,
            "words": [
                {
                    "text": word.text,
                    "start": round(word.start, 3),
                    "end": round(word.end, 3),
                }
                for word in timing.words
            ],
        }
        temporary = target.with_name(f"{target.name}.tmp")
        temporary.write_text(
            json.dumps(document, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        temporary.replace(target)
        return target

    def load(self, subtitle_path):
        """The word times saved beside ``subtitle_path``, or None.

        None when there is no file; also, with a warning, when it cannot be
        read: then every line keeps the split by letters.
        """
        path = self.path_for(subtitle_path)
        if not path.is_file():
            return None
        try:
            return self._timing(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, KeyError):
            self.writer(
                f"No se pudo leer «{path.name}»: la palabra que suena se "
                "reparte por letras en todas las líneas."
            )
            return None

    def for_srt_video(self, source_subtitle_path, painted_subtitle_path, subtitle_profile):
        """Word times for painting an SRT + VIDEO, or None.

        Only for profiles that light up the word that sounds; the warning
        counts the lines of the painted SRT that keep the split by letters.
        """
        if not self.path_for(source_subtitle_path).is_file():
            return None
        style = SubtitleConfigLoader().load_render_style(subtitle_profile.render_style)
        effect = style.word_effect
        if (
            not style.dynamic
            or effect is None
            or effect.name not in SubtitleConfigLoader.IN_SENTENCE_WORD_EFFECTS
        ):
            return None
        timing = self.load(source_subtitle_path)
        if timing is None:
            return None
        unmatched = self.ass_builder.cues_without_word_times(
            painted_subtitle_path, timing
        )
        if unmatched:
            name = self.path_for(source_subtitle_path).name
            lines = "1 línea del SRT no coincide" if unmatched == 1 else (
                f"{unmatched} líneas del SRT no coinciden"
            )
            where = "en ella" if unmatched == 1 else "en ellas"
            self.writer(
                f"{lines} con «{name}»: {where} la palabra que suena se "
                "reparte por letras."
            )
        return timing

    @staticmethod
    def _timing(document):
        if not isinstance(document, dict) or not isinstance(document.get("words"), list):
            raise ValueError("Archivo de palabras sin lista «words».")
        words = tuple(
            WordTiming(
                text=word["text"],
                start=word["start"],
                end=word["end"],
                source="whisper",
            )
            for word in document["words"]
        )
        if not words:
            raise ValueError("Archivo de palabras vacío.")
        # Checked as Whisper wrote them (SpeechSegment), then given time.
        SpeechSegment(start=words[0].start, end=words[-1].end, words=words)
        words = _with_time_for_untimed_words(words)
        return SubtitleTiming(
            source="whisper",
            segments=(
                SpeechSegment(
                    start=words[0].start,
                    end=words[-1].end,
                    words=words,
                ),
            ),
            duration=words[-1].end,
            reliability="secondary",
        )


# How long a word Whisper gave no time gets when the next one starts at the
# same instant: too short to be lit; the next word lights up at its time.
_UNTIMED_WORD_SECONDS = 0.001


def _with_time_for_untimed_words(words):
    """Give a time to the words Whisper wrote with ``start == end``.

    Without it the line they are in could not use the file and would go
    back to the split by letters (``AssSubtitleBuilder._words_for_cue``
    leaves such words out). The word gets the gap up to the next word; if
    the next one starts at the same instant, 1 ms, and the next one starts
    1 ms later. The words keep their order and never overlap.
    """
    timed = []
    for index, word in enumerate(words):
        start = max(word.start, timed[-1].end) if timed else word.start
        end = max(word.end, start)
        if end <= start:
            following = words[index + 1].start if index + 1 < len(words) else None
            end = (
                following
                if following is not None and following > start
                else start + _UNTIMED_WORD_SECONDS
            )
        timed.append(replace(word, start=start, end=end))
    return tuple(timed)
