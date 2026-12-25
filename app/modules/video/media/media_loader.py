from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class VideoMedia:
    audio_path: Path
    subtitle_path: Path | None
    images_manifest_path: Path
    output_path: Path
    image_paths: tuple[Path, ...]
    # Storyboard duration of each entry's scene, in seconds (None if the
    # storyboard does not give it).
    scene_durations: tuple[float | None, ...] = ()


class MediaLoader:

    def load(
        self,
        audio_path,
        subtitle_path,
        images_manifest_path,
        output_path,
        storyboard_path=None,
        render_subtitles=True,
    ):
        audio_path = Path(
            audio_path
        )

        subtitle_path = (
            Path(subtitle_path)
            if subtitle_path is not None
            else None
        )

        images_manifest_path = Path(
            images_manifest_path
        )

        output_path = Path(
            output_path
        )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._validate_input_files(
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            images_manifest_path=images_manifest_path,
            render_subtitles=render_subtitles,
        )

        image_entries = self._load_image_entries(
            images_manifest_path
        )
        image_paths = tuple(
            image_path
            for _, image_path in image_entries
        )

        storyboard_durations = self._load_storyboard_durations(
            storyboard_path
        )
        scene_durations = tuple(
            storyboard_durations.get(
                scene_number
            )
            for scene_number, _ in image_entries
        )

        return VideoMedia(
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            images_manifest_path=images_manifest_path,
            output_path=output_path,
            image_paths=image_paths,
            scene_durations=scene_durations
        )

    def _validate_input_files(
        self,
        audio_path,
        subtitle_path,
        images_manifest_path,
        render_subtitles,
    ):
        if not audio_path.exists():
            raise FileNotFoundError(
                f"No existe el audio: "
                f"{audio_path}"
            )

        if render_subtitles and subtitle_path is None:
            raise ValueError(
                "La renderización con subtítulos requiere subtitle_path."
            )

        if subtitle_path is not None and not subtitle_path.exists():
            raise FileNotFoundError(
                f"No existen los subtítulos: "
                f"{subtitle_path}"
            )

        if not images_manifest_path.exists():
            raise FileNotFoundError(
                f"No existe el manifiesto "
                f"de imágenes: "
                f"{images_manifest_path}"
            )

    def _load_image_entries(
        self,
        images_manifest_path
    ):
        try:
            images_data = json.loads(
                images_manifest_path.read_text(
                    encoding="utf-8"
                )
            )

        except json.JSONDecodeError as error:
            raise ValueError(
                "No se pudo interpretar el manifiesto "
                "de imágenes."
            ) from error

        if not isinstance(
            images_data,
            list
        ):
            raise ValueError(
                "El manifiesto de imágenes "
                "debe contener una lista."
            )

        image_entries = []

        for item in images_data:
            if not isinstance(
                item,
                dict
            ):
                continue

            image_value = item.get(
                "image"
            )

            if not image_value:
                continue

            image_path = Path(
                image_value
            )

            if image_path.exists():
                image_entries.append(
                    (
                        self._scene_number(
                            item
                        ),
                        image_path
                    )
                )

        if not image_entries:
            raise FileNotFoundError(
                "No se encontraron imágenes válidas "
                "para montar el vídeo."
            )

        return image_entries

    def _load_storyboard_durations(
        self,
        storyboard_path
    ):
        """Map each storyboard scene number to its duration in seconds."""
        if storyboard_path is None:
            return {}

        storyboard_path = Path(
            storyboard_path
        )

        if not storyboard_path.exists():
            return {}

        try:
            data = json.loads(
                storyboard_path.read_text(
                    encoding="utf-8"
                )
            )
        except (
            OSError,
            json.JSONDecodeError
        ):
            return {}

        if not isinstance(
            data,
            list
        ):
            return {}

        durations = {}

        for item in data:
            if not isinstance(
                item,
                dict
            ):
                continue

            scene_number = self._scene_number(
                item
            )

            if scene_number is None:
                continue

            durations[scene_number] = self._positive_seconds(
                item.get(
                    "duration"
                )
            )

        return durations

    @staticmethod
    def _positive_seconds(
        value
    ):
        if isinstance(
            value,
            bool
        ):
            return None

        try:
            seconds = float(
                value
            )
        except (
            TypeError,
            ValueError
        ):
            return None

        return seconds if seconds > 0 else None

    def _scene_number(
        self,
        item
    ):
        try:
            return int(
                item.get(
                    "scene"
                )
            )
        except (
            AttributeError,
            TypeError,
            ValueError
        ):
            return None
