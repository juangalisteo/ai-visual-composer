"""PROTAGONISTA «Personaje aleatorio» (PRV): a new person for each run.

Ollama reads the script and returns a character card with the fields of
``config/protagonist.json``: ``display_name`` (Spanish, for the record),
``subject``, ``description`` and ``identity`` (English, for Flux and Kontext).
The structured-output schema declares every field (J2: a field the schema
does not declare can leave Ollama stuck). The run seed picks the starting
point of the casting (``new_per_video.casting``: a person and an age) and goes
to Ollama as its ``seed`` (one more per attempt), so the same seed asks for
the same person and two videos do not converge on the same kind of person.

If no attempt of ``new_per_video.max_attempts`` gives a valid card, the run
stops with a clear error: it never falls back to a fixed character or to
«Escena según el guion». The card is saved in the project, next to the reference portrait.
"""

import json
from pathlib import Path

from app.modules.images.protagonist import ProtagonistCharacter
from app.providers.ollama_provider import (
    OllamaProvider,
    OllamaRequestPolicy,
)
from app.providers.ollama_settings import ollama_call_settings
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger
from app.shared.prompt_library import PromptLibrary


# Section of config/ai.json with the model and think of this call.
NEW_PROTAGONIST_AI_TASK = "protagonist"
# prompts/ file of the request.
NEW_PROTAGONIST_PROMPT = "image/protagonist_new.txt"
# Name of the saved card inside the images folder of the project.
NEW_PROTAGONIST_CARD_NAME = "protagonista.json"
# Fields of the card, all of them text of one line.
CARD_FIELDS = ("display_name", "subject", "description", "identity")
_OPERATION = "Inventar la protagonista"


def new_protagonist_schema():
    """Structured output of Ollama: the card, with every field declared."""
    return {
        "type": "object",
        "properties": {
            field_name: {"type": "string"}
            for field_name in CARD_FIELDS
        },
        "required": list(CARD_FIELDS),
        "additionalProperties": False,
    }


class InvalidCardError(ValueError):
    """An answer of Ollama that is not a usable card (reason in Spanish)."""


class NewProtagonistWriter:
    """Asks Ollama for a new character that fits the script."""

    def __init__(self, ai_config, catalog, provider=None, prompts=None):
        settings = ollama_call_settings(ai_config, NEW_PROTAGONIST_AI_TASK)
        self.model = settings.model
        self.provider = provider or OllamaProvider(
            settings.model,
            keep_alive=settings.keep_alive,
        )
        self._think = False if settings.think is None else settings.think
        self._options = dict(settings.options or {})
        self.catalog = catalog
        self.settings = catalog.new_per_video
        self.prompts = prompts or PromptLibrary()

    def write(self, script_text, seed):
        """A ``ProtagonistCharacter`` for ``script_text``; error if none is valid.

        ``seed`` is the one of the run: Ollama gets seed + attempt - 1 and the
        portrait is generated with ``seed``.
        """
        script_text = str(script_text or "").strip()
        if not script_text:
            raise ValueError("El guion está vacío: no se puede inventar la protagonista.")
        person, age = self.settings.casting(seed)
        prompt = self.prompts.render(
            NEW_PROTAGONIST_PROMPT,
            guion=script_text,
            persona=person,
            edad=age,
            evitar="\n".join(
                f"  · {character.description}"
                for character in self.catalog.characters
            ),
        )
        attempts = self.settings.max_attempts
        reasons = []
        for attempt in range(1, attempts + 1):
            result = self.provider.generate_result(
                prompt,
                policy=OllamaRequestPolicy(
                    format=new_protagonist_schema(),
                    think=self._think,
                    options={**self._options, "seed": seed + attempt - 1},
                ),
            )
            try:
                card = self._card(result.content)
            except InvalidCardError as error:
                reasons.append(str(error))
                if attempt < attempts:
                    ProgressLogger.warning(
                        f"La ficha de la protagonista no vale ({error}); "
                        f"se pide otra (intento {attempt + 1} de {attempts})."
                    )
                continue
            return ProtagonistCharacter(
                character_id=self.settings.character_id,
                display_name=card["display_name"],
                subject=card["subject"],
                description=card["description"],
                identity=card["identity"],
                reference_image=None,
                reference_seed=seed,
            )
        raise create_operational_error(
            family="VALIDATION",
            user_message=(
                "Ollama no devolvió una ficha válida de la protagonista tras "
                f"{attempts} intentos (el último: {reasons[-1]})."
            ),
            recommended_action=(
                "Vuelve a intentarlo. Si se repite, sube "
                "«new_per_video.max_attempts» en config/protagonist.json o "
                "elige otra opción de PROTAGONISTA."
            ),
            operation=_OPERATION,
            resource=NEW_PROTAGONIST_PROMPT,
            technical_metadata={
                "model": self.model,
                "attempts": attempts,
                "reasons": tuple(reasons),
            },
        )

    def _card(self, content):
        try:
            data = json.loads(str(content or "").strip())
        except json.JSONDecodeError as error:
            raise InvalidCardError("la respuesta no es un JSON válido") from error
        if not isinstance(data, dict):
            raise InvalidCardError("la respuesta no es un objeto JSON")
        card = {}
        for field_name in CARD_FIELDS:
            value = data.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise InvalidCardError(f"falta «{field_name}» o está vacío")
            value = " ".join(value.split())
            card[field_name] = value
        description = card["description"].casefold()
        for character in self.catalog.characters:
            if description == character.description.casefold():
                raise InvalidCardError(
                    f"«description» copia la del personaje «{character.display_name}»"
                )
        return card


def save_card(character, images_dir):
    """Write the card next to the portrait; return its path.

    It has the shape of a card of ``config/protagonist.json``, so the person
    can be kept by copying it there.
    """
    path = Path(images_dir) / NEW_PROTAGONIST_CARD_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "id": character.character_id,
                "display_name": character.display_name,
                "subject": character.subject,
                "description": character.description,
                "identity": character.identity,
                "reference_image": None,
                "reference_seed": character.reference_seed,
            },
            ensure_ascii=False,
            indent=4,
        )
        + "\n",
        encoding="utf-8",
    )
    return path
