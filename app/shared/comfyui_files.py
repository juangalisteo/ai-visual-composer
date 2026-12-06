"""Folders of the local ComfyUI and the files this program leaves in them.

``config/comfyui.json`` declares:

- ``input_directory`` and ``output_directory``: the ``input/`` and
  ``output/`` folders of the local ComfyUI. The program copies into the input
  folder the source image of each WAN clip, and ComfyUI saves into the output
  folder every image and clip it generates.
- ``cleanup_after_copy``: true to delete, as soon as each image or clip has
  been copied into the project, the files this program left in those folders;
  false to keep them there.
- ``cleanup``: how a deletion is retried and where the program's folders are:
  ``retry_attempts`` (tries of each deletion, 1 or more) and
  ``retry_wait_seconds`` (wait between tries) for a file ComfyUI still has
  open; ``pending_file`` (JSON where a job folder that still could not be
  deleted is noted, to delete it when the next video starts or with
  «Eliminar output» of PROYECTO); ``program_folders``: for
  ``input_directory`` and ``output_directory``, the names of the folders this
  program creates there («Eliminar output» empties them; nothing else of
  ComfyUI is touched).

Every key is required: the code never invents a value.

Each image or clip leaves its files in a folder of its own job (a new
technical name), so the cleanup only ever deletes what that job created: the
job folder with what is inside and the empty folders above it that did not
exist before the job. A deletion that fails is tried again; if it still
fails, the job folder is noted in ``pending_file`` without a warning. Only
when it cannot be noted, or a noted folder still cannot be deleted later,
is there a short warning: the run goes on.
"""

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger


COMFYUI_SETTINGS_PATH = Path("config/comfyui.json")

# Folder keys, with what each one names (for the user, in the CONFIG error).
_DIRECTORY_KEYS = (
    ("input_directory", "la carpeta input/ de ComfyUI"),
    ("output_directory", "la carpeta output/ de ComfyUI"),
)
_CLEANUP_KEY = "cleanup_after_copy"
_CLEANUP_SECTION = "cleanup"
_PENDING_KEY = "pending"
# Waits between tries; tests replace it.
_sleep = time.sleep


@dataclass(frozen=True)
class ComfyUICleanupSettings:
    """«cleanup» of config/comfyui.json: retries, pending file, own folders."""

    retry_attempts: int
    retry_wait_seconds: float
    pending_file: Path
    input_folders: tuple[str, ...]
    output_folders: tuple[str, ...]


@dataclass(frozen=True)
class ComfyUISettings:
    input_directory: Path
    output_directory: Path
    cleanup_after_copy: bool
    cleanup: ComfyUICleanupSettings

    def program_folders(self):
        """The folders this program creates in ComfyUI, input first."""
        return tuple(
            self.input_directory / name for name in self.cleanup.input_folders
        ) + tuple(
            self.output_directory / name for name in self.cleanup.output_folders
        )


def load_comfyui_settings(path=COMFYUI_SETTINGS_PATH) -> ComfyUISettings:
    """ComfyUI folders and cleanup setting declared in ``config/comfyui.json``."""
    path = Path(path)
    document = _load(path)
    directories = {}
    for key, meaning in _DIRECTORY_KEYS:
        value = _require_key(document, key, path)
        if not isinstance(value, str) or not value.strip():
            raise _config_error(
                f"En «{_display(path)}», «{key}» debe ser un texto no vacío.",
                f"Escriba en «{key}» la ruta de {meaning}.",
                path,
                key=key,
            )
        directories[key] = Path(value.strip())
    cleanup = _require_key(document, _CLEANUP_KEY, path)
    if not isinstance(cleanup, bool):
        raise _config_error(
            f"En «{_display(path)}», «{_CLEANUP_KEY}» debe ser true o false.",
            f"Escriba true en «{_CLEANUP_KEY}» para borrar de ComfyUI lo que "
            "deja el programa una vez copiado al proyecto, o false para "
            "conservarlo.",
            path,
            key=_CLEANUP_KEY,
        )
    return ComfyUISettings(
        cleanup_after_copy=cleanup,
        cleanup=_cleanup_settings(document, path),
        **directories,
    )


