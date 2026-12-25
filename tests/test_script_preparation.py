import pytest

from app.modules.script import (
    PreparedScript,
    ScriptOperation,
    ScriptPreparationService,
)
from app.shared.error_context import ErrorSeverity
from app.shared.operational_error import OperationalError


def _prepare(root, *, enabled=True):
    return ScriptPreparationService().prepare(
        builders={"script": enabled},
        input_script_path=root / "input" / "guion.txt",
        output_script_path=root / "output" / "scripts" / "guion.txt",
    )


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _assert_input_error(error, user_message, recommended_action):
    context = error.context
    assert context.severity is ErrorSeverity.FATAL_OPERATIONAL
    assert context.user_message == user_message
    assert context.recommended_action == recommended_action
    assert context.operation == "Preparar el guion"


def test_the_script_of_the_owner_is_saved_in_the_project_and_nowhere_else(tmp_path):
    _write(tmp_path / "input" / "guion.txt", "  Guion manual preparado.\n")
    output_script = tmp_path / "output" / "scripts" / "guion.txt"

    prepared = _prepare(tmp_path)

    assert isinstance(prepared, PreparedScript)
    assert prepared.source == "manual"
    assert prepared.text == "Guion manual preparado."
    assert prepared.path == output_script
    assert prepared.word_count == 3
    assert output_script.read_text(encoding="utf-8") == "Guion manual preparado."
    assert [path for path in (tmp_path / "output").rglob("*") if path.is_file()] == [
        output_script
    ]


def test_a_missing_script_is_an_input_error_and_never_falls_back_to_the_topic(tmp_path):
    _write(tmp_path / "input" / "tema.txt", "conciencia")
    input_script = (tmp_path / "input" / "guion.txt").as_posix()

    with pytest.raises(OperationalError) as raised:
        _prepare(tmp_path)

    _assert_input_error(
        raised.value,
        f"No existe {input_script}.",
        f"Crea {input_script} con el guion y vuelve a intentarlo.",
    )
    assert not (tmp_path / "output").exists()


def test_an_empty_script_is_an_input_error(tmp_path):
    _write(tmp_path / "input" / "guion.txt", "   ")
    input_script = (tmp_path / "input" / "guion.txt").as_posix()

    with pytest.raises(OperationalError) as raised:
        _prepare(tmp_path)

    _assert_input_error(
        raised.value,
        f"El archivo {input_script} está vacío.",
        f"Escribe el guion en {input_script} y vuelve a intentarlo.",
    )


def test_with_the_script_step_off_the_script_of_the_project_is_used(tmp_path):
    output_script = tmp_path / "output" / "scripts" / "guion.txt"
    _write(output_script, "Guion existente.")

    prepared = _prepare(tmp_path, enabled=False)

    assert prepared.source == "existing"
    assert prepared.text == "Guion existente."
    assert output_script.read_text(encoding="utf-8") == "Guion existente."


def test_the_script_operation_returns_what_the_preparation_service_prepares(tmp_path):
    calls = []
    prepared = PreparedScript(
        text="Guion preparado.",
        source="manual",
        path=tmp_path / "guion.txt",
        word_count=2,
    )

    class FakePreparationService:
        def prepare(self, **kwargs):
            calls.append(kwargs)
            return prepared

    options = {
        "builders": {"script": True},
        "input_script_path": tmp_path / "input.txt",
        "output_script_path": tmp_path / "guion.txt",
    }

    result = ScriptOperation(preparation_service=FakePreparationService()).execute(
        **options
    )

    assert result is prepared
    assert calls == [options]
