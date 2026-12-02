"""render_style.shadow_blur (soft shadow) and render_style.rule (thin line above).

Generic capabilities read from the profile: validation with a CONFIG error in
Spanish, scaling to the output resolution and the ASS they generate.
"""

import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from app.modules.video.config.loaders.subtitle_loader import (
    SubtitleConfigLoader,
    SubtitleStyleConfigError,
)
from app.modules.video.config.subtitle_config import SubtitleRuleConfig
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.modules.video.subtitles.ass_visual_scale import AssVisualScaleNormalizer
from app.shared.operational_error import OperationalError
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

RULE = {"width": 51.2, "thickness": 0.6, "gap": 3.6, "colour": "&H00FFFFFF"}


def _style(**overrides):
    style = {
        "font": "test_font",
        "font_size": 20,
        "bold": False,
        "primary_colour": "&H004DE1FF",
        "secondary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H60000000",
        "border_style": 1,
        "outline": 2,
        "shadow": 3,
        "alignment": 8,
        "margin_v": 100,
        "margin_l": 20,
        "margin_r": 20,
        "offset": 0.0,
        "dynamic": True,
    }
    style.update(overrides)
    return {key: value for key, value in style.items() if value is not None}


def _load(**overrides):
    return SubtitleConfigLoader().load_render_style(_style(**overrides))


class _Fonts:
    """FontManager stand-in: the name passes through."""

    @staticmethod
    def resolve_name(name):
        return name

    @staticmethod
    def resolve_path(_name):
        # Word boxes (active_pill) measure with a real file of the project.
        return Path("assets/fonts/Anton-Regular.ttf").resolve()


def _document(style, cues=((0, 1000, "uno dos"),), timing=None, cue_policy=None):
    return AssSubtitleBuilder(font_manager=_Fonts())._document(
        cues, style, 1080, 1920, timing=timing, cue_policy=cue_policy
    )


def _events(document):
    return [line for line in document.splitlines() if line.startswith("Dialogue:")]


def _style_line(document):
    return next(line for line in document.splitlines() if line.startswith("Style:"))


# --- loader ---------------------------------------------------------------

def test_absent_keys_leave_both_capabilities_off():
    style = _load()
    assert style.shadow_blur is None
    assert style.rule is None


def test_shadow_blur_is_read_as_a_number():
    assert _load(shadow_blur=1.5).shadow_blur == 1.5
    assert _load(shadow_blur=2).shadow_blur == 2.0
    assert isinstance(_load(shadow_blur=2).shadow_blur, float)


@pytest.mark.parametrize(
    "value", (0, 0.0, -1, "1.5", True, None, [1], math.nan, math.inf)
)
def test_shadow_blur_rejects_values_that_are_not_a_positive_number(value):
    render_style = _style()
    render_style["shadow_blur"] = value
    with pytest.raises(SubtitleStyleConfigError) as captured:
        SubtitleConfigLoader().load_render_style(render_style, profile_path="test.json")
    message = str(captured.value)
    assert message.startswith("Perfil de subtítulos test.json: ")
    assert "render_style.shadow_blur debe ser un número mayor que 0" in message
    assert repr(value) in message
    assert "shadow_blur" in captured.value.recommended_action


def test_shadow_blur_requires_dynamic_and_a_shadow():
    with pytest.raises(SubtitleStyleConfigError, match="dynamic=true"):
        _load(shadow_blur=1.0, dynamic=False)
    with pytest.raises(SubtitleStyleConfigError, match="render_style.shadow debe ser mayor que 0"):
        _load(shadow_blur=1.0, shadow=0)


def test_rule_is_read_with_its_four_fields():
    rule = _load(rule=RULE).rule
    assert rule == SubtitleRuleConfig(width=51.2, thickness=0.6, gap=3.6, colour="&H00FFFFFF")
    assert _load(rule={**RULE, "gap": 0}).rule.gap == 0.0


@pytest.mark.parametrize(
    ("value", "detail"),
    (
        pytest.param("line", "debe ser un objeto", id="no_objeto"),
        pytest.param({**RULE, "test_extra": 1}, "sobran test_extra", id="clave_de_mas"),
        pytest.param(
            {key: value for key, value in RULE.items() if key != "gap"},
            "faltan gap",
            id="falta_gap",
        ),
        pytest.param({**RULE, "width": 0}, "rule.width debe ser un número mayor que 0", id="ancho_0"),
        pytest.param({**RULE, "width": "50"}, "rule.width", id="ancho_texto"),
        pytest.param({**RULE, "thickness": -1}, "rule.thickness", id="grosor_negativo"),
        pytest.param({**RULE, "thickness": True}, "rule.thickness", id="grosor_booleano"),
        pytest.param({**RULE, "gap": -0.5}, "rule.gap debe ser un número mayor o igual que 0", id="separacion_negativa"),
        pytest.param({**RULE, "gap": math.nan}, "rule.gap", id="separacion_nan"),
        pytest.param({**RULE, "colour": "white"}, "rule.colour debe usar el formato ASS", id="color_malo"),
        pytest.param({**RULE, "colour": "&HFFFFFF"}, "rule.colour", id="color_corto"),
    ),
)
def test_rule_rejects_bad_values(value, detail):
    with pytest.raises(SubtitleStyleConfigError) as captured:
        _load(rule=value)
    assert detail in str(captured.value)
    assert "«rule»" in captured.value.recommended_action


