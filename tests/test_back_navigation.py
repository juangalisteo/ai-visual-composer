"""«Volver» (VOLVER): one step back from every menu but the main one."""

import json
from unittest.mock import Mock

import pytest

from app.controllers.interaction.back_navigation import (
    AnswerReplay,
    MenuNavigationSettings,
    load_menu_navigation,
)
from app.controllers.run_controller import RunController
from app.modules.images.image_source import ImageSourceOption
from app.modules.images.protagonist import MENU_CHARACTERS, load_protagonist
from app.shared.operational_error import OperationalError
from tests.test_execution_request import _operational_key
from tests.test_menu_helpers import option_number


class Screen:
    """Fake terminal: answers each menu by label and keeps what it showed."""

    def __init__(self, *labels):
        self._labels = list(labels)
        self._shown = []
        self.menus = []

    def write(self, message):
        self._shown.append(message)

    def select_from_list(self, items, on_cancel):
        text = "\n".join(self._shown)
        self._shown.clear()
        self.menus.append(text)
        return items[int(option_number(text, self._labels.pop(0))) - 1]

    def titles(self):
        return [menu.strip().splitlines()[0] for menu in self.menus]


def _controller(*labels):
    screen = Screen(*labels)
    controller = RunController(terminal=screen)
    controller._ask_project = lambda: ("test_project", False)
    return controller, screen


# --- texts ----------------------------------------------------------------------


def test_the_repository_declares_volver():
    assert load_menu_navigation() == MenuNavigationSettings(
        back_label="Volver",
        single_subtitle_style="Subtítulos: {style}",
    )


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "Falta el archivo de configuración"),
        ("{", "no es un JSON válido"),
        ("[]", "debe ser un objeto JSON"),
        ("{}", "no declara «back_label»"),
        ('{"back_label": "  "}', "«back_label» debe ser un texto no vacío"),
        ('{"back_label": 3}', "«back_label» debe ser un texto no vacío"),
        ('{"back_label": "Volver"}', "no declara «single_subtitle_style»"),
        (
            '{"back_label": "Volver", "single_subtitle_style": " "}',
            "«single_subtitle_style» debe ser un texto no vacío",
        ),
        (
            '{"back_label": "Volver", "single_subtitle_style": "Subtítulos"}',
            "«single_subtitle_style» debe llevar «{style}»",
        ),
    ],
)
def test_each_wrong_text_is_a_spanish_config_error(tmp_path, content, message):
    path = tmp_path / "menu_navigation.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(OperationalError) as caught:
        load_menu_navigation(path)
    assert caught.value.context.family == "CONFIG"
    assert message in caught.value.context.user_message


