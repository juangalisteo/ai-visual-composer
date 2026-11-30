"""Image quality modes of the Flux workflow (J1).

``config/comfyui.json`` declares them in ``image_quality``:

- ``default``: the ``id`` of the mode used when the run does not choose one.
- ``lora_directory``: the ``models/loras/`` folder of the local ComfyUI.
- ``modes``: the modes, in the order the CALIDAD DE IMAGEN menu shows them.
  Each one has a technical ``id``, a ``display_name`` (menu and summary), a
  ``menu_detail`` (in brackets in the menu), the sampler ``steps`` and a
  ``lora`` (null, or its ``file`` inside ``lora_directory`` and its
  ``strength``).

Every key is required: the code never invents a value. A mode with a LoRA
adds one ``LoraLoaderModelOnly`` node (it comes with ComfyUI) between the
``UNETLoader`` and the nodes that used its model; a mode without one leaves
the workflow as it is, apart from the steps.
"""

from dataclasses import dataclass
import json
from pathlib import Path

from app.shared.operational_error import create_operational_error


IMAGE_QUALITY_SETTINGS_PATH = Path("config/comfyui.json")
_SECTION = "image_quality"

# ComfyUI node classes the modes work on.
_MODEL_LOADER_CLASS = "UNETLoader"
_LORA_LOADER_CLASS = "LoraLoaderModelOnly"


@dataclass(frozen=True)
class ImageQualityLora:
    file: str
    strength: float


@dataclass(frozen=True)
class ImageQualityMode:
    mode_id: str
    display_name: str
    menu_detail: str
    steps: int
    lora: ImageQualityLora | None

    @property
    def menu_label(self):
        return f"{self.display_name} ({self.menu_detail})"


@dataclass(frozen=True)
class ImageQualityCatalog:
    default_id: str
    lora_directory: Path
    modes: tuple[ImageQualityMode, ...]
    path: Path

    def mode(self, mode_id=None):
        """The mode ``mode_id``; the default one with None."""
        wanted = self.default_id if mode_id is None else mode_id
        for mode in self.modes:
            if mode.mode_id == wanted:
                return mode
        raise _config_error(
            f"«{_display(self.path)}» no declara la calidad de imagen "
            f"«{wanted}» en «{_SECTION}.modes».",
            f"Añada el modo «{wanted}» a «{_SECTION}.modes» o elija otro.",
            self.path,
            key=f"{_SECTION}.modes",
        )

    def require_lora_file(self, mode):
        """Path of the LoRA of ``mode`` (None without one); CONFIG if missing."""
        if mode.lora is None:
            return None
        lora_path = self.lora_directory / mode.lora.file
        if not lora_path.is_file():
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    f"Falta la LoRA de la calidad de imagen «{mode.display_name}»: "
                    f"«{_display(lora_path)}»."
                ),
                recommended_action=(
                    f"Copie «{mode.lora.file}» en «{_display(self.lora_directory)}» "
                    "o elija otra calidad de imagen."
                ),
                operation="Cargar la calidad de imagen",
                resource=_display(lora_path),
                technical_metadata={"mode": mode.mode_id},
            )
        return lora_path


def load_image_quality(path=IMAGE_QUALITY_SETTINGS_PATH) -> ImageQualityCatalog:
    """The image quality modes declared in ``config/comfyui.json``."""
    path = Path(path)
    document = _load(path)
    section = _require_key(document, _SECTION, path, _SECTION)
    if not isinstance(section, dict):
        raise _config_error(
            f"En «{_display(path)}», «{_SECTION}» debe ser un objeto.",
            f"Escriba «{_SECTION}» entre llaves {{ }}.",
            path,
            key=_SECTION,
        )
    default_id = _require_text(section, "default", path)
    lora_directory = Path(_require_text(section, "lora_directory", path))
    raw_modes = _require_key(section, "modes", path, f"{_SECTION}.modes")
    if not isinstance(raw_modes, list) or not raw_modes:
        raise _config_error(
            f"En «{_display(path)}», «{_SECTION}.modes» debe ser una lista "
            "con al menos un modo.",
            "Declare los modos de calidad de imagen entre corchetes [ ].",
            path,
            key=f"{_SECTION}.modes",
        )
    modes = tuple(
        _mode(raw_mode, index, path)
        for index, raw_mode in enumerate(raw_modes)
    )
    mode_ids = [mode.mode_id for mode in modes]
    if len(set(mode_ids)) != len(mode_ids):
        raise _config_error(
            f"En «{_display(path)}», dos modos de «{_SECTION}.modes» tienen "
            "el mismo «id».",
            "Dé a cada modo un «id» distinto.",
            path,
            key=f"{_SECTION}.modes",
        )
    catalog = ImageQualityCatalog(
        default_id=default_id,
        lora_directory=lora_directory,
        modes=modes,
        path=path,
    )
    catalog.mode(default_id)
    return catalog


