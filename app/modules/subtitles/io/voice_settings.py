"""Voice detection settings declared in ``config/voice_detection.json`` (SUB-T).

After Whisper, a voice detector (Silero VAD) says where the voice really is,
and the word times are fitted to it (``policies/voice_timing.py``):

- ``model_path``: the Silero VAD ONNX model, relative to the project and
  inside it (``models/vad/silero_vad.onnx``; Git ignores ``models/``, see
  docs/INSTALL.md). Without it the program stops with a clear error.
- ``sample_rate``, ``window_samples``, ``context_samples``: what the model
  reads: the audio at that rate, in windows of that many samples, each with
  the last ``context_samples`` of the previous one in front.
- ``speech_threshold`` / ``silence_threshold``: probability from which a
  window is voice, and below which it is silence again (between both, it
  stays as it was).
- ``min_speech_seconds``: shorter voice is not voice.
- ``min_silence_seconds``: shorter silence does not cut the voice.
- ``speech_pad_seconds``: each stretch of voice is widened by this on both
  sides.
- ``word_start_lead_seconds``: a word may start at most this before the voice.
- ``word_end_margin_seconds``: a word may end at most this after the voice.
- ``bridge_max_gap_seconds`` / ``bridge_max_silence_seconds``: a gap between
  two words shorter than the first, with less silence than the second inside
  it, is closed (the earlier word lasts until the next): no blinking.
- ``invented_phrases``: phrases Whisper writes where nobody says them (such
  as the Amara.org credit); they are always removed.

Every key is required: the code never invents a value.
"""

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path

from app.shared.operational_error import create_operational_error


VOICE_DETECTION_SETTINGS_PATH = Path("config/voice_detection.json")


@dataclass(frozen=True)
class VoiceDetectorSettings:
    model_path: Path
    sample_rate: int
    window_samples: int
    context_samples: int
    speech_threshold: float
    silence_threshold: float
    min_speech_seconds: float
    min_silence_seconds: float
    speech_pad_seconds: float


@dataclass(frozen=True)
class VoiceTimingSettings:
    word_start_lead_seconds: float
    word_end_margin_seconds: float
    bridge_max_gap_seconds: float
    bridge_max_silence_seconds: float
    invented_phrases: tuple[str, ...]


def voice_detector_settings(
    path=VOICE_DETECTION_SETTINGS_PATH, project_root=None
) -> VoiceDetectorSettings:
    path = Path(path)
    document = load_settings_document(path, "detección de voz")
    model_path = project_file(
        document,
        "model_path",
        path,
        project_root,
        "detección de voz",
        "models/vad/silero_vad.onnx",
    )
    speech = _probability(document, "speech_threshold", path)
    silence = _probability(document, "silence_threshold", path)
    if silence > speech:
        raise settings_error(
            f"En «{_display(path)}», «silence_threshold» no puede ser mayor "
            "que «speech_threshold».",
            "Escriba en «silence_threshold» un número menor o igual.",
            path,
            "detección de voz",
            key="silence_threshold",
        )
    return VoiceDetectorSettings(
        model_path=model_path,
        sample_rate=positive_int(document, "sample_rate", path, "detección de voz"),
        window_samples=positive_int(
            document, "window_samples", path, "detección de voz"
        ),
        context_samples=positive_int(
            document, "context_samples", path, "detección de voz"
        ),
        speech_threshold=speech,
        silence_threshold=silence,
        min_speech_seconds=seconds(document, "min_speech_seconds", path),
        min_silence_seconds=seconds(document, "min_silence_seconds", path),
        speech_pad_seconds=seconds(document, "speech_pad_seconds", path),
    )