def test_the_label_comes_from_the_config(tmp_path):
    path = tmp_path / "menu_navigation.json"
    document = {
        "back_label": " Atrás de prueba ",
        "single_subtitle_style": "Estilo de prueba: {style}",
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    screen = Screen("Guion", "Atrás de prueba")
    controller = RunController(
        terminal=screen,
        menu_navigation_loader=lambda: load_menu_navigation(path),
    )

    with pytest.raises(IndexError):  # no more answers: the main menu again
        controller.run()

    assert screen.titles() == ["AI VISUAL COMPOSER", "MODO", "AI VISUAL COMPOSER"]
    assert screen.menus[1].splitlines()[-1] == "6. Atrás de prueba"


# --- replay -----------------------------------------------------------------------


def test_replay_gives_the_kept_answers_and_forgets_the_last_one():
    replay = AnswerReplay()
    replay.start()
    assert [replay.answer(lambda value=value: value) for value in "abc"] == list("abc")
    replay.step_back()
    replay.start()
    assert replay.replaying
    assert replay.answer(lambda: "nunca") == "a"
    assert replay.answer(lambda: "nunca") == "b"
    assert not replay.replaying
    assert replay.answer(lambda: "nueva") == "nueva"


def test_a_kept_answer_that_no_longer_fits_asks_again():
    replay = AnswerReplay()
    replay.start()
    replay.answer(lambda: 5)
    replay.answer(lambda: 0)
    replay.step_back()
    replay.start()
    assert replay.answer(lambda: 1, valid=lambda kept: kept < 2) == 1
    assert not replay.replaying


# --- menus --------------------------------------------------------------------------


def test_volver_twice_goes_two_steps_back_and_keeps_the_choices_before():
    controller, screen = _controller(
        "Guion",
        "Solo audio",
        "Horizontal 16:9",
        "Volver",
        "Volver",
        "Solo audio",
        "Vertical 9:16",
        "Piper Davefx (rápida, CPU)",
        "Sin música",
    )

    request = controller.run()

    assert screen.titles() == [
        "AI VISUAL COMPOSER",
        "MODO",
        "FORMATO",
        "VOZ",
        "FORMATO",
        "MODO",
        "FORMATO",
        "VOZ",
        "MÚSICA",
    ]
    # Going back shows only the menu before, as it was shown the first time.
    assert screen.menus[4] == screen.menus[2]
    assert screen.menus[5] == screen.menus[1]
    assert (
        request.route.pipeline_mode,
        request.route.voice_config_id,
        request.route.music_category,
    ) == ("audio", "piper_davefx", None)
    assert request.operational_profile_key.format == "vertical"


def test_every_menu_but_the_main_one_ends_with_volver():
    controller, screen = _controller(
        "Guion",
        "Solo audio",
        "Vertical 9:16",
        "Piper Davefx (rápida, CPU)",
        "Sin música",
    )

    controller.run()

    assert "Volver" not in screen.menus[0]
    for menu in screen.menus[1:]:
        options = [line for line in menu.splitlines() if line[:1].isdigit()]
        assert options[-1] == f"{len(options)}. Volver"


def test_volver_in_the_first_step_shows_the_main_menu_again():
    controller, screen = _controller(
        "Guion",
        "Volver",
        "Guion",
        "Solo audio",
        "Vertical 9:16",
        "Piper Davefx (rápida, CPU)",
        "Sin música",
    )

    request = controller.run()

    assert screen.titles()[:4] == [
        "AI VISUAL COMPOSER",
        "MODO",
        "AI VISUAL COMPOSER",
        "MODO",
    ]
    assert screen.menus[2] == screen.menus[0]
    assert request.route.pipeline_mode == "audio"


def test_volver_in_my_characters_and_in_a_yes_no_step():
    catalog = load_protagonist()
    characters = next(
        option.label for option in catalog.menu if option.kind == MENU_CHARACTERS
    )
    first = catalog.character_options()[0]
    controller, screen = _controller(
        "Guion",
        "Proyecto completo",
        characters,
        "Volver",
        characters,
        first.label,
        "No",
        "Volver",
        "No",
        "NINGUNO",
    )
    controller.select_profile = Mock(
        return_value={"profile_key": _operational_key(), "subtitle_profile_key": None}
    )
    controller.select_voice_config = Mock(return_value="piper_davefx")
    controller.select_music_category = Mock(return_value=None)
    controller.select_image_source = Mock(
        return_value=ImageSourceOption(kind="generate", label="Generar con IA")
    )
    controller.select_image_quality = Mock(return_value="normal")

    request = controller.run()

    assert screen.titles() == [
        "AI VISUAL COMPOSER",
        "MODO",
        "PROTAGONISTA",
        catalog.characters_menu.title,
        "PROTAGONISTA",
        catalog.characters_menu.title,
        "OVERLAYS",
        "INTRO / OUTRO",
        "OVERLAYS",
        "INTRO / OUTRO",
    ]
    # «Mis personajes» has one «Volver» only, the one of every menu.
    assert screen.menus[3].count("Volver") == 1
    assert screen.menus[6].splitlines()[-1] == "3. Volver"
    assert request.route.protagonist == first.character_id
    assert request.route.overlays_mode == "off"
    assert request.route.intro_outro_plan is None
