from pathlib import Path
import json
import time
import urllib.parse
import urllib.request
import uuid

from app.modules.images.image_quality import apply_image_quality
from app.shared.comfyui_files import (
    ComfyUIJobFolder,
    load_comfyui_settings,
)
from app.shared.operational_error import (
    OperationalError,
    create_operational_error,
)


# Folder of the ComfyUI output where each image saves its file, inside a
# folder of its own job, when the program cleans ComfyUI after copying it
# (config/comfyui.json). A new job name also keeps ComfyUI from reusing a
# cached result that points to a file already deleted.
IMAGE_JOB_FOLDER = "aivc_flux"


class ComfyUIBackendError(RuntimeError):
    def __init__(
        self,
        message,
        *,
        category="UNKNOWN_BACKEND_ERROR",
        prompt_id="",
        node_id="",
        node_type="",
        exception_type="",
        exception_message="",
        status="",
    ):
        self.category = category
        self.prompt_id = prompt_id
        self.node_id = node_id
        self.node_type = node_type
        self.exception_type = exception_type
        self.exception_message = exception_message
        self.status = status
        super().__init__(
            message
        )


class ComfyUIBackend:

    def __init__(
        self,
        comfyui_url="http://127.0.0.1:8188",
        workflow_path="config/comfyui_flux_workflow_api.json",
        comfyui_settings=None,
        image_quality=None,
    ):
        self.comfyui_url = comfyui_url
        self.workflow_path = Path(
            workflow_path
        )
        self._comfyui_settings = comfyui_settings
        # ImageQualityMode whose steps and LoRA every image takes; None
        # sends the workflow file as it is.
        self.image_quality = image_quality

    def use_image_quality(self, image_quality):
        """Generate the next images with ``image_quality`` (ImageQualityMode)."""
        self.image_quality = image_quality

    @property
    def comfyui_settings(self):
        """config/comfyui.json, read the first time an image is generated."""
        if self._comfyui_settings is None:
            self._comfyui_settings = load_comfyui_settings()
        return self._comfyui_settings

    def generate(
        self,
        prompt,
        scene_number,
        output_dir,
        width,
        height,
        seed=None
    ):
        try:
            return self._generate(
                prompt=prompt,
                scene_number=scene_number,
                output_dir=output_dir,
                width=width,
                height=height,
                seed=seed,
            )
        except OperationalError:
            raise
        except ComfyUIBackendError as error:
            raise _operational_backend_error(
                error,
                operation="Generar imagen con ComfyUI",
                resource=str(self.workflow_path),
                backend="image",
                scene_number=scene_number,
            ) from error

    def _generate(
        self,
        *,
        prompt,
        scene_number,
        output_dir,
        width,
        height,
        seed=None,
    ):
        workflow = json.loads(
            self.workflow_path.read_text(
                encoding="utf-8"
            )
        )

        workflow = self.inject_prompt(
            workflow,
            prompt
        )

        workflow = self.inject_dimensions(
            workflow,
            width,
            height
        )

        if seed is not None:
            workflow = self.inject_seed(
                workflow,
                seed
            )

        if self.image_quality is not None:
            workflow = apply_image_quality(
                workflow,
                self.image_quality
            )

        job_folder = None
        if self.comfyui_settings.cleanup_after_copy:
            relative_folder = f"{IMAGE_JOB_FOLDER}/{uuid.uuid4().hex}"
            job_folder = ComfyUIJobFolder.before_creating(
                self.comfyui_settings.output_directory,
                relative_folder,
            )
            workflow = self.inject_output_prefix(
                workflow,
                f"{relative_folder}/scene_{scene_number:03d}",
            )

        client_id = str(
            uuid.uuid4()
        )

        prompt_id = self.queue_prompt(
            workflow,
            client_id
        )

        image_info = self.wait_for_image(
            prompt_id
        )

        image_path = self.download_image(
            image_info=image_info,
            scene_number=scene_number,
            output_dir=output_dir
        )

        if job_folder is not None:
            job_folder.remove(self.comfyui_settings)

        return image_path

    def inject_dimensions(
        self,
        workflow,
        width,
        height
    ):
        latent_updated = False
        sampling_updated = False

        for node in workflow.values():
            class_type = node.get(
                "class_type",
                ""
            )

            inputs = node.get(
                "inputs",
                {}
            )

            if class_type == "EmptySD3LatentImage":
                inputs["width"] = width
                inputs["height"] = height
                latent_updated = True

            if class_type == "ModelSamplingFlux":
                inputs["width"] = width
                inputs["height"] = height
                sampling_updated = True

        if not latent_updated:
            raise ValueError(
                "No se encontró el nodo "
                "EmptySD3LatentImage "
                "en el workflow de ComfyUI."
            )

        if not sampling_updated:
            raise ValueError(
                "No se encontró el nodo "
                "ModelSamplingFlux "
                "en el workflow de ComfyUI."
            )

        return workflow

    def inject_seed(
        self,
        workflow,
        seed
    ):
        seed_injected = False

        for node in workflow.values():
            inputs = node.get(
                "inputs",
                {}
            )

            if "noise_seed" in inputs:
                inputs["noise_seed"] = seed
                seed_injected = True

        if not seed_injected:
            raise ValueError(
                "No se encontró ningún nodo con noise_seed "
                "en el workflow de ComfyUI."
            )

        return workflow

    def inject_output_prefix(
        self,
        workflow,
        filename_prefix
    ):
        save_nodes = [
            node
            for node in workflow.values()
            if isinstance(node, dict)
            and node.get("class_type") == "SaveImage"
        ]

        if len(save_nodes) != 1:
            raise ValueError(
                "El workflow de ComfyUI debe tener un solo nodo "
                f"SaveImage (tiene {len(save_nodes)})."
            )

        save_nodes[0].setdefault(
            "inputs",
            {}
        )["filename_prefix"] = filename_prefix

        return workflow

    def queue_prompt(
        self,
        workflow,
        client_id
    ):
        payload = json.dumps({
            "prompt": workflow,
            "client_id": client_id
        }).encode(
            "utf-8"
        )

        request = urllib.request.Request(
            f"{self.comfyui_url}/prompt",
            data=payload,
            headers={
                "Content-Type": "application/json"
            }
        )

        try:
            with urllib.request.urlopen(
                request
            ) as response:
                result = json.loads(
                    response.read()
                )

        except Exception as error:
            raise ComfyUIBackendError(
                "No se pudo enviar el workflow a ComfyUI.",
                category="CONNECTION_ERROR",
                exception_type=type(
                    error
                ).__name__,
                exception_message=str(
                    error
                ),
            ) from error

        if "prompt_id" not in result:
            raise ComfyUIBackendError(
                "ComfyUI no devolvió prompt_id.",
                category="INPUT_VALIDATION_ERROR",
            )

        return result["prompt_id"]

    def wait_for_image(
        self,
        prompt_id
    ):
        while True:
            try:
                with urllib.request.urlopen(
                    f"{self.comfyui_url}/history/"
                    f"{prompt_id}"
                ) as response:
                    history = json.loads(
                        response.read()
                    )

            except Exception as error:
                raise ComfyUIBackendError(
                    "No se pudo consultar el estado de ComfyUI.",
                    category="CONNECTION_ERROR",
                    prompt_id=prompt_id,
                    exception_type=type(
                        error
                    ).__name__,
                    exception_message=str(
                        error
                    ),
                ) from error

            if prompt_id in history:
                outputs = (
                    history[prompt_id]
                    .get(
                        "outputs",
                        {}
                    )
                )

                for node_output in outputs.values():
                    if "images" in node_output:
                        images = (
                            node_output["images"]
                        )

                        if images:
                            return images[0]

                status = (
                    history[prompt_id]
                    .get(
                        "status",
                        {}
                    )
                )

                if status.get(
                    "status_str"
                ) == "error":
                    detail = _extract_error_detail(
                        history[prompt_id],
                        prompt_id
                    )
                    raise ComfyUIBackendError(
                        "ComfyUI devolvió un error durante "
                        "la generación: "
                        f"{detail['category']}. "
                        f"{detail['exception_message']}",
                        category=detail[
                            "category"
                        ],
                        prompt_id=prompt_id,
                        node_id=detail[
                            "node_id"
                        ],
                        node_type=detail[
                            "node_type"
                        ],
                        exception_type=detail[
                            "exception_type"
                        ],
                        exception_message=detail[
                            "exception_message"
                        ],
                        status=status.get(
                            "status_str",
                            ""
                        ),
                    )

            time.sleep(
                1
            )

    def download_image(
        self,
        image_info,
        scene_number,
        output_dir
    ):
        params = urllib.parse.urlencode({
            "filename": image_info["filename"],
            "subfolder": image_info.get(
                "subfolder",
                ""
            ),
            "type": image_info.get(
                "type",
                "output"
            )
        })

        url = (
            f"{self.comfyui_url}/view?"
            f"{params}"
        )

        image_path = (
            output_dir
            / f"scene_{scene_number:03d}.png"
        )

        try:
            with urllib.request.urlopen(
                url
            ) as response:
                image_path.write_bytes(
                    response.read()
                )

        except Exception as error:
            raise ComfyUIBackendError(
                "No se pudo descargar la imagen "
                f"de la escena {scene_number}.",
                category="CONNECTION_ERROR",
                exception_type=type(
                    error
                ).__name__,
                exception_message=str(
                    error
                ),
            ) from error

        if not image_path.exists():
            raise FileNotFoundError(
                "No se guardó la imagen esperada: "
                f"{image_path}"
            )

        if image_path.stat().st_size <= 0:
            raise ComfyUIBackendError(
                "La imagen descargada está vacía: "
                f"{image_path}",
                category="EXECUTION_ERROR",
            )

        return image_path

    def inject_prompt(
        self,
        workflow,
        prompt
    ):
        prompt_injected = False

        for node in workflow.values():
            inputs = node.get(
                "inputs",
                {}
            )

            if "text" in inputs:
                text_value = inputs["text"]

                if isinstance(
                    text_value,
                    str
                ):
                    inputs["text"] = prompt
                    prompt_injected = True
                    break

        if not prompt_injected:
            raise ValueError(
                "No se encontró ningún nodo de texto "
                "en el workflow de ComfyUI."
            )

        return workflow


