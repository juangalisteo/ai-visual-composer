"""ELIMINAR OUTPUT (OUT): delete one project or every project of output/.

``config/delete_output.json`` declares the texts of the menu: the label of
the main menu (``main_menu_label``), the ``title`` and the ``menu`` options
in their order (each with its ``action``: ``one``, ``all`` or ``back``, and
its ``label``), and the texts shown on the way (``projects_title``,
``project_line``, ``no_projects``, ``all_projects``, ``all_projects_single``,
``project_name``, ``all_projects_name``, ``confirm``, ``yes``, ``no``,
``deleted``, ``kept``, ``file_in_use``, ``partly_deleted``) and
``deleting_folder``, the name a project takes while it is deleted. The
templates take the fields in braces of ``_TEMPLATE_FIELDS``. Every key is
required: the code never invents a value.

The project of output/ used without a name (``DEFAULT_PROJECT_NAME``) is never
listed nor deleted. A project is first renamed to its ``deleting_folder``
name: Windows refuses that while one of its files is open, and then nothing is
deleted. With several projects, every one is renamed before any is deleted;
if one cannot be renamed, the others get their name back.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil

from app.managers.output_manager import OUTPUT_ROOT, project_folder_in_output
from app.managers.project_manager import DEFAULT_PROJECT_NAME
from app.shared.operational_error import create_operational_error


DELETE_OUTPUT_SETTINGS_PATH = Path("config/delete_output.json")
MENU_ONE = "one"
MENU_ALL = "all"
MENU_BACK = "back"
_MENU_ACTIONS = (MENU_ONE, MENU_ALL, MENU_BACK)
# Fields each template takes (and the only ones it may use).
_TEMPLATE_FIELDS = {
    "main_menu_label": (),
    "title": (),
    "projects_title": (),
    "project_line": ("name", "size"),
    "no_projects": (),
    "all_projects": ("count", "size"),
    "all_projects_single": ("size",),
    "project_name": ("name",),
    "all_projects_name": ("count",),
    "confirm": ("name", "size"),
    "yes": (),
    "no": (),
    "deleted": ("name",),
    "kept": (),
    "file_in_use": ("name",),
    "partly_deleted": ("name", "folder"),
    "deleting_folder": ("name",),
}
_BYTES_PER_MB = 1024 * 1024


@dataclass(frozen=True)
class DeleteOutputMenuOption:
    action: str
    label: str


@dataclass(frozen=True)
class DeleteOutputSettings:
    """Texts of ELIMINAR OUTPUT (config/delete_output.json)."""

    menu: tuple[DeleteOutputMenuOption, ...]
    texts: dict

    def text(self, key, **fields):
        return self.texts[key].format(**fields)

    @property
    def main_menu_label(self):
        return self.texts["main_menu_label"]

    @property
    def deleting_folder(self):
        """Template of the name a project takes while it is deleted."""
        return self.texts["deleting_folder"]


def load_delete_output_settings(path=DELETE_OUTPUT_SETTINGS_PATH):
    """The texts of ELIMINAR OUTPUT declared in ``config/delete_output.json``."""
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
    return DeleteOutputSettings(menu=_menu(document, path), texts=texts)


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
                f"«{where}.action» debe ser «one», «all» o «back» "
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
            DeleteOutputMenuOption(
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
        "Declare en «menu» una vez cada opción («one», «all» y «back») con su "
        "«label».",
        path,
        key=key,
    )


@dataclass(frozen=True)
class OutputProject:
    name: str
    path: Path
    size_bytes: int

    @property
    def size_mb(self):
        return format_mb(self.size_bytes)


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


def format_mb(size_bytes):
    """Megabytes with one decimal and a decimal comma: «12,5»."""
    return f"{size_bytes / _BYTES_PER_MB:.1f}".replace(".", ",")


class OutputProjects:
    """The project folders of output/ and their deletion."""

    def __init__(self, output_root=OUTPUT_ROOT):
        self.output_root = Path(output_root)

    def projects(self):
        """Every project folder of output/ but the default one, by name."""
        if not self.output_root.is_dir():
            return ()
        return tuple(
            OutputProject(
                name=entry.name,
                path=entry,
                size_bytes=_folder_size(entry),
            )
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


def _folder_size(folder):
    """Bytes of every file inside ``folder``; links are not followed."""
    total = 0
    for root, folders, files in os.walk(folder):
        folders[:] = [
            name
            for name in folders
            if not os.path.isjunction(os.path.join(root, name))
            and not os.path.islink(os.path.join(root, name))
        ]
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue
    return total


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
        operation="Cargar la configuración de Eliminar output",
        resource=_display(path),
        technical_metadata=(
            {"key": key}
            if key is not None
            else None
        ),
    )
