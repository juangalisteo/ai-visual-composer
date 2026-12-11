"""IMÁGENES «Mis fotos» (FOTOS): the owner's photos instead of ComfyUI."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
import pytest

from app.controllers.interaction.common_options import CommonOptions
from app.controllers.interaction.own_photos_selection import OwnPhotosMenus
from app.controllers.run_controller import RunController
from app.core.execution_request import StandardExecutionRequest
from app.managers.pipeline_summary import PipelineSummary
from app.managers.project_manager import ProjectManager
from app.modules.images.image_quality import load_image_quality
from app.modules.images.image_source import (
    SOURCE_GENERATE,
    SOURCE_OWN_PHOTOS,
    ImageSourceOption,
    load_image_source,
)
from app.modules.images.own_photos import (
    GenerateInstead,
    PhotoCheck,
    PhotoScene,
    PhotosReady,
    PhotosRequest,
    adapt_photo,
    build_own_photos_images,
    check_photos,
    read_scenes,
    write_scenes_file,
)
from app.modules.images.protagonist import ProtagonistMenuOption, load_protagonist
from app.modules.standard.execution_coordinator import (
    StandardExecutionCoordinator,
    _final_image_size,
    _photo_shape,
)
from app.shared.operational_error import OperationalError
from tests.test_back_navigation import Screen
from tests.test_execution_request import _operational_key
from tests.test_storyboard_scene_timing import _build as _build_storyboard


SETTINGS = load_image_source().own_photos
COORDINATOR = "app.modules.standard.execution_coordinator"


def _photo(path, size, color=(40, 90, 160)):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
        Image.new("RGB", size, color).save(path)
    else:
        path.write_bytes(b"dummy")
    return path


# --- config/image_source.json ---------------------------------------------------


def test_the_repository_declares_the_images_menu_and_my_photos():
    settings = load_image_source()

    assert settings.menu_title == "IMÁGENES"
    assert [(option.kind, option.label) for option in settings.options] == [
        (SOURCE_GENERATE, "Generar con IA"),
        (SOURCE_OWN_PHOTOS, "Mis fotos"),
    ]
    assert settings.own_photos.folder == "mis_fotos"
    assert settings.own_photos.scenes_file == "escenas.txt"
    assert {".jpg", ".png"} <= set(settings.own_photos.extensions)
    assert settings.own_photos.photo_shape("portrait") == "verticales (9:16)"
    assert settings.own_photos.photo_shape("landscape") == "horizontales (16:9)"


@pytest.mark.parametrize(
    ("profile_path", "size", "shape"),
    [
        (
            "config/profiles/guion/vertical/perfil_guion_vertical.json",
            (1080, 1920),
            "verticales (9:16)",
        ),
        (
            "config/profiles/guion/horizontal/perfil_guion_horizontal.json",
            (1920, 1080),
            "horizontales (16:9)",
        ),
        (
            "config/profiles/imagen/vertical/perfil_imagen_vertical.json",
            (1080, 1920),
            "verticales (9:16)",
        ),
        (
            "config/profiles/imagen/horizontal/perfil_imagen_horizontal.json",
            (1920, 1080),
            "horizontales (16:9)",
        ),
    ],
)
def test_the_size_and_the_words_come_from_the_chosen_format(profile_path, size, shape):
    profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    settings = load_image_source().own_photos

    assert _final_image_size(profile) == size
    assert _photo_shape(settings, profile) == shape


def _document():
    return json.loads(Path("config/image_source.json").read_text(encoding="utf-8"))


def _without(document, *keys):
    section = document
    for key in keys[:-1]:
        section = section[key]
    del section[keys[-1]]
    return document


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda document: None, "Falta el archivo de configuración"),
        (lambda document: "{", "no es un JSON válido"),
        (lambda document: _without(document, "menu"), "no declara «menu»"),
        (
            lambda document: _without(document, "own_photos", "folder"),
            "no declara «own_photos.folder»",
        ),
        (
            lambda document: _without(document, "own_photos", "texts", "request_line"),
            "no declara «own_photos.texts.request_line»",
        ),
        (
            lambda document: {
                **document,
                "menu": {
                    **document["menu"],
                    "options": document["menu"]["options"][:1],
                },
            },
            "le falta la opción «own_photos»",
        ),
        (
            lambda document: {
                **document,
                "menu": {
                    **document["menu"],
                    "options": [{"option": "dummy_source", "label": "Dummy"}],
                },
            },
            "debe ser «generate» u «own_photos»",
        ),
        (
            lambda document: {
                **document,
                "own_photos": {**document["own_photos"], "folder": "a/b"},
            },
            "debe ser un nombre",
        ),
        (
            lambda document: {
                **document,
                "own_photos": {**document["own_photos"], "extensions": ["jpg"]},
            },
            "extensiones con su punto",
        ),
        (
            lambda document: {
                **document,
                "own_photos": {
                    **document["own_photos"],
                    "texts": {
                        **document["own_photos"]["texts"],
                        "missing": "Faltan: {dummy_field}.",
                    },
                },
            },
            "usa un campo entre llaves que no existe",
        ),
    ],
)
def test_each_wrong_setting_is_a_spanish_config_error(tmp_path, change, message):
    path = tmp_path / "image_source.json"
    content = change(_document())
    if content is not None:
        path.write_text(
            content if isinstance(content, str) else json.dumps(content),
            encoding="utf-8",
        )

    with pytest.raises(OperationalError) as caught:
        load_image_source(path)

    assert caught.value.context.family == "CONFIG"
    assert message in caught.value.context.user_message


def test_an_orientation_without_words_is_a_config_error():
    with pytest.raises(OperationalError) as caught:
        SETTINGS.photo_shape("dummy_orientation")

    assert caught.value.context.family == "CONFIG"
    assert "dummy_orientation" in caught.value.context.user_message


def test_the_menu_texts_come_from_the_config(tmp_path):
    document = _document()
    document["menu"]["title"] = "TÍTULO DE PRUEBA"
    document["menu"]["options"] = list(reversed(document["menu"]["options"]))
    document["menu"]["options"][0]["label"] = "Opción de prueba"
    path = tmp_path / "image_source.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    lines = []

    chosen = CommonOptions(
        terminal=None,
        on_cancel=None,
        image_source_loader=lambda: load_image_source(path),
    ).select_image_source(writer=lines.append, selector=lambda items: items[0])

    assert lines == ["\nTÍTULO DE PRUEBA\n", "1. Opción de prueba", "2. Generar con IA"]
    assert chosen.own_photos


# --- the IMÁGENES menu at the start -------------------------------------------------


def _controller(*labels):
    screen = Screen(*labels)
    controller = RunController(terminal=screen)
    controller._ask_project = lambda: ("test_project", False)
    controller.select_profile = Mock(
        return_value={"profile_key": _operational_key(), "subtitle_profile_key": None}
    )
    controller.select_voice_config = Mock(return_value="piper_davefx")
    controller.select_intro_outro = Mock(return_value=None)
    return controller, screen


def _quality_label():
    return load_image_quality().modes[0].menu_label


def _quality_id():
    return load_image_quality().modes[0].mode_id


def _no_protagonist_label():
    return load_protagonist().menu[0].label


def test_guion_imagen_asks_images_after_music_with_volver_last():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Mis fotos",
        "No",
    )

    controller.run()

    assert screen.titles() == [
        "AI VISUAL COMPOSER",
        "DESTINO",
        "MODO",
        "MÚSICA",
        "IMÁGENES",
        "OVERLAYS",
    ]
    assert screen.menus[4].strip().splitlines() == [
        "IMÁGENES",
        "",
        "1. Generar con IA",
        "2. Mis fotos",
        "3. Volver",
    ]


def test_my_photos_skips_image_quality_and_protagonist():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Mis fotos",
        "No",
    )

    request = controller.run()

    assert "CALIDAD DE IMAGEN" not in screen.titles()
    assert "PROTAGONISTA" not in screen.titles()
    assert request.route.own_photos is True
    assert request.route.image_quality is None
    assert request.route.protagonist is None
    assert request.route.new_protagonist is False
    assert request.route.overlays_mode == "off"


def test_generate_with_ai_asks_and_builds_what_it_did_before():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Generar con IA",
        _quality_label(),
        _no_protagonist_label(),
        "No",
    )

    request = controller.run()

    assert screen.titles() == [
        "AI VISUAL COMPOSER",
        "DESTINO",
        "MODO",
        "MÚSICA",
        "IMÁGENES",
        "CALIDAD DE IMAGEN",
        "PROTAGONISTA",
        "OVERLAYS",
    ]
    # The request of always: own_photos is not even given.
    assert request.route == StandardExecutionRequest(
        pipeline_mode="full",
        visual_pipeline="image",
        script_source="manual",
        voice_config_id="piper_davefx",
        music_category=None,
        overlays_mode="off",
        intro_outro_plan=None,
        image_quality=_quality_id(),
        protagonist=None,
        new_protagonist=False,
    )


def test_volver_in_images_shows_music_again():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Volver",
        "Sin música",
        "Mis fotos",
        "No",
    )

    request = controller.run()

    assert screen.titles()[3:] == [
        "MÚSICA",
        "IMÁGENES",
        "MÚSICA",
        "IMÁGENES",
        "OVERLAYS",
    ]
    assert request.route.own_photos is True


def test_volver_after_my_photos_shows_images_again():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Mis fotos",
        "Volver",
        "Generar con IA",
        _quality_label(),
        _no_protagonist_label(),
        "No",
    )

    request = controller.run()

    assert screen.titles()[3:] == [
        "MÚSICA",
        "IMÁGENES",
        "OVERLAYS",
        "IMÁGENES",
        "CALIDAD DE IMAGEN",
        "PROTAGONISTA",
        "OVERLAYS",
    ]
    assert request.route.own_photos is False


def test_imagen_also_asks_images():
    controller, screen = _controller(
        "Imagen",
        "Proyecto completo",
        "Sin música",
        "Mis fotos",
        "No",
    )

    request = controller.run()

    assert "IMÁGENES" in screen.titles()
    assert request.route.own_photos is True
    assert request.route.script_source == "generated"


def test_guion_imagen_without_subtitles_also_asks_images():
    controller, screen = _controller(
        "Guion",
        "Imagen",
        "Proyecto completo sin subtítulos",
        "Sin música",
        "Mis fotos",
        "No",
    )

    request = controller.run()

    assert "IMÁGENES" in screen.titles()
    assert request.route.pipeline_mode == "full_without_subtitles"
    assert request.route.own_photos is True


@pytest.mark.parametrize("start", [("Video",), ("Guion", "Video")])
def test_video_never_asks_images(start):
    controller, screen = _controller(
        *start,
        "Proyecto completo",
        "Sin música",
        _quality_label(),
        _no_protagonist_label(),
        "No",
    )

    request = controller.run()

    assert "IMÁGENES" not in screen.titles()
    assert request.route.own_photos is False


@pytest.mark.parametrize(
    "mode",
    ["Solo audio", "Audio + subtítulos", "Audio + subtítulos + storyboard"],
)
def test_modes_without_images_never_ask_images(mode):
    controller, screen = _controller("Guion", "Imagen", mode, "Sin música")

    request = controller.run()

    assert "IMÁGENES" not in screen.titles()
    assert request.route.own_photos is False


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"visual_pipeline": "video"}, ValueError),
        ({"pipeline_mode": "storyboard"}, ValueError),
        ({"image_quality": "normal"}, ValueError),
        ({"protagonist": "dummy_character"}, ValueError),
        ({"new_protagonist": True}, ValueError),
        ({"own_photos": "yes"}, TypeError),
    ],
)
def test_the_request_refuses_my_photos_where_it_does_not_fit(options, error):
    fields = {
        "pipeline_mode": "full",
        "visual_pipeline": "image",
        "script_source": "manual",
        "voice_config_id": "piper_davefx",
        "own_photos": True,
        **options,
    }

    with pytest.raises(error):
        StandardExecutionRequest(**fields)


# --- the waiting menu -----------------------------------------------------------------


REQUEST = PhotosRequest(
    folder=Path("dummy_root/test_project/mis_fotos"),
    count=3,
    shape="verticales (9:16)",
    scenes_file="escenas.txt",
)
READY = PhotoCheck(photos=(Path("1.jpg"), Path("2.jpg"), Path("3.jpg")))


def _checks(*results):
    results = list(results)
    calls = []

    def check():
        calls.append(len(calls))
        return results.pop(0)

    return check, calls


def test_the_waiting_menu_shows_the_folder_and_what_to_put_in_it():
    screen = Screen("Ya están las fotos")
    check, _ = _checks(READY)

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert decision == PhotosReady(photos=READY.photos)
    assert screen.menus[0].strip().splitlines() == [
        "MIS FOTOS",
        "",
        f"Carpeta: {REQUEST.folder}",
        "Mete 3 fotos verticales (9:16), llamadas 1, 2, 3… (JPG o PNG)",
        "Lo que se dice en cada escena está en escenas.txt.",
        "",
        "1. Ya están las fotos",
        "2. Volver",
    ]


def test_the_waiting_menu_asks_horizontal_photos_for_a_horizontal_format():
    screen = Screen("Ya están las fotos")
    check, _ = _checks(READY)
    request = PhotosRequest(
        folder=REQUEST.folder,
        count=3,
        shape=load_image_source().own_photos.photo_shape("landscape"),
        scenes_file="escenas.txt",
    )

    OwnPhotosMenus(terminal=screen).wait(request, check)

    assert (
        "Mete 3 fotos horizontales (16:9), llamadas 1, 2, 3… (JPG o PNG)"
        in screen.menus[0].splitlines()
    )


def test_photos_not_ready_say_why_and_show_the_same_menu_again():
    screen = Screen("Ya están las fotos", "Ya están las fotos")
    check, calls = _checks(
        PhotoCheck(
            problems=("Faltan fotos: 3.", "Sobran fotos: 4.jpg (solo hay 3 escenas).")
        ),
        READY,
    )

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert decision == PhotosReady(photos=READY.photos)
    assert len(calls) == 2
    second = screen.menus[1].strip().splitlines()
    assert second[:3] == [
        "Las fotos aún no están listas:",
        "- Faltan fotos: 3.",
        "- Sobran fotos: 4.jpg (solo hay 3 escenas).",
    ]
    assert second[3] == ""
    assert second[4:] == screen.menus[0].strip().splitlines()


def test_volver_shows_images_and_my_photos_waits_again():
    screen = Screen("Volver", "Mis fotos", "Ya están las fotos")
    check, calls = _checks(READY)

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert screen.titles() == ["MIS FOTOS", "IMÁGENES", "MIS FOTOS"]
    assert screen.menus[1].strip().splitlines()[-1] == "3. Volver"
    assert decision == PhotosReady(photos=READY.photos)
    assert len(calls) == 1


def test_volver_of_images_goes_back_to_the_waiting_menu():
    screen = Screen("Volver", "Volver", "Ya están las fotos")
    check, _ = _checks(READY)

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert screen.titles() == ["MIS FOTOS", "IMÁGENES", "MIS FOTOS"]
    assert isinstance(decision, PhotosReady)


def test_generate_with_ai_after_volver_asks_quality_and_protagonist():
    protagonist = load_protagonist().menu[0]
    screen = Screen("Volver", "Generar con IA", _quality_label(), protagonist.label)
    check, calls = _checks()

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert screen.titles() == [
        "MIS FOTOS",
        "IMÁGENES",
        "CALIDAD DE IMAGEN",
        "PROTAGONISTA",
    ]
    assert decision == GenerateInstead(
        image_quality=_quality_id(), protagonist=protagonist
    )
    assert calls == []


def test_volver_among_the_generation_menus_shows_the_menu_before():
    screen = Screen(
        "Volver",
        "Generar con IA",
        "Volver",
        "Generar con IA",
        _quality_label(),
        "Volver",
        _quality_label(),
        _no_protagonist_label(),
    )
    check, _ = _checks()

    decision = OwnPhotosMenus(terminal=screen).wait(REQUEST, check)

    assert screen.titles() == [
        "MIS FOTOS",
        "IMÁGENES",
        "CALIDAD DE IMAGEN",
        "IMÁGENES",
        "CALIDAD DE IMAGEN",
        "PROTAGONISTA",
        "CALIDAD DE IMAGEN",
        "PROTAGONISTA",
    ]
    assert isinstance(decision, GenerateInstead)


# --- the photos in the folder -------------------------------------------------------


def _folder(tmp_path, *names):
    folder = tmp_path / "mis_fotos"
    folder.mkdir()
    for name in names:
        _photo(folder / name, (90, 160))
    return folder


def test_n_photos_called_1_to_n_are_ready_in_natural_order(tmp_path):
    names = [f"{number}.jpg" for number in range(1, 11)]
    names[1] = "2.PNG"
    folder = _folder(tmp_path, *names)
    (folder / "escenas.txt").write_text("1 · texto\n", encoding="utf-8")
    (folder / "Thumbs.db").write_bytes(b"dummy")

    result = check_photos(folder, 10, SETTINGS)

    assert result.ready
    assert [photo.name for photo in result.photos] == [
        "1.jpg",
        "2.PNG",
        "3.jpg",
        "4.jpg",
        "5.jpg",
        "6.jpg",
        "7.jpg",
        "8.jpg",
        "9.jpg",
        "10.jpg",
    ]


def test_a_number_with_zeros_in_front_is_its_number(tmp_path):
    folder = _folder(tmp_path, "01.jpg", "02.jpeg")

    result = check_photos(folder, 2, SETTINGS)

    assert [photo.name for photo in result.photos] == ["01.jpg", "02.jpeg"]


@pytest.mark.parametrize(
    ("names", "problem"),
    [
        (("1.jpg", "2.jpg"), "Faltan fotos: 3."),
        (
            ("1.jpg", "2.jpg", "3.jpg", "4.jpg"),
            "Sobran fotos: 4.jpg (solo hay 3 escenas).",
        ),
        (
            ("1.jpg", "2.jpg", "3.jpg", "foto.jpg"),
            "Nombres que no son un número: foto.jpg.",
        ),
        (("1.jpg", "2.jpg", "2.png", "3.jpg"), "Hay más de una foto 2: 2.jpg, 2.png."),
        (
            ("1.jpg", "2.jpg", "3.heic"),
            "Extensión no admitida: 3.heic (solo JPG o PNG).",
        ),
    ],
)
def test_wrong_photos_say_what_is_wrong(tmp_path, names, problem):
    folder = _folder(tmp_path, *names)

    result = check_photos(folder, 3, SETTINGS)

    assert not result.ready
    assert result.photos == ()
    assert problem in result.problems


def test_missing_and_extra_are_said_together(tmp_path):
    folder = _folder(tmp_path, "1.jpg", "2.jpg", "10.jpg", "4.jpg")

    result = check_photos(folder, 3, SETTINGS)

    assert result.problems == (
        "Faltan fotos: 3.",
        "Sobran fotos: 4.jpg, 10.jpg (solo hay 3 escenas).",
    )


def test_a_photo_that_does_not_open_is_not_ready(tmp_path):
    folder = _folder(tmp_path, "1.jpg", "3.jpg")
    (folder / "2.jpg").write_bytes(b"not an image")

    result = check_photos(folder, 3, SETTINGS)

    assert result.problems == ("No se pueden abrir: 2.jpg.",)


def test_five_photos_for_six_scenes_are_not_ready(tmp_path):
    folder = _folder(tmp_path, *(f"{number}.jpg" for number in range(1, 6)))

    result = check_photos(folder, 6, SETTINGS)

    assert result.problems == ("Faltan fotos: 6.",)


# --- adapting a photo to the frame ------------------------------------------------


def _dark_box(image):
    """Bounding box (width, height) of the black square."""
    gray = image.convert("L").point(lambda value: 255 if value < 60 else 0)
    left, top, right, bottom = gray.getbbox()
    return right - left, bottom - top


def _source(path, size, frame_width):
    """Red, a green band of ``frame_width`` in the middle and a black square."""
    width, height = size
    image = Image.new("RGB", size, (220, 20, 20))
    band = (width - frame_width) // 2
    image.paste((20, 200, 20), (band, 0, width - band, height))
    side = 200
    image.paste(
        (0, 0, 0),
        (
            (width - side) // 2,
            (height - side) // 2,
            (width + side) // 2,
            (height + side) // 2,
        ),
    )
    image.save(path)
    return path


def _is_green(pixel):
    red, green, blue = pixel
    return green > 150 and red < 80 and blue < 80


@pytest.mark.parametrize(
    ("size", "frame_width", "scale"),
    [
        ((1600, 900), 600, 1920 / 900),  # horizontal
        ((1000, 1000), 700, 1920 / 1000),  # square
    ],
)
def test_a_wider_photo_is_scaled_to_cover_and_cut_in_the_centre(
    tmp_path, size, frame_width, scale
):
    source = _source(tmp_path / "1.png", size, frame_width)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 1080, 1920)

    with Image.open(target) as result:
        assert result.size == (1080, 1920)
        # The red sides are cut: only the middle is left.
        assert _is_green(result.getpixel((0, 960)))
        assert _is_green(result.getpixel((1079, 960)))
        # Not distorted: the square is still square, scaled as the height.
        width, height = _dark_box(result)
    assert abs(width - height) <= 2
    assert abs(height - 200 * scale) <= 3


def test_a_9_16_photo_is_only_scaled(tmp_path):
    source = tmp_path / "1.png"
    image = Image.new("RGB", (540, 960), (20, 200, 20))
    image.paste((220, 20, 20), (0, 0, 270, 480))
    image.paste((20, 20, 220), (270, 480, 540, 960))
    image.save(source)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 1080, 1920)

    with Image.open(target) as result:
        assert result.size == (1080, 1920)
        assert result.getpixel((2, 2))[0] > 200  # red corner kept
        assert result.getpixel((1077, 1917))[2] > 200  # blue corner kept
        assert result.getpixel((1077, 2))[1] > 150  # green corner kept


def _tall_source(path, size, frame_height):
    """Red, a green band of ``frame_height`` across the middle and a black square."""
    width, height = size
    image = Image.new("RGB", size, (220, 20, 20))
    band = (height - frame_height) // 2
    image.paste((20, 200, 20), (0, band, width, height - band))
    side = 200
    image.paste(
        (0, 0, 0),
        (
            (width - side) // 2,
            (height - side) // 2,
            (width + side) // 2,
            (height + side) // 2,
        ),
    )
    image.save(path)
    return path


@pytest.mark.parametrize(
    ("size", "frame_height", "scale"),
    [
        ((900, 1600), 600, 1920 / 900),  # vertical
        ((1000, 1000), 700, 1920 / 1000),  # square
    ],
)
def test_a_taller_photo_in_a_horizontal_format_is_cut_in_the_centre(
    tmp_path, size, frame_height, scale
):
    source = _tall_source(tmp_path / "1.png", size, frame_height)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 1920, 1080)

    with Image.open(target) as result:
        assert result.size == (1920, 1080)
        # The red top and bottom are cut: only the middle is left.
        assert _is_green(result.getpixel((960, 0)))
        assert _is_green(result.getpixel((960, 1079)))
        # Not distorted: the square is still square, scaled as the width.
        width, height = _dark_box(result)
    assert abs(width - height) <= 2
    assert abs(width - 200 * scale) <= 3


def test_a_16_9_photo_in_a_horizontal_format_is_only_scaled(tmp_path):
    source = tmp_path / "1.png"
    image = Image.new("RGB", (960, 540), (20, 200, 20))
    image.paste((220, 20, 20), (0, 0, 480, 270))
    image.paste((20, 20, 220), (480, 270, 960, 540))
    image.save(source)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 1920, 1080)

    with Image.open(target) as result:
        assert result.size == (1920, 1080)
        assert result.getpixel((2, 2))[0] > 200  # red corner kept
        assert result.getpixel((1917, 1077))[2] > 200  # blue corner kept
        assert result.getpixel((1917, 2))[1] > 150  # green corner kept


def test_a_phone_photo_is_turned_as_its_exif_says(tmp_path):
    source = tmp_path / "1.jpg"
    image = Image.new("RGB", (960, 540), (20, 20, 220))
    image.paste((220, 20, 20), (0, 0, 480, 540))
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90° clockwise to show it.
    image.save(source, exif=exif, quality=95)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 1080, 1920)

    with Image.open(target) as result:
        assert result.getpixel((540, 20))[0] > 180  # top: the red half
        assert result.getpixel((540, 1900))[2] > 180  # bottom: the blue half


def test_a_photo_with_transparency_becomes_rgb(tmp_path):
    source = tmp_path / "1.png"
    Image.new("RGBA", (90, 160), (20, 200, 20, 128)).save(source)
    target = tmp_path / "scene_001.png"

    adapt_photo(source, target, 108, 192)

    with Image.open(target) as result:
        assert result.mode == "RGB"
        assert result.size == (108, 192)


# --- the scenes file, the images and the manifest -----------------------------------


def test_the_scenes_follow_one_another_from_zero(tmp_path):
    storyboard = tmp_path / "storyboard.json"
    storyboard.write_text(
        json.dumps(
            [
                {"scene": 1, "text": "Primera.", "duration": 6.12},
                {"scene": 2, "text": "Segunda.", "duration": 5.5},
            ]
        ),
        encoding="utf-8",
    )

    scenes = read_scenes(storyboard)

    assert [(scene.number, scene.text) for scene in scenes] == [
        (1, "Primera."),
        (2, "Segunda."),
    ]
    assert [(scene.start, scene.end) for scene in scenes] == [
        (0.0, pytest.approx(6.12)),
        (pytest.approx(6.12), pytest.approx(11.62)),
    ]


def test_the_scenes_file_has_number_times_and_text(tmp_path):
    scenes = (
        PhotoScene(number=1, start=0.0, end=6.12, text="Primera frase."),
        PhotoScene(number=2, start=6.12, end=11.625, text="Segunda frase."),
    )

    path = write_scenes_file(tmp_path / "mis_fotos", scenes, SETTINGS)

    assert path == tmp_path / "mis_fotos" / "escenas.txt"
    assert path.read_text(encoding="utf-8").splitlines() == [
        "1 · 0,00–6,12 s · Primera frase.",
        "2 · 6,12–11,62 s · Segunda frase.",
    ]


def _project(tmp_path):
    project = ProjectManager(project_name="test_project")
    project.base_path = tmp_path / "output" / "test_project"
    project.setup()
    return project


def test_each_photo_becomes_the_image_of_its_scene(tmp_path, capsys):
    project = _project(tmp_path)
    photos = (
        _photo(tmp_path / "mis_fotos" / "1.jpg", (90, 160)),
        _photo(tmp_path / "mis_fotos" / "2.png", (160, 90)),
    )
    scenes = (
        PhotoScene(number=1, start=0.0, end=6.0, text="Primera."),
        PhotoScene(number=2, start=6.0, end=11.5, text="Segunda."),
    )

    manifest_path = build_own_photos_images(
        photos=photos,
        scenes=scenes,
        project=project,
        width=108,
        height=192,
        settings=SETTINGS,
    )

    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_path == project.images_manifest_path()
    assert [entry["scene"] for entry in entries] == [1, 2]
    assert {entry["source"] for entry in entries} == {"own_photos"}
    assert [Path(entry["photo"]).name for entry in entries] == ["1.jpg", "2.png"]
    assert [Path(entry["image"]).name for entry in entries] == [
        "scene_001.png",
        "scene_002.png",
    ]
    assert [entry["duration"] for entry in entries] == [6.0, 5.5]
    for entry in entries:
        with Image.open(entry["image"]) as image:
            assert image.size == (108, 192)
    assert "Imágenes: mis fotos (2)" in capsys.readouterr().out


# --- the storyboard without Ollama ---------------------------------------------------


def test_my_photos_cut_the_same_scenes_without_asking_ollama(tmp_path):
    from tests.test_storyboard_scene_timing import _FakeStoryboardAI

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    described, _ = _build_storyboard(tmp_path / "a", 14.0)
    assert len(_FakeStoryboardAI.prompts) == 1

    scenes, _ = _build_storyboard(tmp_path / "b", 14.0, describe_scenes=False)

    assert _FakeStoryboardAI.prompts == []
    assert [set(scene) for scene in scenes] == [{"scene", "text", "duration"}] * len(
        scenes
    )
    assert [(scene["scene"], scene["text"], scene["duration"]) for scene in scenes] == [
        (scene["scene"], scene["text"], scene["duration"]) for scene in described
    ]


# --- the summary ---------------------------------------------------------------------


def test_the_summary_says_my_photos_in_the_images_line():
    summary = PipelineSummary("test_project")
    summary.set_scene_count(3)
    summary.set_image_count(3)
    plain = summary.render()
    summary.set_image_count_text(SETTINGS.texts["summary_images"])

    dots = "." * (PipelineSummary.LABEL_WIDTH - len("Imágenes"))
    assert f"Imágenes{dots} 3" in plain
    assert f"Imágenes{dots} mis fotos (3)" in summary.render()


# --- the run: no ComfyUI with «Mis fotos»; «Generar con IA» as always ----------------


PROFILE = {
    "format": "vertical",
    "builders": {
        name: True
        for name in ("script", "voice", "subtitles", "storyboard", "images", "video")
    },
    "video_style": {"width": 108, "height": 192, "fps": 30},
    "duration": 30,
}


class _Telemetry:
    def measure_stage(self, function, *args, **kwargs):
        return function(*args, **kwargs), 1.0

    def complete(self, summary, stage_times, pipeline_start, artifacts=None):
        self.summary = summary
        self.stage_times = dict(stage_times)


class _PhotosArrive:
    """The owner puts one photo per scene and chooses «Ya están las fotos»."""

    def __init__(self):
        self.requests = []

    def wait(self, request, check):
        self.requests.append(request)
        for number in range(1, request.count + 1):
            _photo(request.folder / f"{number}.jpg", (90, 160))
        result = check()
        assert result.ready, result.problems
        return PhotosReady(photos=result.photos)


def _route(**options):
    return StandardExecutionRequest(
        pipeline_mode="full_without_subtitles",
        visual_pipeline="image",
        script_source="manual",
        voice_config_id="piper_davefx",
        **options,
    )


def _run(tmp_path, route, menus, durations=(6.0, 5.5, 7.0), profile=PROFILE):
    project = _project(tmp_path)
    telemetry = _Telemetry()
    config = SimpleNamespace(
        get_ai_config=lambda: {"model": "dummy_model"},
        get_profile_config=lambda: profile,
    )

    def write_storyboard(**options):
        path = project.storyboard_path()
        path.write_text(
            json.dumps(
                [
                    {"scene": number, "text": f"Texto {number}.", "duration": duration}
                    for number, duration in enumerate(durations, start=1)
                ]
            ),
            encoding="utf-8",
        )
        return path

    def no_comfyui(*args, **kwargs):
        raise AssertionError("ComfyUI no se usa con «Mis fotos».")

    with (
        patch(f"{COORDINATOR}.ScriptOperation") as script,
        patch(f"{COORDINATOR}.VoiceBuilder") as voice,
        patch(f"{COORDINATOR}.AudioMixer") as mixer,
        patch(f"{COORDINATOR}.StoryboardBuilder") as storyboard,
        patch(f"{COORDINATOR}.ImageBuilder") as images,
        patch(f"{COORDINATOR}.VideoBuilder") as video,
        patch(f"{COORDINATOR}.resolve_run_seeds") as seeds,
        patch(
            "app.modules.images.backends.comfyui_backend.ComfyUIBackend.__init__",
            side_effect=no_comfyui,
        ),
    ):
        script.return_value.execute.return_value = SimpleNamespace(
            text="Texto de prueba.", metadata=None
        )
        voice.return_value.build.return_value = project.audio_path()
        voice.return_value.last_voice_name = "dummy_voice"
        voice.return_value.last_pauses = ()
        mixer.return_value.build.return_value = project.final_audio_path()
        storyboard.return_value.build.side_effect = write_storyboard
        images.return_value.build.return_value = project.images_manifest_path()
        video.return_value.build.return_value = project.video_path()
        seeds.return_value.image_base = 7
        seeds.return_value.describe.return_value = "7 (fija)"

        StandardExecutionCoordinator(
            pipeline_telemetry=telemetry,
            own_photos_menus=menus,
        ).run(
            route=route,
            subtitle_profile_key=None,
            operational_profile_key=None,
            config_manager=config,
            project=project,
            pipeline_start=0.0,
        )

    return SimpleNamespace(
        project=project,
        telemetry=telemetry,
        storyboard=storyboard,
        images=images,
        video=video,
        seeds=seeds,
    )


def test_my_photos_make_the_video_without_comfyui(tmp_path):
    menus = _PhotosArrive()

    run = _run(tmp_path, _route(own_photos=True), menus)

    # Scenes without Ollama, and no ComfyUI nor seed.
    run.storyboard.return_value.build.assert_called_once_with(
        subtitle_path=None,
        voice_pauses=(),
        describe_scenes=False,
    )
    run.images.assert_not_called()
    run.seeds.assert_not_called()
    # The waiting menu: the folder with its scenes file.
    folder = run.project.base_path / "mis_fotos"
    assert menus.requests == [
        PhotosRequest(
            folder=folder.resolve(),
            count=3,
            shape="verticales (9:16)",
            scenes_file="escenas.txt",
        )
    ]
    assert len((folder / "escenas.txt").read_text(encoding="utf-8").splitlines()) == 3
    # Each photo is its scene's image, at the size of the profile.
    entries = json.loads(run.project.images_manifest_path().read_text(encoding="utf-8"))
    assert [entry["source"] for entry in entries] == ["own_photos"] * 3
    for number in (1, 2, 3):
        with Image.open(run.project.images_dir() / f"scene_{number:03d}.png") as image:
            assert image.size == (108, 192)
    # The final video is made as always.
    run.video.return_value.build.assert_called_once_with()
    summary = run.telemetry.summary
    assert "Semilla" not in summary.details
    assert "Calidad de imagen" not in summary.details
    assert "Protagonista" not in summary.details
    assert "Espera de las fotos" in summary.details
    assert summary.image_count_text == "mis fotos ({count})"
    assert "Imágenes" in run.telemetry.stage_times


def test_my_photos_in_a_horizontal_format_ask_and_make_horizontal_images(tmp_path):
    menus = _PhotosArrive()  # vertical photos: they are cut in the centre
    profile = {
        **PROFILE,
        "format": "horizontal",
        "video_style": {"width": 192, "height": 108, "fps": 30},
    }

    run = _run(tmp_path, _route(own_photos=True), menus, profile=profile)

    assert [request.shape for request in menus.requests] == ["horizontales (16:9)"]
    for number in (1, 2, 3):
        with Image.open(run.project.images_dir() / f"scene_{number:03d}.png") as image:
            assert image.size == (192, 108)
    run.images.assert_not_called()


def test_generate_with_ai_runs_as_always(tmp_path):
    menus = Mock()

    run = _run(tmp_path, _route(image_quality="normal"), menus)

    menus.wait.assert_not_called()
    run.storyboard.return_value.build.assert_called_once_with(
        subtitle_path=None,
        voice_pauses=(),
    )
    run.seeds.assert_called_once_with(PROFILE)
    run.images.assert_called_once_with(
        profile=PROFILE,
        project=run.project,
        image_quality="normal",
        seeds=run.seeds.return_value,
    )
    assert not (run.project.base_path / "mis_fotos").exists()
    summary = run.telemetry.summary
    assert summary.details["Semilla"] == "7 (fija)"
    assert summary.details["Protagonista"] == load_protagonist().menu[0].label
    assert "Espera de las fotos" not in summary.details
    assert summary.image_count_text is None


def test_volver_and_generate_in_the_waiting_menu_generate_as_chosen(tmp_path):
    menus = Mock()
    menus.wait.return_value = GenerateInstead(
        image_quality="rapida",
        protagonist=ProtagonistMenuOption(kind="none", label="Dummy"),
    )

    run = _run(tmp_path, _route(own_photos=True), menus)

    # First the scenes alone; after «Generar con IA», described by Ollama.
    calls = run.storyboard.return_value.build.call_args_list
    assert [call.kwargs for call in calls] == [
        {"subtitle_path": None, "voice_pauses": (), "describe_scenes": False},
        {"subtitle_path": None, "voice_pauses": ()},
    ]
    run.seeds.assert_called_once_with(PROFILE)
    run.images.assert_called_once_with(
        profile=PROFILE,
        project=run.project,
        image_quality="rapida",
        seeds=run.seeds.return_value,
    )
    summary = run.telemetry.summary
    assert "Semilla" in summary.details
    assert "Protagonista" in summary.details
    assert summary.image_count_text is None


def test_the_image_source_option_says_if_it_is_my_photos():
    assert ImageSourceOption(kind=SOURCE_OWN_PHOTOS, label="Dummy").own_photos
    assert not ImageSourceOption(kind=SOURCE_GENERATE, label="Dummy").own_photos
