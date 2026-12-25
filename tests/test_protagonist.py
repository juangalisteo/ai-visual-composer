"""PROTAGONISTA (J2): config, Kontext, storyboard, menu and image routing."""

from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from app.controllers.interaction.common_options import CommonOptions
from app.core.execution_request import StandardExecutionRequest
from app.core.prompt_engine import PromptEngine
from app.modules.images.backends.comfyui_backend import ComfyUIBackend
from app.modules.images.image_builder import ImageBuilder
from app.modules.images.image_source import ImageSourceOption
from app.modules.images.run_seeds import RunSeeds
from app.modules.images.protagonist import (
    PROTAGONIST_REFERENCE_NAME,
    ProtagonistMenuOption,
    KontextBackend,
    KontextSettings,
    ProtagonistCharacter,
    ProtagonistChoice,
    ProtagonistImages,
    load_protagonist,
    uses_protagonist,
)
from app.modules.storyboard.storyboard_ai_builder import (
    PROTAGONIST_FIELD,
    storyboard_response_schema,
)
from app.modules.storyboard.storyboard_composer import StoryboardComposer
from app.modules.storyboard.storyboard_validator import StoryboardValidator
from tests.comfyui_settings_helpers import comfyui_settings
from app.shared.operational_error import OperationalError


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY_ROOT / "config" / "protagonist.json"
KONTEXT_WORKFLOW = REPOSITORY_ROOT / "config" / "comfyui_flux_kontext_workflow_api.json"


def _document(tmp_path):
    workflow = tmp_path / "dummy_workflow.json"
    workflow.write_text(KONTEXT_WORKFLOW.read_text(encoding="utf-8"), encoding="utf-8")
    models = tmp_path / "dummy_models"
    models.mkdir(exist_ok=True)
    (models / "dummy_model.gguf").write_bytes(b"gguf")
    return {
        "kontext": {
            "workflow": str(workflow),
            "model": "dummy_model.gguf",
            "model_directory": str(models),
            "steps": 12,
            "guidance": 3.5,
        },
        "menu": [
            {"option": "none", "label": "No de prueba"},
            {"option": "new_per_video", "label": "Nueva de prueba"},
            {
                "option": "characters",
                "label": "Lista de prueba",
                "title": "TITULO DE PRUEBA",
                "empty_message": "Vacía de prueba.",
            },
        ],
        "new_per_video": {
            "id": "dummy_new_character",
            "max_attempts": 2,
            "casting": {
                "people": ["persona a", "persona b"],
                "ages": ["edad 1", "edad 2", "edad 3"],
            },
        },
        "characters": [
            {
                "id": "dummy_character",
                "display_name": "Personaje de prueba",
                "subject": "dummy subject",
                "description": "a dummy description",
                "identity": "dummy identity",
                "reference_image": None,
                "reference_seed": 7,
            }
        ],
    }


def _write(tmp_path, document):
    path = tmp_path / "protagonist.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _config_error(path):
    with pytest.raises(OperationalError) as caught:
        load_protagonist(path)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context.user_message


def _choice(tmp_path, reference_image=None):
    catalog = load_protagonist(_write(tmp_path, _document(tmp_path)))
    character = catalog.characters[0]
    if reference_image is not None:
        character = ProtagonistCharacter(
            **{**character.__dict__, "reference_image": reference_image}
        )
    return ProtagonistChoice(character=character, kontext=catalog.kontext)


# --- config/protagonist.json ---------------------------------------------------


def test_repository_config_saves_four_characters_with_their_portraits_and_kontext():
    catalog = load_protagonist(SETTINGS)

    assert [option.label for option in catalog.character_options()] == [
        "Hombre",
        "Mujer",
        "Alma",
        "Juan",
    ]
    # Every portrait is declared: the program uses it and never draws one.
    for character in catalog.characters:
        assert character.reference_image == Path(
            f"assets/personajes/{character.display_name}.png"
        )
    hombre = catalog.character("hombre")
    assert hombre.reference_seed == 2619685504240793
    assert "scar" not in hombre.identity
    # The three portraits made outside the program have no seed.
    assert [catalog.character(i).reference_seed for i in ("mujer", "alma", "juan")] == [
        None,
        None,
        None,
    ]
    assert catalog.kontext.workflow == Path(
        "config/comfyui_flux_kontext_workflow_api.json"
    )
    assert catalog.kontext.steps == 20
    assert catalog.kontext.guidance == 2.5


def test_loads_every_declared_value(tmp_path):
    catalog = load_protagonist(_write(tmp_path, _document(tmp_path)))
    character = catalog.character("dummy_character")

    assert catalog.kontext.model == "dummy_model.gguf"
    assert catalog.kontext.steps == 12
    assert catalog.kontext.guidance == 3.5
    assert character.display_name == "Personaje de prueba"
    assert character.subject == "dummy subject"
    assert character.description == "a dummy description"
    assert character.identity == "dummy identity"
    assert character.reference_seed == 7


