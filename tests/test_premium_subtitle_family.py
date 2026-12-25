"""The «premium» subtitle family of the project's config (J3a).

Only vertical, in the four components; its two fonts are static files of
assets/fonts declared in config/fonts.json.
"""

import struct
from pathlib import Path

import pytest

from app.controllers.interaction import labels
from app.managers.font_manager import FontManager
from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

COMPONENTS = ("guion", "studio")
FAMILY = "premium"


def _menu_families(resolver, component):
    families = labels.presentation_families(
        resolver.discover_families(component, "vertical")
    )
    return SubtitleProfileResolver.menu_ordered(
        families,
        [
            resolver.family_menu_order(component, "vertical", family)
            for family in families
        ],
    )


@pytest.mark.parametrize("component", COMPONENTS)
def test_premium_is_the_last_vertical_family_with_its_two_profiles(component):
    resolver = SubtitleProfileResolver()
    families = _menu_families(resolver, component)
    assert families[-1] == FAMILY
    assert labels.family_label(FAMILY) == "PREMIUM"
    profiles = resolver.discover_profiles_for_family(component, "vertical", FAMILY)
    assert [profile.display_name for profile in profiles] == [
        "Negrita con contorno",
        "Cine documental",
    ]


@pytest.mark.parametrize("component", COMPONENTS)
def test_premium_is_not_horizontal(component):
    assert FAMILY not in SubtitleProfileResolver().discover_families(
        component, "horizontal"
    )


@pytest.mark.parametrize("component", COMPONENTS)
def test_premium_profiles_use_the_new_capabilities(component):
    resolver = SubtitleProfileResolver()
    styles = {
        profile.profile_id: SubtitleConfigLoader().load_render_style(
            resolver.load(profile.key).render_style
        )
        for profile in resolver.discover_profiles_for_family(
            component, "vertical", FAMILY
        )
    }
    bold, documentary = styles.values()
    assert bold.shadow_blur is not None and bold.rule is None
    assert bold.word_effect.name == "highlight_in_sentence"
    assert documentary.shadow_blur is not None and documentary.rule is not None
    assert documentary.italic is True


def test_premium_profiles_are_the_same_in_the_four_components():
    resolver = SubtitleProfileResolver()
    documents = {}
    for component in COMPONENTS:
        for profile in resolver.discover_profiles_for_family(
            component, "vertical", FAMILY
        ):
            loaded = resolver.load(profile.key)
            documents.setdefault(profile.profile_id, set()).add(
                repr((loaded.cue_policy, loaded.render_style))
            )
    assert len(documents) == 2
    assert all(len(variants) == 1 for variants in documents.values())


def _is_static_font(path):
    data = path.read_bytes()
    tables = {
        data[12 + 16 * index : 16 + 16 * index]
        for index in range(struct.unpack(">H", data[4:6])[0])
    }
    return b"fvar" not in tables and b"gvar" not in tables


@pytest.mark.parametrize(
    ("alias", "name", "file_name"),
    (
        ("montserrat black", "Montserrat Black", "Montserrat-Black.ttf"),
        (
            "playfair display semibold",
            "Playfair Display SemiBold",
            "PlayfairDisplay-SemiBoldItalic.ttf",
        ),
    ),
)
def test_premium_fonts_are_static_files_of_assets_fonts(alias, name, file_name):
    manager = FontManager()
    assert manager.resolve_name(alias) == name
    path = manager.resolve_path(alias)
    assert path == (Path("assets/fonts") / file_name).resolve()
    # libass only uses the default instance of a variable font (J0c).
    assert _is_static_font(path)
    assert (Path("assets/licenses") / f"OFL_{file_name.split('-')[0]}.txt").is_file()