@pytest.mark.parametrize("alignment", (1, 2, 3, 4, 5, 6))
def test_rule_requires_text_hanging_from_the_top(alignment):
    with pytest.raises(SubtitleStyleConfigError, match="alignment debe ser 7, 8 o 9"):
        _load(rule=RULE, alignment=alignment)


@pytest.mark.parametrize("alignment", (7, 8, 9))
def test_rule_accepts_top_alignments(alignment):
    assert _load(rule=RULE, alignment=alignment).rule is not None


def test_rule_requires_dynamic_and_no_cue_effect():
    with pytest.raises(SubtitleStyleConfigError, match="dynamic=true"):
        _load(rule=RULE, dynamic=False)
    with pytest.raises(SubtitleStyleConfigError, match="cue_effect"):
        _load(rule=RULE, cue_effect="gravity_drop")


@pytest.mark.parametrize(
    ("missing", "detail"),
    (
        (("margin_l",), "falta margin_l."),
        (("margin_r",), "falta margin_r."),
        (("margin_l", "margin_r"), "falta margin_l y margin_r."),
    ),
)
def test_rule_requires_both_side_margins(missing, detail):
    # J3b: no margin of 20 px written in the code; the rule uses the profile's.
    with pytest.raises(SubtitleStyleConfigError) as captured:
        _load(rule=RULE, **{field: None for field in missing})
    assert "render_style.rule requiere los márgenes laterales" in str(captured.value)
    assert str(captured.value).endswith(detail)
    assert "«margin_l» y «margin_r»" in captured.value.recommended_action


def test_a_bad_value_in_a_profile_is_a_config_error(tmp_path):
    directory = tmp_path / "studio" / "vertical" / "test_family" / "subtitulos"
    directory.mkdir(parents=True)
    path = directory / "dummy_profile.json"
    path.write_text(
        json.dumps({
            "component": "studio",
            "format": "vertical",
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
            "render_style": _style(shadow_blur=-2),
        }),
        encoding="utf-8",
    )
    resolver = SubtitleProfileResolver(tmp_path)
    key = SubtitleProfileKey("studio", "vertical", "dummy_profile", "test_family")
    for call in (
        lambda: resolver.load(key),
        lambda: resolver.discover_profiles_for_family("studio", "vertical", "test_family"),
    ):
        with pytest.raises(OperationalError) as captured:
            call()
        context = captured.value.context
        assert context.family == "CONFIG"
        assert "render_style.shadow_blur debe ser un número mayor que 0" in context.user_message
        assert "shadow_blur" in context.recommended_action
        assert context.resource == str(path)
        assert isinstance(captured.value.__cause__, SubtitleStyleConfigError)


# --- scaling --------------------------------------------------------------

def test_scaling_uses_vertical_units_for_blur_thickness_and_gap():
    style = _load(shadow_blur=1.5, rule=RULE)
    scaled = AssVisualScaleNormalizer().normalize(style, 1080, 1920)
    assert scaled.shadow_blur == 10.0
    assert scaled.rule == SubtitleRuleConfig(
        width=144.0, thickness=4.0, gap=24.0, colour="&H00FFFFFF"
    )
    horizontal = AssVisualScaleNormalizer().normalize(style, 1920, 1080)
    assert horizontal.shadow_blur == 5.62
    assert horizontal.rule.width == 256.0
    assert horizontal.rule.thickness == 2.25


def test_scaling_keeps_absent_decorations_absent():
    scaled = AssVisualScaleNormalizer().normalize(_load(), 1080, 1920)
    assert scaled.shadow_blur is None
    assert scaled.rule is None


# --- ASS ------------------------------------------------------------------

def test_without_the_keys_the_document_does_not_change():
    plain = _load()
    for word_effect in (None, "highlight_in_sentence", "active_pill", "alpha_fade"):
        extra = {"word_effect": word_effect} if word_effect else {}
        if word_effect == "active_pill":
            extra["pill_colour"] = "&H00000000"
        style = _load(**extra)
        with_none = replace(style, shadow_blur=None, rule=None)
        assert _document(style) == _document(with_none)
    assert ",2,3,8," in _style_line(_document(plain))


def test_soft_shadow_moves_the_shadow_to_a_blurred_copy_under_the_text():
    document = _document(_load(shadow_blur=1.5), cues=((0, 1000, "uno"), (1000, 2000, "dos")))
    assert ",2,0,8," in _style_line(document)
    assert _events(document) == [
        "Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,"
        "{\\1a&HFE&\\2a&HFF&\\3a&HFF&\\shad3\\blur1.5}uno",
        "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,"
        "{\\1a&HFE&\\2a&HFF&\\3a&HFF&\\shad3\\blur1.5}dos",
        "Dialogue: 1,0:00:00.00,0:00:01.00,Default,,0,0,0,,uno",
        "Dialogue: 1,0:00:01.00,0:00:02.00,Default,,0,0,0,,dos",
    ]


