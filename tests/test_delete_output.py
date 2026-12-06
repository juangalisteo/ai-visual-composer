"""ELIMINAR OUTPUT (OUT): one project or all, always after «1. Sí · 2. No».

Every test works on a temporary output/ folder: never on the real one.
default_project is never listed nor deleted; a project with a file open in
another program is not touched at all.
"""

import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.controllers.interaction.delete_output_selection import (
    DeleteOutputSelection,
)
from app.controllers.interaction.terminal import Terminal
from app.controllers.run_controller import RunController
from app.managers import output_deletion
from app.managers.output_deletion import (
    OutputProjects,
    ProjectInUseError,
    format_mb,
    load_delete_output_settings,
)
from app.shared.operational_error import OperationalError
from tests.test_menu_helpers import MenuAnswers, Typed


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY_ROOT / "config" / "delete_output.json"
MB = 1024 * 1024


def _settings():
    return load_delete_output_settings(SETTINGS)


def _project(root, name, sizes=(MB,)):
    folder = root / name
    (folder / "test_sub").mkdir(parents=True)
    for index, size in enumerate(sizes):
        target = folder / ("test_sub" if index % 2 else ".") / f"test_file_{index}.bin"
        target.write_bytes(b"x" * size)
    return folder


@pytest.fixture
def output_root(tmp_path):
    """output/ with two projects, default_project and a loose file."""
    root = tmp_path / "output"
    root.mkdir()
    _project(root, "test_project_2", sizes=(MB, MB // 2))
    _project(root, "test_project_10", sizes=(3 * MB,))
    _project(root, "default_project", sizes=(MB,))
    (root / "test_loose_file.txt").write_text("x", encoding="utf-8")
    return root


def _tree(root):
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*"))


# --- config/delete_output.json ---------------------------------------------


def test_the_repository_texts_are_the_ones_of_the_menu():
    settings = _settings()

    assert settings.main_menu_label == "Eliminar output"
    assert settings.text("title") == "ELIMINAR OUTPUT"
    assert [(option.action, option.label) for option in settings.menu] == [
        ("one", "Un proyecto"),
        ("all", "Todos los proyectos"),
        ("back", "Volver"),
    ]
    assert settings.text(
        "confirm", name=settings.text("project_name", name="1"), size="3,5"
    ) == "¿Seguro que quieres borrar «1» (3,5 MB)?"
    assert (settings.text("yes"), settings.text("no")) == ("Sí", "No")


def _document():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def _config_error(tmp_path, document):
    path = tmp_path / "delete_output.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(OperationalError) as caught:
        load_delete_output_settings(path)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context.user_message


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.pop("confirm"), "no declara «confirm»"),
        (lambda d: d.__setitem__("title", " "), "«title» debe ser un texto no vacío"),
        (lambda d: d.__setitem__("confirm", "Borrar {project}"), "«confirm» usa un campo"),
        (lambda d: d.__setitem__("kept", "Nada {name}"), "«kept» usa un campo"),
        (lambda d: d.__setitem__("deleting_folder", "{name}"), "«deleting_folder» debe dar un nombre"),
        (lambda d: d.__setitem__("deleting_folder", "x/{name}"), "«deleting_folder» debe dar un nombre"),
        (lambda d: d.__setitem__("menu", {}), "«menu» debe ser una lista"),
        (lambda d: d["menu"].__setitem__(0, "x"), "«menu[0]» debe ser un objeto"),
        (lambda d: d["menu"][0].__setitem__("action", "x"), "«menu[0].action» debe ser"),
        (lambda d: d["menu"].append({"action": "all", "label": "X"}), "«all» está repetida"),
        (lambda d: d["menu"].pop(2), "le falta la opción «back»"),
        (lambda d: d["menu"][1].__setitem__("label", ""), "«menu[1].label» debe ser un texto"),
    ],
)
def test_each_wrong_value_is_a_spanish_config_error(tmp_path, change, message):
    document = _document()
    change(document)

    assert message in _config_error(tmp_path, document)


def test_a_missing_or_broken_file_is_a_config_error(tmp_path):
    with pytest.raises(OperationalError, match="Falta el archivo de configuración"):
        load_delete_output_settings(tmp_path / "missing.json")
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(OperationalError, match="no es un JSON válido"):
        load_delete_output_settings(path)


# --- The projects of output/ ----------------------------------------------------


