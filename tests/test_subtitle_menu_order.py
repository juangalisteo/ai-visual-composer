"""menu_order of subtitle families (familia.json) and profiles: presentation only.

Without it the menu keeps today's order; with it the family or profile takes
that position. A bad value is a CONFIG error in Spanish.
"""

import json

import pytest

from app.controllers.interaction import labels
from app.controllers.interaction.subtitle_selection import SubtitleSelection
from app.shared.operational_error import OperationalError
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

CUE_POLICY = {
    "mode": "single_line",
    "max_chars_per_line": 20,
    "min_duration": 1.0,
    "max_duration": 3.0,
    "significant_gap_threshold": 0.35,
    "text_case": "original",
}
RENDER_STYLE = {
    "font": "test_font",
    "font_size": 10,
    "bold": False,
    "primary_colour": "&H00FFFFFF",
    "outline_colour": "&H00000000",
    "back_colour": "&H00000000",
    "border_style": 1,
    "outline": 0,
    "shadow": 0,
    "alignment": 2,
    "margin_v": 10,
    "offset": 0.0,
}


def _profile(root, family, profile_id, display_name, **extra):
    directory = root / "studio" / "vertical" / family / "subtitulos"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{profile_id}.json"
    path.write_text(json.dumps({
        "component": "studio",
        "format": "vertical",
        "family": family,
        "profile_id": profile_id,
        "display_name": display_name,
        "cue_policy": CUE_POLICY,
        "render_style": RENDER_STYLE,
        **extra,
    }), encoding="utf-8")
    return path


def _family_document(root, family, content):
    path = root / "studio" / "vertical" / family / "familia.json"
    path.write_text(
        content if isinstance(content, str) else json.dumps(content),
        encoding="utf-8",
    )
    return path


def _names(descriptors):
    return [descriptor.display_name for descriptor in descriptors]


# --- the rule ---------------------------------------------------------------

def test_without_declarations_nothing_moves():
    assert SubtitleProfileResolver.menu_ordered("abcd", [None] * 4) == tuple("abcd")


@pytest.mark.parametrize(
    ("orders", "expected"),
    (
        pytest.param([None, None, None, 1], "dabc", id="ultima_a_la_primera"),
        pytest.param([9, None, None, None], "bcda", id="primera_al_final"),
        pytest.param([None, None, None, 4], "abcd", id="su_misma_posicion"),
        pytest.param([None, 1, None, None], "bacd", id="empate_gana_la_declarada"),
        pytest.param([4, 3, 2, 1], "dcba", id="todas_declaradas"),
        pytest.param([2, 2, None, None], "abcd", id="empate_entre_declaradas"),
    ),
)
def test_declared_items_take_their_position(orders, expected):
    assert SubtitleProfileResolver.menu_ordered("abcd", orders) == tuple(expected)


# --- profiles -----------------------------------------------------------------

def test_profiles_keep_alphabetical_order_without_menu_order(tmp_path):
    _profile(tmp_path, "test_family", "dummy_b", "Beta")
    _profile(tmp_path, "test_family", "dummy_a", "Alfa")
    descriptors = SubtitleProfileResolver(tmp_path).discover_profiles_for_family(
        "studio", "vertical", "test_family"
    )
    assert _names(descriptors) == ["Alfa", "Beta"]
    assert [descriptor.menu_order for descriptor in descriptors] == [None, None]


def test_profile_menu_order_moves_it(tmp_path):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa", menu_order=2)
    _profile(tmp_path, "test_family", "dummy_b", "Beta", menu_order=1)
    _profile(tmp_path, "test_family", "dummy_c", "Gamma")
    descriptors = SubtitleProfileResolver(tmp_path).discover_profiles_for_family(
        "studio", "vertical", "test_family"
    )
    assert _names(descriptors) == ["Beta", "Alfa", "Gamma"]
    assert descriptors[0].menu_order == 1


@pytest.mark.parametrize("value", (0, -1, 1.5, "1", True, None, [1]))
def test_profile_menu_order_rejects_bad_values(tmp_path, value):
    path = _profile(tmp_path, "test_family", "dummy_a", "Alfa", menu_order=value)
    with pytest.raises(OperationalError) as captured:
        SubtitleProfileResolver(tmp_path).discover_profiles_for_family(
            "studio", "vertical", "test_family"
        )
    context = captured.value.context
    assert context.family == "CONFIG"
    assert "«menu_order» debe ser un número entero mayor que 0" in context.user_message
    assert repr(value) in context.user_message
    assert "menu_order" in context.recommended_action
    assert context.resource == str(path)