def test_soft_shadow_copies_every_word_interval_of_a_word_effect():
    style = _load(shadow_blur=1.0, word_effect="highlight_in_sentence")
    events = _events(_document(style))
    plain = _events(_document(replace(style, shadow_blur=None)))
    assert len(events) == 2 * len(plain) == 4
    for copy, original in zip(events[:2], plain):
        assert copy.startswith(original.split(",,", 1)[0])
        assert copy.endswith(original.rsplit(",,", 1)[1])
        assert "{\\1a&HFE&\\2a&HFF&\\3a&HFF&\\shad3\\blur1}" in copy
    for text, original in zip(events[2:], plain):
        assert text == original.replace("Dialogue: 0,", "Dialogue: 1,", 1)


def test_soft_shadow_hides_the_alpha_the_dialogue_sets_itself():
    style = _load(shadow_blur=1.0, word_effect="alpha_fade")
    events = _events(_document(style))
    copies = events[: len(events) // 2]
    assert any("\\1a&H00&" in event for event in events[len(events) // 2:])
    for copy in copies:
        assert "\\1a&H00&" not in copy
        assert "\\1a&HFF&" not in copy
        assert "\\1a&HFE&" in copy


def test_soft_shadow_keeps_the_layer_order_of_drawings():
    style = _load(
        shadow_blur=1.0, word_effect="active_pill", pill_colour="&H00000000"
    )
    plain = _events(_document(replace(style, shadow_blur=None)))
    events = _events(_document(style))
    plain_layers = sorted({event.split(",", 1)[0] for event in plain})
    assert plain_layers == ["Dialogue: 0", "Dialogue: 1"]
    layers = [int(event.split(",", 1)[0].removeprefix("Dialogue: ")) for event in events]
    half = len(events) // 2
    assert sorted(set(layers[:half])) == [0, 1]
    assert sorted(set(layers[half:])) == [2, 3]


@pytest.mark.parametrize(
    ("alignment", "left", "right"),
    ((7, 20, 164), (8, 468, 612), (9, 916, 1060)),
)
def test_rule_draws_one_rectangle_per_line_above_the_text(alignment, left, right):
    style = AssVisualScaleNormalizer().normalize(
        _load(rule=RULE, alignment=alignment, margin_v=150), 1080, 1920
    )
    style = replace(style, margin_l=20, margin_r=20)
    events = _events(_document(style, cues=((0, 1000, "uno"), (1500, 2500, "dos"), (3000, 3000, "x"))))
    rules = [event for event in events if "\\p1" in event]
    assert rules == [
        f"Dialogue: 0,{start},{end},Default,,0,0,0,,"
        "{\\an7\\pos(0,0)\\bord0\\1c&HFFFFFF&\\1a&H00&\\p1}"
        f"m {left} 972 l {right} 972 l {right} 976 l {left} 976"
        for start, end in (("0:00:00.00", "0:00:01.00"), ("0:00:01.50", "0:00:02.50"))
    ]


@pytest.mark.parametrize(
    ("alignment", "left", "right"),
    # Centred, it sits between the margins, as libass centres the text
    # there: (100 + 1080 - 200 - 144) / 2 = 418.
    ((7, 100, 244), (8, 418, 562), (9, 736, 880)),
)
def test_rule_follows_its_own_side_margin(alignment, left, right):
    style = AssVisualScaleNormalizer().normalize(
        _load(rule=RULE, alignment=alignment, margin_v=150), 1080, 1920
    )
    style = replace(style, margin_l=100, margin_r=200)
    (rule,) = [event for event in _events(_document(style)) if "\\p1" in event]
    assert rule.endswith(f"m {left} 972 l {right} 972 l {right} 976 l {left} 976")


def test_rule_uses_the_colour_and_alpha_of_its_config():
    style = _load(rule={**RULE, "colour": "&H40332211"})
    rule = next(event for event in _events(_document(style)) if "\\p1" in event)
    assert "\\1c&H332211&\\1a&H40&\\p1" in rule


def test_rule_and_soft_shadow_together_give_the_rule_its_shadow_too():
    style = _load(rule=RULE, shadow_blur=1.0)
    events = _events(_document(style))
    assert len(events) == 4
    copies, texts = events[:2], events[2:]
    assert all(event.startswith("Dialogue: 0,") for event in copies)
    assert all(event.startswith("Dialogue: 1,") for event in texts)
    rule_copy = next(event for event in copies if "\\p1" in event)
    assert "{\\an7\\pos(0,0)\\bord0\\1c&HFFFFFF&\\1a&HFE&\\p1}" in rule_copy