@pytest.mark.parametrize("absent", [True, False])
def test_the_seed_is_optional_with_a_declared_portrait(tmp_path, absent):
    document = _document(tmp_path)
    character = document["characters"][0]
    character["reference_image"] = "dummy_portrait.png"
    if absent:
        character.pop("reference_seed")
    else:
        character["reference_seed"] = None

    loaded = load_protagonist(_write(tmp_path, document)).characters[0]

    assert loaded.reference_image == Path("dummy_portrait.png")
    assert loaded.reference_seed is None


@pytest.mark.parametrize("absent", [True, False])
def test_without_portrait_nor_seed_it_is_a_spanish_config_error(tmp_path, absent):
    document = _document(tmp_path)
    if absent:
        document["characters"][0].pop("reference_seed")
    else:
        document["characters"][0]["reference_seed"] = None

    assert "no tiene retrato ni semilla" in _config_error(_write(tmp_path, document))


def test_missing_file_and_bad_json_are_config_errors(tmp_path):
    assert "Falta el archivo" in _config_error(tmp_path / "missing.json")
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    assert "no es un JSON válido" in _config_error(path)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.__setitem__("characters", "x"), "«characters» debe ser una lista"),
        (lambda d: d.pop("characters"), "no declara «characters»"),
        (lambda d: d.pop("kontext"), "no declara «kontext»"),
        (
            lambda d: d["kontext"].__setitem__("steps", 0),
            "«kontext.steps» debe ser un entero",
        ),
        (
            lambda d: d["kontext"].__setitem__("steps", True),
            "«kontext.steps» debe ser un entero",
        ),
        (
            lambda d: d["kontext"].__setitem__("guidance", "2"),
            "«kontext.guidance» debe ser un número",
        ),
        (
            lambda d: d["kontext"].__setitem__("guidance", 0),
            "«kontext.guidance» debe ser un número",
        ),
        (
            lambda d: d["kontext"].__setitem__("model", " "),
            "«kontext.model» debe ser un texto",
        ),
        (
            lambda d: d["characters"][0].__setitem__("reference_seed", -1),
            "reference_seed» debe ser un entero",
        ),
        (
            lambda d: d["characters"][0].__setitem__("reference_seed", 1.5),
            "reference_seed» debe ser un entero",
        ),
        (
            lambda d: d["characters"][0].__setitem__("reference_image", ""),
            "reference_image» debe ser null",
        ),
        (
            lambda d: d["characters"][0].pop("identity"),
            "no declara «characters[0].identity»",
        ),
        (
            lambda d: d["characters"].append(deepcopy(d["characters"][0])),
            "el mismo «id»",
        ),
        (
            lambda d: d["characters"].__setitem__(0, "dummy"),
            "«characters[0]» debe ser un objeto",
        ),
        (lambda d: d.pop("menu"), "no declara «menu»"),
        (lambda d: d.__setitem__("menu", []), "«menu» debe ser una lista"),
        (lambda d: d["menu"].__setitem__(0, "dummy"), "«menu[0]» debe ser un objeto"),
        (
            lambda d: d["menu"][0].__setitem__("option", "dummy"),
            "«menu[0].option» debe ser",
        ),
        (
            lambda d: d["menu"].append({"option": "characters"}),
            "«characters» está repetida",
        ),
        (lambda d: d["menu"].pop(1), "le falta la opción «new_per_video»"),
        (lambda d: d["menu"][0].pop("label"), "no declara «menu[0].label»"),
        (lambda d: d["menu"][2].pop("label"), "no declara «menu[2].label»"),
        (lambda d: d["menu"][2].pop("title"), "no declara «menu[2].title»"),
        (
            lambda d: d["menu"][2].__setitem__("empty_message", " "),
            "«menu[2].empty_message» debe ser un texto",
        ),
        (lambda d: d.pop("new_per_video"), "no declara «new_per_video»"),
        (
            lambda d: d["new_per_video"].__setitem__("max_attempts", 0),
            "«new_per_video.max_attempts» debe ser",
        ),
        (
            lambda d: d["new_per_video"].__setitem__("max_attempts", True),
            "«new_per_video.max_attempts» debe ser",
        ),
        (lambda d: d["new_per_video"].pop("id"), "no declara «new_per_video.id»"),
        (
            lambda d: d["new_per_video"].__setitem__("id", "dummy_character"),
            "«new_per_video.id» no puede ser",
        ),
        (
            lambda d: d["new_per_video"].pop("casting"),
            "no declara «new_per_video.casting»",
        ),
        (
            lambda d: d["new_per_video"].__setitem__("casting", []),
            "«new_per_video.casting» debe ser un objeto",
        ),
        (
            lambda d: d["new_per_video"]["casting"].pop("ages"),
            "no declara «new_per_video.casting.ages»",
        ),
        (
            lambda d: d["new_per_video"]["casting"].__setitem__("people", []),
            "«new_per_video.casting.people» debe ser una lista",
        ),
        (
            lambda d: d["new_per_video"]["casting"].__setitem__("ages", ["x", " "]),
            "«new_per_video.casting.ages» debe ser una lista",
        ),
        (
            lambda d: d["new_per_video"]["casting"].__setitem__("people", "x"),
            "«new_per_video.casting.people» debe ser una lista",
        ),
    ],
)
def test_each_wrong_value_is_a_spanish_config_error(tmp_path, change, message):
    document = _document(tmp_path)
    change(document)

    assert message in _config_error(_write(tmp_path, document))