def _cleanup_settings(document, path):
    section = _require_key(document, _CLEANUP_SECTION, path)
    if not isinstance(section, dict):
        raise _config_error(
            f"En «{_display(path)}», «{_CLEANUP_SECTION}» debe ser un objeto.",
            "Escriba entre llaves { } «retry_attempts», «retry_wait_seconds», "
            "«pending_file» y «program_folders».",
            path,
            key=_CLEANUP_SECTION,
        )
    attempts = _require_key(section, "retry_attempts", path, "cleanup.retry_attempts")
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1:
        raise _config_error(
            f"En «{_display(path)}», «cleanup.retry_attempts» debe ser un "
            "entero de 1 o más.",
            "Escriba, por ejemplo, 5.",
            path,
            key="cleanup.retry_attempts",
        )
    wait = _require_key(
        section, "retry_wait_seconds", path, "cleanup.retry_wait_seconds"
    )
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
        raise _config_error(
            f"En «{_display(path)}», «cleanup.retry_wait_seconds» debe ser un "
            "número de 0 o más.",
            "Escriba, por ejemplo, 1.0.",
            path,
            key="cleanup.retry_wait_seconds",
        )
    pending = _require_key(section, "pending_file", path, "cleanup.pending_file")
    if not isinstance(pending, str) or not pending.strip():
        raise _config_error(
            f"En «{_display(path)}», «cleanup.pending_file» debe ser un texto "
            "no vacío.",
            "Escriba la ruta del archivo JSON de lo que falta por borrar.",
            path,
            key="cleanup.pending_file",
        )
    folders = _require_key(
        section, "program_folders", path, "cleanup.program_folders"
    )
    if not isinstance(folders, dict):
        raise _config_error(
            f"En «{_display(path)}», «cleanup.program_folders» debe ser un "
            "objeto.",
            "Escriba en «input_directory» y «output_directory» los nombres de "
            "las carpetas que crea el programa en ComfyUI.",
            path,
            key="cleanup.program_folders",
        )
    return ComfyUICleanupSettings(
        retry_attempts=attempts,
        retry_wait_seconds=float(wait),
        pending_file=Path(pending.strip()),
        input_folders=_folder_names(folders, "input_directory", path),
        output_folders=_folder_names(folders, "output_directory", path),
    )


def _folder_names(folders, key, path):
    where = f"cleanup.program_folders.{key}"
    names = _require_key(folders, key, path, where)
    valid = isinstance(names, list) and all(
        isinstance(name, str)
        and name.strip()
        and name.strip() not in (".", "..")
        and "/" not in name
        and "\\" not in name
        for name in names
    )
    if not valid:
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser una lista de nombres de "
            "carpeta (sin «/» ni «\\»).",
            f"Escriba en «{where}» el nombre de cada carpeta que crea el "
            "programa, por ejemplo «aivc_flux».",
            path,
            key=where,
        )
    return tuple(name.strip() for name in names)


@dataclass(frozen=True)
class ComfyUIJobFolder:
    """Folder of one job inside a ComfyUI folder.

    ``path`` is the job folder (with a new technical name, so this execution
    creates it) and ``existing`` the closest folder above it that already
    existed before the job (or the ComfyUI folder itself).
    """

    path: Path
    existing: Path

    @classmethod
    def before_creating(cls, root, relative_path):
        """Job folder ``root/relative_path``, read before anything is created."""
        relative = PurePosixPath(Path(relative_path).as_posix())
        if (
            not relative.parts
            or relative.is_absolute()
            or ".." in relative.parts
        ):
            raise ValueError(
                "La carpeta del trabajo debe quedar dentro de la carpeta de "
                f"ComfyUI: {relative_path}"
            )
        root = Path(root)
        path = root.joinpath(*relative.parts)
        existing = path.parent
        while existing != root and not existing.is_dir():
            existing = existing.parent
        return cls(path=path, existing=existing)

    def contains(self, path) -> bool:
        path = Path(path).resolve()
        return self.path.resolve() in (path, *path.parents)

    def remove(self, settings):
        """Delete the job folder and the empty folders the job created above it.

        Never ``existing`` nor anything above it, and never a folder that is
        not empty. A file still open is tried again (``settings.cleanup``);
        if it still fails, the folder is noted to delete it later, without a
        warning. The run always goes on.
        """
        error = self._remove_with_retries(settings.cleanup)
        if error is None:
            return
        if not _note_pending(self, settings.cleanup):
            _warn_not_deleted(self.path, error)

    def _remove_with_retries(self, cleanup):
        """None once deleted; the last error after every try failed."""
        for attempt in range(cleanup.retry_attempts):
            if attempt:
                _sleep(cleanup.retry_wait_seconds)
            try:
                self._remove_once()
            except OSError as error:
                last_error = error
            else:
                return None
        return last_error

    def _remove_once(self):
        if self.path.exists():
            shutil.rmtree(self.path)
        current = self.path.parent
        while current != self.existing and self.existing in current.parents:
            if current.is_dir():
                if any(current.iterdir()):
                    return
                current.rmdir()
            current = current.parent