def _extract_error_detail(
    history_item,
    prompt_id
):
    status = history_item.get(
        "status",
        {}
    )
    messages = status.get(
        "messages",
        ()
    )
    payload = {}
    for message in messages:
        if (
            isinstance(
                message,
                (
                    list,
                    tuple,
                )
            )
            and len(
                message
            ) >= 2
            and isinstance(
                message[1],
                dict
            )
        ):
            payload = message[1]
    exception_type = str(
        payload.get(
            "exception_type",
            ""
        )
    )
    exception_message = str(
        payload.get(
            "exception_message",
            ""
        )
    )
    return {
        "prompt_id": prompt_id,
        "node_id": str(
            payload.get(
                "node_id",
                ""
            )
        ),
        "node_type": str(
            payload.get(
                "node_type",
                ""
            )
        ),
        "exception_type": exception_type,
        "exception_message": exception_message,
        "category": _classify_comfyui_error(
            exception_type,
            exception_message,
        ),
    }


def _operational_backend_error(
    error,
    *,
    operation,
    resource,
    backend,
    scene_number,
):
    metadata = {
        "service": "comfyui",
        "backend": backend,
        "category": error.category,
        "scene_number": scene_number,
    }
    for field_name in (
        "prompt_id",
        "node_id",
        "node_type",
        "exception_type",
        "status",
    ):
        value = getattr(error, field_name, "")
        if value:
            metadata[field_name] = value
    return create_operational_error(
        family="EXTERNAL_SERVICE",
        user_message="ComfyUI no pudo generar la imagen solicitada.",
        recommended_action=(
            "Comprueba que ComfyUI esté disponible y revisa el estado del "
            "backend antes de reintentar."
        ),
        operation=operation,
        resource=resource,
        technical_metadata=metadata,
    )


def _classify_comfyui_error(
    exception_type,
    exception_message
):
    text = (
        f"{exception_type} {exception_message}"
    ).lower()
    if "outofmemory" in text or "out of memory" in text:
        return "OUT_OF_MEMORY"
    if (
        "token indices sequence length" in text
        or "maximum sequence length" in text
        or "too long" in text
    ):
        return "PROMPT_TOO_LONG"
    if "model" in text and "not found" in text:
        return "MODEL_NOT_FOUND"
    if "node" in text and "not found" in text:
        return "NODE_NOT_FOUND"
    if "workflow" in text:
        return "WORKFLOW_INVALID"
    if "validation" in text or "invalid input" in text:
        return "INPUT_VALIDATION_ERROR"
    if exception_type or exception_message:
        return "EXECUTION_ERROR"
    return "UNKNOWN_BACKEND_ERROR"