def test_choose_checks_the_character_the_model_the_workflow_and_the_portrait(tmp_path):
    document = _document(tmp_path)
    catalog = load_protagonist(_write(tmp_path, document))

    assert catalog.choose("dummy_character").character.character_id == "dummy_character"
    with pytest.raises(OperationalError, match="no declara el personaje «other»"):
        catalog.choose("other")

    Path(document["kontext"]["model_directory"], "dummy_model.gguf").unlink()
    with pytest.raises(OperationalError, match="No se encuentra el modelo de Kontext"):
        catalog.choose("dummy_character")

    document["kontext"]["workflow"] = str(tmp_path / "missing_workflow.json")
    catalog = load_protagonist(_write(tmp_path, document))
    with pytest.raises(OperationalError, match="No existe el workflow de Kontext"):
        catalog.choose("dummy_character")

    document = _document(tmp_path)
    document["characters"][0]["reference_image"] = str(tmp_path / "missing.png")
    catalog = load_protagonist(_write(tmp_path, document))
    with pytest.raises(OperationalError, match="No existe la imagen de referencia"):
        catalog.choose("dummy_character")


# --- Kontext backend ---------------------------------------------------------


def _kontext_settings(tmp_path):
    return load_protagonist(_write(tmp_path, _document(tmp_path))).kontext


def _comfy_settings(tmp_path, cleanup):
    return comfyui_settings(
        input_directory=tmp_path / "comfy_input",
        output_directory=tmp_path / "comfy_output",
        cleanup_after_copy=cleanup,
        pending_file=tmp_path / "test_pending.json",
    )


def test_kontext_workflow_takes_prompt_reference_model_steps_and_guidance(tmp_path):
    settings = _kontext_settings(tmp_path)
    backend = KontextBackend(settings, comfyui_url="http://dummy")
    backend.reference_input = "dummy_folder/reference.png"
    workflow = json.loads(settings.workflow.read_text(encoding="utf-8"))

    workflow = backend.inject_prompt(workflow, "dummy instruction")
    by_class = {node["class_type"]: node["inputs"] for node in workflow.values()}

    assert by_class["CLIPTextEncode"]["text"] == "dummy instruction"
    assert by_class["LoadImage"]["image"] == "dummy_folder/reference.png"
    assert by_class["UnetLoaderGGUF"]["unet_name"] == "dummy_model.gguf"
    assert by_class["BasicScheduler"]["steps"] == 12
    assert by_class["FluxGuidance"]["guidance"] == 3.5
    # The link of FluxKontextImageScale to LoadImage is not an «image» value.
    assert by_class["FluxKontextImageScale"]["image"] == ["40", 0]


def test_a_workflow_with_two_guidance_nodes_is_a_config_error(tmp_path):
    settings = _kontext_settings(tmp_path)
    backend = KontextBackend(settings, comfyui_url="http://dummy")
    workflow = json.loads(settings.workflow.read_text(encoding="utf-8"))
    workflow["99"] = {"class_type": "FluxGuidance", "inputs": {"guidance": 1.0}}

    with pytest.raises(
        OperationalError, match="un solo nodo con «guidance» \\(tiene 2\\)"
    ):
        backend.inject_prompt(workflow, "dummy instruction")


def test_kontext_keeps_its_own_steps_whatever_the_image_quality(tmp_path):
    backend = KontextBackend(_kontext_settings(tmp_path), comfyui_url="http://dummy")

    backend.use_image_quality(Mock())

    assert backend.image_quality is None


