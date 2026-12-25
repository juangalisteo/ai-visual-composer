"""render_style.shrink_to_fit: a line that does not fit is drawn smaller (J3b).

Generic capability read from the profile: validation with a CONFIG error in
Spanish, scaling to the output resolution, the size the layout picks and the
ASS it generates. The PREMIUM profiles turn it on with the safe zones of the
vertical video.
"""

import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from app.modules.subtitles.rendering.font_metrics import FontMetricsEngine
from app.modules.video.config.loaders.subtitle_loader import (
    SubtitleConfigLoader,
    SubtitleStyleConfigError,
)
from app.modules.video.config.subtitle_config import (
    SubtitleKeepOutArea,
    SubtitleShrinkToFitConfig,
)
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.modules.video.subtitles.ass_visual_scale import AssVisualScaleNormalizer
from app.modules.video.subtitles.shrink_to_fit import ShrinkToFitLayout
from app.shared.operational_error import OperationalError
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

WIDTH, HEIGHT = 1080, 1920
# The safe zones of the vertical video: 12 % top, 20 % bottom and 15 % on the
# right between 30 % and 80 % of the height.
SAFE_ZONES = [
    {"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 0.12},
    {"left": 0.0, "top": 0.8, "right": 1.0, "bottom": 1.0},
    {"left": 0.85, "top": 0.3, "right": 1.0, "bottom": 0.8},
]
SHRINK = {"min_font_size": 5, "max_lines": 2, "keep_out": SAFE_ZONES}
# 32 letters of the test font (narrow): at 100 px it reaches the right zone.
WIDE = "SUPERCALIFRAGILISTICOEXPIALIDOSO"


def _style(**overrides):
    style = {
        "font": "test_font",
        "font_size": 15,
        "bold": False,
        "primary_colour": "&H004DE1FF",
        "secondary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H60000000",
        "border_style": 1,
        "outline": 1,
        "shadow": 1,
        "alignment": 2,
        "margin_v": 90,
        "margin_l": 58,
        "margin_r": 58,
        "offset": 0.0,
        "dynamic": True,
    }
    style.update(overrides)
    return {key: value for key, value in style.items() if value is not None}


def _load(**overrides):
    return SubtitleConfigLoader().load_render_style(_style(**overrides))


def _scaled(**overrides):
    return AssVisualScaleNormalizer().normalize(_load(**overrides), WIDTH, HEIGHT)


class _Fonts:
    """FontManager stand-in: a real font file of the project for every name."""

    @staticmethod
    def resolve_name(name):
        return name

    @staticmethod
    def resolve_path(_name):
        return Path("assets/fonts/Anton-Regular.ttf").resolve()


def _layout():
    return ShrinkToFitLayout(FontMetricsEngine(font_manager=_Fonts()))


def _size(text, style):
    return _layout().font_size(text, style, WIDTH, HEIGHT)


def _fits(text, style, size):
    rows = [row.split() for row in text.split("\n") if row.split()]
    return _layout()._fits(rows, style, size, WIDTH, HEIGHT)


def _document(style, cues):
    return AssSubtitleBuilder(font_manager=_Fonts())._document(
        cues, style, WIDTH, HEIGHT
    )


def _events(document):
    return [line for line in document.splitlines() if line.startswith("Dialogue:")]


# --- loader ---------------------------------------------------------------


def test_absent_key_leaves_the_capability_off():
    assert _load().shrink_to_fit is None


def test_shrink_to_fit_is_read_with_its_areas():
    shrink = _load(shrink_to_fit=SHRINK).shrink_to_fit
    assert shrink == SubtitleShrinkToFitConfig(
        min_font_size=5.0,
        max_lines=2,
        keep_out=(
            SubtitleKeepOutArea(0.0, 0.0, 1.0, 0.12),
            SubtitleKeepOutArea(0.0, 0.8, 1.0, 1.0),
            SubtitleKeepOutArea(0.85, 0.3, 1.0, 0.8),
        ),
    )
    assert _load(shrink_to_fit={**SHRINK, "keep_out": []}).shrink_to_fit.keep_out == ()
    assert (
        _load(
            shrink_to_fit={**SHRINK, "min_font_size": 14.5}
        ).shrink_to_fit.min_font_size
        == 14.5
    )


@pytest.mark.parametrize(
    ("value", "detail"),
    (
        pytest.param([], "shrink_to_fit debe ser un objeto", id="no_objeto"),
        pytest.param(
            {**SHRINK, "test_extra": 1}, "sobran test_extra", id="clave_de_mas"
        ),
        pytest.param(
            {"min_font_size": 5, "keep_out": []},
            "faltan max_lines",
            id="falta_max_lines",
        ),
        pytest.param(
            {**SHRINK, "min_font_size": 0}, "min_font_size debe ser", id="minimo_0"
        ),
        pytest.param(
            {**SHRINK, "min_font_size": -1},
            "min_font_size debe ser",
            id="minimo_negativo",
        ),
        pytest.param(
            {**SHRINK, "min_font_size": 15},
            "menor que render_style.font_size (15)",
            id="minimo_igual",
        ),
        pytest.param(
            {**SHRINK, "min_font_size": 16}, "min_font_size", id="minimo_mayor"
        ),
        pytest.param(
            {**SHRINK, "min_font_size": math.nan}, "min_font_size", id="minimo_nan"
        ),
        pytest.param(
            {**SHRINK, "min_font_size": True}, "min_font_size", id="minimo_booleano"
        ),
        pytest.param(
            {**SHRINK, "min_font_size": "5"}, "min_font_size", id="minimo_texto"
        ),
        pytest.param(
            {**SHRINK, "max_lines": 0},
            "max_lines debe ser un entero mayor o igual que 1",
            id="lineas_0",
        ),
        pytest.param({**SHRINK, "max_lines": 2.0}, "max_lines", id="lineas_decimal"),
        pytest.param({**SHRINK, "max_lines": True}, "max_lines", id="lineas_booleano"),
        pytest.param(
            {**SHRINK, "keep_out": {}},
            "keep_out debe ser una lista",
            id="zonas_no_lista",
        ),
        pytest.param(
            {**SHRINK, "keep_out": ["top"]},
            "keep_out[0] debe ser un objeto",
            id="zona_no_objeto",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [{"left": 0, "top": 0, "right": 1}]},
            "keep_out[0] debe declarar exactamente left, top, right, bottom (faltan bottom)",
            id="zona_sin_bottom",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [SAFE_ZONES[0], {**SAFE_ZONES[1], "right": 1.5}]},
            "keep_out[1].right debe ser un número entre 0 y 1",
            id="zona_fuera",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [{**SAFE_ZONES[0], "top": -0.1}]},
            "keep_out[0].top",
            id="zona_negativa",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [{**SAFE_ZONES[0], "left": True}]},
            "keep_out[0].left",
            id="zona_booleana",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [{**SAFE_ZONES[0], "left": 1.0}]},
            "«left» menor que «right»",
            id="zona_sin_ancho",
        ),
        pytest.param(
            {**SHRINK, "keep_out": [{**SAFE_ZONES[0], "bottom": 0.0}]},
            "«top» menor que «bottom»",
            id="zona_sin_alto",
        ),
    ),
)
def test_shrink_to_fit_rejects_bad_values(value, detail):
    with pytest.raises(SubtitleStyleConfigError) as captured:
        _load(shrink_to_fit=value)
    assert detail in str(captured.value)
    assert "«shrink_to_fit»" in captured.value.recommended_action


