"""IMÁGENES (FOTOS): generate the images with AI or use the owner's photos.

``config/image_source.json`` declares:

- ``menu``: the ``title`` of the IMÁGENES menu and its ``options`` in their
  order, each with its ``option`` (``generate``: ComfyUI as always;
  ``own_photos``: the owner's photos, without ComfyUI) and its ``label``. Its
  «Volver» is the one of every menu (config/menu_navigation.json).
- ``own_photos``: the ``folder`` the program creates in the project for the
  photos, the ``scenes_file`` it writes there (what is said in each scene),
  the ``extensions`` a photo may have (with their dot, any case), the
  ``photo_shapes`` (the words of «Mete N fotos …» for each orientation of
  config/formats.json) and the ``texts``: menus, warnings, record and summary.
  The templates take the fields in braces of ``_TEMPLATE_FIELDS``.

Every key is required: the code never invents a value. The size a photo is
adapted to is the one of the profile (``video_style.width`` and ``height``),
the same the generated images have.
"""

from dataclasses import dataclass
import json
from pathlib import Path

from app.shared.operational_error import create_operational_error


IMAGE_SOURCE_SETTINGS_PATH = Path("config/image_source.json")
# Options of the IMÁGENES menu (config/image_source.json, «menu.options»).
SOURCE_GENERATE = "generate"
SOURCE_OWN_PHOTOS = "own_photos"
_SOURCES = (SOURCE_GENERATE, SOURCE_OWN_PHOTOS)
_OPERATION = "Leer la configuración de IMÁGENES"
# Fields each text takes (and the only ones it may use).
_TEMPLATE_FIELDS = {
    "scene_line": ("number", "start", "end", "text"),
    "wait_title": (),
    "folder_line": ("folder",),
    "request_line": ("count", "shape", "extensions"),
    "scenes_line": ("file",),
    "ready": (),
    "cancelled": (),
    "extensions_label": (),
    "not_ready": (),
    "problem_line": ("problem",),
    "names_separator": (),
    "missing": ("names",),
    "extra": ("names", "count"),
    "repeated": ("number", "names"),
    "odd_names": ("names",),
    "wrong_extension": ("names", "extensions"),
    "unreadable": ("names",),
    "preparing": (),
    "size_line": ("width", "height"),
    "progress": ("done", "count"),
    "finished": (),
    "record": ("count",),
    "summary_images": ("count",),
    "wait_time": (),
}
# Texts that are written as they are, spaces included.
_RAW_TEXTS = ("names_separator",)


@dataclass(frozen=True)
class ImageSourceOption:
    """One line of the IMÁGENES menu: its ``kind`` and its ``label``."""

    kind: str
    label: str

    @property
    def own_photos(self):
        return self.kind == SOURCE_OWN_PHOTOS


@dataclass(frozen=True)
class OwnPhotosSettings:
    """Folder, scenes file, extensions, shapes and texts of «Mis fotos»."""

    folder: str
    scenes_file: str
    extensions: tuple[str, ...]
    photo_shapes: dict
    texts: dict
    path: Path

    def text(self, key, **fields):
        return self.texts[key].format(**fields)

    def names(self, names):
        """``names`` joined as the warnings show them."""
        return self.texts["names_separator"].join(str(name) for name in names)

    def photo_shape(self, orientation):
        """Words of «Mete N fotos …» for a format ``orientation``."""
        if orientation not in self.photo_shapes:
            raise _config_error(
                f"«{_display(self.path)}» no declara en «own_photos.photo_shapes» "
                f"cómo se llaman las fotos de orientación «{orientation}».",
                f"Añada «{orientation}» a «own_photos.photo_shapes».",
                self.path,
                key="own_photos.photo_shapes",
            )
        return self.photo_shapes[orientation]

    def admits(self, suffix):
        """True when a file with ``suffix`` (with its dot) may be a photo."""
        return suffix.lower() in self.extensions


@dataclass(frozen=True)
class ImageSourceSettings:
    menu_title: str
    options: tuple[ImageSourceOption, ...]
    own_photos: OwnPhotosSettings

    def option(self, kind):
        for option in self.options:
            if option.kind == kind:
                return option
        raise ValueError(f"IMÁGENES no tiene la opción {kind!r}.")


def load_image_source(path=IMAGE_SOURCE_SETTINGS_PATH) -> ImageSourceSettings:
    """The menu and the settings of «Mis fotos» of ``config/image_source.json``."""
    path = Path(path)
    document = _load(path)
    menu = _object(document, "menu", path, "menu")
    return ImageSourceSettings(
        menu_title=_text(menu, "title", path, "menu.title"),
        options=_options(menu, path),
        own_photos=_own_photos(
            _object(document, "own_photos", path, "own_photos"), path
        ),
    )