@pytest.mark.parametrize("cleanup", [True, False])
def test_the_portrait_is_in_the_comfyui_input_only_while_generating(tmp_path, cleanup):
    portrait = tmp_path / "portrait.png"
    portrait.write_bytes(b"portrait")
    backend = KontextBackend(
        _kontext_settings(tmp_path),
        comfyui_url="http://dummy",
        comfyui_settings=_comfy_settings(tmp_path, cleanup),
    )
    backend.use_reference(portrait)
    staged = []

    def fake_generate(self, **kwargs):
        staged_path = tmp_path / "comfy_input" / self.reference_input
        staged.append((self.reference_input, staged_path.read_bytes(), kwargs["seed"]))
        return tmp_path / "scene_003.png"

    with patch.object(ComfyUIBackend, "_generate", fake_generate):
        result = backend.generate(
            prompt="dummy",
            scene_number=3,
            output_dir=tmp_path,
            width=8,
            height=16,
            seed=5,
        )

    reference_input, content, seed = staged[0]
    assert result == tmp_path / "scene_003.png"
    assert content == b"portrait" and seed == 5
    assert reference_input.startswith("aivc_kontext/")
    assert reference_input.endswith(PROTAGONIST_REFERENCE_NAME)
    assert backend.reference_input is None
    assert (tmp_path / "comfy_input" / reference_input).exists() is (not cleanup)


def test_kontext_without_portrait_refuses_to_generate(tmp_path):
    backend = KontextBackend(_kontext_settings(tmp_path), comfyui_url="http://dummy")

    with pytest.raises(RuntimeError, match="retrato de referencia"):
        backend.generate(
            prompt="dummy", scene_number=1, output_dir=tmp_path, width=8, height=16
        )


# --- portrait and instruction ------------------------------------------------


def test_the_portrait_is_generated_once_with_flux_and_the_character_seed(tmp_path):
    flux = Mock(comfyui_url="http://dummy")

    def generate(**kwargs):
        path = Path(kwargs["output_dir"]) / "scene_000.png"
        path.write_bytes(b"flux portrait")
        return path

    flux.generate.side_effect = generate
    kontext = Mock()
    images = ProtagonistImages(
        _choice(tmp_path), flux_backend=flux, kontext_backend=kontext
    )

    reference = images.prepare(output_dir=tmp_path, width=8, height=16)

    kwargs = flux.generate.call_args.kwargs
    assert "a dummy description" in kwargs["prompt"]
    assert kwargs["seed"] == 7 and (kwargs["width"], kwargs["height"]) == (8, 16)
    assert reference == tmp_path / PROTAGONIST_REFERENCE_NAME
    assert reference.read_bytes() == b"flux portrait"
    assert not (tmp_path / "scene_000.png").exists()
    kontext.use_reference.assert_called_once_with(reference)


def test_the_seed_of_the_run_replaces_the_reference_seed_of_the_portrait(tmp_path):
    flux = Mock(comfyui_url="http://dummy")
    flux.generate.side_effect = lambda **kwargs: _write_png(Path(kwargs["output_dir"]))
    images = ProtagonistImages(
        _choice(tmp_path), flux_backend=flux, kontext_backend=Mock()
    )

    images.prepare(output_dir=tmp_path, width=8, height=16, seed=500)

    assert flux.generate.call_args.kwargs["seed"] == 500


def _write_png(folder):
    path = folder / "scene_000.png"
    path.write_bytes(b"flux portrait")
    return path


def test_a_declared_portrait_is_used_without_flux(tmp_path):
    portrait = tmp_path / "dummy_portrait.png"
    portrait.write_bytes(b"declared")
    flux = Mock(comfyui_url="http://dummy")
    kontext = Mock()
    images = ProtagonistImages(
        _choice(tmp_path, reference_image=portrait),
        flux_backend=flux,
        kontext_backend=kontext,
    )

    assert images.prepare(output_dir=tmp_path, width=8, height=16) == portrait
    flux.generate.assert_not_called()
    kontext.use_reference.assert_called_once_with(portrait)


def test_the_instruction_joins_the_scene_the_subject_and_the_identity(tmp_path):
    images = ProtagonistImages(
        _choice(tmp_path), flux_backend=Mock(comfyui_url="x"), kontext_backend=Mock()
    )

    instruction = images.instruction({"filmable_interpretation": " A dummy scene. "})

    assert instruction.startswith("A dummy scene. The protagonist is the dummy subject")
    assert "dummy identity" in instruction
    assert "{" not in instruction


def test_only_a_true_mark_uses_the_protagonist():
    assert uses_protagonist({"uses_protagonist": True})
    assert not uses_protagonist({"uses_protagonist": "true"})
    assert not uses_protagonist({"uses_protagonist": False})
    assert not uses_protagonist({})


# --- storyboard ----------------------------------------------------------------


def test_the_schema_asks_the_mark_only_with_protagonist():
    plain = storyboard_response_schema()["items"]
    marked = storyboard_response_schema(True)["items"]

    assert PROTAGONIST_FIELD not in plain["properties"]
    assert PROTAGONIST_FIELD not in plain["required"]
    assert marked["properties"][PROTAGONIST_FIELD] == {"type": "boolean"}
    assert marked["required"][-1] == PROTAGONIST_FIELD
    assert marked["additionalProperties"] is False