def clean_pending(settings):
    """Delete the job folders noted in ``pending_file`` (next video, «Eliminar output»).

    Only a folder inside one of the program's folders of ComfyUI is deleted;
    any other entry is dropped. What still cannot be deleted stays noted and
    gives one short warning.
    """
    cleanup = settings.cleanup
    entries = _read_pending(cleanup.pending_file)
    if entries is None:
        return
    remaining = []
    for job in entries:
        if not _inside_program_folders(job.path, settings):
            continue
        error = job._remove_with_retries(cleanup)
        if error is not None:
            remaining.append(job)
            _warn_not_deleted(job.path, error, short=True)
    _write_pending(cleanup.pending_file, remaining)


def clean_program_folders(settings):
    """«Eliminar output» of PROYECTO: what is noted, then every program folder.

    Only the folders of ``cleanup.program_folders``; nothing else of ComfyUI.
    A folder still in use is noted and deleted later.
    """
    clean_pending(settings)
    for folder in settings.program_folders():
        if not folder.exists():
            continue
        ComfyUIJobFolder(path=folder, existing=folder.parent).remove(settings)


def _inside_program_folders(path, settings):
    path = Path(path).resolve()
    return any(
        folder.resolve() in (path, *path.parents)
        for folder in settings.program_folders()
    )


def _read_pending(pending_file):
    """Noted job folders; None when there is no pending file."""
    if not pending_file.is_file():
        return None
    try:
        document = json.loads(pending_file.read_text(encoding="utf-8"))
        return [
            ComfyUIJobFolder(path=Path(entry["path"]), existing=Path(entry["existing"]))
            for entry in document[_PENDING_KEY]
        ]
    except (OSError, ValueError, KeyError, TypeError):
        # Our own note, unreadable: nothing in it can be trusted.
        return []


def _write_pending(pending_file, jobs):
    """Keep ``jobs`` noted; no file when nothing is left. False if it fails."""
    try:
        if not jobs:
            if pending_file.exists():
                pending_file.unlink()
            return True
        pending_file.parent.mkdir(parents=True, exist_ok=True)
        pending_file.write_text(
            json.dumps(
                {
                    _PENDING_KEY: [
                        {
                            "path": job.path.as_posix(),
                            "existing": job.existing.as_posix(),
                        }
                        for job in jobs
                    ]
                },
                ensure_ascii=False,
                indent=4,
            )
            + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def _note_pending(job, cleanup):
    jobs = _read_pending(cleanup.pending_file) or []
    if job not in jobs:
        jobs.append(job)
    return _write_pending(cleanup.pending_file, jobs)


def _warn_not_deleted(path, error, short=False):
    path = Path(path).as_posix()
    if short:
        ProgressLogger.warning(
            f"No se pudo borrar de ComfyUI «{path}»: sigue en uso. "
            "Puede borrarlo a mano."
        )
        return
    reason = getattr(error, "strerror", None) or str(error)
    ProgressLogger.warning(
        f"No se pudo borrar de ComfyUI «{path}» ({reason}). "
        "La ejecución sigue; puede borrarlo a mano."
    )


def _load(path):
    if not path.is_file():
        raise _config_error(
            "Falta el archivo de configuración de ComfyUI "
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


def _require_key(document, key, path, where=None):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{where or key}».",
            f"Añada «{where or key}» al archivo.",
            path,
            key=where or key,
        )
    return document[key]


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation="Cargar configuración de ComfyUI",
        resource=_display(path),
        technical_metadata=(
            {"key": key}
            if key is not None
            else None
        ),
    )
