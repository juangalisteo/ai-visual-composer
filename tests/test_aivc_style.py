"""AIVC-H1: «AIVC | Modo Estándar», the only subtitle style of the horizontal
format, and the menus of a format with a single style."""

import json
import shutil

import pytest

from app.controllers.interaction.subtitle_selection import SubtitleSelection
from app.controllers.interaction.translator_selection import TranslatorSelection
from app.controllers.run_controller import RunController
from app.modules.studio import StudioInputMode
from app.modules.translator.settings import TranslatorSettings
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver
from tests.test_back_navigation import Screen
from tests.test_menu_helpers import MenuAnswers


COMPONENTS = tuple(ProfileComponent)
LINE = "\nSubtítulos: AIVC | Modo Estándar"
PUNCTUATION = (
    "commas",
    "periods",
    "colons",
    "semicolons",
    "question_marks",
    "exclamation_marks",
    "ellipsis",
    "hyphens",
    "em_dashes",
    "double_quotes",
    "single_quotes",
    "parentheses",
)


def _key(component):
    return SubtitleProfileKey(component, "horizontal", "aivc_modo_estandar", "aivc")


@pytest.mark.parametrize("component", COMPONENTS)
def test_the_horizontal_format_has_only_this_style(component):
    resolver = SubtitleProfileResolver()
    assert resolver.discover_families(component, "horizontal") == ("aivc",)
    (descriptor,) = resolver.discover_profiles_for_family(
        component, "horizontal", "aivc"
    )
    assert descriptor.key == _key(component)
    assert descriptor.display_name == "AIVC | Modo Estándar"


@pytest.mark.parametrize("component", COMPONENTS)
def test_the_style_is_the_single_line_one_of_mc_l2c(component):
    profile = SubtitleProfileResolver().load(_key(component))
    assert profile.cue_policy == {
        "mode": "single_line",
        "max_chars_per_line": 42,
        "sentence_breaks": True,
        "min_duration": 1.0,
        "max_duration": 3.0,
        "significant_gap_threshold": 0.35,
        "text_case": "original",
        "punctuation": {f"remove_{name}": False for name in PUNCTUATION},
    }
    assert profile.render_style == {
        "font": "poppins semibold",
        "font_size": 28,
        "bold": False,
        "primary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "border_style": 1,
        "outline": 0,
        "shadow": 1,
        "alignment": 2,
        "margin_v": 19,
        "offset": 0.0,
    }


# --- A single style: no menu, one line ------------------------------------------


def _select(selection, menu, profile_format, answers):
    """The style chosen in each of the three menus of subtitles."""
    options = {"writer": answers.write, "selector": answers.select}
    if menu == "profile":
        return selection.select_profile_subtitle_profile(
            ProfileComponent.STUDIO, profile_format, **options
        )
    if menu == "studio":
        key, original = selection.select_studio_subtitle_profile(
            StudioInputMode.SRT_VIDEO.value, profile_format, **options
        )
        assert original is True  # the SRT is painted as it is
        return key
    return selection.select_studio_video_audio_srt_subtitle_profile(
        OperationalProfileKey("studio", profile_format, f"studio_{profile_format}"),
        **options,
    )


MENUS = ("profile", "studio", "video_audio_srt")


@pytest.mark.parametrize("menu", MENUS)
def test_a_single_style_is_taken_without_asking(menu):
    answers = MenuAnswers()
    selection = SubtitleSelection(SubtitleProfileResolver(), None, None)
    assert _select(selection, menu, "horizontal", answers) == _key("studio")
    assert answers.messages == [LINE]


@pytest.mark.parametrize("menu", MENUS)
def test_a_second_style_is_one_file_and_brings_the_menus_back(menu, tmp_path):
    folder = tmp_path / "studio/horizontal/aivc/subtitulos"
    shutil.copytree("config/profiles/studio/horizontal/aivc/subtitulos", folder)
    document = json.loads(
        (folder / "aivc_modo_estandar.json").read_text(encoding="utf-8")
    )
    document.update(profile_id="test_profile", display_name="Test profile")
    (folder / "test_profile.json").write_text(json.dumps(document), encoding="utf-8")

    answers = MenuAnswers("AIVC", "Test profile")
    selection = SubtitleSelection(SubtitleProfileResolver(tmp_path), None, None)
    assert _select(selection, menu, "horizontal", answers).profile_id == "test_profile"
    shown = "\n".join(answers.messages)
    assert "FAMILIA\n" in shown and "1. AIVC\n" in shown
    assert shown.endswith("\nPERFIL\n\n1. AIVC | Modo Estándar\n2. Test profile")
    assert "Subtítulos:" not in shown


@pytest.mark.parametrize("menu", MENUS)
def test_vertical_still_asks_family_and_profile(menu):
    answers = MenuAnswers("MODO CONCIENCIA", "Modo Conciencia | Podcast")
    selection = SubtitleSelection(SubtitleProfileResolver(), None, None)
    key = _select(selection, menu, "vertical", answers)
    assert key.profile_id == "modo_conciencia_podcast"
    shown = "\n".join(answers.messages)
    assert "FAMILIA\n" in shown and "\nPERFIL\n" in shown
    assert "Subtítulos:" not in shown


def test_the_translator_takes_it_too():
    settings = TranslatorSettings()
    horizontal = next(
        item for item in settings.formats() if item.format_id == "horizontal"
    )
    answers = MenuAnswers()
    key = TranslatorSelection(None, None, None).select_subtitle_profile(
        horizontal,
        SubtitleSelection(SubtitleProfileResolver(), None, None),
        writer=answers.write,
        selector=answers.select,
    )
    assert key == _key("studio")
    assert answers.messages == [LINE]


def test_volver_after_the_line_goes_back_to_the_format():
    # GUION → Imagen → … horizontal: the line, then VOZ.
    screen = Screen(
        "Guion",
        "Imagen",
        "Audio + subtítulos",
        "Horizontal 16:9",
        "Volver",
        "Horizontal 16:9",
    )
    with pytest.raises(IndexError):  # no more answers
        RunController(terminal=screen).run()

    formats = [
        index for index, title in enumerate(screen.titles()) if title == "FORMATO"
    ]
    assert len(formats) == 2
    for index in formats:
        voice = screen.menus[index + 1]
        assert voice.startswith(LINE + "\n\nVOZ\n")
        assert voice.splitlines()[-1].endswith(". Volver")
