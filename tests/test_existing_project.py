"""PROYECTO with a name that already exists: «Sobrescribir · Poner otro nombre ·
Eliminar output» (OUT2).

«Eliminar output» asks «1. Sí · 2. No» once, with no default answer. Only
«Sí» deletes: every project of output/ but default_project, then the folders
of the program in ComfyUI, and the video goes on with that name. Every test
works on a temporary output/ folder: never on the real one. A project with a
file open in another program is not touched at all.
"""

import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.controllers.interaction.existing_project_selection import (
    ExistingProjectSelection,
)
from app.controllers.interaction.terminal import Terminal
from app.controllers.run_controller import RunController
from app.managers import output_deletion
from app.managers.output_deletion import (
    OutputProjects,
    ProjectInUseError,
    load_existing_project_settings,
)
from app.shared.operational_error import OperationalError
from tests.test_menu_helpers import MenuAnswers, Typed


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY_ROOT / "config" / "existing_project.json"
DELETED = "{name}.test_deleting"


def _settings():
    return load_existing_project_settings(SETTINGS)


def _project(root, name):
    folder = root / name
    (folder / "test_sub").mkdir(parents=True)
    (folder / "test_file.bin").write_bytes(b"x")
    (folder / "test_sub" / "test_file.bin").write_bytes(b"y")
    return folder


@pytest.fixture
def output_root(tmp_path):
    """output/ with two projects, default_project and a loose file."""
    root = tmp_path / "output"
    root.mkdir()
    _project(root, "test_project_2")
    _project(root, "test_project_10")
    _project(root, "default_project")
    (root / "test_loose_file.txt").write_text("x", encoding="utf-8")
    return root


def _tree(root):
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*"))


ONLY_DEFAULT_PROJECT = [
    "default_project",
    "default_project/test_file.bin",
    "default_project/test_sub",
    "default_project/test_sub/test_file.bin",
    "test_loose_file.txt",
]


# --- config/existing_project.json --------------------------------------------


def test_the_repository_texts_are_the_ones_of_the_menu():
    settings = _settings()

    assert settings.text("title", name="1") == "El proyecto «1» ya existe."
    assert [(option.action, option.label) for option in settings.menu] == [
        ("overwrite", "Sobrescribir"),
        ("rename", "Poner otro nombre"),
        ("delete_output", "Eliminar output"),
    ]
    assert settings.text("confirm") == "¿Eliminar?"
    assert (settings.text("yes"), settings.text("no")) == ("Sí", "No")
    assert settings.text("invalid_option") == "Opción no válida."


def _document():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def _config_error(tmp_path, document):
    path = tmp_path / "existing_project.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(OperationalError) as caught:
        load_existing_project_settings(path)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context.user_message


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.pop("confirm"), "no declara «confirm»"),
        (lambda d: d.__setitem__("title", " "), "«title» debe ser un texto no vacío"),
        (lambda d: d.__setitem__("title", "{project}"), "«title» usa un campo"),
        (lambda d: d.__setitem__("confirm", "¿{name}?"), "«confirm» usa un campo"),
        (lambda d: d.__setitem__("kept", "Nada {name}"), "«kept» usa un campo"),
        (lambda d: d.__setitem__("deleting_folder", "{name}"), "«deleting_folder» debe dar un nombre"),
        (lambda d: d.__setitem__("deleting_folder", "x/{name}"), "«deleting_folder» debe dar un nombre"),
        (lambda d: d.__setitem__("menu", {}), "«menu» debe ser una lista"),
        (lambda d: d["menu"].__setitem__(0, "x"), "«menu[0]» debe ser un objeto"),
        (lambda d: d["menu"][0].__setitem__("action", "x"), "«menu[0].action» debe ser"),
        (lambda d: d["menu"].append({"action": "rename", "label": "X"}), "«rename» está repetida"),
        (lambda d: d["menu"].pop(2), "le falta la opción «delete_output»"),
        (lambda d: d["menu"][1].__setitem__("label", ""), "«menu[1].label» debe ser un texto"),
    ],
)
def test_each_wrong_value_is_a_spanish_config_error(tmp_path, change, message):
    document = _document()
    change(document)

    assert message in _config_error(tmp_path, document)