def _visual_scene(number, **extra):
    return {
        "scene": number,
        "visible_subject": "dummy subject",
        "visible_action": "dummy action",
        "visible_environment": "dummy place",
        "filmable_interpretation": "dummy image",
        **extra,
    }


def test_the_validator_keeps_the_mark_only_with_protagonist():
    scenes = [
        _visual_scene(1, uses_protagonist=True),
        _visual_scene(2, uses_protagonist=False),
    ]

    plain = StoryboardValidator().validate(scenes, 2)
    marked = StoryboardValidator().validate(scenes, 2, protagonist=True)

    assert all("uses_protagonist" not in scene for scene in plain)
    assert [scene["uses_protagonist"] for scene in marked] == [True, False]
    with pytest.raises(
        ValueError, match="La escena 2 no indica si sale el protagonista"
    ):
        StoryboardValidator().validate(
            [
                _visual_scene(1, uses_protagonist=True),
                _visual_scene(2, uses_protagonist="no"),
            ],
            2,
            protagonist=True,
        )


def test_the_composer_passes_the_mark_to_the_storyboard():
    base = [{"scene": 1, "text": "uno"}, {"scene": 2, "text": "dos"}]
    visual = StoryboardValidator().validate(
        [
            _visual_scene(1, uses_protagonist=True),
            _visual_scene(2, uses_protagonist=False),
        ],
        2,
        protagonist=True,
    )

    marked = StoryboardComposer().compose(base, visual, [1.0, 2.0])
    plain = StoryboardComposer().compose(
        base, StoryboardValidator().validate(visual, 2), [1.0, 2.0]
    )

    assert [scene["uses_protagonist"] for scene in marked] == [True, False]
    assert all("uses_protagonist" not in scene for scene in plain)


def test_the_storyboard_prompt_adds_the_block_only_with_protagonist():
    scenes = [{"scene": 1, "text": "Texto de prueba."}]
    profile = {"tone": "modo_conciencia", "format": "vertical"}
    engine = PromptEngine()

    plain = engine.build_storyboard_prompt(scenes=scenes, profile=profile)
    marked = engine.build_storyboard_prompt(
        scenes=scenes, profile=profile, protagonist_description="a dummy description"
    )

    assert "uses_protagonist" not in plain
    assert marked.startswith(plain)
    assert marked.endswith('cada objeto lleva "uses_protagonist" (true o false).')
    assert "la misma persona: a dummy description." in marked


# --- menu and request --------------------------------------------------------


def _options(tmp_path, characters=None):
    document = _document(tmp_path)
    if characters is not None:
        document["characters"] = [
            {**document["characters"][0], "id": character_id, "display_name": label}
            for character_id, label in characters
        ]
    lines = []
    loader = Mock(return_value=load_protagonist(_write(tmp_path, document)))
    options = CommonOptions(Mock(), on_cancel=Mock(), protagonist_loader=loader)
    return options, lines


def _answers(*indexes):
    """Selector that answers each menu with the next index (0 = first)."""
    pending = list(indexes)
    return lambda items: items[pending.pop(0)]


def test_the_menu_lists_its_options_in_the_config_order_and_texts(tmp_path):
    options, lines = _options(tmp_path, [("dummy_a", "A"), ("dummy_b", "B")])

    result = options.select_protagonist(writer=lines.append, selector=_answers(0))

    assert result == ProtagonistMenuOption(kind="none", label="No de prueba")
    assert result.character_id is None and not result.new_per_video
    assert lines == [
        "\nPROTAGONISTA\n",
        "1. No de prueba",
        "2. Nueva de prueba",
        "3. Lista de prueba",
    ]


def test_my_characters_lists_each_saved_one(tmp_path):
    # Its «Volver» is the one of every menu, added by the selector of
    # RunController (VOLVER, tests/test_back_navigation.py).
    options, lines = _options(tmp_path, [("dummy_a", "A"), ("dummy_b", "B")])

    result = options.select_protagonist(writer=lines.append, selector=_answers(2, 1))

    assert result == ProtagonistMenuOption(
        kind="characters", label="B", character_id="dummy_b"
    )
    assert not result.new_per_video and not result.opens_characters
    assert lines[4:] == [
        "\nTITULO DE PRUEBA\n",
        "1. A",
        "2. B",
    ]