def add_image_quality_detail(summary, image_builder):
    """Add to the run summary the image quality ``image_builder`` used."""
    mode = getattr(image_builder, "image_quality_mode", None)
    if isinstance(mode, ImageQualityMode):
        summary.add_detail("Calidad de imagen", mode.display_name)


def apply_image_quality(workflow, mode):
    """``workflow`` (the API JSON of Flux) with the steps and LoRA of ``mode``."""
    steps_inputs = [
        node["inputs"]
        for node in workflow.values()
        if isinstance(node, dict)
        and isinstance(node.get("inputs"), dict)
        and "steps" in node["inputs"]
    ]
    if len(steps_inputs) != 1:
        raise ValueError(
            "El workflow de ComfyUI debe tener un solo nodo con «steps» "
            f"(tiene {len(steps_inputs)})."
        )
    steps_inputs[0]["steps"] = mode.steps

    if mode.lora is None:
        return workflow

    loader_ids = [
        node_id
        for node_id, node in workflow.items()
        if isinstance(node, dict)
        and node.get("class_type") == _MODEL_LOADER_CLASS
    ]
    if len(loader_ids) != 1:
        raise ValueError(
            "El workflow de ComfyUI debe tener un solo nodo "
            f"{_MODEL_LOADER_CLASS} (tiene {len(loader_ids)})."
        )
    loader_output = [loader_ids[0], 0]
    lora_id = _new_node_id(workflow)

    for node in workflow.values():
        inputs = node.get("inputs") if isinstance(node, dict) else None
        if not isinstance(inputs, dict):
            continue
        for key, value in inputs.items():
            if value == loader_output:
                inputs[key] = [lora_id, 0]

    workflow[lora_id] = {
        "inputs": {
            "lora_name": mode.lora.file,
            "strength_model": mode.lora.strength,
            "model": loader_output,
        },
        "class_type": _LORA_LOADER_CLASS,
        "_meta": {"title": f"LoRA ({mode.display_name})"},
    }
    return workflow


def _new_node_id(workflow):
    numeric_ids = [
        int(node_id)
        for node_id in workflow
        if str(node_id).isdigit()
    ]
    return str(max(numeric_ids, default=0) + 1)


def _mode(raw_mode, index, path):
    where = f"{_SECTION}.modes[{index}]"
    if not isinstance(raw_mode, dict):
        raise _config_error(
            f"En «{_display(path)}», «{where}» debe ser un objeto.",
            "Escriba cada modo entre llaves { }.",
            path,
            key=where,
        )
    steps = _require_key(raw_mode, "steps", path, f"{where}.steps")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps <= 0:
        raise _config_error(
            f"En «{_display(path)}», «{where}.steps» debe ser un entero mayor que cero.",
            "Escriba el número de pasos de Flux de ese modo.",
            path,
            key=f"{where}.steps",
        )
    return ImageQualityMode(
        mode_id=_require_text(raw_mode, "id", path, where),
        display_name=_require_text(raw_mode, "display_name", path, where),
        menu_detail=_require_text(raw_mode, "menu_detail", path, where),
        steps=steps,
        lora=_lora(raw_mode, where, path),
    )


def _lora(raw_mode, where, path):
    raw_lora = _require_key(raw_mode, "lora", path, f"{where}.lora")
    if raw_lora is None:
        return None
    if not isinstance(raw_lora, dict):
        raise _config_error(
            f"En «{_display(path)}», «{where}.lora» debe ser null o un objeto.",
            "Escriba null (sin LoRA) o el archivo y la fuerza de la LoRA.",
            path,
            key=f"{where}.lora",
        )
    strength = _require_key(raw_lora, "strength", path, f"{where}.lora.strength")
    if isinstance(strength, bool) or not isinstance(strength, (int, float)):
        raise _config_error(
            f"En «{_display(path)}», «{where}.lora.strength» debe ser un número.",
            "Escriba la fuerza de la LoRA (por ejemplo, 1.0).",
            path,
            key=f"{where}.lora.strength",
        )
    return ImageQualityLora(
        file=_require_text(raw_lora, "file", path, f"{where}.lora"),
        strength=float(strength),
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


def _require_key(document, key, path, where):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{where}».",
            f"Añada «{where}» al archivo.",
            path,
            key=where,
        )
    return document[key]


def _require_text(document, key, path, parent=_SECTION):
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
        operation="Cargar la calidad de imagen",
        resource=_display(path),
        technical_metadata=(
            {"key": key}
            if key is not None
            else None
        ),
    )