def test_profile_menu_order_does_not_change_identity_or_loading(tmp_path):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa", menu_order=3)
    resolver = SubtitleProfileResolver(tmp_path)
    (descriptor,) = resolver.discover_profiles_for_family(
        "studio", "vertical", "test_family"
    )
    loaded = resolver.load(descriptor.key)
    assert loaded.key == descriptor.key
    assert loaded.display_name == "Alfa"


# --- families ------------------------------------------------------------------

def test_family_without_document_has_no_menu_order(tmp_path):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa")
    assert SubtitleProfileResolver(tmp_path).family_menu_order(
        "studio", "vertical", "test_family"
    ) is None


def test_family_document_declares_its_menu_order(tmp_path):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa")
    _family_document(tmp_path, "test_family", {"menu_order": 3})
    assert SubtitleProfileResolver(tmp_path).family_menu_order(
        "studio", "vertical", "test_family"
    ) == 3


def test_family_document_is_not_a_profile(tmp_path):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa")
    _family_document(tmp_path, "test_family", {"menu_order": 1})
    resolver = SubtitleProfileResolver(tmp_path)
    assert resolver.discover_families("studio", "vertical") == ("test_family",)
    assert _names(resolver.discover_profiles_for_family(
        "studio", "vertical", "test_family"
    )) == ["Alfa"]


@pytest.mark.parametrize(
    ("content", "detail"),
    (
        pytest.param({"menu_order": 0}, "debe ser un número entero mayor que 0", id="cero"),
        pytest.param({"menu_order": "2"}, "debe ser un número entero mayor que 0", id="texto"),
        pytest.param({"menu_order": False}, "debe ser un número entero mayor que 0", id="booleano"),
        pytest.param({"menu_order": 2, "test_extra": 1}, "solo admite «menu_order»; sobra «test_extra»", id="clave_de_mas"),
        pytest.param([1], "debe ser un objeto JSON", id="no_objeto"),
        pytest.param("{", "no contiene JSON válido", id="json_roto"),
    ),
)
def test_family_document_rejects_bad_content(tmp_path, content, detail):
    _profile(tmp_path, "test_family", "dummy_a", "Alfa")
    path = _family_document(tmp_path, "test_family", content)
    with pytest.raises(OperationalError) as captured:
        SubtitleProfileResolver(tmp_path).family_menu_order(
            "studio", "vertical", "test_family"
        )
    context = captured.value.context
    assert context.family == "CONFIG"
    assert detail in context.user_message
    assert context.resource == str(path)


class _Terminal:
    def __init__(self):
        self.lines = []

    def write(self, message):
        self.lines.append(message)


def _menu_families(root):
    terminal = _Terminal()
    seen = {}

    def selector(items):
        seen.setdefault("families", tuple(items))
        return items[0]

    SubtitleSelection(SubtitleProfileResolver(root), terminal, None).select_studio_subtitle_profile(
        "SRT + VIDEO", profile_format="vertical", selector=selector
    )
    return seen["families"], terminal.lines


def test_studio_menu_keeps_todays_family_order_without_documents(tmp_path):
    for family in ("test_zeta", "estandar", "test_alfa", "design"):
        _profile(tmp_path, family, "dummy_a", "Alfa")
    families, lines = _menu_families(tmp_path)
    assert families == ("design", "estandar", "test_alfa", "test_zeta")
    assert labels.presentation_families(
        SubtitleProfileResolver(tmp_path).discover_families("studio", "vertical")
    ) == families
    assert "1. MODO CONCIENCIA" in lines


def test_studio_menu_moves_a_family_by_its_document(tmp_path):
    for family in ("test_zeta", "estandar", "test_alfa", "design"):
        _profile(tmp_path, family, "dummy_a", "Alfa")
    _family_document(tmp_path, "test_zeta", {"menu_order": 1})
    _family_document(tmp_path, "design", {"menu_order": 4})
    families, lines = _menu_families(tmp_path)
    assert families == ("test_zeta", "estandar", "test_alfa", "design")
    assert lines[lines.index("FAMILIA\n") + 1] == "1. TEST ZETA"
