"""PROTAGONISTA (J2): the same person in every scene where they appear.

``config/protagonist.json`` declares:

- ``kontext``: the ComfyUI ``workflow`` of Flux Kontext (API JSON), its
  ``model`` (file name, inside ``model_directory``), the sampler ``steps`` and
  the Flux ``guidance``.
- ``menu``: the options of the PROTAGONISTA menu, in their order, each with
  its ``option`` and its ``label``: ``none`` (each scene shows what the script
  asks for), ``new_per_video`` (a new person in each video, PRV) and
  ``characters`` (OUT: opens the list of saved characters, each one with its
  ``display_name``; it also declares that list's ``title``, the
  ``empty_message`` shown when there is none, and the ``back_label`` of the
  option that goes back to PROTAGONISTA).
- ``new_per_video``: the technical ``id`` of the invented character, the
  ``max_attempts`` of Ollama to invent a valid one and the ``casting``: lists
  of ``people`` and ``ages`` (Spanish text for the prompt); the seed of the
  video picks one of each as the starting point, so two videos do not get the
  same kind of person.
- ``characters``: the saved characters (the list may be empty), each one with
  a technical ``id``, a ``display_name`` (menu, record and summary only), its ``subject`` ("woman", "man"…), its ``description`` (one line in
  English: the storyboard and the reference portrait use it), its
  ``identity`` (the features Kontext must keep), a ``reference_image`` (null:
  the program generates the portrait with Flux) and the ``reference_seed`` of
  that portrait (optional, absent or null, when ``reference_image`` is
  declared: nothing is drawn then).

Every other key is required: the code never invents a value. With a protagonist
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
# Options of the PROTAGONISTA menu (config/protagonist.json, «menu»).
MENU_NONE = "none"
MENU_NEW_PER_VIDEO = "new_per_video"
MENU_CHARACTERS = "characters"
_MENU_OPTIONS = (MENU_NONE, MENU_NEW_PER_VIDEO, MENU_CHARACTERS)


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
    # None only with ``reference_image``: the portrait is not drawn.
    reference_seed: int | None


@dataclass(frozen=True)
class NewProtagonistSettings:
    """«Personaje aleatorio»: id of the invented character, attempts."""

    character_id: str
    max_attempts: int
    people: tuple[str, ...]
    ages: tuple[str, ...]

    def casting(self, seed):
        """(person, age) the ``seed`` of the video picks."""
        person = self.people[seed % len(self.people)]
        age = self.ages[(seed // len(self.people)) % len(self.ages)]
        return person, age


@dataclass(frozen=True)
class ProtagonistMenuOption:
    """One line of the PROTAGONISTA menu.

    ``kind`` is ``none``, ``new_per_video`` or ``characters`` (then
    ``character_id`` names the character).
    """

    kind: str
    label: str
    character_id: str | None = None

    @property
    def new_per_video(self):
        return self.kind == MENU_NEW_PER_VIDEO

    @property
    def opens_characters(self):
        """«Mis personajes» itself, before a character is chosen."""
        return self.kind == MENU_CHARACTERS and self.character_id is None


@dataclass(frozen=True)
class CharactersMenu:
    """Texts of the list of saved characters («Mis personajes»)."""

    title: str
    empty_message: str
    back_label: str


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
    menu: tuple[ProtagonistMenuOption, ...] = ()
    new_per_video: NewProtagonistSettings | None = None
    characters_menu: CharactersMenu | None = None

    def character_options(self):
        """One option per saved character, in the config order."""
        return tuple(
            ProtagonistMenuOption(
                kind=MENU_CHARACTERS,
                label=character.display_name,
                character_id=character.character_id,
            )
            for character in self.characters
        )

    def label(self, kind):
        """Label of the PROTAGONISTA option ``kind`` (record and summary)."""
        for option in self.menu:
            if option.kind == kind:
                return option.label
        raise ValueError(f"PROTAGONISTA no tiene la opción {kind!r}.")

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

    def choose_new(self, character):
        """The invented ``character`` (PRV) ready to generate."""
        self.require_ready(character)
        return ProtagonistChoice(character=character, kontext=self.kontext)

    def require_ready(self, character):
        """CONFIG error if the workflow, the model or the portrait is missing."""
        self.require_kontext()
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

    def require_kontext(self):
        """CONFIG error if the Kontext workflow or model is missing."""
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
                "Descárguelo (docs/INSTALL.md) o elija en PROTAGONISTA "
                "«Escena según el guion».",
                self.path,
                key="kontext.model",
            )


def load_protagonist(path=PROTAGONIST_SETTINGS_PATH) -> ProtagonistCatalog:
    """The Kontext settings and the characters of ``config/protagonist.json``."""
    path = Path(path)
    document = _load(path)
    kontext = _kontext(_require_object(document, "kontext", path), path)
    raw_characters = _require_key(document, "characters", path, "characters")
    if not isinstance(raw_characters, list):
        raise _config_error(
            f"En «{_display(path)}», «characters» debe ser una lista de "
            "personajes (puede estar vacía).",
            "Declare cada personaje con «id», «display_name», «subject», "
            "«description», «identity» y «reference_image» (con null, también "
            "«reference_seed»), o deje la lista vacía: [].",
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
    new_per_video = _new_per_video(
        _require_object(document, MENU_NEW_PER_VIDEO, path), path
    )
    if new_per_video.character_id in character_ids:
        raise _config_error(
            f"En «{_display(path)}», «new_per_video.id» no puede ser el «id» "
            "de un personaje de «characters».",
            "Dé al personaje aleatorio un «id» distinto.",
            path,
            key="new_per_video.id",
        )
    menu, characters_menu = _menu(document, path)
    return ProtagonistCatalog(
        kontext=kontext,
        characters=characters,
        path=path,
        menu=menu,
        new_per_video=new_per_video,
        characters_menu=characters_menu,
    )


def _menu(document, path):
    """Options of PROTAGONISTA, in the order of «menu», and «Mis personajes»."""
    raw_menu = _require_key(document, "menu", path, "menu")
    if not isinstance(raw_menu, list) or not raw_menu:
        raise _menu_error(path, "«menu» debe ser una lista de opciones")
    options = []
    seen = []
    characters_menu = None
    for index, raw_option in enumerate(raw_menu):
        where = f"menu[{index}]"
        if not isinstance(raw_option, dict):
            raise _menu_error(path, f"«{where}» debe ser un objeto", key=where)
        kind = raw_option.get("option")
        if kind not in _MENU_OPTIONS:
            raise _menu_error(
                path,
                f"«{where}.option» debe ser «none», «new_per_video» o "
                f"«characters» (tiene {kind!r})",
                key=f"{where}.option",
            )
        if kind in seen:
            raise _menu_error(
                path,
                f"la opción «{kind}» está repetida en «menu»",
                key=f"{where}.option",
            )
        seen.append(kind)
        options.append(
            ProtagonistMenuOption(
                kind=kind,
                label=_require_text(raw_option, "label", path, where),
            )
        )
        if kind == MENU_CHARACTERS:
            characters_menu = CharactersMenu(
                title=_require_text(raw_option, "title", path, where),
                empty_message=_require_text(
                    raw_option, "empty_message", path, where
                ),
                back_label=_require_text(raw_option, "back_label", path, where),
            )
    missing = [kind for kind in _MENU_OPTIONS if kind not in seen]
    if missing:
        raise _menu_error(
            path,
            "a «menu» le falta la opción " + ", ".join(f"«{kind}»" for kind in missing),
        )
    return tuple(options), characters_menu


def _menu_error(path, problem, *, key="menu"):
    return _config_error(
        f"En «{_display(path)}», {problem}.",
        "Declare en «menu» una vez cada opción con su «label»: «none», "
        "«new_per_video» y «characters» (esta, además, con «title», "
        "«empty_message» y «back_label»).",
        path,
        key=key,
    )


def _new_per_video(section, path):
    attempts = _require_key(
        section, "max_attempts", path, "new_per_video.max_attempts"
    )
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1:
        raise _config_error(
            f"En «{_display(path)}», «new_per_video.max_attempts» debe ser un "
            "entero de 1 o más.",
            "Escriba, por ejemplo, 2.",
            path,
            key="new_per_video.max_attempts",
        )
    casting = _require_object(section, "casting", path, "new_per_video.casting")
    return NewProtagonistSettings(
        character_id=_require_text(section, "id", path, MENU_NEW_PER_VIDEO),
        max_attempts=attempts,
        people=_text_list(casting, "people", path),
        ages=_text_list(casting, "ages", path),
    )


def _text_list(casting, key, path):
    where = f"new_per_video.casting.{key}"
    values = _require_key(casting, key, path, where)
    if (
        not isinstance(values, list)
        or not values
        or not all(isinstance(value, str) and value.strip() for value in values)
    ):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser una lista de textos no "
            "vacíos.",
            f"Escriba en «{where}» al menos un texto.",
            path,
            key=where,
        )
    return tuple(value.strip() for value in values)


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
                folder.remove(self.comfyui_settings)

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

    def prepare(self, output_dir, width, height, seed=None):
        """The portrait (declared, or generated once with Flux), staged.

        ``seed`` is the one of the run (PRV); None: ``reference_seed``.
        """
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
                seed=(
                    self.character.reference_seed
                    if seed is None
                    else seed
                ),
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
    # Optional (absent or null) only with a declared portrait: the seed only
    # draws the portrait, so a character with an image needs none.
    seed = raw_character.get("reference_seed")
    if seed is None:
        if reference_image is None:
            raise _config_error(
                f"En «{_display(path)}», «{where}» no tiene retrato ni semilla: "
                "hace falta «reference_image» o «reference_seed».",
                "Escriba en «reference_image» la ruta del retrato, o en "
                "«reference_seed» la semilla con la que el programa lo dibuja.",
                path,
                key=f"{where}.reference_seed",
            )
    elif isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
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


def _require_object(document, key, path, where=None):
    where = where or key
    value = _require_key(document, key, path, where)
    if not isinstance(value, dict):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un objeto.",
            f"Escriba «{where}» entre llaves {{ }}.",
            path,
            key=where,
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
