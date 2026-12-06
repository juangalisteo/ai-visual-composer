"""PROYECTO, a name that already exists: its menu and «Eliminar output» (OUT2).

``config/existing_project.json`` declares the texts: the ``title`` (with the
project ``{name}``), the ``menu`` options in their order (each with its
``action``: ``overwrite``, ``rename`` or ``delete_output``, and its ``label``),
``invalid_option``, the texts of «Eliminar output» (``confirm``, ``yes``,
``no``, ``no_projects``, ``deleted``, ``kept``, ``file_in_use``,
``partly_deleted``) and ``deleting_folder``, the name a project takes while it
is deleted. The templates take the fields in braces of ``_TEMPLATE_FIELDS``.
Every key is required: the code never invents a value.

«Eliminar output» deletes every project of output/ but the one used without a
name (``DEFAULT_PROJECT_NAME``), which is never listed nor deleted. A project
is first renamed to its ``deleting_folder`` name: Windows refuses that while
one of its files is open, and then nothing is deleted. Every project is
renamed before any is deleted; if one cannot be renamed, the others get their
name back.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil

from app.managers.output_manager import OUTPUT_ROOT, project_folder_in_output
from app.managers.project_manager import DEFAULT_PROJECT_NAME
from app.shared.operational_error import create_operational_error


EXISTING_PROJECT_SETTINGS_PATH = Path("config/existing_project.json")
MENU_OVERWRITE = "overwrite"
MENU_RENAME = "rename"
MENU_DELETE_OUTPUT = "delete_output"
_MENU_ACTIONS = (MENU_OVERWRITE, MENU_RENAME, MENU_DELETE_OUTPUT)
# Fields each template takes (and the only ones it may use).
_TEMPLATE_FIELDS = {
    "title": ("name",),
    "invalid_option": (),
    "confirm": (),
    "yes": (),
    "no": (),
    "no_projects": (),
    "deleted": ("name",),
    "kept": (),
    "file_in_use": ("name",),
    "partly_deleted": ("name", "folder"),
    "deleting_folder": ("name",),
}


@dataclass(frozen=True)
class ExistingProjectMenuOption:
    action: str
    label: str


@dataclass(frozen=True)
class ExistingProjectSettings:
    """Texts of the menu of an existing project (config/existing_project.json)."""

    menu: tuple[ExistingProjectMenuOption, ...]
    texts: dict

    def text(self, key, **fields):
        return self.texts[key].format(**fields)

    @property
    def deleting_folder(self):
        """Template of the name a project takes while it is deleted."""
        return self.texts["deleting_folder"]


def load_existing_project_settings(path=EXISTING_PROJECT_SETTINGS_PATH):
    """The texts declared in ``config/existing_project.json``."""
    path = Path(path)
    document = _load(path)
    texts = {}
    for key, fields in _TEMPLATE_FIELDS.items():
        if key not in document:
            raise _config_error(
                f"«{_display(path)}» no declara «{key}».",
                f"Añada «{key}» al archivo.",
                path,
                key=key,
            )
        texts[key] = _template(document[key], key, fields, path)
    sample = texts["deleting_folder"].format(name="test_project")
    if sample == "test_project" or not _plain_folder_name(sample):
        raise _config_error(
            f"En «{_display(path)}», «deleting_folder» debe dar un nombre de "
            "carpeta distinto del proyecto (sin «/» ni «\\»).",
            "Escriba, por ejemplo, «{name}.borrando».",
            path,
            key="deleting_folder",
        )
    return ExistingProjectSettings(menu=_menu(document, path), texts=texts)


def _template(value, key, fields, path):
    if not isinstance(value, str) or not value.strip():
        raise _config_error(
            f"En «{_display(path)}», «{key}» debe ser un texto no vacío.",
            f"Escriba el texto de «{key}».",
            path,
            key=key,
        )
    try:
        value.format(**{field: "1" for field in fields})
    except (KeyError, IndexError, ValueError) as error:
        allowed = ", ".join(f"{{{field}}}" for field in fields) or "ninguno"
        raise _config_error(
            f"En «{_display(path)}», «{key}» usa un campo entre llaves que no "
            f"existe. Campos que admite: {allowed}.",
            f"Corrija el texto de «{key}».",
            path,
            key=key,
        ) from error
    return value


def _menu(document, path):
    raw_menu = document.get("menu")
    if not isinstance(raw_menu, list):
        raise _menu_error(path, "«menu» debe ser una lista de opciones")
    options = []
    for index, raw_option in enumerate(raw_menu):
        where = f"menu[{index}]"
        if not isinstance(raw_option, dict):
            raise _menu_error(path, f"«{where}» debe ser un objeto", key=where)
        action = raw_option.get("action")
        if action not in _MENU_ACTIONS:
            raise _menu_error(
                path,
                f"«{where}.action» debe ser «overwrite», «rename» o «delete_output» "
                f"(tiene {action!r})",
                key=f"{where}.action",
            )
        if any(option.action == action for option in options):
            raise _menu_error(
                path,
                f"la opción «{action}» está repetida en «menu»",
                key=f"{where}.action",
            )
        options.append(
            ExistingProjectMenuOption(
                action=action,
                label=_template(raw_option.get("label"), f"{where}.label", (), path),
            )
        )
    missing = [action for action in _MENU_ACTIONS if action not in
               {option.action for option in options}]
    if missing:
        raise _menu_error(
            path,
            "a «menu» le falta la opción " + ", ".join(f"«{action}»" for action in missing),
        )
    return tuple(options)


def _menu_error(path, problem, *, key="menu"):
    return _config_error(
        f"En «{_display(path)}», {problem}.",
        "Declare en «menu» una vez cada opción («overwrite», «rename» y "
        "«delete_output») con su «label».",
        path,
        key=key,
    )


@dataclass(frozen=True)
class OutputProject:
    name: str
    path: Path


@dataclass(frozen=True)
class DeletionResult:
    """Projects deleted and those left in part (with the folder that stays)."""

    deleted: tuple[OutputProject, ...]
    partly_deleted: tuple[tuple[OutputProject, Path], ...]


class ProjectInUseError(Exception):
    """A project could not be renamed: one of its files is open."""

    def __init__(self, project):
        super().__init__(project.name)
        self.project = project


class OutputProjects:
    """The project folders of output/ and their deletion."""

    def __init__(self, output_root=OUTPUT_ROOT):
        self.output_root = Path(output_root)

    def projects(self):
        """Every project folder of output/ but the default one, by name."""
        if not self.output_root.is_dir():
            return ()
        return tuple(
            OutputProject(name=entry.name, path=entry)
            for entry in sorted(self.output_root.iterdir(), key=_natural_key)
            if entry.is_dir() and not self._protected(entry)
        )

    def delete(self, projects, deleting_folder):
        """Delete ``projects``; ``deleting_folder`` names each one meanwhile.

        ProjectInUseError, with nothing deleted, when one of them cannot be
        renamed because one of its files is open.
        """
        for project in projects:
            if self._protected(project.path) or not project_folder_in_output(
                project.path, self.output_root
            ):
                raise ValueError(
                    f"«{project.name}» no es un proyecto que se pueda borrar."
                )
        renamed = []
        for project in projects:
            target = self._free_name(project, deleting_folder)
            try:
                project.path.rename(target)
            except PermissionError as error:
                for done, folder in reversed(renamed):
                    folder.rename(done.path)
                raise ProjectInUseError(project) from error
            renamed.append((project, target))
        deleted = []
        partly_deleted = []
        for project, folder in renamed:
            try:
                shutil.rmtree(folder)
            except PermissionError:
                partly_deleted.append((project, folder))
            else:
                deleted.append(project)
        return DeletionResult(
            deleted=tuple(deleted),
            partly_deleted=tuple(partly_deleted),
        )

    def _protected(self, folder):
        # Windows does not tell «DEFAULT_PROJECT» from «default_project».
        return Path(folder).name.casefold() == DEFAULT_PROJECT_NAME.casefold()

    def _free_name(self, project, deleting_folder):
        target = self.output_root / deleting_folder.format(name=project.name)
        number = 2
        while target.exists():
            target = self.output_root / deleting_folder.format(
                name=f"{project.name}_{number}"
            )
            number += 1
        return target


def _natural_key(path):
    return [
        (0, int(part), "") if part.isdigit() else (1, 0, part.casefold())
        for part in re.split(r"(\d+)", path.name)
        if part
    ]


def _plain_folder_name(name):
    return (
        bool(name.strip())
        and name not in (".", "..")
        and "/" not in name
        and "\\" not in name
    )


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


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation="Cargar la configuración de proyecto existente",
        resource=_display(path),
        technical_metadata=(
            {"key": key}
            if key is not None
            else None
        ),
    )