def test_with_no_saved_character_it_says_so_and_asks_protagonista_again(tmp_path):
    options, lines = _options(tmp_path, [])

    result = options.select_protagonist(writer=lines.append, selector=_answers(2, 0))

    assert result == ProtagonistMenuOption(kind="none", label="No de prueba")
    assert lines == [
        "\nPROTAGONISTA\n",
        "1. No de prueba",
        "2. Nueva de prueba",
        "3. Lista de prueba",
        "\nVacía de prueba.",
        "\nPROTAGONISTA\n",
        "1. No de prueba",
        "2. Nueva de prueba",
        "3. Lista de prueba",
    ]


def test_the_menu_order_is_the_one_of_the_config(tmp_path):
    document = _document(tmp_path)
    document["menu"] = [document["menu"][2], document["menu"][1], document["menu"][0]]
    options = CommonOptions(
        Mock(),
        on_cancel=Mock(),
        protagonist_loader=Mock(
            return_value=load_protagonist(_write(tmp_path, document))
        ),
    )
    lines = []

    options.select_protagonist(writer=lines.append, selector=_answers(1))

    assert lines[1:] == ["1. Lista de prueba", "2. Nueva de prueba", "3. No de prueba"]


def test_the_menu_new_per_video_and_a_character(tmp_path):
    options, lines = _options(tmp_path, [("dummy_a", "A"), ("dummy_b", "B")])

    new = options.select_protagonist(writer=lines.append, selector=_answers(1))
    character = options.select_protagonist(writer=lines.append, selector=_answers(2, 1))

    assert new.new_per_video and new.character_id is None
    assert character.character_id == "dummy_b" and not character.new_per_video


def test_the_seed_picks_the_person_and_the_age_of_the_casting(tmp_path):
    settings = load_protagonist(_write(tmp_path, _document(tmp_path))).new_per_video

    assert settings.people == ("persona a", "persona b")
    assert settings.ages == ("edad 1", "edad 2", "edad 3")
    picks = {seed: settings.casting(seed) for seed in range(6)}
    assert picks == {
        0: ("persona a", "edad 1"),
        1: ("persona b", "edad 1"),
        2: ("persona a", "edad 2"),
        3: ("persona b", "edad 2"),
        4: ("persona a", "edad 3"),
        5: ("persona b", "edad 3"),
    }
    assert settings.casting(6) == ("persona a", "edad 1")


def test_the_repository_casting_has_women_and_men_of_every_age():
    settings = load_protagonist(SETTINGS).new_per_video

    assert settings.people == ("una mujer", "un hombre")
    assert len(settings.ages) == 4


def test_the_repository_menu_is_script_then_random_then_my_characters():
    catalog = load_protagonist(SETTINGS)

    assert [(option.kind, option.label) for option in catalog.menu] == [
        ("none", "Escena según el guion"),
        ("new_per_video", "Personaje aleatorio"),
        ("characters", "Mis personajes"),
    ]
    assert catalog.characters_menu.title == "MIS PERSONAJES"
    assert catalog.characters_menu.empty_message == "Aún no hay personajes guardados."
    assert catalog.label("none") == "Escena según el guion"
    assert catalog.label("new_per_video") == "Personaje aleatorio"


def test_the_request_takes_one_protagonist_option_only():
    request = StandardExecutionRequest(
        pipeline_mode="full",
        new_protagonist=True,
    )

    assert request.new_protagonist is True and request.protagonist is None
    with pytest.raises(ValueError, match="una sola opción"):
        StandardExecutionRequest(
            pipeline_mode="full",
            protagonist="dummy_character",
            new_protagonist=True,
        )
    with pytest.raises(TypeError, match="new_protagonist"):
        StandardExecutionRequest(
            pipeline_mode="full",
            new_protagonist="yes",
        )


def test_the_request_keeps_the_character_id_and_rejects_other_text():
    request = StandardExecutionRequest(
        pipeline_mode="full",
        protagonist="dummy_character",
    )

    assert request.protagonist == "dummy_character"
    assert (
        StandardExecutionRequest(
            pipeline_mode="full",
        ).protagonist
        is None
    )
    with pytest.raises(ValueError):
        StandardExecutionRequest(
            pipeline_mode="full",
            protagonist="Personaje A",
        )


# --- image routing -----------------------------------------------------------


def test_marked_scenes_go_to_kontext_and_the_rest_to_flux():
    backend = Mock()
    builder = ImageBuilder(backend=backend)
    builder.protagonist_images = Mock()
    builder._kontext_instructions = {2: "dummy instruction"}

    builder._generate_image("flux prompt", 1, "out", 8, 16, seed=11)
    builder._generate_image("flux prompt", 2, "out", 8, 16, seed=12)

    backend.generate.assert_called_once_with(
        prompt="flux prompt",
        scene_number=1,
        output_dir="out",
        width=8,
        height=16,
        seed=11,
    )
    builder.protagonist_images.generate.assert_called_once_with(
        instruction="dummy instruction",
        scene_number=2,
        output_dir="out",
        width=8,
        height=16,
        seed=12,
    )