def test_a_missing_or_broken_file_is_a_config_error(tmp_path):
    with pytest.raises(OperationalError, match="Falta el archivo de configuración"):
        load_existing_project_settings(tmp_path / "missing.json")
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(OperationalError, match="no es un JSON válido"):
        load_existing_project_settings(path)


# --- The projects of output/ ----------------------------------------------------


def test_the_list_has_every_project_but_default_project_in_natural_order(output_root):
    projects = OutputProjects(output_root).projects()

    assert [project.name for project in projects] == ["test_project_2", "test_project_10"]


def test_default_project_is_not_listed_whatever_its_case(tmp_path):
    root = tmp_path / "output"
    _project(root, "DEFAULT_PROJECT")

    assert OutputProjects(root).projects() == ()


def test_without_output_there_is_no_project(tmp_path):
    assert OutputProjects(tmp_path / "missing").projects() == ()


def test_deleting_every_project_never_deletes_default_project(output_root):
    projects = OutputProjects(output_root)

    result = projects.delete(projects.projects(), DELETED)

    assert len(result.deleted) == 2
    assert _tree(output_root) == ONLY_DEFAULT_PROJECT


def test_default_project_is_refused_even_if_asked(output_root):
    projects = OutputProjects(output_root)
    default = output_deletion.OutputProject(
        name="default_project",
        path=output_root / "default_project",
    )
    before = _tree(output_root)

    with pytest.raises(ValueError, match="no es un proyecto que se pueda borrar"):
        projects.delete(projects.projects() + (default,), DELETED)

    assert _tree(output_root) == before


def test_a_folder_outside_output_is_refused(output_root, tmp_path):
    outside = _project(tmp_path, "test_outside")
    project = output_deletion.OutputProject("test_outside", outside)

    with pytest.raises(ValueError):
        OutputProjects(output_root).delete((project,), DELETED)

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
        projects.delete(projects.projects(), DELETED)

    assert caught.value.project.name == "test_project_10"
    # test_project_2 was already renamed: it gets its name back.
    assert _tree(output_root) == before


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename it")
def test_a_really_open_file_stops_the_deletion_before_anything_is_deleted(output_root):
    projects = OutputProjects(output_root)
    before = _tree(output_root)

    with (output_root / "test_project_10" / "test_file.bin").open("rb"):
        with pytest.raises(ProjectInUseError):
            projects.delete(projects.projects(), DELETED)

    assert _tree(output_root) == before


def _busy_rmtree_of(monkeypatch, prefix):
    real_rmtree = output_deletion.shutil.rmtree

    def rmtree(path, *args, **kwargs):
        if Path(path).name.startswith(prefix):
            raise PermissionError(32, "En uso", str(path))
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(output_deletion.shutil, "rmtree", rmtree)


def test_a_deletion_left_in_part_says_where_the_rest_is(output_root, monkeypatch):
    projects = OutputProjects(output_root)
    first, second = projects.projects()
    _busy_rmtree_of(monkeypatch, "test_project_10")

    result = projects.delete((first, second), DELETED)

    assert result.deleted == (first,)
    assert result.partly_deleted == (
        (second, output_root / "test_project_10.test_deleting"),
    )


def test_the_deleting_name_never_takes_an_existing_folder(output_root):
    projects = OutputProjects(output_root)
    (output_root / "test_project_2.test_deleting").mkdir()
    (output_root / "test_project_2.test_deleting" / "test_keep.txt").write_text("x")
    target = next(p for p in projects.projects() if p.name == "test_project_2")

    projects.delete((target,), DELETED)

    assert (output_root / "test_project_2.test_deleting" / "test_keep.txt").is_file()
    assert not (output_root / "test_project_2").exists()


# --- The menu of an existing project ------------------------------------------


