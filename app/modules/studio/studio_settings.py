"""STUDIO settings shared by every format, declared in ``config/studio.json``.

- ``video_audio_srt.audio_tail_margin_seconds``: in VIDEO + AUDIO | SRT, a
  new audio shorter than the video by less than this many seconds is taken as
  equal: nothing is asked and nothing is added after it (PRUEBA-GS: the
  question «AUDIO MÁS CORTO QUE EL VÍDEO» came up for 6 ms).
- ``word_times.file_suffix``: end of the name of the file with the time of
  each word that Whisper heard, saved beside each SRT it makes (SOLO VIDEO
  and EXPORTAR SRT · TRANSCRIBIR): ``<SRT name without .srt><suffix>``, such
  as ``proyecto_palabras.json``. SRT + VIDEO looks for it beside its SRT (J3b).

Every key is required: the code never invents a value.
"""

import re
from pathlib import Path

from app.shared.settings_file import (
    display_path,
    load_settings_document,
    require_seconds,
    require_setting,
    settings_error,
)


STUDIO_SETTINGS_PATH = Path("config/studio.json")
_OPERATION = "Cargar configuración de STUDIO"
# A file name ending: letters, digits, «_», «-» and «.», and «.json» at the end.
_FILE_SUFFIX = re.compile(r"[A-Za-z0-9_.-]*\.json")


def word_times_file_suffix(path=STUDIO_SETTINGS_PATH) -> str:
    document = load_settings_document(path, operation=_OPERATION)
    keys = ("word_times", "file_suffix")
    example = "«_palabras.json»"
    value = require_setting(
        document, keys, path, operation=_OPERATION, example=example
    )
    if not isinstance(value, str) or _FILE_SUFFIX.fullmatch(value) is None:
        name = ".".join(keys)
        raise settings_error(
            path,
            f"En «{display_path(path)}», «{name}» debe ser el final de un nombre "
            "de archivo acabado en «.json», sin carpetas ni espacios; se "
            f"recibió {value!r}.",
            f"Escriba en «{name}» un final como {example}.",
            operation=_OPERATION,
            key=name,
        )
    return value


def video_audio_tail_margin(path=STUDIO_SETTINGS_PATH) -> float:
    document = load_settings_document(path, operation=_OPERATION)
    return require_seconds(
        document,
        ("video_audio_srt", "audio_tail_margin_seconds"),
        path,
        operation=_OPERATION,
        example="0.1",
    )