def test_shrink_to_fit_requires_dynamic_and_both_side_margins():
    with pytest.raises(SubtitleStyleConfigError, match="dynamic=true"):
        _load(shrink_to_fit=SHRINK, dynamic=False)
    for field in ("margin_l", "margin_r"):
        with pytest.raises(SubtitleStyleConfigError) as captured:
            _load(shrink_to_fit=SHRINK, **{field: None})
        assert f"shrink_to_fit requiere los márgenes laterales: falta {field}." in str(
            captured.value
        )


def test_shrink_to_fit_cannot_be_combined_with_boxes_measured_at_the_profile_size():
    with pytest.raises(SubtitleStyleConfigError, match="word_effect active_pill"):
        _load(shrink_to_fit=SHRINK, word_effect="active_pill", pill_colour="&H00000000")
    for effect in ("highlight_in_sentence", "pop_in_sentence", "alpha_fade"):
        assert _load(shrink_to_fit=SHRINK, word_effect=effect).shrink_to_fit is not None


def test_a_bad_value_in_a_profile_is_a_config_error(tmp_path):
    directory = tmp_path / "studio" / "vertical" / "test_family" / "subtitulos"
    directory.mkdir(parents=True)
    path = directory / "dummy_profile.json"
    path.write_text(
        json.dumps(
            {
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
                "render_style": _style(shrink_to_fit={**SHRINK, "max_lines": 0}),
            }
        ),
        encoding="utf-8",
    )
    resolver = SubtitleProfileResolver(tmp_path)
    key = SubtitleProfileKey("studio", "vertical", "dummy_profile", "test_family")
    with pytest.raises(OperationalError) as captured:
        resolver.load(key)
    context = captured.value.context
    assert context.family == "CONFIG"
    assert "shrink_to_fit.max_lines debe ser un entero" in context.user_message
    assert "shrink_to_fit" in context.recommended_action
    assert isinstance(captured.value.__cause__, SubtitleStyleConfigError)


