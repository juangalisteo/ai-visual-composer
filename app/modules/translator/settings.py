"""TRADUCTOR settings, declared in ``config/translator.json``.

- ``input_dir``: folder, relative to the project and inside it, with the MP4
  videos in English (``input/traductor``).
- ``formats``: the formats TRADUCTOR offers, each with the ``display_name``
  of its menu option. Each one must be a format of ``config/formats.json``
  with an ``orientation``: the chosen video must have it (the video is never
  deformed). The menu follows the ``order`` of ``config/formats.json``.

Every key is required: the code never invents a value. A missing or invalid
one is a CONFIG error that names the file and the key.
"""

from dataclasses import dataclass
from pathlib import Path

from app.shared.format_catalog import FORMAT_ORIENTATIONS, FormatCatalog
from app.shared.settings_file import (
    display_path,
    load_settings_document,
    require_project_folder,
    require_setting,
    settings_error,
)


TRANSLATOR_SETTINGS_PATH = Path("config/translator.json")
_OPERATION = "Cargar configuración del TRADUCTOR"


@dataclass(frozen=True)
class TranslatorFormat:
    """One format TRADUCTOR offers: its technical id, label and orientation."""

    format_id: str
    display_name: str
    orientation: str


class TranslatorSettings:
    """Reads ``config/translator.json`` once, when a value is first needed."""

    def __init__(self, path=TRANSLATOR_SETTINGS_PATH, project_root=None):
        self.path = Path(path)
        self._project_root = project_root
        self._document = None

    def _load(self):
        if self._document is None:
            self._document = load_settings_document(
                self.path, operation=_OPERATION
            )
        return self._document

    def _require(self, keys, example):
        return require_setting(
            self._load(), keys, self.path, operation=_OPERATION, example=example
        )

    def _error(self, keys, message, action):
        name = ".".join(keys)
        return settings_error(
            self.path,
            f"En «{display_path(self.path)}», «{name}» {message}",
            action,
            operation=_OPERATION,
            key=name,
        )

    def input_dir(self) -> Path:
        return require_project_folder(
            self._load(),
            ("input_dir",),
            self.path,
            operation=_OPERATION,
            example="input/traductor",
            project_root=self._project_root,
        )

    def formats(self, format_catalog=None) -> tuple[TranslatorFormat, ...]:
        """The declared formats, in the order of ``config/formats.json``."""
        catalog = format_catalog or FormatCatalog()
        declared = self._require(("formats",), '{"vertical": {"display_name": "Vertical"}}')
        if not isinstance(declared, dict) or not declared:
            raise self._error(
                ("formats",),
                "debe ser un objeto con al menos un formato.",
                'Escriba, por ejemplo, "formats": {"vertical": {"display_name": "Vertical"}}.',
            )
        formats = []
        for format_id in catalog.ordered(tuple(declared)):
            keys = ("formats", format_id)
            entry = declared[format_id]
            name = entry.get("display_name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name.strip():
                raise self._error(
                    (*keys, "display_name"),
                    "debe ser un texto no vacío.",
                    "Escriba el nombre de la opción del menú, por ejemplo «Vertical».",
                )
            orientation = catalog.orientation(format_id)
            if orientation not in FORMAT_ORIENTATIONS:
                raise self._error(
                    keys,
                    "no es un formato de config/formats.json con «orientation».",
                    "Use un formato declarado en config/formats.json con su "
                    "«orientation» (portrait o landscape).",
                )
            formats.append(TranslatorFormat(format_id, name.strip(), orientation))
        return tuple(formats)