def voice_timing_settings(path=VOICE_DETECTION_SETTINGS_PATH) -> VoiceTimingSettings:
    path = Path(path)
    document = load_settings_document(path, "detección de voz")
    phrases = require_key(document, "invented_phrases", path, "detección de voz")
    if not isinstance(phrases, list) or not all(
        isinstance(phrase, str) and phrase.strip() for phrase in phrases
    ):
        raise settings_error(
            f"En «{_display(path)}», «invented_phrases» debe ser una lista "
            "de textos no vacíos.",
            "Escriba en «invented_phrases» las frases entre comillas, "
            "separadas por comas, dentro de [ ].",
            path,
            "detección de voz",
            key="invented_phrases",
        )
    return VoiceTimingSettings(
        word_start_lead_seconds=seconds(document, "word_start_lead_seconds", path),
        word_end_margin_seconds=seconds(document, "word_end_margin_seconds", path),
        bridge_max_gap_seconds=seconds(document, "bridge_max_gap_seconds", path),
        bridge_max_silence_seconds=seconds(
            document, "bridge_max_silence_seconds", path
        ),
        invented_phrases=tuple(phrase.strip() for phrase in phrases),
    )


def load_settings_document(path, subject):
    """The JSON object of ``path``, or a CONFIG error naming ``subject``."""
    path = Path(path)
    if not path.is_file():
        raise settings_error(
            f"Falta el archivo de configuración de {subject} «{_display(path)}».",
            "Restaure el archivo en la carpeta config/.",
            path,
            subject,
        )
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise settings_error(
            f"«{_display(path)}» no es un JSON válido (línea {error.lineno}).",
            "Corrija el JSON del archivo.",
            path,
            subject,
        ) from error
    if not isinstance(document, dict):
        raise settings_error(
            f"«{_display(path)}» debe ser un objeto JSON.",
            "Escriba el contenido entre llaves { }.",
            path,
            subject,
        )
    return document


def require_key(document, key, path, subject):
    if key not in document:
        raise settings_error(
            f"«{_display(path)}» no declara «{key}».",
            f"Añada «{key}» al archivo.",
            path,
            subject,
            key=key,
        )
    return document[key]


def positive_int(document, key, path, subject):
    value = require_key(document, key, path, subject)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise settings_error(
            f"En «{_display(path)}», «{key}» debe ser un número entero mayor que 0.",
            f"Escriba en «{key}» un número entero, por ejemplo 6.",
            path,
            subject,
            key=key,
        )
    return value


def seconds(document, key, path, subject="detección de voz"):
    value = require_key(document, key, path, subject)
    if not is_number(value) or value < 0:
        raise settings_error(
            f"En «{_display(path)}», «{key}» debe ser un número de segundos "
            "mayor o igual que 0.",
            f"Escriba en «{key}» un número, por ejemplo 0.05.",
            path,
            subject,
            key=key,
        )
    return float(value)


def _probability(document, key, path):
    value = require_key(document, key, path, "detección de voz")
    if not is_number(value) or not 0 < value < 1:
        raise settings_error(
            f"En «{_display(path)}», «{key}» debe ser un número entre 0 y 1.",
            f"Escriba en «{key}» un número, por ejemplo 0.5.",
            path,
            "detección de voz",
            key=key,
        )
    return float(value)


def project_file(document, key, path, project_root, subject, example):
    """The file ``key`` declares: relative, and inside the project."""
    value = require_key(document, key, path, subject)
    root = Path(os.path.abspath(project_root or Path.cwd()))
    declared = Path(value.strip()) if isinstance(value, str) else None
    if declared is not None and value.strip() and not declared.anchor:
        candidate = Path(os.path.normpath(root / declared))
        if candidate != root and candidate.is_relative_to(root):
            return candidate
    raise settings_error(
        f"En «{_display(path)}», «{key}» debe ser un archivo relativo, dentro "
        "de la carpeta del proyecto.",
        f"Escriba en «{key}» un archivo del proyecto, por ejemplo {example}.",
        path,
        subject,
        key=key,
    )


def is_number(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def _display(path):
    return Path(path).as_posix()


def settings_error(user_message, recommended_action, path, subject, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation=f"Cargar configuración de {subject}",
        resource=_display(path),
        technical_metadata={"key": key} if key is not None else None,
    )