# --- scaling --------------------------------------------------------------


def test_scaling_turns_the_smallest_size_into_pixels_like_font_size():
    style = _scaled(shrink_to_fit={**SHRINK, "min_font_size": 7})
    assert style.font_size == 100
    assert style.shrink_to_fit.min_font_size == round(7 * HEIGHT / 288) == 47
    assert (
        style.shrink_to_fit.keep_out
        == _load(shrink_to_fit=SHRINK).shrink_to_fit.keep_out
    )
    assert _scaled().shrink_to_fit is None


# --- layout ---------------------------------------------------------------


def test_a_line_that_fits_keeps_the_profile_size():
    style = _scaled(shrink_to_fit=SHRINK)
    assert _size("UNO DOS TRES", style) is None
    assert _size("", style) is None
    assert _size("UNO DOS TRES", _scaled()) is None


def test_a_word_too_wide_takes_the_largest_size_that_keeps_it_out_of_the_zones():
    style = _scaled(shrink_to_fit=SHRINK)
    word = WIDE
    size = _size(word, style)
    assert size is not None and size < style.font_size
    assert _fits(word, style, size)
    assert not _fits(word, style, size + 1)
    # Without the right-hand zone the frame and the margins are all that
    # count: the same word may stay larger.
    free = replace(style, shrink_to_fit=replace(style.shrink_to_fit, keep_out=()))
    assert (_size(word, free) or free.font_size) >= size


def test_a_line_that_wraps_into_too_many_lines_gets_smaller_until_it_fits():
    style = _scaled(shrink_to_fit=SHRINK)
    text = "UNO DOS TRES CUATRO CINCO SEIS SIETE OCHO NUEVE DIEZ ONCE DOCE TRECE"
    size = _size(text, style)
    assert size is not None
    assert len(_layout()._wrapped(text.split(), style, size, WIDTH)) <= 2
    assert len(_layout()._wrapped(text.split(), style, style.font_size, WIDTH)) > 2
    # A wrapped line almost as wide as the margins also reaches the right
    # zone; without zones and with lines to spare, it fits as it is.
    more_lines = replace(
        style, shrink_to_fit=replace(style.shrink_to_fit, max_lines=9, keep_out=())
    )
    assert _size(text, more_lines) is None


def test_explicit_lines_of_the_srt_count_as_lines():
    style = _scaled(shrink_to_fit={**SHRINK, "max_lines": 1})
    assert _size("UNO DOS", style) is None
    assert _size("UNO\nDOS", style) is not None
    assert _size("UNO\n\nDOS", style) is not None


def test_text_hanging_from_the_top_is_kept_out_of_the_bottom_zone():
    style = _scaled(shrink_to_fit={**SHRINK, "max_lines": 9}, alignment=8, margin_v=200)
    text = "UNO DOS TRES CUATRO CINCO SEIS SIETE OCHO NUEVE DIEZ ONCE DOCE TRECE"
    size = _size(text, style)
    assert size is not None and _fits(text, style, size)
    lines = _layout()._wrapped(text.split(), style, size, WIDTH)
    assert style.margin_v + size * len(lines) <= 0.8 * HEIGHT


def test_a_centred_line_in_the_middle_is_measured_from_the_middle():
    style = _scaled(shrink_to_fit={**SHRINK, "max_lines": 9}, alignment=5)
    keep_middle = replace(
        style,
        shrink_to_fit=replace(
            style.shrink_to_fit,
            keep_out=(SubtitleKeepOutArea(0.0, 0.49, 1.0, 0.51),),
        ),
    )
    assert _size("UNO", keep_middle) == keep_middle.shrink_to_fit.min_font_size
    assert _size("UNO", style) is None