def test_the_list_has_every_project_but_default_project_in_natural_order(output_root):
    projects = OutputProjects(output_root).projects()

    assert [(project.name, project.size_bytes) for project in projects] == [
        ("test_project_2", MB + MB // 2),
        ("test_project_10", 3 * MB),
    ]
    assert [project.size_mb for project in projects] == ["1,5", "3,0"]


def test_default_project_is_not_listed_whatever_its_case(tmp_path):
    root = tmp_path / "output"
    _project(root, "DEFAULT_PROJECT")

    assert OutputProjects(root).projects() == ()


def test_without_output_there_is_no_project(tmp_path):
    assert OutputProjects(tmp_path / "missing").projects() == ()


def test_megabytes_have_one_decimal_and_a_comma():
    assert format_mb(0) == "0,0"
    assert format_mb(MB * 12.25) == "12,2"
    assert format_mb(MB * 1024) == "1024,0"


def test_deleting_one_project_leaves_the_rest(output_root):
    projects = OutputProjects(output_root)
    first, second = projects.projects()

    result = projects.delete((first,), "{name}.test_deleting")

    assert result.deleted == (first,) and result.partly_deleted == ()
    assert not first.path.exists()
    assert second.path.is_dir()
    assert (output_root / "default_project" / "test_file_0.bin").is_file()
    assert (output_root / "test_loose_file.txt").is_file()


def test_deleting_every_project_never_deletes_default_project(output_root):
    projects = OutputProjects(output_root)

    result = projects.delete(projects.projects(), "{name}.test_deleting")

    assert len(result.deleted) == 2
    assert _tree(output_root) == [
        "default_project",
        "default_project/test_file_0.bin",
        "default_project/test_sub",
        "test_loose_file.txt",
    ]


def test_default_project_is_refused_even_if_asked(output_root):
    projects = OutputProjects(output_root)
    default = output_deletion.OutputProject(
        name="default_project",
        path=output_root / "default_project",
        size_bytes=MB,
    )
    before = _tree(output_root)

    with pytest.raises(ValueError, match="no es un proyecto que se pueda borrar"):
        projects.delete(projects.projects() + (default,), "{name}.test_deleting")

    assert _tree(output_root) == before


def test_a_folder_outside_output_is_refused(output_root, tmp_path):
    outside = _project(tmp_path, "test_outside")
    project = output_deletion.OutputProject("test_outside", outside, MB)

    with pytest.raises(ValueError):
        OutputProjects(output_root).delete((project,), "{name}.test_deleting")

    assert outside.is_dir()


def _refuse_rename_of(monkeypatch, name):
    real_rename = Path.rename

    def rename(self, target):
        if self.name == name:
            raise PermissionError(5, "Acceso denegado", str(self))
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", rename)


def test_a_project_with_a_file_open_is_not_touched(output_root, monkeypatch):
    projects = OutputProjects(output_root)
    before = _tree(output_root)
    _refuse_rename_of(monkeypatch, "test_project_10")

    with pytest.raises(ProjectInUseError) as caught:
        projects.delete(projects.projects(), "{name}.test_deleting")

    assert caught.value.project.name == "test_project_10"
    # test_project_2 was already renamed: it gets its name back.
    assert _tree(output_root) == before


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename it")
def test_a_really_open_file_stops_the_deletion_before_anything_is_deleted(output_root):
    projects = OutputProjects(output_root)
    before = _tree(output_root)

    with (output_root / "test_project_10" / "test_file_0.bin").open("rb"):
        with pytest.raises(ProjectInUseError):
            projects.delete(projects.projects(), "{name}.test_deleting")

    assert _tree(output_root) == before


def test_a_deletion_left_in_part_says_where_the_rest_is(output_root, monkeypatch):
    projects = OutputProjects(output_root)
    first, second = projects.projects()
    real_rmtree = output_deletion.shutil.rmtree

    def rmtree(path, *args, **kwargs):
        if Path(path).name.startswith("test_project_10"):
            raise PermissionError(32, "En uso", str(path))
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(output_deletion.shutil, "rmtree", rmtree)
    result = projects.delete((first, second), "{name}.test_deleting")

    assert result.deleted == (first,)
    assert result.partly_deleted == (
        (second, output_root / "test_project_10.test_deleting"),
    )


def test_the_deleting_name_never_takes_an_existing_folder(output_root):
    projects = OutputProjects(output_root)
    (output_root / "test_project_2.test_deleting").mkdir()
    (output_root / "test_project_2.test_deleting" / "test_keep.txt").write_text("x")
    target = next(p for p in projects.projects() if p.name == "test_project_2")

    projects.delete((target,), "{name}.test_deleting")

    assert (output_root / "test_project_2.test_deleting" / "test_keep.txt").is_file()
    assert not (output_root / "test_project_2").exists()


# --- The ELIMINAR OUTPUT menu -------------------------------------------------


def _menu(output_root, *answers):
    """The menu with a real Terminal that reads ``answers`` as typed."""
    typed = list(answers)
    shown = []
    terminal = Terminal(reader=lambda prompt: typed.pop(0), writer=shown.append)
    cleanup = Mock()
    selection = DeleteOutputSelection(
        terminal,
        on_cancel=Mock(side_effect=AssertionError("No debe cancelar")),
        settings_loader=_settings,
        projects=OutputProjects(output_root),
        comfyui_cleanup=cleanup,
    )
    return selection, shown, cleanup, typed


def test_volver_deletes_nothing(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "3")
    before = _tree(output_root)

    selection.run()

    assert shown == [
        "\nELIMINAR OUTPUT\n",
        "1. Un proyecto",
        "2. Todos los proyectos",
        "3. Volver",
    ]
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_one_project_lists_them_with_their_size_and_deletes_the_chosen_one(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "1", "2", "1")

    selection.run()

    assert shown[4:] == [
        "\nPROYECTOS\n",
        "1. test_project_2 (1,5 MB)",
        "2. test_project_10 (3,0 MB)",
        "\n¿Seguro que quieres borrar «test_project_10» (3,0 MB)?\n",
        "1. Sí",
        "2. No",
        "",
        "Borrado: «test_project_10».",
    ]
    assert not (output_root / "test_project_10").exists()
    assert (output_root / "test_project_2").is_dir()
    assert (output_root / "default_project").is_dir()
    cleanup.assert_called_once_with()


def test_no_deletes_nothing_and_cleans_nothing(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "1", "2", "2")
    before = _tree(output_root)

    selection.run()

    assert shown[-1] == "\nNo se ha borrado nada."
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_the_confirmation_has_no_default_answer(output_root):
    selection, shown, cleanup, typed = _menu(output_root, "1", "1", "", "s", "3", "2")
    before = _tree(output_root)

    selection.run()

    assert typed == []
    assert shown.count("\nOpción no válida.") == 3
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_all_projects_says_how_many_and_their_total_and_asks(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "2", "1")

    selection.run()

    assert shown[4:] == [
        "\nHay 2 proyectos en output/: 4,5 MB en total.",
        "\n¿Seguro que quieres borrar los 2 proyectos (4,5 MB)?\n",
        "1. Sí",
        "2. No",
        "",
        "Borrado: «test_project_2».",
        "Borrado: «test_project_10».",
    ]
    assert _tree(output_root) == [
        "default_project",
        "default_project/test_file_0.bin",
        "default_project/test_sub",
        "test_loose_file.txt",
    ]
    cleanup.assert_called_once_with()


def test_all_projects_with_no_keeps_everything(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "2", "2")
    before = _tree(output_root)

    selection.run()

    assert shown[-1] == "\nNo se ha borrado nada."
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_all_projects_with_only_one_names_it(tmp_path):
    root = tmp_path / "output"
    _project(root, "test_only")
    selection, shown, cleanup, _ = _menu(root, "2", "1")

    selection.run()

    assert shown[4:6] == [
        "\nHay 1 proyecto en output/: 1,0 MB.",
        "\n¿Seguro que quieres borrar «test_only» (1,0 MB)?\n",
    ]
    assert not (root / "test_only").exists()


@pytest.mark.parametrize("answer", ["1", "2"])
def test_with_no_project_it_says_so_and_goes_back(tmp_path, answer):
    root = tmp_path / "output"
    _project(root, "default_project")
    selection, shown, cleanup, typed = _menu(root, answer)

    selection.run()

    assert shown[-1] == "\nNo hay proyectos en output/."
    assert typed == []
    assert (root / "default_project").is_dir()
    cleanup.assert_not_called()


def test_a_file_open_in_another_program_is_said_clearly(output_root, monkeypatch):
    selection, shown, cleanup, _ = _menu(output_root, "1", "1", "1")
    before = _tree(output_root)
    _refuse_rename_of(monkeypatch, "test_project_2")

    selection.run()

    assert shown[-1] == (
        "\nNo se puede borrar «test_project_2»: uno de sus archivos está "
        "abierto en otro programa. No se ha borrado nada; cierra ese archivo "
        "y vuelve a intentarlo."
    )
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_the_default_comfyui_cleanup_empties_the_program_folders(monkeypatch):
    from app.controllers.interaction import delete_output_selection

    settings = Mock()
    monkeypatch.setattr(delete_output_selection, "load_comfyui_settings", lambda: settings)
    cleaned = Mock()
    monkeypatch.setattr(delete_output_selection, "clean_program_folders", cleaned)

    delete_output_selection._clean_comfyui()

    cleaned.assert_called_once_with(settings)


# --- Main menu ------------------------------------------------------------------


def test_the_main_menu_has_it_sixth_and_goes_back_to_it(output_root):
    answers = MenuAnswers(
        "Eliminar output",
        "Un proyecto",
        "test_project_2 (1,5 MB)",
        "Sí",
        "Eliminar output",
        "Volver",
        "Traductor",
        Typed("0"),
    )
    terminal = Terminal(reader=answers.read, writer=answers.write)
    cleanup = Mock()
    controller = RunController(
        terminal=terminal,
        delete_output_selection=DeleteOutputSelection(
            terminal,
            on_cancel=Mock(),
            settings_loader=_settings,
            projects=OutputProjects(output_root),
            comfyui_cleanup=cleanup,
        ),
    )

    with pytest.raises(OperationalError, match="cancelada"):
        controller.run()

    assert answers.messages[:7] == [
        "\nAI VISUAL COMPOSER\n",
        "1. Guion",
        "2. Imagen",
        "3. Video",
        "4. Studio",
        "5. Traductor",
        "6. Eliminar output",
    ]
    assert answers.messages.count("\nAI VISUAL COMPOSER\n") == 3
    assert not (output_root / "test_project_2").exists()
    assert (output_root / "test_project_10").is_dir()
    cleanup.assert_called_once_with()