def _options(menu, path):
    raw_options = _required(menu, "options", path, "menu.options")
    if not isinstance(raw_options, list):
        raise _menu_error(path, "«menu.options» debe ser una lista de opciones")
    options = []
    for index, raw_option in enumerate(raw_options):
        where = f"menu.options[{index}]"
        if not isinstance(raw_option, dict):
            raise _menu_error(path, f"«{where}» debe ser un objeto", key=where)
        kind = raw_option.get("option")
        if kind not in _SOURCES:
            raise _menu_error(
                path,
                f"«{where}.option» debe ser «generate» u «own_photos» (tiene {kind!r})",
                key=f"{where}.option",
            )
        if any(option.kind == kind for option in options):
            raise _menu_error(
                path,
                f"la opción «{kind}» está repetida en «menu.options»",
                key=f"{where}.option",
            )
        options.append(
            ImageSourceOption(
                kind=kind, label=_text(raw_option, "label", path, f"{where}.label")
            )
        )
    missing = [
        kind for kind in _SOURCES if kind not in {option.kind for option in options}
    ]
    if missing:
        raise _menu_error(
            path,
            "a «menu.options» le falta la opción "
            + ", ".join(f"«{kind}»" for kind in missing),
        )
    return tuple(options)


def _own_photos(section, path):
    folder = _plain_name(section, "folder", path)
    scenes_file = _plain_name(section, "scenes_file", path)
    extensions = _required(section, "extensions", path, "own_photos.extensions")
    if (
        not isinstance(extensions, list)
        or not extensions
        or not all(
            isinstance(extension, str)
            and len(extension.strip()) > 1
            and extension.strip().startswith(".")
            for extension in extensions
        )
    ):
        raise _config_error(
            f"En «{_display(path)}», «own_photos.extensions» debe ser una lista de "
            "extensiones con su punto.",
            'Escriba, por ejemplo, [".jpg", ".jpeg", ".png"].',
            path,
            key="own_photos.extensions",
        )
    shapes = _object(section, "photo_shapes", path, "own_photos.photo_shapes")
    for orientation, words in shapes.items():
        if not isinstance(words, str) or not words.strip():
            raise _config_error(
                f"En «{_display(path)}», «own_photos.photo_shapes.{orientation}» "
                "debe ser un texto no vacío.",
                f"Escriba cómo se llaman las fotos de orientación «{orientation}».",
                path,
                key=f"own_photos.photo_shapes.{orientation}",
            )
    raw_texts = _object(section, "texts", path, "own_photos.texts")
    texts = {
        key: _template(raw_texts, key, fields, path)
        for key, fields in _TEMPLATE_FIELDS.items()
    }
    return OwnPhotosSettings(
        folder=folder,
        scenes_file=scenes_file,
        extensions=tuple(extension.strip().lower() for extension in extensions),
        photo_shapes={
            orientation: words.strip() for orientation, words in shapes.items()
        },
        texts=texts,
        path=path,
    )


def _plain_name(section, key, path):
    """A file or folder name inside the project folder (no «/» nor «\\»)."""
    value = _text(section, key, path, f"own_photos.{key}")
    if any(mark in value for mark in "/\\") or value in {".", ".."}:
        raise _config_error(
            f"En «{_display(path)}», «own_photos.{key}» debe ser un nombre, sin "
            "«/» ni «\\».",
            f"Escriba solo el nombre de «own_photos.{key}».",
            path,
            key=f"own_photos.{key}",
        )
    return value


def _template(texts, key, fields, path):
    where = f"own_photos.texts.{key}"
    value = _required(texts, key, path, where)
    if not isinstance(value, str) or (key not in _RAW_TEXTS and not value.strip()):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un texto no vacío.",
            f"Escriba el texto de «{where}».",
            path,
            key=where,
        )
    try:
        value.format(**{field: "1" for field in fields})
    except (KeyError, IndexError, ValueError) as error:
        allowed = ", ".join(f"{{{field}}}" for field in fields) or "ninguno"
        raise _config_error(
            f"En «{_display(path)}», «{where}» usa un campo entre llaves que no "
            f"existe. Campos que admite: {allowed}.",
            f"Corrija el texto de «{where}».",
            path,
            key=where,
        ) from error
    return value if key in _RAW_TEXTS else value.strip()


def _load(path):
    if not path.is_file():
        raise _config_error(
            f"Falta el archivo de configuración «{_display(path)}».",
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


def _required(document, key, path, where):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{where}».",
            f"Añada «{where}» al archivo.",
            path,
            key=where,
        )
    return document[key]


def _object(document, key, path, where):
    value = _required(document, key, path, where)
    if not isinstance(value, dict):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un objeto.",
            f"Escriba «{where}» entre llaves {{ }}.",
            path,
            key=where,
        )
    return value


def _text(document, key, path, where):
    value = _required(document, key, path, where)
    if not isinstance(value, str) or not value.strip():
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un texto no vacío.",
            f"Escriba el texto de «{where}».",
            path,
            key=where,
        )
    return value.strip()


def _menu_error(path, problem, *, key="menu.options"):
    return _config_error(
        f"En «{_display(path)}», {problem}.",
        "Declare en «menu.options» una vez cada opción («generate» y "
        "«own_photos») con su «label».",
        path,
        key=key,
    )


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation=_OPERATION,
        resource=_display(path),
        technical_metadata=({"key": key} if key is not None else None),
    )
