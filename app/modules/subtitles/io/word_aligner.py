"""Place Whisper's words where their letters sound in the audio (SUB-T2).

A speech model in the language of the transcription (wav2vec2 with CTC, ONNX;
``config/word_alignment.json``) says which letter sounds in each frame; the
alignment itself is in ``policies/word_alignment.py``. The model is not in Git
(``models/``): without it the program stops with an error that says what is
missing and how to get it (docs/INSTALL.md). A language without a declared
model is not aligned.
"""

import json
import os

import numpy as np

from app.modules.subtitles.io.voice_activity import read_mono_audio
from app.modules.subtitles.io.word_alignment_settings import word_alignment_settings
from app.modules.subtitles.policies.word_alignment import (
    AlignmentVocabulary,
    align_words,
    place_words,
)
from app.shared.operational_error import create_operational_error


class CtcWordAligner:
    def __init__(self, settings=None):
        self._settings = settings

    @property
    def settings(self):
        if self._settings is None:
            self._settings = word_alignment_settings()
        return self._settings

    def supports(self, language):
        return self._model(language) is not None

    def ensure_available(self, language):
        """Stop with a clear error when a file of the model is missing."""
        model = self._model(language)
        if model is None:
            return
        for path in (model.model_path, model.vocab_path):
            if not path.is_file():
                raise create_operational_error(
                    family="FILESYSTEM",
                    user_message=(
                        "Falta el modelo que pone cada palabra de los subtítulos "
                        f"en su momento: {path}"
                    ),
                    recommended_action=(
                        "Descarga model.onnx y vocab.json y ponlos en esa carpeta "
                        "(cómo y de dónde: docs/INSTALL.md, apartado «Alineador "
                        "de palabras (wav2vec2)»)."
                    ),
                    operation="Preparar la alineación de palabras",
                    resource=str(path),
                )

    def align(self, audio_path, segments, regions, language):
        """``(segments, heard)``: a copy of Whisper's ``segments`` with each
        word where it is heard, and the stretches of the trusted words."""
        self.ensure_available(language)
        model = self._model(language)
        vocabulary = AlignmentVocabulary.from_symbols(
            json.loads(model.vocab_path.read_text(encoding="utf-8"))
        )
        samples = read_mono_audio(audio_path, self.settings.sample_rate)
        return self.align_segments(
            self.log_probabilities(samples, model.model_path),
            segments,
            regions,
            vocabulary,
        )

    def align_segments(self, log_probabilities, segments, regions, vocabulary):
        settings = self.settings
        segments = [
            {**segment, "words": [dict(word) for word in segment.get("words") or ()]}
            for segment in segments
        ]
        heard = []
        begin = 0.0
        chunks = list(_chunks(segments, settings.chunk_seconds))
        for index, words in enumerate(chunks):
            finish = (
                float(chunks[index + 1][0]["start"]) + settings.chunk_margin_seconds
                if index + 1 < len(chunks)
                else len(log_probabilities) * settings.frame_seconds
            )
            first = round(begin / settings.frame_seconds)
            last = round(finish / settings.frame_seconds)
            aligned = align_words(
                log_probabilities[first:last],
                [word.get("word", "") for word in words],
                vocabulary,
                settings.frame_seconds,
                settings.unwritten_sound_penalty,
            )
            if aligned is None:
                # More letters than sound: these words keep Whisper's times.
                begin = max(begin, float(words[-1]["end"]))
                continue
            offset = first * settings.frame_seconds
            times, trusted = place_words(
                [
                    (float(word["start"]) - offset, float(word["end"]) - offset)
                    for word in words
                ],
                aligned,
                [(start - offset, end - offset) for start, end in regions],
                settings.min_word_score,
                settings.max_unsure_shift_seconds,
            )
            for word, (start, end) in zip(words, times):
                _move(word, round(start + offset, 3), round(end + offset, 3))
            heard.extend(
                (round(start + offset, 3), round(end + offset, 3))
                for start, end in trusted
            )
            begin = float(words[-1]["end"])
        for segment in segments:
            if segment["words"]:
                segment["start"] = segment["words"][0]["start"]
                segment["end"] = segment["words"][-1]["end"]
        return segments, tuple(heard)

    def log_probabilities(self, samples, model_path):
        """Frames x symbols: the audio read in stretches that overlap."""
        import onnxruntime

        settings = self.settings
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(settings.threads, os.cpu_count() or 1)
        session = onnxruntime.InferenceSession(
            str(model_path), options, providers=["CPUExecutionProvider"]
        )
        name = session.get_inputs()[0].name
        frame = settings.frame_samples
        margin = round(settings.window_margin_seconds * settings.sample_rate / frame)
        window = round(settings.window_seconds * settings.sample_rate / frame)
        total = len(samples) // frame
        parts = []
        for begin in range(0, max(total, 1), window - 2 * margin):
            closes = begin + window >= total
            stretch = samples[begin * frame : (begin + window) * frame]
            # The model cannot read less than this; silence changes nothing.
            stretch = np.pad(stretch, (0, max(0, 2 * frame - len(stretch))))
            stretch = (stretch - stretch.mean()) / (stretch.std() + 1e-7)
            logits = session.run(None, {name: stretch[None, :].astype(np.float32)})
            logits = logits[0][0]
            keep_from = 0 if begin == 0 else margin
            parts.append(logits[keep_from : None if closes else window - margin])
            if closes:
                break
        logits = np.concatenate(parts).astype(np.float64)
        return logits - np.logaddexp.reduce(logits, axis=1, keepdims=True)

    def _model(self, language):
        return self.settings.languages.get(str(language or "").casefold())


def _chunks(segments, seconds):
    """The words of whole segments, at least ``seconds`` of them at a time."""
    words = []
    for segment in segments:
        words.extend(segment["words"])
        if words and float(words[-1]["end"]) - float(words[0]["start"]) >= seconds:
            yield words
            words = []
    if words:
        yield words


def _move(word, start, end):
    if (start, end) == (float(word["start"]), float(word["end"])):
        return
    word.setdefault("whisper_start", word["start"])
    word.setdefault("whisper_end", word["end"])
    word["start"] = start
    word["end"] = end
