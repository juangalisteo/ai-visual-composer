"""«Mis fotos» (FOTOS): the owner's photos instead of the images of ComfyUI.

Once the scenes are known, the program writes in the project folder the
folder of ``config/image_source.json`` (``own_photos.folder``) with the scenes
file (one line per scene: its number, from–to in seconds and what is said) and
waits for one photo per scene, called 1, 2, 3… (``check_photos``). Each photo
is adapted to the size of the profile without distorting it (scaled until it
covers the frame and cut in the centre) and saved as the image of its scene,
``images/scene_NNN.png``, the name ComfyUI gives it; ``images_manifest.json``
says they are the owner's photos (``source``). From there the video is made as
always: motion, transitions, overlays and subtitles. ComfyUI is never used.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import time

from PIL import Image, ImageOps

from app.modules.images.image_source import SOURCE_OWN_PHOTOS
from app.modules.images.manifest_writer import ImageManifestWriter
from app.modules.images.protagonist import ProtagonistMenuOption
from app.shared.progress_logger import ProgressLogger
from app.shared.screen_number import screen_decimal


# Name of the image of a scene in the images folder: the one ComfyUI gives it.
SCENE_IMAGE_NAME = "scene_{number:03d}.png"
# A photo is called with its number alone: 1, 2, 3… (also 01, 02…).
_NUMBER = re.compile(r"[0-9]+")
# What Pillow raises for a file that is not an image it can read.
_UNREADABLE = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)


@dataclass(frozen=True)
class PhotoScene:
    """One scene of the storyboard: where it is in the audio and what is said."""

    number: int
    start: float
    end: float
    text: str

    @property
    def duration(self):
        return self.end - self.start


@dataclass(frozen=True)
class PhotoCheck:
    """The photo of each scene, in order, or what is wrong with them."""

    photos: tuple[Path, ...] = ()
    problems: tuple[str, ...] = ()

    @property
    def ready(self):
        return not self.problems


@dataclass(frozen=True)
class PhotosRequest:
    """What the waiting menu asks for: ``count`` photos in ``folder``."""

    folder: Path
    count: int
    shape: str
    scenes_file: str


@dataclass(frozen=True)
class PhotosReady:
    """«Ya están las fotos» and they are right: the photo of each scene."""

    photos: tuple[Path, ...]


@dataclass(frozen=True)
class GenerateInstead:
    """«Volver» and then «Generar con IA»: what was chosen to generate."""

    image_quality: str
    protagonist: ProtagonistMenuOption


def read_scenes(storyboard_path):
    """The scenes of the storyboard, one after another from 0 seconds."""
    data = json.loads(Path(storyboard_path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("El storyboard no contiene escenas.")
    scenes = []
    start = 0.0
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict) or "duration" not in item:
            raise ValueError(f"La escena {index} del storyboard no tiene duración.")
        end = start + float(item["duration"])
        scenes.append(
            PhotoScene(
                number=int(item.get("scene", index)),
                start=start,
                end=end,
                text=str(item.get("text", "")).strip(),
            )
        )
        start = end
    return tuple(scenes)


def write_scenes_file(folder, scenes, settings):
    """The scenes file of the photos folder (the folder is created)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / settings.scenes_file
    lines = (
        settings.text(
            "scene_line",
            number=scene.number,
            start=screen_decimal(scene.start, 2),
            end=screen_decimal(scene.end, 2),
            text=scene.text,
        )
        for scene in scenes
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def check_photos(folder, count, settings):
    """``count`` photos called 1…``count`` that open, or the problems found.

    Only files whose extension ``settings`` admits are photos; the scenes
    file, folders and any other file without a number for name are left
    alone. Numbers go in natural order (2 before 10). Wrong: a missing number,
    a number beyond ``count``, two photos with the same number, a photo whose
    name is not a number, a number with an extension not admitted, and a photo
    that cannot be opened.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    numbered = {}
    odd_names = []
    wrong_extension = []
    for path in sorted(folder.iterdir(), key=_natural_key):
        if not path.is_file() or path.name.lower() == settings.scenes_file.lower():
            continue
        has_number = _NUMBER.fullmatch(path.stem) is not None
        if settings.admits(path.suffix):
            if has_number:
                numbered.setdefault(int(path.stem), []).append(path)
            else:
                odd_names.append(path.name)
        elif has_number:
            wrong_extension.append(path.name)

    in_range = {
        number: paths for number, paths in numbered.items() if 1 <= number <= count
    }
    missing = [number for number in range(1, count + 1) if number not in in_range]
    extra = [
        path.name
        for number, paths in sorted(numbered.items())
        if number not in in_range
        for path in paths
    ]
    unreadable = [
        path.name
        for number, paths in sorted(in_range.items())
        for path in paths
        if not _opens(path)
    ]
    extensions = settings.text("extensions_label")
    problems = []
    if missing:
        problems.append(settings.text("missing", names=settings.names(missing)))
    if extra:
        problems.append(
            settings.text("extra", names=settings.names(extra), count=count)
        )
    for number, paths in sorted(in_range.items()):
        if len(paths) > 1:
            problems.append(
                settings.text(
                    "repeated",
                    number=number,
                    names=settings.names(path.name for path in paths),
                )
            )
    if odd_names:
        problems.append(settings.text("odd_names", names=settings.names(odd_names)))
    if wrong_extension:
        problems.append(
            settings.text(
                "wrong_extension",
                names=settings.names(wrong_extension),
                extensions=extensions,
            )
        )
    if unreadable:
        problems.append(settings.text("unreadable", names=settings.names(unreadable)))
    if problems:
        return PhotoCheck(problems=tuple(problems))
    return PhotoCheck(
        photos=tuple(in_range[number][0] for number in range(1, count + 1))
    )


def adapt_photo(source, target, width, height):
    """``source`` at ``width``×``height`` without distorting it, as PNG.

    The photo is turned as its EXIF says (a phone photo taken upright), scaled
    until it covers the whole frame and cut in the centre: a photo with the
    proportions of the frame is only scaled.
    """
    with Image.open(source) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
    fitted = ImageOps.fit(
        upright,
        (width, height),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )
    fitted.save(target, format="PNG")
    return Path(target)


def build_own_photos_images(*, photos, scenes, project, width, height, settings):
    """Each photo as the image of its scene, and the images manifest.

    ``photos`` holds the photo of each of ``scenes``, in the same order. The
    manifest has the entry ComfyUI's would have (``scene``, ``image``,
    ``width``, ``height``, ``duration``) and says where it comes from:
    ``source`` ``own_photos`` and the ``photo`` it was made from.
    """
    if len(photos) != len(scenes):
        raise ValueError("Cada escena necesita su foto.")
    start = time.perf_counter()
    ProgressLogger.start(settings.text("preparing"))
    ProgressLogger.detail(settings.text("size_line", width=width, height=height))
    images_dir = project.images_dir()
    images_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for done, (photo, scene) in enumerate(zip(photos, scenes), start=1):
        image_path = adapt_photo(
            photo,
            images_dir / SCENE_IMAGE_NAME.format(number=scene.number),
            width,
            height,
        )
        entries.append(
            {
                "scene": scene.number,
                "source": SOURCE_OWN_PHOTOS,
                "photo": str(photo),
                "image": str(image_path),
                "width": width,
                "height": height,
                "duration": round(scene.duration, 3),
            }
        )
        ProgressLogger.info(settings.text("progress", done=done, count=len(scenes)))
    manifest_path = ImageManifestWriter().write(
        manifest_path=project.images_manifest_path(),
        entries=entries,
    )
    ProgressLogger.info(settings.text("record", count=len(entries)))
    ProgressLogger.finish(settings.text("finished"), time.perf_counter() - start)
    return manifest_path


def _opens(path):
    try:
        with Image.open(path) as image:
            image.load()
    except _UNREADABLE:
        return False
    return True


def _natural_key(path):
    """Files by number (2 before 10), then the rest by name."""
    stem = path.stem
    if _NUMBER.fullmatch(stem):
        return (0, int(stem), path.name.lower())
    return (1, 0, path.name.lower())
