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
from app.modules.images.protagonist import (
    PROTAGONIST_REFERENCE_NAME,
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
from app.shared.comfyui_files import ComfyUISettings
from app.shared.operational_error import OperationalError


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY_ROOT / "config" / "protagonist.json"
KONTEXT_WORKFLOW = (
    REPOSITORY_ROOT / "config" / "comfyui_flux_kontext_workflow_api.json"
)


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


def test_repository_config_declares_one_ready_character_with_kontext():
    catalog = load_protagonist(SETTINGS)

    assert [character.character_id for character in catalog.characters] == [
        "character_1"
    ]
    assert catalog.kontext.workflow == Path(
        "config/comfyui_flux_kontext_workflow_api.json"
    )
    assert catalog.kontext.steps == 20
    assert catalog.kontext.guidance == 2.5
    assert catalog.characters[0].reference_image is None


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


def test_missing_file_and_bad_json_are_config_errors(tmp_path):
    assert "Falta el archivo" in _config_error(tmp_path / "missing.json")
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    assert "no es un JSON válido" in _config_error(path)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.__setitem__("characters", []), "«characters» debe ser una lista"),
        (lambda d: d.pop("kontext"), "no declara «kontext»"),
        (lambda d: d["kontext"].__setitem__("steps", 0), "«kontext.steps» debe ser un entero"),
        (lambda d: d["kontext"].__setitem__("steps", True), "«kontext.steps» debe ser un entero"),
        (lambda d: d["kontext"].__setitem__("guidance", "2"), "«kontext.guidance» debe ser un número"),
        (lambda d: d["kontext"].__setitem__("guidance", 0), "«kontext.guidance» debe ser un número"),
        (lambda d: d["kontext"].__setitem__("model", " "), "«kontext.model» debe ser un texto"),
        (lambda d: d["characters"][0].__setitem__("reference_seed", -1), "reference_seed» debe ser un entero"),
        (lambda d: d["characters"][0].__setitem__("reference_seed", 1.5), "reference_seed» debe ser un entero"),
        (lambda d: d["characters"][0].__setitem__("reference_image", ""), "reference_image» debe ser null"),
        (lambda d: d["characters"][0].pop("identity"), "no declara «characters[0].identity»"),
        (lambda d: d["characters"].append(deepcopy(d["characters"][0])), "el mismo «id»"),
        (lambda d: d["characters"].__setitem__(0, "dummy"), "«characters[0]» debe ser un objeto"),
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
    return ComfyUISettings(
        input_directory=tmp_path / "comfy_input",
        output_directory=tmp_path / "comfy_output",
        cleanup_after_copy=cleanup,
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

    with pytest.raises(OperationalError, match="un solo nodo con «guidance» \\(tiene 2\\)"):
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
            prompt="dummy", scene_number=3, output_dir=tmp_path, width=8, height=16, seed=5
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
        backend.generate(prompt="dummy", scene_number=1, output_dir=tmp_path, width=8, height=16)


# --- portrait and instruction ------------------------------------------------


def test_the_portrait_is_generated_once_with_flux_and_the_character_seed(tmp_path):
    flux = Mock(comfyui_url="http://dummy")

    def generate(**kwargs):
        path = Path(kwargs["output_dir"]) / "scene_000.png"
        path.write_bytes(b"flux portrait")
        return path

    flux.generate.side_effect = generate
    kontext = Mock()
    images = ProtagonistImages(_choice(tmp_path), flux_backend=flux, kontext_backend=kontext)

    reference = images.prepare(output_dir=tmp_path, width=8, height=16)

    kwargs = flux.generate.call_args.kwargs
    assert "a dummy description" in kwargs["prompt"]
    assert kwargs["seed"] == 7 and (kwargs["width"], kwargs["height"]) == (8, 16)
    assert reference == tmp_path / PROTAGONIST_REFERENCE_NAME
    assert reference.read_bytes() == b"flux portrait"
    assert not (tmp_path / "scene_000.png").exists()
    kontext.use_reference.assert_called_once_with(reference)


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
    scenes = [_visual_scene(1, uses_protagonist=True), _visual_scene(2, uses_protagonist=False)]

    plain = StoryboardValidator().validate(scenes, 2)
    marked = StoryboardValidator().validate(scenes, 2, protagonist=True)

    assert all("uses_protagonist" not in scene for scene in plain)
    assert [scene["uses_protagonist"] for scene in marked] == [True, False]
    with pytest.raises(ValueError, match="La escena 2 no indica si sale el protagonista"):
        StoryboardValidator().validate(
            [_visual_scene(1, uses_protagonist=True), _visual_scene(2, uses_protagonist="no")],
            2,
            protagonist=True,
        )


def test_the_composer_passes_the_mark_to_the_storyboard():
    base = [{"scene": 1, "text": "uno"}, {"scene": 2, "text": "dos"}]
    visual = StoryboardValidator().validate(
        [_visual_scene(1, uses_protagonist=True), _visual_scene(2, uses_protagonist=False)],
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


def _options(characters):
    lines = []
    terminal = Mock()
    loader = Mock(return_value=Mock(characters=characters))
    options = CommonOptions(terminal, on_cancel=Mock(), protagonist_loader=loader)
    return options, lines, loader


def _character(character_id, display_name):
    return Mock(character_id=character_id, display_name=display_name)


def test_menu_no_returns_none_without_reading_the_config():
    options, lines, loader = _options([_character("dummy_a", "A")])

    result = options.select_protagonist(writer=lines.append, selector=lambda items: items[0])

    assert result is None
    loader.assert_not_called()
    assert lines == [
        "\nPROTAGONISTA\n",
        "1. No (cada escena con sus propias personas)",
        "2. Sí (la misma persona en las escenas donde salga)",
    ]


def test_menu_yes_with_one_character_does_not_ask_which():
    options, lines, _ = _options([_character("dummy_a", "A")])

    result = options.select_protagonist(writer=lines.append, selector=lambda items: items[1])

    assert result == "dummy_a"
    assert "\nPERSONAJE\n" not in lines


def test_menu_yes_with_two_characters_asks_which_by_display_name():
    options, lines, _ = _options([_character("dummy_a", "A"), _character("dummy_b", "B")])
    answers = iter((1, 1))

    result = options.select_protagonist(
        writer=lines.append, selector=lambda items: items[next(answers)]
    )

    assert result == "dummy_b"
    assert lines[-3:] == ["\nPERSONAJE\n", "1. A", "2. B"]


def test_the_request_keeps_the_character_id_and_rejects_other_text():
    request = StandardExecutionRequest(
        pipeline_mode="full",
        visual_pipeline="video",
        script_source="manual",
        protagonist="dummy_character",
    )

    assert request.protagonist == "dummy_character"
    assert StandardExecutionRequest(
        pipeline_mode="full", visual_pipeline="video", script_source="manual"
    ).protagonist is None
    with pytest.raises(ValueError):
        StandardExecutionRequest(
            pipeline_mode="full",
            visual_pipeline="video",
            script_source="manual",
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
        prompt="flux prompt", scene_number=1, output_dir="out", width=8, height=16, seed=11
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
    catalog_path.write_text(json.dumps({"formats": {"vertical": {
        "display_name": "Formato técnico",
        "order": 1,
        "scene_seconds": {"min": 1, "target_min": 2, "target_max": 8, "max": 9},
    }}}), encoding="utf-8")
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
    with patch(
        "app.modules.storyboard.storyboard_builder.MediaProbe.get_duration",
        return_value=3.0,
    ), patch(
        "app.modules.storyboard.storyboard_builder.StoryboardAIBuilder",
        _RecordingStoryboardAI,
    ), patch("app.modules.storyboard.storyboard_builder.ProgressLogger"):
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
    builder.protagonist_images.instruction.side_effect = lambda scene: f"instruction {scene['scene']}"

    marked = builder._register_kontext_scene({"scene": 1, "uses_protagonist": True}, 1)
    unmarked = builder._register_kontext_scene({"scene": 2, "uses_protagonist": False}, 2)

    assert (marked, unmarked) == ("instruction 1", None)
    assert builder._kontext_instructions == {1: "instruction 1"}


def test_without_protagonist_a_marked_scene_goes_to_flux():
    builder = ImageBuilder(backend=Mock())

    assert builder._register_kontext_scene({"scene": 1, "uses_protagonist": True}, 1) is None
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
    controller.select_visual_pipeline = Mock(return_value="video")
    controller.select_pipeline_mode = Mock(return_value="full")
    controller.select_profile = Mock(return_value={
        "profile_key": OperationalProfileKey(ProfileComponent.VIDEO, "vertical", "dummy_profile"),
        "subtitle_profile_key": None,
    })
    controller.select_voice_config = Mock(return_value="dummy_voice")
    controller.select_music_category = Mock(return_value=None)
    controller.select_image_quality = Mock(return_value="normal")
    controller.select_protagonist = Mock(return_value="dummy_character")
    controller.select_overlays_mode = Mock(return_value="off")
    controller.select_intro_outro = Mock(return_value=None)
    controller.ask_project = Mock(return_value=("Proyecto", False))

    request = controller.run()

    controller.select_protagonist.assert_called_once_with()
    assert request.route.protagonist == "dummy_character"


def test_routes_without_a_final_video_do_not_ask_the_protagonist():
    from app.controllers.run_controller import RunController
    from app.shared.profile_identity import OperationalProfileKey, ProfileComponent

    controller = RunController()
    controller.select_visual_pipeline = Mock(return_value="video")
    controller.select_pipeline_mode = Mock(return_value="storyboard")
    controller.select_profile = Mock(return_value={
        "profile_key": OperationalProfileKey(ProfileComponent.VIDEO, "vertical", "dummy_profile"),
        "subtitle_profile_key": None,
    })
    controller.select_voice_config = Mock(return_value="dummy_voice")
    controller.select_music_category = Mock(return_value=None)
    controller.select_protagonist = Mock(return_value="dummy_character")
    controller.ask_project = Mock(return_value=("Proyecto", False))

    request = controller.run()

    controller.select_protagonist.assert_not_called()
    assert request.route.protagonist is None
