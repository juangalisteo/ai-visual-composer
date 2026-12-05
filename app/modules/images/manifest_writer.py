import json


class ImageManifestWriter:

    def build_entry(
        self,
        generation_result,
        prompt,
        prompt_metadata,
        image_path
    ):
        entry = {
            "scene": generation_result.scene_number,
            "prompt": prompt,
            "positive_prompt": (
                prompt_metadata[
                    "positive_prompt"
                ]
            ),
            "negative_prompt": (
                prompt_metadata[
                    "negative_prompt"
                ]
            ),
            "visual_director": (
                prompt_metadata[
                    "visual_director"
                ]
            ),
            "image": str(
                image_path
            ),
            "width": generation_result.width,
            "height": generation_result.height,
            "duration": generation_result.duration
        }
        # PROTAGONISTA: Sí (J2): the character and portrait of a Kontext scene.
        if "protagonist" in prompt_metadata:
            entry["protagonist"] = prompt_metadata["protagonist"]
        # PRV: the seed the accepted image was generated with (GUION, IMAGEN
        # and VIDEO; DISEÑO does not record it).
        if "seed" in prompt_metadata:
            entry["seed"] = prompt_metadata["seed"]
        return entry

    def write(
        self,
        manifest_path,
        entries
    ):
        manifest_path.write_text(
            json.dumps(
                entries,
                ensure_ascii=False,
                indent=4
            ),
            encoding="utf-8"
        )

        if not manifest_path.exists():
            raise FileNotFoundError(
                "No se encontró el manifiesto "
                "de imágenes esperado: "
                f"{manifest_path}"
            )

        if manifest_path.stat().st_size <= 0:
            raise RuntimeError(
                "El manifiesto de imágenes "
                "está vacío."
            )

        return manifest_path
