"""PROTAGONISTA (J2): the same person in every scene where they appear.

``config/protagonist.json`` declares:

- ``kontext``: the ComfyUI ``workflow`` of Flux Kontext (API JSON), its
  ``model`` (file name, inside ``model_directory``), the sampler ``steps`` and
  the Flux ``guidance``.
- ``characters``: each one with a technical ``id``, a ``display_name`` (menu
  only), its ``subject`` ("woman", "man"…), its ``description`` (one line in
  English: the storyboard and the reference portrait use it), its
  ``identity`` (the features Kontext must keep), a ``reference_image`` (null:
  the program generates the portrait with Flux) and the ``reference_seed`` of
  that portrait.

Every key is required: the code never invents a value. With PROTAGONISTA: Sí
the storyboard marks ``uses_protagonist`` in each scene; the marked scenes are
generated with Kontext from the reference portrait, the rest with Flux as
always. Kontext keeps its own ``steps``: CALIDAD DE IMAGEN only changes Flux.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import uuid

from app.modules.images.backends import ComfyUIBackend
from app.shared.comfyui_files import ComfyUIJobFolder
from app.shared.operational_error import create_operational_error
from app.shared.prompt_library import PromptLibrary


PROTAGONIST_SETTINGS_PATH = Path("config/protagonist.json")
# prompts/ files of the reference portrait and of the Kontext instruction.
PROTAGONIST_REFERENCE_PROMPT = "image/protagonist_reference.txt"
PROTAGONIST_KONTEXT_PROMPT = "image/protagonist_kontext.txt"
# Name of the reference portrait inside the images folder of the project.
PROTAGONIST_REFERENCE_NAME = "protagonista.png"
# Folder of the ComfyUI input where the reference portrait is staged.
KONTEXT_INPUT_FOLDER = "aivc_kontext"
_OPERATION = "Cargar el protagonista"


@dataclass(frozen=True)
class KontextSettings:
    workflow: Path
    model: str
    model_directory: Path
    steps: int
    guidance: float

    @property
    def model_path(self):
        return self.model_directory / self.model


@dataclass(frozen=True)
class ProtagonistCharacter:
    character_id: str
    display_name: str
    subject: str
    description: str
    identity: str
    reference_image: Path | None
    reference_seed: int


@dataclass(frozen=True)
class ProtagonistChoice:
    """The character chosen in PROTAGONISTA and the Kontext settings."""

    character: ProtagonistCharacter
    kontext: KontextSettings


@dataclass(frozen=True)
class ProtagonistCatalog:
    kontext: KontextSettings
    characters: tuple[ProtagonistCharacter, ...]
    path: Path

    def character(self, character_id):
        for character in self.characters:
            if character.character_id == character_id:
                return character
        raise _config_error(
            f"«{_display(self.path)}» no declara el personaje «{character_id}» "
            "en «characters».",
            f"Añada el personaje «{character_id}» o elija otro.",
            self.path,
            key="characters",
        )

    def choose(self, character_id):
        """``character_id`` ready to generate (CONFIG error if not)."""
        character = self.character(character_id)
        self.require_ready(character)
        return ProtagonistChoice(character=character, kontext=self.kontext)

    def require_ready(self, character):
        """CONFIG error if the workflow, the model or the portrait is missing."""
        if not self.kontext.workflow.is_file():
            raise _config_error(
                "No existe el workflow de Kontext "
                f"«{_display(self.kontext.workflow)}».",
                "Restaure el archivo en la carpeta config/.",
                self.path,
                key="kontext.workflow",
            )
        if not self.kontext.model_path.is_file():
            raise _config_error(
                "No se encuentra el modelo de Kontext "
                f"«{self.kontext.model}» en «{_display(self.kontext.model_directory)}».",
                "Descárguelo (docs/INSTALL.md) o elija «PROTAGONISTA: 1. No».",
                self.path,
                key="kontext.model",
            )
        if (
            character.reference_image is not None
            and not character.reference_image.is_file()
        ):
            raise _config_error(
                "No existe la imagen de referencia "
                f"«{_display(character.reference_image)}» del personaje "
                f"«{character.character_id}».",
                "Ponga la imagen en esa ruta o deje «reference_image» en null "
                "para que el programa la genere.",
                self.path,
                key="characters",
            )


def load_protagonist(path=PROTAGONIST_SETTINGS_PATH) -> ProtagonistCatalog:
    """The Kontext settings and the characters of ``config/protagonist.json``."""
    path = Path(path)
    document = _load(path)
    kontext = _kontext(_require_object(document, "kontext", path), path)
    raw_characters = _require_key(document, "characters", path, "characters")
    if not isinstance(raw_characters, list) or not raw_characters:
        raise _config_error(
            f"En «{_display(path)}», «characters» debe ser una lista con al "
            "menos un personaje.",
            "Declare cada personaje con «id», «display_name», «subject», "
            "«description», «identity», «reference_image» y «reference_seed».",
            path,
            key="characters",
        )
    characters = tuple(
        _character(raw_character, index, path)
        for index, raw_character in enumerate(raw_characters)
    )
    character_ids = [character.character_id for character in characters]
    if len(set(character_ids)) != len(character_ids):
        raise _config_error(
            f"En «{_display(path)}», dos personajes de «characters» tienen el "
            "mismo «id».",
            "Dé a cada personaje un «id» distinto.",
            path,
            key="characters",
        )
    return ProtagonistCatalog(kontext=kontext, characters=characters, path=path)


class KontextBackend(ComfyUIBackend):
    """Flux Kontext through ComfyUI, with the reference portrait staged."""

    def __init__(self, settings, comfyui_url, comfyui_settings=None):
        super().__init__(
            comfyui_url=comfyui_url,
            workflow_path=settings.workflow,
            comfyui_settings=comfyui_settings,
        )
        self.settings = settings
        self.reference_image = None
        self.reference_input = None

    def use_image_quality(self, image_quality):
        """Kontext keeps the steps of ``config/protagonist.json``."""

    def use_reference(self, reference_image):
        """Portrait every next image starts from."""
        self.reference_image = Path(reference_image)

    def generate(self, prompt, scene_number, output_dir, width, height, seed=None):
        """One image; the portrait goes to the ComfyUI input only meanwhile."""
        if self.reference_image is None:
            raise RuntimeError(
                "Kontext necesita el retrato de referencia antes de generar."
            )
        relative_folder = f"{KONTEXT_INPUT_FOLDER}/{uuid.uuid4().hex}"
        folder = ComfyUIJobFolder.before_creating(
            self.comfyui_settings.input_directory,
            relative_folder,
        )
        folder.path.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.reference_image, folder.path / PROTAGONIST_REFERENCE_NAME)
        self.reference_input = f"{relative_folder}/{PROTAGONIST_REFERENCE_NAME}"
        try:
            return super().generate(
                prompt=prompt,
                scene_number=scene_number,
                output_dir=output_dir,
                width=width,
                height=height,
                seed=seed,
            )
        finally:
            self.reference_input = None
            if self.comfyui_settings.cleanup_after_copy:
                folder.remove()

    def inject_prompt(self, workflow, prompt):
        workflow = super().inject_prompt(workflow, prompt)
        for key, value in (
            ("image", self.reference_input),
            ("unet_name", self.settings.model),
            ("steps", self.settings.steps),
            ("guidance", self.settings.guidance),
        ):
            _set_single_input(workflow, key, value, self.settings.workflow)
        return workflow


class ProtagonistImages:
    """Reference portrait and Kontext images of one character."""

    def __init__(
        self,
        choice,
        flux_backend,
        kontext_backend=None,
        prompts=None,
    ):
        self.character = choice.character
        self.flux_backend = flux_backend
        self.kontext_backend = kontext_backend or KontextBackend(
            choice.kontext,
            comfyui_url=flux_backend.comfyui_url,
        )
        self.prompts = prompts or PromptLibrary()
        self.reference_image = None

    def prepare(self, output_dir, width, height):
        """The portrait (declared, or generated once with Flux), staged."""
        output_dir = Path(output_dir)
        reference = self.character.reference_image
        if reference is None:
            generated = self.flux_backend.generate(
                prompt=self.prompts.render(
                    PROTAGONIST_REFERENCE_PROMPT,
                    descripcion=self.character.description,
                ),
                scene_number=0,
                output_dir=output_dir,
                width=width,
                height=height,
                seed=self.character.reference_seed,
            )
            reference = output_dir / PROTAGONIST_REFERENCE_NAME
            Path(generated).replace(reference)
        self.reference_image = Path(reference)
        self.kontext_backend.use_reference(self.reference_image)
        return self.reference_image

    def instruction(self, scene):
        """Kontext instruction of one storyboard scene."""
        filmable = str(scene.get("filmable_interpretation", "")).strip()
        return self.prompts.render(
            PROTAGONIST_KONTEXT_PROMPT,
            escena=filmable.rstrip("."),
            sujeto=self.character.subject,
            identidad=self.character.identity,
        )

    def generate(self, instruction, scene_number, output_dir, width, height, seed=None):
        return self.kontext_backend.generate(
            prompt=instruction,
            scene_number=scene_number,
            output_dir=output_dir,
            width=width,
            height=height,
            seed=seed,
        )


def uses_protagonist(scene):
    """True when the storyboard marked the protagonist in ``scene``."""
    return isinstance(scene, dict) and scene.get("uses_protagonist") is True


def _set_single_input(workflow, key, value, workflow_path):
    inputs = [
        node["inputs"]
        for node in workflow.values()
        if isinstance(node, dict)
        and isinstance(node.get("inputs"), dict)
        and key in node["inputs"]
        and not isinstance(node["inputs"][key], list)
    ]
    if len(inputs) != 1:
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                f"El workflow de Kontext «{_display(workflow_path)}» debe tener "
                f"un solo nodo con «{key}» (tiene {len(inputs)})."
            ),
            recommended_action="Restaure el workflow de Kontext del repositorio.",
            operation="Generar imagen con Kontext",
            resource=_display(workflow_path),
            technical_metadata={"key": key},
        )
    inputs[0][key] = value


def _kontext(section, path):
    steps = _require_key(section, "steps", path, "kontext.steps")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps <= 0:
        raise _config_error(
            f"En «{_display(path)}», «kontext.steps» debe ser un entero mayor "
            "que cero.",
            "Escriba, por ejemplo, 20.",
            path,
            key="kontext.steps",
        )
    guidance = _require_key(section, "guidance", path, "kontext.guidance")
    if (
        isinstance(guidance, bool)
        or not isinstance(guidance, (int, float))
        or guidance <= 0
    ):
        raise _config_error(
            f"En «{_display(path)}», «kontext.guidance» debe ser un número "
            "mayor que cero.",
            "Escriba, por ejemplo, 2.5.",
            path,
            key="kontext.guidance",
        )
    return KontextSettings(
        workflow=Path(_require_text(section, "workflow", path, "kontext")),
        model=_require_text(section, "model", path, "kontext"),
        model_directory=Path(
            _require_text(section, "model_directory", path, "kontext")
        ),
        steps=steps,
        guidance=float(guidance),
    )


def _character(raw_character, index, path):
    where = f"characters[{index}]"
    if not isinstance(raw_character, dict):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un objeto.",
            "Escriba cada personaje entre llaves { }.",
            path,
            key=where,
        )
    reference_image = _require_key(
        raw_character, "reference_image", path, f"{where}.reference_image"
    )
    if reference_image is not None and (
        not isinstance(reference_image, str) or not reference_image.strip()
    ):
        raise _config_error(
            f"En «{_display(path)}», «{where}.reference_image» debe ser null o "
            "la ruta de una imagen.",
            "Escriba null para que el programa genere el retrato, o la ruta "
            "de la imagen.",
            path,
            key=f"{where}.reference_image",
        )
    seed = _require_key(raw_character, "reference_seed", path, f"{where}.reference_seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise _config_error(
            f"En «{_display(path)}», «{where}.reference_seed» debe ser un "
            "entero de 0 o más.",
            "Escriba la semilla del retrato de referencia.",
            path,
            key=f"{where}.reference_seed",
        )
    return ProtagonistCharacter(
        character_id=_require_text(raw_character, "id", path, where),
        display_name=_require_text(raw_character, "display_name", path, where),
        subject=_require_text(raw_character, "subject", path, where),
        description=_require_text(raw_character, "description", path, where),
        identity=_require_text(raw_character, "identity", path, where),
        reference_image=(
            None if reference_image is None else Path(reference_image.strip())
        ),
        reference_seed=seed,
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


def _require_object(document, key, path):
    value = _require_key(document, key, path, key)
    if not isinstance(value, dict):
        raise _config_error(
            f"En «{_display(path)}», «{key}» debe ser un objeto.",
            f"Escriba «{key}» entre llaves {{ }}.",
            path,
            key=key,
        )
    return value


def _require_key(document, key, path, where):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{where}».",
            f"Añada «{where}» al archivo.",
            path,
            key=where,
        )
    return document[key]


def _require_text(document, key, path, parent):
    where = f"{parent}.{key}"
    value = _require_key(document, key, path, where)
    if not isinstance(value, str) or not value.strip():
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un texto no vacío.",
            f"Escriba «{where}».",
            path,
            key=where,
        )
    return value.strip()


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation=_OPERATION,
        resource=_display(path),
        technical_metadata=({"key": key} if key is not None else None),
    )
