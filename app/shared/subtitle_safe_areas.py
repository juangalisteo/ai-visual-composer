"""Safe areas of each video format, declared in ``config/subtitle_safe_areas.json`` (J3c).

The parts of the video that social apps cover with their buttons and texts,
where a subtitle that shrinks to fit (``render_style.shrink_to_fit``) must
not go. One entry per format that uses them::

    {"vertical": {"keep_out": [{"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 0.12}, ...]}}

Each zone gives ``left``, ``top``, ``right`` and ``bottom`` as fractions of
the video (0 to 1, from its top left corner), with ``left < right`` and
``top < bottom``. A profile whose ``shrink_to_fit`` has no ``keep_out`` takes
its format's zones from here (``SubtitleProfileResolver``); a profile that
needs others declares its own. Every problem is a CONFIG error.
"""

from pathlib import Path

from app.shared.settings_file import (
    display_path,
    load_settings_document,
    require_setting,
    settings_error,
)


SAFE_AREAS_FILE_NAME = "subtitle_safe_areas.json"
_OPERATION = "Cargar las zonas seguras de los subtítulos"
_ZONE_FIELDS = ("left", "top", "right", "bottom")
_EXAMPLE = (
    '[{"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 0.12}]'
)


def format_keep_out(path, profile_format):
    """The keep-out zones of ``profile_format``, as a list of zone objects."""
    path = Path(path)
    document = load_settings_document(path, operation=_OPERATION)
    keys = (str(profile_format), "keep_out")
    name = ".".join(keys)
    zones = require_setting(
        document, keys, path, operation=_OPERATION, example=_EXAMPLE
    )
    if not isinstance(zones, list) or not zones:
        raise _error(
            path,
            name,
            f"«{name}» debe ser una lista con al menos una zona; se recibió {zones!r}.",
        )
    return [
        _zone(zone, path, f"{name}[{index}]")
        for index, zone in enumerate(zones)
    ]


def _zone(zone, path, name):
    if not isinstance(zone, dict) or set(zone) != set(_ZONE_FIELDS):
        raise _error(
            path,
            name,
            f"«{name}» debe ser un objeto con exactamente left, top, right y "
            f"bottom; se recibió {zone!r}.",
        )
    for field in _ZONE_FIELDS:
        value = zone[field]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value <= 1
        ):
            raise _error(
                path,
                f"{name}.{field}",
                f"«{name}.{field}» debe ser un número entre 0 y 1; se recibió "
                f"{value!r}.",
            )
    if zone["left"] >= zone["right"] or zone["top"] >= zone["bottom"]:
        raise _error(
            path,
            name,
            f"«{name}» debe tener «left» menor que «right» y «top» menor que "
            f"«bottom»; se recibió {zone!r}.",
        )
    return {field: zone[field] for field in _ZONE_FIELDS}


def _error(path, key, detail):
    return settings_error(
        path,
        f"En «{display_path(path)}», {detail}",
        f"Escriba cada zona como {_EXAMPLE[1:-1]}, con números entre 0 y 1.",
        operation=_OPERATION,
        key=key,
    )