def test_without_protagonist_no_portrait_is_prepared(tmp_path):
    builder = ImageBuilder(backend=Mock())

    builder._prepare_protagonist(output_dir=tmp_path, width=8, height=16)

    assert builder.protagonist_images is None
    assert builder._kontext_instructions == {}


def test_with_protagonist_the_portrait_is_prepared_before_the_scenes(tmp_path):
    flux = Mock(comfyui_url="http://dummy")
    builder = ImageBuilder(backend=flux, protagonist=_choice(tmp_path))

    with patch("app.modules.images.image_builder.ProtagonistImages") as images_class:
        images_class.return_value.prepare.return_value = tmp_path / "protagonista.png"
        builder._prepare_protagonist(output_dir=tmp_path, width=8, height=16)

    images_class.assert_called_once_with(builder.protagonist, flux_backend=flux)
    images_class.return_value.prepare.assert_called_once_with(
        output_dir=tmp_path, width=8, height=16
    )
    assert builder.protagonist_images is images_class.return_value


def test_with_run_seeds_the_portrait_takes_the_seed_of_the_run(tmp_path):
    flux = Mock(comfyui_url="http://dummy")
    builder = ImageBuilder(
        backend=flux,
        protagonist=_choice(tmp_path),
        seeds=RunSeeds(mode="random", image_base=500, retry_base=500),
    )

    with patch("app.modules.images.image_builder.ProtagonistImages") as images_class:
        images_class.return_value.prepare.return_value = tmp_path / "protagonista.png"
        builder._prepare_protagonist(output_dir=tmp_path, width=8, height=16)

    images_class.return_value.prepare.assert_called_once_with(
        output_dir=tmp_path, width=8, height=16, seed=500
    )


def test_the_kontext_settings_dataclass_points_to_the_model_file():
    settings = KontextSettings(
        workflow=Path("dummy.json"),
        model="dummy.gguf",
        model_directory=Path("dummy_models"),
        steps=1,
        guidance=1.0,
    )

    assert settings.model_path == Path("dummy_models/dummy.gguf")


# --- storyboard builder --------------------------------------------------------


class _RecordingStoryboardAI:
    calls = []

    def __init__(self, ai_config, **options):
        _RecordingStoryboardAI.calls.append(options)
        self.options = options

    def build(self, prompt):
        _RecordingStoryboardAI.prompts.append(prompt)
        scene = _visual_scene(1)
        if self.options.get("protagonist"):
            scene["uses_protagonist"] = True
        return json.dumps([scene])