@pytest.mark.parametrize("alignment", (1, 3))
def test_side_aligned_lines_start_at_their_margin(alignment):
    style = _scaled(shrink_to_fit={**SHRINK, "max_lines": 9}, alignment=alignment)
    side = (0.0, 0.1) if alignment == 1 else (0.9, 1.0)
    edge = replace(
        style,
        shrink_to_fit=replace(
            style.shrink_to_fit,
            keep_out=(SubtitleKeepOutArea(side[0], 0.0, side[1], 1.0),),
        ),
    )
    # The margin is 163 px (15 % of 1080 is 162): the text starts or ends
    # past the area, so it fits.
    assert _size("UNO", edge) is None
    tight = replace(edge, margin_l=50, margin_r=50)
    assert _size("UNO", tight) == tight.shrink_to_fit.min_font_size


def test_outline_and_shadow_count_as_part_of_the_line():
    word = WIDE
    plain = _scaled(shrink_to_fit=SHRINK, outline=0, shadow=0)
    thick = _scaled(shrink_to_fit=SHRINK, outline=3, shadow=0)
    shadowed = _scaled(shrink_to_fit=SHRINK, outline=0, shadow=3)
    blurred = _scaled(shrink_to_fit=SHRINK, outline=0, shadow=1, shadow_blur=3)
    plain_size = _size(word, plain) or plain.font_size
    for style in (thick, shadowed, blurred):
        assert (_size(word, style) or style.font_size) < plain_size


def test_when_nothing_fits_the_smallest_size_is_used():
    style = _scaled(shrink_to_fit={**SHRINK, "max_lines": 1})
    text = " ".join(["PALABRA"] * 40)
    assert _size(text, style) == style.shrink_to_fit.min_font_size == 33
    same = replace(
        style, shrink_to_fit=replace(style.shrink_to_fit, min_font_size=style.font_size)
    )
    assert _size(text, same) is None


def test_a_line_outside_the_video_gets_smaller_even_without_zones():
    style = _scaled(
        shrink_to_fit={**SHRINK, "keep_out": [], "max_lines": 9}, margin_l=0, margin_r=0
    )
    word = WIDE + WIDE
    size = _size(word, style)
    assert size is not None and _fits(word, style, size)


# --- ASS ------------------------------------------------------------------


def test_without_the_key_or_when_every_line_fits_the_document_does_not_change():
    cues = ((0, 1000, "UNO DOS"), (1000, 2000, "TRES"))
    for effect in (None, "highlight_in_sentence"):
        extra = {"word_effect": effect} if effect else {}
        style = _scaled(shrink_to_fit=SHRINK, **extra)
        assert _document(style, cues) == _document(
            replace(style, shrink_to_fit=None), cues
        )


def test_only_the_line_that_does_not_fit_is_drawn_smaller():
    style = _scaled(shrink_to_fit=SHRINK, word_effect="highlight_in_sentence")
    cues = ((0, 1000, "UNO DOS"), (1000, 2000, f"{WIDE} TRES"))
    size = _size(cues[1][2], style)
    scale = size / style.font_size
    events = _events(_document(style, cues))
    plain = _events(_document(replace(style, shrink_to_fit=None), cues))
    assert len(events) == len(plain) == 4
    assert events[:2] == plain[:2]
    number = AssSubtitleBuilder._number
    tags = (
        f"{{\\fs{size}\\bord{number(round(style.outline * scale, 2))}"
        f"\\shad{number(round(style.shadow * scale, 2))}}}"
    )
    for event, original in zip(events[2:], plain[2:]):
        head, text = original.split(",0,0,0,,", 1)
        assert event == f"{head},0,0,0,,{tags}{text}"