def _menu(output_root, *answers):
    """The menu with a real Terminal that reads ``answers`` as typed."""
    typed = list(answers)
    shown = []
    terminal = Terminal(reader=lambda prompt: typed.pop(0), writer=shown.append)
    cleanup = Mock()
    selection = ExistingProjectSelection(
        terminal,
        on_cancel=Mock(side_effect=AssertionError("No debe cancelar")),
        settings_loader=_settings,
        projects=OutputProjects(output_root),
        comfyui_cleanup=cleanup,
    )
    return selection, shown, cleanup, typed


MENU = [
    "\nEl proyecto «test_project_2» ya existe.\n",
    "1. Sobrescribir",
    "2. Poner otro nombre",
    "3. Eliminar output",
]
QUESTION = ["\n¿Eliminar?\n", "1. Sí", "2. No"]


@pytest.mark.parametrize(("answer", "action"), (("1", "overwrite"), ("2", "rename")))
def test_overwrite_and_rename_only_answer(output_root, answer, action):
    selection, shown, cleanup, _ = _menu(output_root, answer)
    before = _tree(output_root)

    assert selection.ask("test_project_2") == action

    assert shown == MENU
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_the_menu_retries_until_a_valid_number(output_root):
    selection, shown, cleanup, typed = _menu(output_root, "x", "", "4", "01", "2")

    assert selection.ask("test_project_2") == "rename"

    assert typed == []
    assert shown[4:] == ["\nOpción no válida."] * 4


def test_zero_cancels(output_root):
    typed = ["0"]
    cancel = Mock(side_effect=RuntimeError("cancelled"))
    selection = ExistingProjectSelection(
        Terminal(reader=lambda prompt: typed.pop(0), writer=lambda message: None),
        on_cancel=cancel,
        settings_loader=_settings,
        projects=OutputProjects(output_root),
        comfyui_cleanup=Mock(),
    )

    with pytest.raises(RuntimeError, match="cancelled"):
        selection.ask("test_project_2")
    cancel.assert_called_once_with()


def test_yes_deletes_every_project_but_default_project_and_cleans_comfyui(output_root):
    selection, shown, cleanup, typed = _menu(output_root, "3", "1")

    assert selection.ask("test_project_2") == "delete_output"

    assert typed == []
    assert shown == MENU + QUESTION + [
        "",
        "Borrado: «test_project_2».",
        "Borrado: «test_project_10».",
    ]
    assert _tree(output_root) == ONLY_DEFAULT_PROJECT
    cleanup.assert_called_once_with()


def test_no_deletes_nothing_and_cleans_nothing(output_root):
    selection, shown, cleanup, _ = _menu(output_root, "3", "2")
    before = _tree(output_root)

    assert selection.ask("test_project_2") == "delete_output"

    assert shown == MENU + QUESTION + ["\nNo se ha borrado nada."]
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_the_question_has_no_default_answer(output_root):
    selection, shown, cleanup, typed = _menu(output_root, "3", "", "s", "3", "2")
    before = _tree(output_root)

    selection.ask("test_project_2")

    assert typed == []
    assert shown.count("\nOpción no válida.") == 3
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_a_file_open_in_another_program_is_said_clearly(output_root, monkeypatch):
    selection, shown, cleanup, _ = _menu(output_root, "3", "1")
    before = _tree(output_root)
    _refuse_rename_of(monkeypatch, "test_project_10")

    selection.ask("test_project_2")

    assert shown[-1] == (
        "\nNo se puede borrar «test_project_10»: uno de sus archivos está "
        "abierto en otro programa. No se ha borrado nada; cierra ese archivo "
        "y vuelve a intentarlo."
    )
    assert _tree(output_root) == before
    cleanup.assert_not_called()


def test_a_deletion_left_in_part_is_said(output_root, monkeypatch):
    selection, shown, cleanup, _ = _menu(output_root, "3", "1")
    _busy_rmtree_of(monkeypatch, "test_project_10")

    selection.ask("test_project_2")

    assert shown[-2:] == [
        "Borrado: «test_project_2».",
        "«test_project_10» se borró solo en parte: un archivo seguía abierto "
        "en otro programa. Lo que queda está en "
        f"«{(output_root / 'test_project_10.borrando').as_posix()}»; cierra ese "
        "archivo y bórralo con Eliminar output.",
    ]
    cleanup.assert_called_once_with()


