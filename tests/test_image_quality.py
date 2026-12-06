"""CALIDAD DE IMAGEN: the Normal and Rápida modes of Flux (J1)."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.controllers.interaction.common_options import CommonOptions
from app.core.execution_request import (
    DesignExecutionRequest,
    StandardExecutionRequest,
)
from app.managers.pipeline_summary import PipelineSummary
from app.modules.images.backends.comfyui_backend import ComfyUIBackend
from app.modules.images.image_builder import ImageBuilder
from app.modules.images.image_quality import (
    ImageQualityLora,
    ImageQualityMode,
    add_image_quality_detail,
    apply_image_quality,
    load_image_quality,
)
from tests.comfyui_settings_helpers import comfyui_settings
from app.shared.operational_error import OperationalError


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY_ROOT / "config" / "comfyui.json"
FLUX_WORKFLOW = REPOSITORY_ROOT / "config" / "comfyui_flux_workflow_api.json"

NORMAL = ImageQualityMode(
    mode_id="test_normal",
    display_name="Normal de prueba",
    menu_detail="detalle normal",
    steps=20,
    lora=None,
)
FAST = ImageQualityMode(
    mode_id="test_fast",
    display_name="Rápida de prueba",
    menu_detail="detalle rápido",
    steps=8,
    lora=ImageQualityLora(file="dummy_lora.safetensors", strength=0.75),
)


def _document(lora_directory="test_loras"):
    return {
        "input_directory": "test_comfy/input",
        "output_directory": "test_comfy/output",
        "cleanup_after_copy": False,
        "image_quality": {
            "default": "test_normal",
            "lora_directory": lora_directory,
            "modes": [
                {
                    "id": "test_normal",
                    "display_name": "Normal de prueba",
                    "menu_detail": "detalle normal",
                    "steps": 20,
                    "lora": None,
                },
                {
                    "id": "test_fast",
                    "display_name": "Rápida de prueba",
                    "menu_detail": "detalle rápido",
                    "steps": 8,
                    "lora": {
                        "file": "dummy_lora.safetensors",
                        "strength": 0.75,
                    },
                },
            ],
        },
    }


def _write(tmp_path, document):
    path = tmp_path / "comfyui.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _config_error(path):
    with pytest.raises(OperationalError) as caught:
        load_image_quality(path)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context


# --- configuration -----------------------------------------------------------


def test_the_project_declares_normal_as_today_and_rapida_with_turbo_alpha():
    catalog = load_image_quality(SETTINGS)

    assert catalog.default_id == "normal"
    assert catalog.lora_directory == Path("ComfyUI/ComfyUI/models/loras")
    assert catalog.modes == (
        ImageQualityMode(
            mode_id="normal",
            display_name="Normal",
            menu_detail="mejor calidad",
            steps=20,
            lora=None,
        ),
        ImageQualityMode(
            mode_id="rapida",
            display_name="Rápida",
            menu_detail="unas 2 veces más rápida",
            steps=8,
            lora=ImageQualityLora(
                file="FLUX.1-Turbo-Alpha.safetensors",
                strength=1.0,
            ),
        ),
    )
    assert catalog.mode() is catalog.modes[0]


def test_the_normal_steps_are_the_steps_of_the_workflow_file():
    workflow = json.loads(FLUX_WORKFLOW.read_text(encoding="utf-8"))
    (steps,) = [
        node["inputs"]["steps"]
        for node in workflow.values()
        if "steps" in node["inputs"]
    ]

    assert load_image_quality(SETTINGS).mode("normal").steps == steps


def test_modes_are_read_as_declared(tmp_path):
    catalog = load_image_quality(_write(tmp_path, _document()))

    assert catalog.modes == (NORMAL, FAST)
    assert catalog.mode("test_fast") == FAST
    assert catalog.mode(None) == NORMAL
    assert FAST.menu_label == "Rápida de prueba (detalle rápido)"


@pytest.mark.parametrize(
    "remove",
    (
        ("image_quality",),
        ("image_quality", "default"),
        ("image_quality", "lora_directory"),
        ("image_quality", "modes"),
        ("image_quality", "modes", 0, "id"),
        ("image_quality", "modes", 0, "display_name"),
        ("image_quality", "modes", 0, "menu_detail"),
        ("image_quality", "modes", 0, "steps"),
        ("image_quality", "modes", 0, "lora"),
        ("image_quality", "modes", 1, "lora", "file"),
        ("image_quality", "modes", 1, "lora", "strength"),
    ),
)
def test_each_key_is_required(tmp_path, remove):
    document = _document()
    parent = document
    for key in remove[:-1]:
        parent = parent[key]
    del parent[remove[-1]]

    context = _config_error(_write(tmp_path, document))

    assert str(remove[-1]) in context.user_message
    assert context.user_message.startswith("«") or "En «" in context.user_message


@pytest.mark.parametrize(
    ("path", "value", "fragment"),
    (
        (("default",), "test_missing", "no declara la calidad de imagen «test_missing»"),
        (("default",), " ", "«image_quality.default» debe ser un texto no vacío"),
        (("modes",), [], "debe ser una lista con al menos un modo"),
        (("modes", 0, "steps"), 0, "debe ser un entero mayor que cero"),
        (("modes", 0, "steps"), True, "debe ser un entero mayor que cero"),
        (("modes", 0, "steps"), 8.5, "debe ser un entero mayor que cero"),
        (("modes", 1, "lora"), "dummy_lora.safetensors", "debe ser null o un objeto"),
        (("modes", 1, "lora", "strength"), "1", "debe ser un número"),
        (("modes", 1, "id"), "test_normal", "el mismo «id»"),
    ),
)
def test_wrong_values_are_config_errors(tmp_path, path, value, fragment):
    document = _document()
    parent = document["image_quality"]
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value

    context = _config_error(_write(tmp_path, document))

    assert fragment in context.user_message


def test_a_missing_lora_file_is_a_config_error(tmp_path):
    catalog = load_image_quality(
        _write(tmp_path, _document(str(tmp_path / "loras")))
    )

    assert catalog.require_lora_file(catalog.mode("test_normal")) is None
    with pytest.raises(OperationalError) as caught:
        catalog.require_lora_file(catalog.mode("test_fast"))

    context = caught.value.context
    assert context.family == "CONFIG"
    assert context.user_message == (
        "Falta la LoRA de la calidad de imagen «Rápida de prueba»: "
        f"«{(tmp_path / 'loras' / 'dummy_lora.safetensors').as_posix()}»."
    )

    (tmp_path / "loras").mkdir()
    (tmp_path / "loras" / "dummy_lora.safetensors").write_bytes(b"lora")
    assert catalog.require_lora_file(catalog.mode("test_fast")) == (
        tmp_path / "loras" / "dummy_lora.safetensors"
    )


# --- the workflow --------------------------------------------------------------


def _flux_workflow():
    return json.loads(FLUX_WORKFLOW.read_text(encoding="utf-8"))


def test_normal_only_sets_the_steps_it_already_has():
    workflow = _flux_workflow()

    assert apply_image_quality(deepcopy(workflow), NORMAL) == workflow


def test_rapida_puts_the_lora_between_the_model_and_its_users():
    original = _flux_workflow()

    workflow = apply_image_quality(deepcopy(original), FAST)

    assert set(workflow) == set(original) | {"31"}
    assert workflow["31"] == {
        "inputs": {
            "lora_name": "dummy_lora.safetensors",
            "strength_model": 0.75,
            "model": ["12", 0],
        },
        "class_type": "LoraLoaderModelOnly",
        "_meta": {"title": "LoRA (Rápida de prueba)"},
    }
    assert workflow["30"]["inputs"]["model"] == ["31", 0]
    assert workflow["17"]["inputs"]["steps"] == 8
    changed = {
        node_id
        for node_id in original
        if workflow[node_id] != original[node_id]
    }
    assert changed == {"17", "30"}


def test_every_user_of_the_model_takes_the_lora():
    workflow = {
        "1": {"class_type": "UNETLoader", "inputs": {}},
        "7": {"class_type": "test_a", "inputs": {"model": ["1", 0], "steps": 3}},
        "9": {"class_type": "test_b", "inputs": {"model": ["1", 0], "clip": ["1", 1]}},
    }

    apply_image_quality(workflow, FAST)

    assert workflow["7"]["inputs"]["model"] == ["10", 0]
    assert workflow["9"]["inputs"] == {"model": ["10", 0], "clip": ["1", 1]}
    assert workflow["10"]["inputs"]["model"] == ["1", 0]


@pytest.mark.parametrize(
    ("workflow", "fragment"),
    (
        ({"1": {"class_type": "UNETLoader", "inputs": {}}}, "un solo nodo con «steps» (tiene 0)"),
        (
            {
                "1": {"class_type": "test_a", "inputs": {"steps": 1}},
                "2": {"class_type": "test_b", "inputs": {"steps": 1}},
            },
            "un solo nodo con «steps» (tiene 2)",
        ),
        (
            {"1": {"class_type": "test_a", "inputs": {"steps": 1}}},
            "un solo nodo UNETLoader (tiene 0)",
        ),
    ),
)
def test_a_workflow_it_cannot_change_is_an_error(workflow, fragment):
    with pytest.raises(ValueError, match=fragment.replace("(", r"\(").replace(")", r"\)")):
        apply_image_quality(workflow, FAST)


class _CapturingBackend(ComfyUIBackend):

    def __init__(self, **kwargs):
        super().__init__(
            workflow_path=FLUX_WORKFLOW,
            comfyui_settings=comfyui_settings(
                input_directory=Path("test_in"),
                output_directory=Path("test_out"),
                cleanup_after_copy=False,
                pending_file=Path("test_out/test_pending.json"),
            ),
            **kwargs,
        )
        self.payloads = []

    def queue_prompt(self, workflow, client_id):
        self.payloads.append(json.dumps(workflow, sort_keys=True))
        return "test-prompt"

    def wait_for_image(self, prompt_id):
        return {"filename": "x.png"}

    def download_image(self, image_info, scene_number, output_dir):
        return Path(output_dir) / "x.png"


def _payload(backend):
    backend.generate(
        prompt="test prompt",
        scene_number=1,
        output_dir=Path("test_project"),
        width=1080,
        height=1920,
        seed=1234,
    )
    return backend.payloads[-1]


def test_normal_sends_comfyui_exactly_what_it_sent_before_j1():
    before_j1 = _payload(_CapturingBackend())
    normal = load_image_quality(SETTINGS).mode("normal")

    assert _payload(_CapturingBackend(image_quality=normal)) == before_j1


def test_rapida_keeps_the_seed_prompt_and_size():
    rapida = load_image_quality(SETTINGS).mode("rapida")
    workflow = json.loads(_payload(_CapturingBackend(image_quality=rapida)))

    assert workflow["25"]["inputs"]["noise_seed"] == 1234
    assert workflow["6"]["inputs"]["text"] == "test prompt"
    assert workflow["27"]["inputs"]["width"] == 1080
    assert workflow["17"]["inputs"]["steps"] == 8
    assert workflow["31"]["inputs"]["lora_name"] == (
        "FLUX.1-Turbo-Alpha.safetensors"
    )
    assert workflow["31"]["inputs"]["strength_model"] == 1.0


# --- menu, request, builder and summary -------------------------------------


def test_the_menu_lists_the_modes_in_the_declared_order(tmp_path):
    path = _write(tmp_path, _document())
    written = []
    options = CommonOptions(
        terminal=None,
        on_cancel=None,
        image_quality_loader=lambda: load_image_quality(path),
    )

    chosen = options.select_image_quality(
        writer=written.append,
        selector=lambda items: items[1],
    )

    assert chosen == "test_fast"
    assert written == [
        "\nCALIDAD DE IMAGEN\n",
        "1. Normal de prueba (detalle normal)",
        "2. Rápida de prueba (detalle rápido)",
    ]


def test_the_project_menu_reads_like_the_other_questions():
    written = []

    CommonOptions(terminal=None, on_cancel=None).select_image_quality(
        writer=written.append,
        selector=lambda items: items[0],
    )

    assert written == [
        "\nCALIDAD DE IMAGEN\n",
        "1. Normal (mejor calidad)",
        "2. Rápida (unas 2 veces más rápida)",
    ]


def test_the_requests_carry_a_technical_id():
    standard = StandardExecutionRequest(
        pipeline_mode="full",
        visual_pipeline="image",
        script_source="generated",
        image_quality="Test_Fast",
    )

    assert standard.image_quality == "test_fast"
    assert DesignExecutionRequest(mode="design_image").image_quality is None
    with pytest.raises(ValueError, match="image_quality"):
        DesignExecutionRequest(mode="design_image", image_quality="no válida")


def _builder(tmp_path, image_quality, backend=None):
    path = _write(tmp_path, _document(str(tmp_path / "loras")))
    builder = ImageBuilder(
        image_quality=image_quality,
        image_quality_loader=lambda: load_image_quality(path),
        backend=backend,
    )
    return builder


def test_the_builder_gives_its_backend_the_chosen_mode(tmp_path):
    (tmp_path / "loras").mkdir()
    (tmp_path / "loras" / "dummy_lora.safetensors").write_bytes(b"lora")
    builder = _builder(tmp_path, "test_fast")

    builder._use_image_quality()

    assert builder.backend.image_quality == FAST
    assert builder.image_quality_mode == FAST


def test_without_a_choice_the_builder_uses_the_default_mode(tmp_path):
    builder = _builder(tmp_path, None)

    builder._use_image_quality()

    assert builder.backend.image_quality == NORMAL


def test_the_builder_stops_before_any_image_without_the_lora(tmp_path):
    builder = _builder(tmp_path, "test_fast")

    with pytest.raises(OperationalError) as caught:
        builder._use_image_quality()

    assert caught.value.context.family == "CONFIG"
    assert builder.backend.image_quality is None


def test_an_injected_backend_is_left_alone(tmp_path):
    backend = Mock()
    builder = _builder(tmp_path, "test_fast", backend=backend)

    assert builder._owns_backend is False


def test_the_summary_says_the_mode_used():
    summary = PipelineSummary("test_project")

    add_image_quality_detail(summary, SimpleNamespace(image_quality_mode=FAST))
    fake_builder_summary = PipelineSummary("x")
    add_image_quality_detail(fake_builder_summary, Mock())
    add_image_quality_detail(
        fake_builder_summary, SimpleNamespace(image_quality_mode=None)
    )

    assert "Calidad de imagen.......... Rápida de prueba" in summary.render()
    assert "Calidad de imagen" not in fake_builder_summary.render()
