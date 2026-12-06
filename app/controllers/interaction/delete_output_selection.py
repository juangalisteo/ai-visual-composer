"""ELIMINAR OUTPUT (OUT): menu of the main menu to delete projects of output/.

«Un proyecto» lists the projects with their size and deletes the chosen one;
«Todos los proyectos» says how many there are and their total size. Both ask
«1. Sí · 2. No» before deleting, with no default answer. After deleting, the
folders this program leaves in ComfyUI are emptied too. Texts:
config/delete_output.json (app/managers/output_deletion.py).
"""

from app.managers.output_deletion import (
    MENU_ALL,
    MENU_BACK,
    OutputProjects,
    ProjectInUseError,
    format_mb,
    load_delete_output_settings,
)
from app.shared.comfyui_files import clean_program_folders, load_comfyui_settings


class DeleteOutputSelection:
    """The ELIMINAR OUTPUT menu; it always ends back at the main menu."""

    def __init__(
        self,
        terminal,
        on_cancel,
        settings_loader=load_delete_output_settings,
        projects=None,
        comfyui_cleanup=None,
    ):
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._settings_loader = settings_loader
        self._projects = projects or OutputProjects()
        self._comfyui_cleanup = comfyui_cleanup or _clean_comfyui

    def main_menu_label(self):
        return self._settings_loader().main_menu_label

    def _write(self, message, writer):
        (writer or self._terminal.write)(message)

    def _select(self, items, selector):
        if selector is not None:
            return selector(items)
        return self._terminal.select_from_list(items, self._on_cancel)

    def run(self, writer=None, selector=None):
        settings = self._settings_loader()
        self._write(f"\n{settings.text('title')}\n", writer)
        for index, option in enumerate(settings.menu, start=1):
            self._write(f"{index}. {option.label}", writer)
        action = self._select(
            tuple(option.action for option in settings.menu),
            selector,
        )
        if action == MENU_BACK:
            return
        projects = self._projects.projects()
        if not projects:
            self._write(f"\n{settings.text('no_projects')}", writer)
            return
        if action == MENU_ALL:
            targets, name = self._all_projects(settings, projects, writer)
        else:
            targets, name = self._one_project(settings, projects, writer, selector)
        size = format_mb(sum(project.size_bytes for project in targets))
        if not self._confirm(settings, name, size, writer, selector):
            self._write(f"\n{settings.text('kept')}", writer)
            return
        self._delete(settings, targets, writer)

    def _all_projects(self, settings, projects, writer):
        size = format_mb(sum(project.size_bytes for project in projects))
        if len(projects) == 1:
            self._write(f"\n{settings.text('all_projects_single', size=size)}", writer)
            return projects, settings.text("project_name", name=projects[0].name)
        self._write(
            f"\n{settings.text('all_projects', count=len(projects), size=size)}",
            writer,
        )
        return projects, settings.text("all_projects_name", count=len(projects))

    def _one_project(self, settings, projects, writer, selector):
        self._write(f"\n{settings.text('projects_title')}\n", writer)
        for index, project in enumerate(projects, start=1):
            line = settings.text("project_line", name=project.name, size=project.size_mb)
            self._write(f"{index}. {line}", writer)
        project = self._select(projects, selector)
        return (project,), settings.text("project_name", name=project.name)

    def _confirm(self, settings, name, size, writer, selector):
        """True only after «1. Sí»; there is no default answer."""
        self._write(f"\n{settings.text('confirm', name=name, size=size)}\n", writer)
        self._write(f"1. {settings.text('yes')}", writer)
        self._write(f"2. {settings.text('no')}", writer)
        return self._select((True, False), selector) is True

    def _delete(self, settings, targets, writer):
        try:
            result = self._projects.delete(targets, settings.deleting_folder)
        except ProjectInUseError as error:
            self._write(
                f"\n{settings.text('file_in_use', name=error.project.name)}",
                writer,
            )
            return
        self._write("", writer)
        for project in result.deleted:
            name = settings.text("project_name", name=project.name)
            self._write(settings.text("deleted", name=name), writer)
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