def test_with_only_default_project_it_says_so(tmp_path):
    root = tmp_path / "output"
    _project(root, "default_project")
    selection, shown, cleanup, _ = _menu(root, "3", "1")

    selection.ask("default_project")

    assert shown[-1] == "\nNo hay proyectos en output/."
    assert (root / "default_project" / "test_file.bin").is_file()
    cleanup.assert_called_once_with()


def test_the_default_comfyui_cleanup_empties_the_program_folders(monkeypatch):
    from app.controllers.interaction import existing_project_selection

    settings = Mock()
    monkeypatch.setattr(existing_project_selection, "load_comfyui_settings", lambda: settings)
    cleaned = Mock()
    monkeypatch.setattr(existing_project_selection, "clean_program_folders", cleaned)

    existing_project_selection._clean_comfyui()

    cleaned.assert_called_once_with(settings)


# --- PROYECTO in RunController --------------------------------------------------


@pytest.fixture
def project_root(output_root, monkeypatch):
    monkeypatch.chdir(output_root.parent)
    return output_root


def _controller(*answers):
    typed = list(answers)
    shown = []
    terminal = Terminal(reader=lambda prompt: typed.pop(0), writer=shown.append)
    cleanup = Mock()
    controller = RunController(
        terminal=terminal,
        existing_project_selection=ExistingProjectSelection(
            terminal,
            on_cancel=Mock(side_effect=AssertionError("No debe cancelar")),
            settings_loader=_settings,
            comfyui_cleanup=cleanup,
        ),
    )
    controller._print = shown.append
    return controller, shown, cleanup, typed


def test_yes_goes_on_with_the_same_name_without_overwriting(project_root):
    controller, shown, cleanup, typed = _controller("test_project_2", "3", "1")

    assert controller.ask_project() == ("test_project_2", False)

    assert typed == []
    assert shown.count("\nPROYECTO\n") == 1
    assert _tree(project_root) == ONLY_DEFAULT_PROJECT
    cleanup.assert_called_once_with()


def test_no_goes_back_to_the_three_options(project_root):
    controller, shown, cleanup, typed = _controller("test_project_2", "3", "2", "1")
    before = _tree(project_root)

    assert controller.ask_project() == ("test_project_2", True)

    assert typed == []
    assert shown.count("\nEl proyecto «test_project_2» ya existe.\n") == 2
    # Overwriting is main.py's job, once the request is complete.
    assert _tree(project_root) == before
    cleanup.assert_not_called()


def test_a_file_open_goes_back_to_the_three_options(project_root, monkeypatch):
    controller, shown, cleanup, typed = _controller(
        "test_project_2", "3", "1", "2", "test_new"
    )
    before = _tree(project_root)
    _refuse_rename_of(monkeypatch, "test_project_10")

    assert controller.ask_project() == ("test_new", False)

    assert typed == []
    assert shown.count("\nEl proyecto «test_project_2» ya existe.\n") == 2
    assert shown.count("\nPROYECTO\n") == 2
    assert _tree(project_root) == before
    cleanup.assert_not_called()


def test_default_project_stays_and_the_three_options_come_back(project_root):
    controller, shown, cleanup, typed = _controller("default_project", "3", "1", "2", "test_new")

    assert controller.ask_project() == ("test_new", False)

    assert typed == []
    assert shown.count("\nEl proyecto «default_project» ya existe.\n") == 2
    assert _tree(project_root) == ONLY_DEFAULT_PROJECT


# --- Main menu ------------------------------------------------------------------


def test_the_main_menu_has_only_the_components():
    answers = MenuAnswers("Traductor", Typed("0"))
    controller = RunController(terminal=Terminal(reader=answers.read, writer=answers.write))

    with pytest.raises(OperationalError, match="cancelada"):
        controller.run()

    assert answers.messages[:6] == [
        "\nAI VISUAL COMPOSER\n",
        "1. Guion",
        "2. Imagen",
        "3. Video",
        "4. Studio",
        "5. Traductor",
    ]
    assert answers.messages[6] == "\nPROYECTO\n"
