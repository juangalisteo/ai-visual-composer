import json


class ImageManifestWriter:
    def write(self, manifest_path, entries):
        manifest_path.write_text(
            json.dumps(entries, ensure_ascii=False, indent=4), encoding="utf-8"
        )

        if not manifest_path.exists():
            raise FileNotFoundError(
                f"No se encontró el manifiesto de imágenes esperado: {manifest_path}"
            )

        if manifest_path.stat().st_size <= 0:
            raise RuntimeError("El manifiesto de imágenes está vacío.")

        return manifest_path
