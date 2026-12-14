"""Where the voice is in an audio: Silero VAD (ONNX) after Whisper (SUB-T).

Whisper gets right what is said but not always when a word starts after a
silence, and with music or effects underneath it cannot tell them from the
voice. Silero VAD, a small voice detector (``model_path`` of
``config/voice_detection.json``, ``models/vad/silero_vad.onnx``), tells voice
from music, effects and silence. The audio is read with FFmpeg (any format
Whisper reads), at the model's rate, as one channel.

The model is not in Git (``models/``): without it the program stops with an
error that says what is missing and how to get it (docs/INSTALL.md). It
never goes on without the detector.
"""

import subprocess

import numpy as np

from app.modules.subtitles.io.voice_settings import voice_detector_settings
from app.shared.operational_error import (
    create_operational_error,
    summarize_technical_text,
)


class SileroVoiceDetector:
    def __init__(self, settings=None):
        self._settings = settings

    @property
    def settings(self):
        if self._settings is None:
            self._settings = voice_detector_settings()
        return self._settings

    def ensure_available(self):
        """Stop with a clear error when the model file is missing."""
        model_path = self.settings.model_path
        if not model_path.is_file():
            raise create_operational_error(
                family="FILESYSTEM",
                user_message=(
                    "Falta el detector de voz (Silero VAD), que pone los "
                    "subtítulos de Whisper en su sitio: "
                    f"{model_path}"
                ),
                recommended_action=(
                    "Descarga silero_vad.onnx y ponlo en esa ruta "
                    "(cómo y de dónde: docs/INSTALL.md, apartado «Detector "
                    "de voz (Silero VAD)»)."
                ),
                operation="Preparar el detector de voz",
                resource=str(model_path),
            )

    def voice_regions(self, audio_path):
        """Ordered ``(start, end)`` stretches of voice, in seconds."""
        self.ensure_available()
        probabilities = self.speech_probabilities(self._read_audio(audio_path))
        return speech_regions(probabilities, self.settings)

    def speech_probabilities(self, samples):
        settings = self.settings
        import onnxruntime

        session = onnxruntime.InferenceSession(
            str(settings.model_path),
            providers=["CPUExecutionProvider"],
        )
        # The model declares the shape of its state; its open size is the
        # batch, one audio here.
        state_shape = next(
            entry.shape for entry in session.get_inputs() if entry.name == "state"
        )
        state = np.zeros(
            [size if isinstance(size, int) else 1 for size in state_shape],
            dtype=np.float32,
        )
        context = np.zeros((1, settings.context_samples), dtype=np.float32)
        rate = np.array(settings.sample_rate, dtype=np.int64)
        window = settings.window_samples
        probabilities = []
        for begin in range(0, len(samples) - window + 1, window):
            chunk = samples[begin : begin + window][None, :]
            model_input = np.concatenate([context, chunk], axis=1)
            output, state = session.run(
                None,
                {"input": model_input, "state": state, "sr": rate},
            )
            context = model_input[:, -settings.context_samples :]
            probabilities.append(float(output[0][0]))
        return probabilities

    def _read_audio(self, audio_path):
        command = [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            str(self.settings.sample_rate),
            "-f",
            "f32le",
            "-",
        ]
        try:
            completed = subprocess.run(
                command,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise create_operational_error(
                family="FFMPEG",
                user_message=(
                    f"No se pudo leer el audio {audio_path} para buscar la voz."
                ),
                recommended_action=(
                    "Comprueba que FFmpeg esté instalado y que el audio sea válido."
                ),
                operation="Buscar la voz en el audio",
                resource=str(audio_path),
                technical_metadata={
                    "stderr_summary": summarize_technical_text(
                        getattr(error, "stderr", b"").decode("utf-8", errors="replace")
                        if isinstance(getattr(error, "stderr", None), bytes)
                        else str(error)
                    ),
                },
            ) from error
        return np.frombuffer(completed.stdout, dtype=np.float32)


def speech_regions(probabilities, settings):
    """Turn the voice probability of each window into stretches of voice.

    A stretch starts at a window at or over ``speech_threshold`` and ends
    when the probability has been under ``silence_threshold`` for
    ``min_silence_seconds``; shorter than ``min_speech_seconds``, it is
    dropped. Each one is widened by ``speech_pad_seconds`` (never below 0),
    and stretches that then touch are joined.
    """
    step = settings.window_samples / settings.sample_rate
    regions = []
    start = None
    silence_from = None
    for index, probability in enumerate(probabilities):
        moment = index * step
        if probability >= settings.speech_threshold:
            silence_from = None
            if start is None:
                start = moment
        elif probability < settings.silence_threshold and start is not None:
            if silence_from is None:
                silence_from = moment
            if moment + step - silence_from >= settings.min_silence_seconds:
                regions.append((start, silence_from))
                start = None
                silence_from = None
    if start is not None:
        regions.append((start, len(probabilities) * step))

    padded = []
    for region_start, region_end in regions:
        if region_end - region_start < settings.min_speech_seconds:
            continue
        region_start = max(0.0, region_start - settings.speech_pad_seconds)
        region_end = region_end + settings.speech_pad_seconds
        if padded and region_start <= padded[-1][1]:
            padded[-1] = (padded[-1][0], max(padded[-1][1], region_end))
        else:
            padded.append((region_start, region_end))
    return tuple(padded)