def _build_storyboard(tmp_path, protagonist):
    from types import SimpleNamespace

    from app.modules.storyboard.storyboard_builder import StoryboardBuilder
    from app.shared.format_catalog import FormatCatalog

    catalog_path = tmp_path / "formats.json"
    catalog_path.write_text(
        json.dumps(
            {
                "formats": {
                    "vertical": {
                        "display_name": "Formato técnico",
                        "order": 1,
                        "scene_seconds": {
                            "min": 1,
                            "target_min": 2,
                            "target_max": 8,
                            "max": 9,
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    script_path = tmp_path / "guion.txt"
    script_path.write_text("Una frase de prueba.", encoding="utf-8")
    audio_path = tmp_path / "voz.mp3"
    audio_path.write_bytes(b"audio")
    output_path = tmp_path / "storyboard.json"
    project = SimpleNamespace(
        final_audio_path=lambda: tmp_path / "audio_final.mp3",
        audio_path=lambda: audio_path,
        script_path=lambda: script_path,
        storyboard_path=lambda: output_path,
    )
    config = SimpleNamespace(
        get_ai_config=lambda: {"model": "dummy-model"},
        get_profile_config=lambda: {"tone": "modo_conciencia", "format": "vertical"},
    )
    _RecordingStoryboardAI.calls = []
    _RecordingStoryboardAI.prompts = []
    options = {} if protagonist is None else {"protagonist": protagonist}
    with (
        patch(
            "app.modules.storyboard.storyboard_builder.MediaProbe.get_duration",
            return_value=3.0,
        ),
        patch(
            "app.modules.storyboard.storyboard_builder.StoryboardAIBuilder",
            _RecordingStoryboardAI,
        ),
        patch("app.modules.storyboard.storyboard_builder.ProgressLogger"),
    ):
        StoryboardBuilder(
            config_manager=config,
            project=project,
            format_catalog=FormatCatalog(catalog_path),
            **options,
        ).build()
    return json.loads(output_path.read_text(encoding="utf-8"))


def test_the_storyboard_with_protagonist_asks_and_keeps_the_mark(tmp_path):
    scenes = _build_storyboard(tmp_path, _choice(tmp_path))

    assert _RecordingStoryboardAI.calls == [{"protagonist": True}]
    assert "la misma persona: a dummy description." in _RecordingStoryboardAI.prompts[0]
    assert scenes[0]["uses_protagonist"] is True


def test_the_storyboard_without_protagonist_is_the_one_of_always(tmp_path):
    scenes = _build_storyboard(tmp_path, None)

    assert _RecordingStoryboardAI.calls == [{}]
    assert "uses_protagonist" not in _RecordingStoryboardAI.prompts[0]
    assert "uses_protagonist" not in scenes[0]


# --- scenes that go to Kontext, manifest and menu request ----------------------


def test_only_marked_scenes_get_a_kontext_instruction():
    builder = ImageBuilder(backend=Mock())
    builder.protagonist_images = Mock()
    builder.protagonist_images.instruction.side_effect = lambda scene: (
        f"instruction {scene['scene']}"
    )

    marked = builder._register_kontext_scene({"scene": 1, "uses_protagonist": True}, 1)
    unmarked = builder._register_kontext_scene(
        {"scene": 2, "uses_protagonist": False}, 2
    )

    assert (marked, unmarked) == ("instruction 1", None)
    assert builder._kontext_instructions == {1: "instruction 1"}


def test_without_protagonist_a_marked_scene_goes_to_flux():
    builder = ImageBuilder(backend=Mock())

    assert (
        builder._register_kontext_scene({"scene": 1, "uses_protagonist": True}, 1)
        is None
    )
    assert builder._kontext_instructions == {}


def test_the_image_manifest_keeps_the_protagonist_only_in_its_scenes():
    from app.modules.images.manifest_writer import ImageManifestWriter

    result = Mock(scene_number=1, width=8, height=16, duration=2.0)
    metadata = {"positive_prompt": "p", "negative_prompt": "", "visual_director": {}}
    writer = ImageManifestWriter()

    plain = writer.build_entry(result, "p", dict(metadata), "scene_001.png")
    marked = writer.build_entry(
        result,
        "instruction",
        {**metadata, "protagonist": {"character": "dummy_character"}},
        "scene_001.png",
    )

    assert "protagonist" not in plain
    assert marked["protagonist"] == {"character": "dummy_character"}
    assert marked["prompt"] == "instruction"


def test_the_menu_answer_reaches_the_request():
    from app.controllers.run_controller import RunController
    from app.shared.profile_identity import OperationalProfileKey, ProfileComponent

    controller = RunController()
    controller.select_visual_pipeline = Mock(return_value="script")
    controller.select_pipeline_mode = Mock(return_value="full")
    controller.select_profile = Mock(
        return_value={
            "profile_key": OperationalProfileKey(
                ProfileComponent.GUION, "vertical", "dummy_profile"
            ),
            "subtitle_profile_key": None,
        }
    )
    controller.select_voice_config = Mock(return_value="dummy_voice")
    controller.select_music_category = Mock(return_value=None)
    controller.select_image_source = Mock(
        return_value=ImageSourceOption(kind="generate", label="Generar con IA")
    )
    controller.select_image_quality = Mock(return_value="normal")
    controller.select_protagonist = Mock(
        return_value=ProtagonistMenuOption(
            kind="characters", label="Personaje", character_id="dummy_character"
        )
    )
    controller.select_overlays_mode = Mock(return_value="off")
    controller.select_intro_outro = Mock(return_value=None)
    controller.ask_project = Mock(return_value=("Proyecto", False))

    request = controller.run()

    controller.select_protagonist.assert_called_once_with()
    assert request.route.protagonist == "dummy_character"
    assert request.route.new_protagonist is False

    controller.select_protagonist.return_value = ProtagonistMenuOption(
        kind="new_per_video", label="Nueva"
    )
    request = controller.run()

    assert request.route.protagonist is None
    assert request.route.new_protagonist is True


def test_routes_without_a_final_video_do_not_ask_the_protagonist():
    from app.controllers.run_controller import RunController
    from app.shared.profile_identity import OperationalProfileKey, ProfileComponent

    controller = RunController()
    controller.select_visual_pipeline = Mock(return_value="script")
    controller.select_pipeline_mode = Mock(return_value="storyboard")
    controller.select_profile = Mock(
        return_value={
            "profile_key": OperationalProfileKey(
                ProfileComponent.GUION, "vertical", "dummy_profile"
            ),
            "subtitle_profile_key": None,
        }
    )
    controller.select_voice_config = Mock(return_value="dummy_voice")
    controller.select_music_category = Mock(return_value=None)
    controller.select_protagonist = Mock(return_value="dummy_character")
    controller.ask_project = Mock(return_value=("Proyecto", False))

    request = controller.run()

    controller.select_protagonist.assert_not_called()
    assert request.route.protagonist is None
