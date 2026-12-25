"""Safe areas in one place: config/subtitle_safe_areas.json (J3c).

A profile whose shrink_to_fit has no keep_out takes its format's zones from
there (SubtitleProfileResolver); one with its own keep_out keeps them. The
PREMIUM profiles declare none and get the same zones they had in J3b, so
what they paint does not change.
"""

import json
from pathlib import Path

import pytest

from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.modules.video.subtitles.ass_visual_scale import AssVisualScaleNormalizer
from app.shared.operational_error import OperationalError
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver
from app.shared.subtitle_safe_areas import format_keep_out

# The zones the 8 PREMIUM profiles declared in J3b.
J3B_ZONES = [
    {"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 0.12},
    {"left": 0.0, "top": 0.8, "right": 1.0, "bottom": 1.0},
    {"left": 0.85, "top": 0.3, "right": 1.0, "bottom": 0.8},
]
OWN_ZONES = [{"left": 0.0, "top": 0.5, "right": 1.0, "bottom": 0.6}]
COMPONENTS = ("guion", "studio")
PREMIUM = ("premium_negrita_contorno", "premium_cine_documental")


def _style(**shrink):
    return {
        "font": "anton",
        "font_size": 15,
        "bold": False,
        "primary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "border_style": 1,
        "outline": 1,
        "shadow": 0,
        "alignment": 2,
        "margin_v": 90,
        "margin_l": 58,
        "margin_r": 58,
        "offset": 0.0,
        "dynamic": True,
        "shrink_to_fit": {"min_font_size": 7, "max_lines": 3, **shrink},
    }


def _write_profile(root, render_style, profile_format="vertical"):
    directory = (
        root / "profiles" / "studio" / profile_format / "test_family" / "subtitulos"
    )
    directory.mkdir(parents=True)
    (directory / "dummy_profile.json").write_text(
        json.dumps(
            {
                "component": "studio",
                "format": profile_format,
                "family": "test_family",
                "profile_id": "dummy_profile",
                "display_name": "Dummy",
                "cue_policy": {
                    "mode": "single_line",
                    "max_chars_per_line": 20,
                    "min_duration": 1.0,
                    "max_duration": 3.0,
                    "significant_gap_threshold": 0.35,
                    "text_case": "original",
                },
                "render_style": render_style,
            }
        ),
        encoding="utf-8",
    )
    return SubtitleProfileKey("studio", profile_format, "dummy_profile", "test_family")


def _write_areas(root, document):
    path = root / "subtitle_safe_areas.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


# --- the project's config -------------------------------------------------


def test_the_project_declares_the_vertical_safe_areas_of_j3b():
    assert (
        format_keep_out(Path("config/subtitle_safe_areas.json"), "vertical")
        == J3B_ZONES
    )


@pytest.mark.parametrize("component", COMPONENTS)
@pytest.mark.parametrize("profile_id", PREMIUM)
def test_premium_profiles_declare_no_zones_and_get_the_vertical_ones(
    component, profile_id
):
    key = SubtitleProfileKey(component, "vertical", profile_id, "premium")
    raw = json.loads(
        (Path("config/profiles") / key.relative_path).read_text(encoding="utf-8")
    )
    assert "keep_out" not in raw["render_style"]["shrink_to_fit"]
    resolved = SubtitleProfileResolver().load(key).render_style
    assert resolved["shrink_to_fit"]["keep_out"] == J3B_ZONES
    raw["render_style"]["shrink_to_fit"]["keep_out"] = J3B_ZONES
    assert resolved == raw["render_style"]


@pytest.mark.parametrize("profile_id", PREMIUM)
def test_what_premium_paints_does_not_change(profile_id):
    resolved = (
        SubtitleProfileResolver()
        .load(SubtitleProfileKey("studio", "vertical", profile_id, "premium"))
        .render_style
    )
    declared = json.loads(json.dumps(resolved))
    declared["shrink_to_fit"]["keep_out"] = J3B_ZONES
    cues = (
        (0, 2000, "¡Mañana, niño!"),
        (
            2000,
            5000,
            "La conciencia se expresa a través del lenguaje simbólico, las metáforas y las parábolas.",
        ),
        (5000, 7000, "Extraordinariamente"),
    )

    def document(render_style):
        style = AssVisualScaleNormalizer().normalize(
            SubtitleConfigLoader().load_render_style(render_style), 1080, 1920
        )
        return AssSubtitleBuilder()._document(cues, style, 1080, 1920)

    assert document(resolved) == document(declared)


# --- how a profile takes them ---------------------------------------------


def test_a_profile_without_zones_takes_its_formats_and_one_with_zones_keeps_them(
    tmp_path,
):
    _write_areas(tmp_path, {"vertical": {"keep_out": J3B_ZONES}})
    key = _write_profile(tmp_path, _style())
    resolver = SubtitleProfileResolver(tmp_path / "profiles")
    assert resolver.safe_areas_path == tmp_path / "subtitle_safe_areas.json"
    assert resolver.load(key).render_style["shrink_to_fit"]["keep_out"] == J3B_ZONES
    (descriptor,) = resolver.discover_profiles_for_family(
        "studio", "vertical", "test_family"
    )
    assert descriptor.profile_id == "dummy_profile"

    own = tmp_path / "own"
    own.mkdir()
    key = _write_profile(own, _style(keep_out=OWN_ZONES))
    # No safe areas file at all: a profile with its own zones does not need it.
    assert (
        SubtitleProfileResolver(own / "profiles")
        .load(key)
        .render_style["shrink_to_fit"]["keep_out"]
        == OWN_ZONES
    )


def test_profiles_without_shrink_to_fit_do_not_read_the_file(tmp_path):
    style = _style()
    del style["shrink_to_fit"]
    key = _write_profile(tmp_path, style)
    assert (
        SubtitleProfileResolver(tmp_path / "profiles").load(key).render_style == style
    )


def test_the_resolved_zones_are_a_copy(tmp_path):
    _write_areas(tmp_path, {"vertical": {"keep_out": J3B_ZONES}})
    key = _write_profile(tmp_path, _style())
    resolver = SubtitleProfileResolver(tmp_path / "profiles")
    first = resolver.load(key).render_style["shrink_to_fit"]["keep_out"]
    first[0]["left"] = 0.5
    assert resolver.load(key).render_style["shrink_to_fit"]["keep_out"] == J3B_ZONES


def test_an_explicit_safe_areas_file_is_used(tmp_path):
    path = _write_areas(tmp_path, {"vertical": {"keep_out": OWN_ZONES}})
    other = tmp_path / "other"
    other.mkdir()
    key = _write_profile(other, _style())
    resolver = SubtitleProfileResolver(other / "profiles", safe_areas_path=path)
    assert resolver.load(key).render_style["shrink_to_fit"]["keep_out"] == OWN_ZONES


# --- CONFIG errors --------------------------------------------------------


@pytest.mark.parametrize(
    ("document", "detail"),
    (
        pytest.param(None, "Falta el archivo de configuración", id="sin_archivo"),
        pytest.param(
            {"horizontal": {"keep_out": J3B_ZONES}},
            "no declara «vertical»",
            id="sin_formato",
        ),
        pytest.param(
            {"vertical": {}}, "no declara «vertical.keep_out»", id="sin_keep_out"
        ),
        pytest.param(
            {"vertical": {"keep_out": []}}, "al menos una zona", id="lista_vacia"
        ),
        pytest.param(
            {"vertical": {"keep_out": {}}}, "debe ser una lista", id="no_lista"
        ),
        pytest.param(
            {"vertical": {"keep_out": ["arriba"]}},
            "«vertical.keep_out[0]» debe ser un objeto",
            id="zona_no_objeto",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{"left": 0, "top": 0, "right": 1}]}},
            "exactamente left, top, right y bottom",
            id="zona_sin_bottom",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{**J3B_ZONES[0], "test_extra": 1}]}},
            "exactamente left, top, right y bottom",
            id="clave_de_mas",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{**J3B_ZONES[0], "right": 1.5}]}},
            "«vertical.keep_out[0].right» debe ser un número entre 0 y 1",
            id="fuera",
        ),
        pytest.param(
            {"vertical": {"keep_out": [J3B_ZONES[0], {**J3B_ZONES[1], "top": -0.2}]}},
            "«vertical.keep_out[1].top»",
            id="negativo",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{**J3B_ZONES[0], "left": True}]}},
            "«vertical.keep_out[0].left»",
            id="booleano",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{**J3B_ZONES[0], "left": 1.0}]}},
            "«left» menor que «right»",
            id="sin_ancho",
        ),
        pytest.param(
            {"vertical": {"keep_out": [{**J3B_ZONES[0], "bottom": 0.0}]}},
            "«top» menor que «bottom»",
            id="sin_alto",
        ),
    ),
)
def test_a_bad_safe_areas_file_is_a_config_error(tmp_path, document, detail):
    if document is not None:
        _write_areas(tmp_path, document)
    key = _write_profile(tmp_path, _style())
    with pytest.raises(OperationalError) as captured:
        SubtitleProfileResolver(tmp_path / "profiles").load(key)
    context = captured.value.context
    assert context.family == "CONFIG"
    assert detail in context.user_message
    assert context.resource.endswith("subtitle_safe_areas.json")


def test_with_format_safe_areas_leaves_what_it_receives_untouched(tmp_path):
    path = _write_areas(tmp_path, {"vertical": {"keep_out": J3B_ZONES}})
    resolver = SubtitleProfileResolver(tmp_path / "profiles", safe_areas_path=path)
    profile = {"render_style": _style()}
    first = resolver.with_format_safe_areas(profile, "vertical")
    assert "keep_out" not in profile["render_style"]["shrink_to_fit"]
    first["render_style"]["shrink_to_fit"]["keep_out"][0]["left"] = 0.5
    second = resolver.with_format_safe_areas(profile, "vertical")
    assert second["render_style"]["shrink_to_fit"]["keep_out"] == J3B_ZONES
