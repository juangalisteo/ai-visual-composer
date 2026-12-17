"""Put the words of a Whisper transcription where they are said (SUB-T, SUB-T2).

``SubtitleBuilder`` calls it once, after Whisper and its repetition filter:
every route that transcribes with Whisper (GUION, IMAGEN, VIDEO, STUDIO SOLO
VIDEO, EXPORTAR SRT · TRANSCRIBIR and TRADUCTOR) gets the corrected times,
and only those. STUDIO SRT + VIDEO and VIDEO + AUDIO | SRT do not transcribe:
their SRT is painted as it is (AGENTS.md §8).

First each word is placed where its letters are heard (``CtcWordAligner``, if
the language has a model); then the times are fitted to the voice. A word the
alignment trusts is voice too, even if the voice detector misses it under the
music. Words with no model for their language are only fitted to the voice.

The JSON keeps its shape: the word times change (the originals stay in
``whisper_start`` / ``whisper_end``), segments without voice go away, and
``voice_regions`` records where the voice is. Whisper's SRT is written again
from the corrected segments: one cue per segment, from its first word to its
last one. The text taken out is returned, so it can be warned about.
"""

import json
from pathlib import Path

from app.modules.subtitles.io.voice_activity import SileroVoiceDetector
from app.modules.subtitles.io.voice_settings import voice_timing_settings
from app.modules.subtitles.io.word_aligner import CtcWordAligner
from app.modules.subtitles.policies.voice_timing import fit_segments_to_voice
from app.modules.subtitles.policies.word_alignment import merge_regions
from app.shared.progress_logger import ProgressLogger


class WhisperVoiceCorrection:
    def __init__(self, detector=None, settings=None, aligner=None):
        self.detector = detector if detector is not None else SileroVoiceDetector()
        self.aligner = aligner if aligner is not None else CtcWordAligner()
        self._settings = settings

    @property
    def settings(self):
        if self._settings is None:
            self._settings = voice_timing_settings()
        return self._settings

    def ensure_available(self, language):
        """Stop before Whisper runs when the detector or the aligner of
        ``language`` cannot work."""
        self.settings
        self.detector.ensure_available()
        self.aligner.ensure_available(language)

    def apply(self, subtitle_path, timing_path, audio_path, language):
        """Correct ``subtitle_path`` and ``timing_path``; the text removed."""
        timing_path = Path(timing_path)
        if not timing_path.is_file():
            return []
        data = json.loads(timing_path.read_text(encoding="utf-8"))
        regions = self.detector.voice_regions(audio_path)
        segments = data.get("segments", [])
        if self.aligner.supports(language):
            segments, heard = self.aligner.align(
                audio_path, segments, regions, language
            )
            regions = merge_regions(regions, heard)
            ProgressLogger.detail(
                "Palabras colocadas por su sonido: "
                f"{len(heard)} de {sum(len(entry['words']) for entry in segments)}"
            )
        segments, removed = fit_segments_to_voice(
            segments,
            regions,
            self.settings,
        )
        data["segments"] = segments
        data["text"] = "".join(segment.get("text", "") for segment in segments)
        data["voice_regions"] = [{"start": start, "end": end} for start, end in regions]
        timing_path.write_text(json.dumps(data), encoding="utf-8")
        write_srt(Path(subtitle_path), segments)
        return removed


def write_srt(path, segments):
    """Whisper's SRT again: one cue per segment, with its own line breaks."""
    with path.open(encoding="utf-8", newline="") as file:
        content = file.read()
    newline = "\r\n" if "\r\n" in content else "\n"
    blocks = [
        newline.join(
            [
                str(number),
                f"{_srt_time(segment['start'])} --> {_srt_time(segment['end'])}",
                " ".join(str(segment.get("text", "")).split()),
            ]
        )
        for number, segment in enumerate(segments, start=1)
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        file.write("".join(block + newline * 2 for block in blocks))


def _srt_time(seconds):
    total = max(0, round(float(seconds) * 1000))
    hours, total = divmod(total, 3_600_000)
    minutes, total = divmod(total, 60_000)
    whole, milliseconds = divmod(total, 1000)
    return f"{hours:02}:{minutes:02}:{whole:02},{milliseconds:03}"
