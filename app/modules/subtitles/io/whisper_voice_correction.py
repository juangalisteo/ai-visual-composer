"""Fit a Whisper transcription to the voice of its audio (SUB-T).

``SubtitleBuilder`` calls it once, after Whisper and its repetition filter:
every route that transcribes with Whisper (GUION, IMAGEN, VIDEO, STUDIO SOLO
VIDEO, EXPORTAR SRT · TRANSCRIBIR and TRADUCTOR) gets the corrected times,
and only those. STUDIO SRT + VIDEO and VIDEO + AUDIO | SRT do not transcribe:
their SRT is painted as it is (AGENTS.md §8).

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
from app.modules.subtitles.policies.voice_timing import fit_segments_to_voice


class WhisperVoiceCorrection:
    def __init__(self, detector=None, settings=None):
        self.detector = detector if detector is not None else SileroVoiceDetector()
        self._settings = settings

    @property
    def settings(self):
        if self._settings is None:
            self._settings = voice_timing_settings()
        return self._settings

    def ensure_available(self):
        """Stop before Whisper runs when the detector cannot work."""
        self.settings
        self.detector.ensure_available()

    def apply(self, subtitle_path, timing_path, audio_path):
        """Correct ``subtitle_path`` and ``timing_path``; the text removed."""
        timing_path = Path(timing_path)
        if not timing_path.is_file():
            return []
        data = json.loads(timing_path.read_text(encoding="utf-8"))
        regions = self.detector.voice_regions(audio_path)
        segments, removed = fit_segments_to_voice(
            data.get("segments", []),
            regions,
            self.settings,
        )
        data["segments"] = segments
        data["text"] = "".join(segment.get("text", "") for segment in segments)
        data["voice_regions"] = [{"start": start, "end": end} for start, end in regions]
        timing_path.write_text(json.dumps(data), encoding="utf-8")
        _write_srt(Path(subtitle_path), segments)
        return removed


def _write_srt(path, segments):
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
