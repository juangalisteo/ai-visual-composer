"""The video TRADUCTOR translates: found in its input folder and checked.

Only the ``.mp4`` files directly inside the folder count (no subfolders): the
transcription takes its audio from an MP4. The video must have the
orientation of the chosen format, once the rotation a player applies is taken
into account, and it must have sound. Nothing is deformed: a video of the
other orientation is a clear error and the run stops.
"""

from dataclasses import dataclass
from pathlib import Path

from app.shared.format_catalog import LANDSCAPE, PORTRAIT
from app.shared.media_probe import MediaProbe
from app.shared.operational_error import create_operational_error


VIDEO_EXTENSION = ".mp4"
_OPERATION = "Elegir el vídeo del TRADUCTOR"
# How the closed orientation vocabulary of config/formats.json reads on screen.
_ORIENTATION_WORDS = {PORTRAIT: "vertical", LANDSCAPE: "horizontal"}


@dataclass(frozen=True)
class TranslatorVideo:
    """A checked video: its size as shown (rotation applied) and duration."""

    path: Path
    duration: float
    width: int
    height: int
    rotation: int


class TranslatorVideoInput:

    def __init__(self, input_dir, media_probe=None):
        self.input_dir = Path(input_dir)
        self.media_probe = media_probe or MediaProbe()

    def discover(self) -> tuple[Path, ...]:
        """The MP4 videos of the input folder, by name."""
        shown = self._shown(self.input_dir)
        if not self.input_dir.is_dir():
            raise create_operational_error(
                family="FILESYSTEM",
                user_message=f"No existe la carpeta de entrada del TRADUCTOR: {shown}",
                recommended_action=(
                    "Crea esa carpeta y pon en ella el vídeo MP4 en inglés "
                    "(qué meter: su README)."
                ),
                operation=_OPERATION,
                resource=shown,
            )
        videos = tuple(
            sorted(
                (
                    self._relative(path)
                    for path in self.input_dir.iterdir()
                    if path.is_file() and path.suffix.lower() == VIDEO_EXTENSION
                ),
                key=lambda path: path.name.lower(),
            )
        )
        if not videos:
            raise create_operational_error(
                family="FILESYSTEM",
                user_message=f"No hay ningún vídeo MP4 en {shown}.",
                recommended_action=(
                    "Pon en esa carpeta el vídeo MP4 en inglés y vuelve a intentarlo."
                ),
                operation=_OPERATION,
                resource=shown,
            )
        return videos

    def check(self, video_path, translator_format) -> TranslatorVideo:
        """The video, if it has sound and the orientation of the format."""
        video_path = Path(video_path)
        info = self.media_probe.inspect(video_path)
        rotation = self.media_probe.get_video_rotation(video_path)
        width, height = info.width, info.height
        if rotation in (90, 270):
            width, height = height, width
        if not info.has_audio:
            raise create_operational_error(
                family="AUDIO",
                user_message=(
                    f"El vídeo «{video_path.name}» no tiene audio: el TRADUCTOR "
                    "necesita la voz en inglés."
                ),
                recommended_action="Usa un vídeo con sonido y vuelve a intentarlo.",
                operation=_OPERATION,
                resource=str(video_path),
            )
        orientation = (
            PORTRAIT if height > width else LANDSCAPE if width > height else None
        )
        if orientation != translator_format.orientation:
            raise self._format_error(
                video_path, width, height, rotation, orientation, translator_format
            )
        return TranslatorVideo(
            path=video_path,
            duration=info.duration,
            width=width,
            height=height,
            rotation=rotation,
        )

    @staticmethod
    def _format_error(video_path, width, height, rotation, orientation, chosen):
        size = f"{width} × {height}"
        if rotation:
            size += f", girado {rotation}°"
        kind = _ORIENTATION_WORDS.get(orientation, "cuadrado")
        expected = _ORIENTATION_WORDS[chosen.orientation]
        return create_operational_error(
            family="VALIDATION",
            user_message=(
                f"El vídeo «{video_path.name}» es {kind} ({size}) y elegiste "
                f"el formato {chosen.display_name}."
            ),
            recommended_action=(
                f"Elige el formato del vídeo o usa un vídeo {expected}: el "
                "TRADUCTOR no deforma el vídeo."
            ),
            operation=_OPERATION,
            resource=str(video_path),
        )

    @staticmethod
    def _relative(path):
        """``path`` from the program folder if it is inside it (as STUDIO shows it)."""
        try:
            return path.resolve().relative_to(Path.cwd().resolve())
        except ValueError:
            return path

    @classmethod
    def _shown(cls, path):
        """The folder as written from the project, if it is inside it."""
        return cls._relative(path).as_posix()
