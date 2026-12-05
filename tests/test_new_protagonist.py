"""PRV: PROTAGONISTA «Sí, nueva en cada vídeo», a new character from Ollama."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.modules.images.new_protagonist import (
    CARD_FIELDS,
    NEW_PROTAGONIST_PROMPT,
    NewProtagonistWriter,
    new_protagonist_schema,
    save_card,
)
from app.modules.images.protagonist import (
    NewProtagonistSettings,
    ProtagonistCharacter,
)
from app.shared.operational_error import OperationalError
from app.shared.prompt_library import PromptLibrary


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
AI_CONFIG = {"model": "dummy_model", "keep_alive": 0, "protagonist": {"think": False}}
FIXED = ProtagonistCharacter(
    character_id="dummy_character",
    display_name="Personaje de prueba",
    subject="dummy subject",
    description="A dummy Fixed description",
    identity="dummy identity",
    reference_image=None,
    reference_seed=7,
)


def _catalog(max_attempts=2):
    return SimpleNamespace(
        characters=(FIXED,),
        new_per_video=NewProtagonistSettings(
            character_id="dummy_new_character",
            max_attempts=max_attempts,
            people=("persona de prueba a", "persona de prueba b"),
            ages=("edad de prueba",),
        ),
    )


def _card(**changes):
    card = {
        "display_name": "Hombre de prueba",
        "subject": "dummy man",
        "description": "a dummy new description",
        "identity": "same face, dummy identity",
    }
    card.update(changes)
    return json.dumps(card)


def _writer(*answers, max_attempts=2):
    provider = Mock()
    provider.generate_result.side_effect = [
        SimpleNamespace(content=answer) for answer in answers
    ]
    writer = NewProtagonistWriter(
        AI_CONFIG,
        _catalog(max_attempts),
        provider=provider,
        prompts=PromptLibrary(REPOSITORY_ROOT / "prompts"),
    )
    return writer, provider


def test_the_schema_declares_and_requires_every_field_of_the_card():
    schema = new_protagonist_schema()

    assert set(schema["properties"]) == set(CARD_FIELDS)
    assert schema["required"] == list(CARD_FIELDS)
    assert schema["additionalProperties"] is False
    assert set(CARD_FIELDS) == {"display_name", "subject", "description", "identity"}


def test_a_valid_card_is_a_character_with_the_seed_of_the_run():
    writer, provider = _writer(_card(description="  a dummy\n new   description "))

    character = writer.write("Texto del guion de prueba.", seed=500)

    assert character == ProtagonistCharacter(
        character_id="dummy_new_character",
        display_name="Hombre de prueba",
        subject="dummy man",
        description="a dummy new description",
        identity="same face, dummy identity",
        reference_image=None,
        reference_seed=500,
    )
    policy = provider.generate_result.call_args.kwargs["policy"]
    assert policy.format == new_protagonist_schema()
    assert policy.think is False
    assert policy.options == {"seed": 500}
    assert policy.timeout is None


def test_the_prompt_has_the_script_and_the_fixed_characters_to_avoid():
    writer, provider = _writer(_card())

    writer.write("Texto del guion de prueba.", seed=1)

    prompt = provider.generate_result.call_args.args[0]
    assert "Texto del guion de prueba." in prompt
    assert "A dummy Fixed description" in prompt
    assert '"identity"' in prompt
    # Seed 1 picks the second person of the casting.
    assert "persona de prueba b edad de prueba" in prompt
    assert (REPOSITORY_ROOT / "prompts" / NEW_PROTAGONIST_PROMPT).is_file()


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ("no es json", "no es un JSON válido"),
        ("[]", "no es un objeto JSON"),
        (_card(subject=""), "falta «subject»"),
        (_card(identity=3), "falta «identity»"),
        (json.dumps({"display_name": "x", "subject": "x", "description": "x"}), "falta «identity»"),
        (_card(description="a DUMMY fixed DESCRIPTION"), "copia la del personaje «Personaje de prueba»"),
    ],
)
def test_a_wrong_card_is_asked_again_with_the_next_seed(answer, reason, capsys):
    writer, provider = _writer(answer, _card())

    character = writer.write("Guion.", seed=40)

    assert character.description == "a dummy new description"
    seeds = [
        call.kwargs["policy"].options["seed"]
        for call in provider.generate_result.call_args_list
    ]
    assert seeds == [40, 41]
    output = capsys.readouterr().out
    assert reason in output
    assert "intento 2 de 2" in output


def test_without_a_valid_card_the_run_stops_and_never_falls_back(capsys):
    writer, provider = _writer("no es json", _card(subject=" "), max_attempts=2)

    with pytest.raises(OperationalError) as caught:
        writer.write("Guion.", seed=1)

    output = capsys.readouterr().out
    assert "intento 2 de 2" in output
    assert "intento 3" not in output

    context = caught.value.context
    assert context.family == "VALIDATION"
    assert "tras 2 intentos" in context.user_message
    assert "falta «subject»" in context.user_message
    assert "new_per_video.max_attempts" in context.recommended_action
    assert provider.generate_result.call_count == 2


def test_the_attempts_are_the_ones_of_the_config():
    writer, provider = _writer("x", "x", "x", _card(), max_attempts=3)

    with pytest.raises(OperationalError):
        writer.write("Guion.", seed=1)

    assert provider.generate_result.call_count == 3


def test_an_empty_script_is_an_error():
    writer, provider = _writer(_card())

    with pytest.raises(ValueError, match="El guion está vacío"):
        writer.write("  ", seed=1)
    provider.generate_result.assert_not_called()


def test_the_settings_of_the_call_come_from_its_section_of_ai_json():
    writer = NewProtagonistWriter(
        {"model": "dummy_model", "protagonist": {"model": "dummy_other", "options": {"num_ctx": 9}}},
        _catalog(),
        provider=Mock(),
    )
    writer.provider.generate_result.return_value = SimpleNamespace(content=_card())

    writer.write("Guion.", seed=3)

    policy = writer.provider.generate_result.call_args.kwargs["policy"]
    assert writer.model == "dummy_other"
    assert policy.options == {"num_ctx": 9, "seed": 3}
    assert policy.think is False


def test_the_card_is_saved_with_the_shape_of_a_config_card(tmp_path):
    writer, _ = _writer(_card())
    character = writer.write("Guion.", seed=9)

    path = save_card(character, tmp_path / "images")

    assert path == tmp_path / "images" / "protagonista.json"
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "id": "dummy_new_character",
        "display_name": "Hombre de prueba",
        "subject": "dummy man",
        "description": "a dummy new description",
        "identity": "same face, dummy identity",
        "reference_image": None,
        "reference_seed": 9,
    }


def test_the_repository_config_declares_the_call_and_its_attempts():
    ai_config = json.loads((REPOSITORY_ROOT / "config" / "ai.json").read_text(encoding="utf-8"))
    document = json.loads(
        (REPOSITORY_ROOT / "config" / "protagonist.json").read_text(encoding="utf-8")
    )

    assert ai_config["protagonist"] == {"model": "qwen3:14b", "think": False}
    assert "timeout" not in json.dumps(ai_config["protagonist"])
    assert document["new_per_video"]["max_attempts"] >= 1
