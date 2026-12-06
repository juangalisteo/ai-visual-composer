"""PROYECTO with a name that already exists (OUT2).

«Sobrescribir» and «Poner otro nombre» only answer: main.py overwrites once
the request is complete. «Eliminar output» asks «1. Sí · 2. No» once, with no
default answer; only «Sí» deletes every project of output/ but
default_project and then empties the folders this program leaves in ComfyUI.
Texts: config/existing_project.json (app/managers/output_deletion.py).
"""

from app.managers.output_deletion import (
    MENU_DELETE_OUTPUT,
    OutputProjects,
    ProjectInUseError,
    load_existing_project_settings,
)
from app.shared.comfyui_files import clean_program_folders, load_comfyui_settings


class ExistingProjectSelection:
    """The menu of PROYECTO when the project folder already exists."""

    def __init__(
        self,
        terminal,
        on_cancel,
        settings_loader=load_existing_project_settings,
        projects=None,
        comfyui_cleanup=None,
    ):
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._settings_loader = settings_loader
        self._projects = projects or OutputProjects()
        self._comfyui_cleanup = comfyui_cleanup or _clean_comfyui

    def _write(self, message, writer):
        (writer or self._terminal.write)(message)

    def ask(self, project_name, writer=None):
        """The ``action`` chosen: ``overwrite``, ``rename`` or ``delete_output``.

        With ``delete_output`` the deletion has already been asked (and done
        only after «Sí»); the caller looks again whether the project exists.
        """
        settings = self._settings_loader()
        self._write(f"\n{settings.text('title', name=project_name)}\n", writer)
        for index, option in enumerate(settings.menu, start=1):
            self._write(f"{index}. {option.label}", writer)
        action = self._read_option(
            settings,
            tuple(option.action for option in settings.menu),
            writer,
        )
        if action == MENU_DELETE_OUTPUT:
            self._delete_output(settings, writer)
        return action

    def _read_option(self, settings, values, writer):
        """The value of the number typed; there is no default answer."""
        numbered = {str(index): value for index, value in enumerate(values, start=1)}
        while True:
            option = self._terminal.read("\n> ").strip()
            if option == "0":
                self._on_cancel()
            if option in numbered:
                return numbered[option]
            self._write(f"\n{settings.text('invalid_option')}", writer)

    def _delete_output(self, settings, writer):
        self._write(f"\n{settings.text('confirm')}\n", writer)
        self._write(f"1. {settings.text('yes')}", writer)
        self._write(f"2. {settings.text('no')}", writer)
        if self._read_option(settings, (True, False), writer) is not True:
            self._write(f"\n{settings.text('kept')}", writer)
            return
        projects = self._projects.projects()
        if not projects:
            self._write(f"\n{settings.text('no_projects')}", writer)
        try:
            result = self._projects.delete(projects, settings.deleting_folder)
        except ProjectInUseError as error:
            self._write(
                f"\n{settings.text('file_in_use', name=error.project.name)}",
                writer,
            )
            return
        if projects:
            self._write("", writer)
        for project in result.deleted:
            self._write(settings.text("deleted", name=project.name), writer)
        for project, folder in result.partly_deleted:
            self._write(
                settings.text(
                    "partly_deleted",
                    name=project.name,
                    folder=folder.as_posix(),
                ),
                writer,
            )
        self._comfyui_cleanup()


def _clean_comfyui():
    clean_program_folders(load_comfyui_settings())