def test_soft_shadow_keeps_its_own_offset_and_its_copy_gets_the_size():
    style = _scaled(shrink_to_fit=SHRINK, shadow_blur=1.5)
    events = _events(_document(style, ((0, 1000, WIDE),)))
    size = _size(WIDE, style)
    number = AssSubtitleBuilder._number
    bord = number(round(style.outline * size / style.font_size, 2))
    assert len(events) == 2
    copy, text = events
    assert copy.endswith(
        f"{{\\1a&HFE&\\2a&HFF&\\3a&HFF&\\shad{style.shadow}\\blur{number(style.shadow_blur)}}}"
        f"{{\\fs{size}\\bord{bord}}}{WIDE}"
    )
    assert text.endswith(f",,{{\\fs{size}\\bord{bord}}}{WIDE}")


def test_without_outline_or_shadow_only_the_size_changes():
    style = _scaled(shrink_to_fit=SHRINK, outline=0, shadow=0)
    (event,) = _events(_document(style, ((0, 1000, WIDE),)))
    size = _size(WIDE, style)
    assert event.endswith(f",,{{\\fs{size}}}{WIDE}")


def test_the_rule_is_not_made_smaller():
    rule = {"width": 51.2, "thickness": 0.6, "gap": 3.6, "colour": "&H00FFFFFF"}
    style = _scaled(shrink_to_fit=SHRINK, rule=rule, alignment=8, margin_v=198)
    events = _events(_document(style, ((0, 1000, WIDE),)))
    plain = _events(_document(replace(style, shrink_to_fit=None), ((0, 1000, WIDE),)))
    rules = [event for event in events if "\\p1" in event]
    assert rules == [event for event in plain if "\\p1" in event]
    assert all("\\fs" not in event for event in rules)


def test_an_unexpected_dialogue_is_an_error():
    with pytest.raises(ValueError, match="Diálogo ASS inesperado al encoger"):
        AssSubtitleBuilder(font_manager=_Fonts())._with_font_size(
            "texto", 50, _scaled()
        )


# --- PREMIUM profiles -----------------------------------------------------

PREMIUM = ("premium_negrita_contorno", "premium_cine_documental")
COMPONENTS = ("guion", "studio")
# The extremes of J3a: a word of 19 letters and an SRT line of 88.
LONG_WORD = "Extraordinariamente"
LONG_LINE = (
    "La conciencia se expresa a través del lenguaje simbólico, las "
    "metáforas y las parábolas."
)


def _premium_style(component, profile_id):
    resolver = SubtitleProfileResolver()
    key = SubtitleProfileKey(component, "vertical", profile_id, "premium")
    profile = resolver.load(key)
    style = SubtitleConfigLoader().load_render_style(profile.render_style)
    upper = profile.cue_policy.get("text_case") == "uppercase"
    return AssVisualScaleNormalizer().normalize(style, WIDTH, HEIGHT), upper


@pytest.mark.parametrize("component", COMPONENTS)
@pytest.mark.parametrize("profile_id", PREMIUM)
def test_premium_profiles_shrink_inside_the_safe_zones(component, profile_id):
    style, _ = _premium_style(component, profile_id)
    shrink = style.shrink_to_fit
    assert shrink is not None and shrink.max_lines == 3
    assert shrink.keep_out == tuple(SubtitleKeepOutArea(**zone) for zone in SAFE_ZONES)


@pytest.mark.parametrize("profile_id", PREMIUM)
def test_the_extremes_of_j3a_now_fit_and_ordinary_lines_keep_their_size(profile_id):
    style, upper = _premium_style("studio", profile_id)
    layout = ShrinkToFitLayout(FontMetricsEngine())

    def text(value):
        return value.upper() if upper else value

    for extreme in (LONG_LINE, LONG_WORD):
        size = layout.font_size(text(extreme), style, WIDTH, HEIGHT) or style.font_size
        rows = [text(extreme).split()]
        assert layout._fits(rows, style, size, WIDTH, HEIGHT), extreme
    assert layout.font_size(text(LONG_LINE), style, WIDTH, HEIGHT) is not None
    for ordinary in (
        "que se expresa",
        "¿Qué pasó? Pingüino",
        "a través de las parábolas.",
    ):
        assert layout.font_size(text(ordinary), style, WIDTH, HEIGHT) is None


def test_a_centred_line_sits_between_its_margins():
    # libass centres the text between margin_l and margin_r: with a wide left
    # margin the line moves right and reaches the right zone sooner.
    centred = _scaled(shrink_to_fit=SHRINK)
    shifted = replace(centred, margin_l=300, margin_r=0)
    word = WIDE[:28]
    assert _size(word, centred) is None
    assert _size(word, shifted) is not None
