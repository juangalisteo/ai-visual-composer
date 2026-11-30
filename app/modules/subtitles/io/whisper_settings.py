"""Whisper settings declared in ``config/whisper.json``.

- ``model``, ``device`` and ``language``: the Whisper model (such as
  ``medium``), where it runs (such as ``cuda``) and the language it
  transcribes (such as ``Spanish``), passed to the Whisper command as they
  are. The other transcription options are fixed in
  ``WhisperTranscriptionConfig``.
- ``word_overlap_tolerance_seconds``: Whisper writes some word times with a
  float rounding error, such as a word that ends at 28.080000000000002 s
  while the next one starts at 28.08 s. An overlap between two consecutive
  words up to this many seconds is that rounding, and the later word starts
  where the earlier one ends; a larger overlap is real and the whole
  transcription is rejected (see ``WhisperTimingParser``).
- ``triton_cache_dir``: folder, relative to the project and inside it, where
  Whisper keeps the GPU kernels that Triton compiles for the word times. It is
  given to the Whisper process as ``TRITON_CACHE_DIR``; without it, Triton
  writes them in the user folder (``~/.triton/cache``). It should be a folder
  Git ignores (``models/`` in the project).
- ``cuda_cache_dir``: folder, relative to the project and inside it, where
  CUDA keeps the kernels it compiles for the GPU while Whisper runs. It is
  given to the Whisper process as ``CUDA_CACHE_PATH``; without it, CUDA writes
  them in ``%APPDATA%\\NVIDIA\\ComputeCache``. Like ``triton_cache_dir``, a
  folder Git ignores.
- ``model_dir``: folder, relative to the project and inside it, where Whisper
  looks for its model files (such as ``medium.pt``) and downloads the one that
  is missing. It is given to the Whisper command as ``--model_dir``; without
  it, Whisper keeps them in the user folder (``~/.cache/whisper``). Like the
  caches, a folder Git ignores; Whisper creates it.

Every key is required: the code never invents a value.
"""

import json
import math
import os
from pathlib import Path

from app.modules.subtitles.io.whisper_transcription_config import (
    WhisperTranscriptionConfig,
)
from app.shared.operational_error import create_operational_error


WHISPER_SETTINGS_PATH = Path("config/whisper.json")

# Keys passed to the Whisper command, with what each one names (for the
# user, in the CONFIG error).
_TRANSCRIPTION_KEYS = (
    ("model", "el nombre del modelo de Whisper"),
    ("device", "el dispositivo en que se ejecuta Whisper"),
    ("language", "el idioma que transcribe Whisper"),
)


def whisper_transcription_config(
    path=WHISPER_SETTINGS_PATH,
) -> WhisperTranscriptionConfig:
    """Transcription settings with the declared model, device and language."""
    path = Path(path)
    document = _load(path)
    values = {}
    for key, meaning in _TRANSCRIPTION_KEYS:
        value = _require_key(document, key, path)
        if not isinstance(value, str) or not value.strip():
            raise _config_error(
                f"En «{_display(path)}», «{key}» debe ser un texto no vacío.",
                f"Escriba en «{key}» {meaning}.",
                path,
                key=key,
            )
        values[key] = value.strip()
    return WhisperTranscriptionConfig(**values)


def whisper_word_overlap_tolerance(path=WHISPER_SETTINGS_PATH) -> float:
    """Largest overlap, in seconds, between two words treated as rounding."""
    path = Path(path)
    key = "word_overlap_tolerance_seconds"
    value = _require_key(_load(path), key, path)
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise _config_error(
            f"En «{_display(path)}», «{key}» debe ser un número de "
            "segundos mayor o igual que 0.",
            f"Escriba en «{key}» un número, por ejemplo 0.001 (1 ms).",
            path,
            key=key,
        )
    return float(value)


def whisper_triton_cache_dir(path=WHISPER_SETTINGS_PATH, project_root=None) -> Path:
    """Absolute folder for Triton's cache, declared relative to the project."""
    return _project_folder(
        Path(path), "triton_cache_dir", "models/whisper/_cache/triton", project_root
    )


def whisper_cuda_cache_dir(path=WHISPER_SETTINGS_PATH, project_root=None) -> Path:
    """Absolute folder for CUDA's kernel cache, declared relative to the project."""
    return _project_folder(
        Path(path), "cuda_cache_dir", "models/whisper/_cache/cuda", project_root
    )


def whisper_model_dir(path=WHISPER_SETTINGS_PATH, project_root=None) -> Path:
    """Absolute folder for Whisper's model files, declared relative to the project."""
    return _project_folder(
        Path(path), "model_dir", "models/whisper/weights", project_root
    )


def _project_folder(path, key, example, project_root):
    value = _require_key(_load(path), key, path)
    declared = Path(value.strip()) if isinstance(value, str) else None
    root = Path(os.path.abspath(project_root or Path.cwd()))
    if declared is None or not value.strip() or declared.anchor:
        raise _project_folder_error(path, key, example)
    candidate = Path(os.path.normpath(root / declared))
    if candidate == root or not candidate.is_relative_to(root):
        raise _project_folder_error(path, key, example)
    return candidate


def _project_folder_error(path, key, example):
    return _config_error(
        f"En «{_display(path)}», «{key}» debe ser una carpeta relativa, "
        "dentro de la carpeta del proyecto.",
        f"Escriba en «{key}» una carpeta del proyecto que Git ignore, por "
        f"ejemplo {example}.",
        path,
        key=key,
    )


def _load(path):
    if not path.is_file():
        raise _config_error(
            "Falta el archivo de configuración de Whisper "
            f"«{_display(path)}».",
            "Restaure el archivo en la carpeta config/.",
            path,
        )
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise _config_error(
            f"«{_display(path)}» no es un JSON válido (línea {error.lineno}).",
            "Corrija el JSON del archivo.",
            path,
        ) from error
    if not isinstance(document, dict):
        raise _config_error(
            f"«{_display(path)}» debe ser un objeto JSON.",
            "Escriba el contenido entre llaves { }.",
            path,
        )
    return document


def _require_key(document, key, path):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{key}».",
            f"Añada «{key}» al archivo.",
            path,
            key=key,
        )
    return document[key]


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation="Cargar configuración de Whisper",
        resource=_display(path),
        technical_metadata=(
            {"key": key}
            if key is not None
            else None
        ),
    )
