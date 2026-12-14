"""«Primado Negativo | Sin interfaz», the STUDIO vertical style of PN2.

For full-screen videos (no frame): Gotham Narrow Bold in CAPITALS (with its
accents and with ¿? ¡! …), without commas or full stops, white with a very
soft black shadow, no border or box, centred, without effects. SOLO VIDEO
groups 1-3 words as the voice goes (three_two_words, 12 letters). The first line always
has its centre at ~1489 px of 1920 (~77.5 %) and its capitals ~40 px high;
a group wider than the margins wraps to two lines of the same size, the
second one below. Every value comes from the profile's config.
"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.managers.font_manager import FontManager
from app.modules.studio.execution_coordinator import StudioExecutionCoordinator
from app.modules.studio.render_service import StudioRenderService
from app.modules.studio.word_times import StudioWordTimes
from app.modules.subtitles.pipeline.cue_transformer import SubtitleCueTransformer
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.modules.video.subtitles.ass_subtitle_builder import SubtitleRenderBackend
from app.modules.video.subtitles.ass_visual_scale import AssVisualScaleNormalizer
from app.modules.video.subtitles.subtitle_render_preparation import (
    SubtitleRenderPreparation,
)
from app.shared.operational_error import OperationalError
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

KEY = SubtitleProfileKey(
    component="studio",
    format="vertical",
    family="primado_negativo",
    profile_id="primado_negativo_sin_interfaz",
)
PROFILE_PATH = Path(
    "config/profiles/studio/vertical/primado_negativo/subtitulos/"
    "primado_negativo_sin_interfaz.json"
)
CON_INTERFAZ_PATH = Path(
    "config/profiles/studio/vertical/primado_negativo/subtitulos/"
    "primado_negativo_con_interfaz.json"
)
WIDTH, HEIGHT = 1080, 1920
PHRASE = "¿Qué viste, Ángela? ¡Mira esto! Era… algo único, sí."
GROUPING_KEYS = (
    "mode",
    "min_duration",
    "max_duration",
    "significant_gap_threshold",
)


def _profile():
    return SubtitleProfileResolver().load(KEY)


def _style():
    return SubtitleConfigLoader().load_render_style(_profile().render_style)


def _timing(text, start=0.0, step=0.4):
    words = tuple(
        WordTiming(
            text=word,
            start=round(start + index * step, 3),
            end=round(start + index * step + step - 0.05, 3),
            source="whisper",
        )
        for index, word in enumerate(text.split())
    )
    return SubtitleTiming(
        source="whisper",
        segments=(SpeechSegment(start=words[0].start, end=words[-1].end, words=words),),
        duration=words[-1].end,
        reliability="secondary",
    )


def _cue_texts(srt):
    return [block.splitlines()[2] for block in srt.strip().split("\n\n")]


def test_it_is_in_its_family_with_its_menu_name():
    profiles = SubtitleProfileResolver().discover_profiles_for_family(
        "studio", "vertical", "primado_negativo"
    )
    assert [profile.display_name for profile in profiles] == [
        "Primado Negativo | Con interfaz",
        "Primado Negativo | Sin interfaz",
    ]
    assert profiles[1].key == KEY
    assert SubtitleProfileResolver().resolve(KEY) == PROFILE_PATH


def test_its_look_comes_from_its_config():
    profile = _profile()
    style = _style()
    assert FontManager().declaration(style.font).name == "Gotham Narrow Bold"
    # The font is already the bold one: libass would make it thicker.
    assert style.bold is False
    assert style.primary_colour == "&H00FFFFFF"
    # No border or box; a black shadow, mostly transparent and blurred.
    assert (style.border_style, style.outline, style.shadow) == (1, 0, 1)
    assert style.back_colour == "&HB0000000"
    assert style.shadow_blur == 2.0
    assert style.rule is None
    assert style.alignment == 8
    assert style.dynamic is True
    assert style.cue_effect is None and style.word_effect is None
    assert style.shrink_to_fit is None
    assert not StudioWordTimes.lights_up_words(profile)
    assert profile.cue_policy["text_case"] == "uppercase"


def test_it_groups_the_words_as_con_interfaz_in_shorter_groups():
    con_interfaz = json.loads(CON_INTERFAZ_PATH.read_text(encoding="utf-8"))
    cue_policy = _profile().cue_policy
    assert cue_policy["mode"] == "three_two_words"
    # 12 letters (16 in «Con interfaz»): groups of 1-3 words as the voice goes.
    assert cue_policy["max_chars_per_line"] == 12
    assert {key: cue_policy[key] for key in GROUPING_KEYS} == {
        key: con_interfaz["cue_policy"][key] for key in GROUPING_KEYS
    }
    assert "fixed_chunk_size" not in cue_policy


def test_in_1080x1920_its_size_place_and_shadow():
    style = AssVisualScaleNormalizer().normalize(_style(), WIDTH, HEIGHT)
    assert style.font_size == 67
    assert (style.scale_x, style.scale_y) == (105.0, 105.0)
    assert style.margin_v == 1453
    assert style.shadow == 7
    assert WIDTH - style.margin_l - style.margin_r == 996


@pytest.mark.parametrize(
    ("section", "key"),
    (
        ("render_style", "font"),
        ("render_style", "font_size"),
        ("render_style", "primary_colour"),
        ("render_style", "back_colour"),
        ("render_style", "shadow"),
        ("render_style", "alignment"),
        ("render_style", "margin_v"),
        ("cue_policy", "mode"),
    ),
)
def test_a_missing_key_stops_with_a_spanish_error_naming_the_file(
    tmp_path, section, key
):
    data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    del data[section][key]
    root = tmp_path / "profiles"
    path = root / KEY.relative_path
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        SubtitleProfileResolver(profiles_root=root).load(KEY)

    context = caught.value.context
    assert context.family == "VALIDATION"
    assert context.user_message == "El perfil de subtítulos no cumple su contrato."
    assert context.resource == str(path)
    assert str(caught.value.__cause__) == (
        f"Falta la configuración obligatoria: {section}.{key}."
    )


def test_a_missing_menu_name_stops_with_a_spanish_error(tmp_path):
    data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    del data["display_name"]
    root = tmp_path / "profiles"
    path = root / KEY.relative_path
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        SubtitleProfileResolver(profiles_root=root).load(KEY)

    assert caught.value.context.user_message == (
        "El perfil de subtítulos no declara display_name válido."
    )


def test_solo_video_capitals_with_accents_and_signs_without_commas_or_stops():
    source = "1\n00:00:00,000 --> 00:00:05,000\n" + PHRASE + "\n"

    cues = _cue_texts(
        SubtitleCueTransformer(_profile(), 30).transform(source, timing=_timing(PHRASE))
    )

    text = " ".join(cues)
    assert text == "¿QUÉ VISTE ÁNGELA? ¡MIRA ESTO! ERA… ALGO ÚNICO SÍ"
    assert "," not in text and "." not in text
    assert all(1 <= len(cue.split()) <= 3 for cue in cues)


def test_srt_video_paints_the_srt_as_it_is_in_capitals(tmp_path):
    base = tmp_path / "subtitles" / "base.srt"
    base.parent.mkdir()
    base.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\n¿Qué viste, Ángela?\n", encoding="utf-8"
    )

    painted = StudioExecutionCoordinator.persist_render_subtitle(
        base_subtitle_path=base,
        output_path=tmp_path / "video" / "base.mp4",
        subtitle_profile=_profile(),
        render_fps=30,
        original=True,
    )

    # AGENTS.md §8: the SRT as it is, only with the case of the profile.
    assert painted.read_text(encoding="utf-8") == (
        "1\n00:00:00,000 --> 00:00:01,000\n¿QUÉ VISTE, ÁNGELA?\n"
    )


def test_each_srt_line_is_one_plain_dialogue(tmp_path):
    subtitle = tmp_path / "captions.srt"
    subtitle.write_text(
        "1\n00:00:00,000 --> 00:00:00,900\n¿QUÉ VISTE?\n", encoding="utf-8"
    )
    profile = _profile()
    prepared = SubtitleRenderPreparation().prepare(
        subtitle_path=subtitle,
        render_style=_style(),
        width=WIDTH,
        height=HEIGHT,
        style_source=profile.render_style,
        cue_policy=profile.cue_policy,
    )
    try:
        document = prepared.path.read_text(encoding="utf-8")
    finally:
        prepared.cleanup()

    assert prepared.backend is SubtitleRenderBackend.DYNAMIC
    dialogues = [
        line for line in document.splitlines() if line.startswith("Dialogue: ")
    ]
    # The blurred shadow is its own layer under the plain text; no layer is
    # animated: it appears and goes with its group.
    shadow, text = dialogues
    assert shadow.endswith("\\shad7\\blur13.33}¿QUÉ VISTE?")
    assert text.endswith(",,¿QUÉ VISTE?")
    for tag in ("\\t(", "\\fad", "\\move", "\\k"):
        assert all(tag not in line for line in dialogues)


def _gotham_file():
    declaration = FontManager().declaration("gotham narrow bold")
    return FontManager.FONTS_DIR / declaration.file


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or not _gotham_file().is_file(),
    reason="Hacen falta FFmpeg y Gotham Narrow Bold (fuera de Git) para pintar.",
)
class TestRealPainting:
    """Painted by FFmpeg/libass as STUDIO paints it (``ass`` filter)."""

    @staticmethod
    def _frame(tmp_path, text, background):
        subtitle = tmp_path / "captions.srt"
        subtitle.write_text(
            f"1\n00:00:00,000 --> 00:00:01,000\n{text}\n", encoding="utf-8"
        )
        profile = _profile()
        prepared = SubtitleRenderPreparation().prepare(
            subtitle_path=subtitle,
            render_style=_style(),
            width=WIDTH,
            height=HEIGHT,
            style_source=profile.render_style,
            cue_policy=profile.cue_policy,
        )
        frame = tmp_path / "frame.png"
        escape = StudioRenderService._escape_filter_path
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={background}:s={WIDTH}x{HEIGHT}:d=1",
                    "-vf",
                    f"ass='{escape(prepared.path)}':"
                    f"fontsdir='{escape(StudioRenderService.FONTS_DIRECTORY)}'",
                    "-ss",
                    "0.5",
                    "-frames:v",
                    "1",
                    str(frame),
                ],
                check=True,
            )
        finally:
            prepared.cleanup()
        return np.asarray(Image.open(frame).convert("L")).astype(int)

    def _painted_lines(self, tmp_path, text):
        ink = self._frame(tmp_path, text, "black") > 200
        rows = np.flatnonzero(ink.any(axis=1))
        lines = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
        result = []
        for line in lines:
            columns = np.flatnonzero(ink[line[0] : line[-1] + 1].any(axis=0))
            result.append(
                (int(line[0]), int(line[-1]), int(columns[0]), int(columns[-1]))
            )
        return result

    def test_the_first_line_is_centred_at_1489_with_capitals_of_40_px(self, tmp_path):
        [(top, bottom, left, right)] = self._painted_lines(tmp_path, "HHHH")
        assert abs((top + bottom) / 2 - 1489) <= 4
        assert abs((bottom - top + 1) - 40) <= 2
        assert abs((left + right) / 2 - WIDTH / 2) <= 2

    def test_a_long_group_wraps_to_two_lines_of_the_same_size(self, tmp_path):
        [first] = self._painted_lines(tmp_path, "HHHH")
        wrapped = self._painted_lines(tmp_path, " ".join(["HHHHH"] * 5))
        assert len(wrapped) == 2
        (top, bottom, _, _), (second_top, second_bottom, left, right) = wrapped
        assert (top, bottom) == first[:2]
        assert second_bottom - second_top == bottom - top
        assert second_top > bottom
        assert left >= 42 and right <= WIDTH - 42

    def test_the_shadow_is_very_soft(self, tmp_path):
        # On a light grey (224) the shadow darkens a little, never to black.
        light = self._frame(tmp_path, "HHHH", "0xE0E0E0")
        shaded = light[light < 224]
        assert shaded.size > 0
        assert shaded.min() >= 160


# PN3: the second voice, marked by hand in the SRT that SRT + VIDEO paints.

CON_INTERFAZ_KEY = SubtitleProfileKey(
    component="studio",
    format="vertical",
    family="primado_negativo",
    profile_id="primado_negativo_con_interfaz",
)
SECOND_VOICE_SRT = (
    "1\n00:00:00,000 --> 00:00:01,000\nJohn Wick.\n\n"
    "2\n00:00:01,000 --> 00:00:02,000\n*¿El hombre del saco?\n\n"
    "3\n00:00:02,000 --> 00:00:03,000\n* Era... quien enviabas.\n"
)


def _painted_dialogues(tmp_path, key, srt=SECOND_VOICE_SRT, render_style=None):
    """The text dialogues of the ASS that SRT + VIDEO paints with ``key``."""
    profile = SubtitleProfileResolver().load(key)
    base = tmp_path / "subtitles" / "base.srt"
    base.parent.mkdir(exist_ok=True)
    base.write_text(srt, encoding="utf-8")
    painted = StudioExecutionCoordinator.persist_render_subtitle(
        base_subtitle_path=base,
        output_path=tmp_path / "video" / "base.mp4",
        subtitle_profile=profile,
        render_fps=30,
        original=True,
    )
    render_style = render_style or profile.render_style
    prepared = SubtitleRenderPreparation().prepare(
        subtitle_path=painted,
        render_style=SubtitleConfigLoader().load_render_style(render_style),
        width=WIDTH,
        height=HEIGHT,
        style_source=render_style,
        cue_policy=profile.cue_policy,
    )
    try:
        document = prepared.path.read_text(encoding="utf-8")
    finally:
        prepared.cleanup()
    dialogues = [
        line for line in document.splitlines() if line.startswith("Dialogue: ")
    ]
    if "shadow_blur" in render_style:
        # The blurred shadow copies come first; the texts, after them.
        dialogues = dialogues[len(dialogues) // 2 :]
    return dialogues


@pytest.mark.parametrize("key", (KEY, CON_INTERFAZ_KEY))
def test_both_styles_declare_the_second_voice_in_their_config(key):
    profile = SubtitleProfileResolver().load(key)
    second_voice = (
        SubtitleConfigLoader().load_render_style(profile.render_style).second_voice
    )
    # #F0C50F in ASS (&HAABBGGRR).
    assert second_voice.primary_colour == "&H000FC5F0"
    assert second_voice.marker == "*"


@pytest.mark.parametrize(
    ("key", "texts"),
    (
        (KEY, ("JOHN WICK.", "¿EL HOMBRE DEL SACO?", "ERA... QUIEN ENVIABAS.")),
        (
            CON_INTERFAZ_KEY,
            ("John Wick.", "¿El hombre del saco?", "Era... quien enviabas."),
        ),
    ),
)
def test_a_marked_line_is_yellow_without_the_marker(tmp_path, key, texts):
    first, second, third = _painted_dialogues(tmp_path, key)

    # Without the marker: white, as the style; with it (with or without a
    # space after it): yellow and without the marker, in capitals in «Sin
    # interfaz». The words and times do not change.
    assert first.endswith(",," + texts[0])
    assert "\\1c" not in first
    assert second.endswith(",,{\\1c&H0FC5F0&\\1a&H00&}" + texts[1])
    assert third.endswith(",,{\\1c&H0FC5F0&\\1a&H00&}" + texts[2])
    assert "*" not in second + third
    assert ",0:00:01.00,0:00:02.00," in second


def test_the_shadow_of_a_marked_line_stays_black_and_hidden(tmp_path):
    profile = _profile()
    base = tmp_path / "captions.srt"
    base.write_text("1\n00:00:00,000 --> 00:00:01,000\n*HOLA\n", encoding="utf-8")
    prepared = SubtitleRenderPreparation().prepare(
        subtitle_path=base,
        render_style=_style(),
        width=WIDTH,
        height=HEIGHT,
        style_source=profile.render_style,
        cue_policy=profile.cue_policy,
    )
    try:
        document = prepared.path.read_text(encoding="utf-8")
    finally:
        prepared.cleanup()
    shadow, text = [
        line for line in document.splitlines() if line.startswith("Dialogue: ")
    ]
    # The copy keeps its fill hidden: only the black shadow (BackColour).
    assert shadow.endswith("{\\1c&H0FC5F0&\\1a&HFE&}HOLA")
    assert text.endswith("{\\1c&H0FC5F0&\\1a&H00&}HOLA")


def test_a_style_without_second_voice_paints_the_marker_as_it_is(tmp_path):
    render_style = dict(_profile().render_style)
    del render_style["second_voice"]

    dialogues = _painted_dialogues(tmp_path, KEY, render_style=render_style)

    # The SRT as it is (AGENTS.md §8): the marker is one more character.
    assert dialogues[1].endswith(",,*¿EL HOMBRE DEL SACO?")
    assert dialogues[2].endswith(",,* ERA... QUIEN ENVIABAS.")
    assert all("\\1c" not in dialogue for dialogue in dialogues)


@pytest.mark.parametrize("field", ("marker", "primary_colour"))
def test_a_second_voice_without_marker_or_colour_stops_in_spanish(tmp_path, field):
    data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    del data["render_style"]["second_voice"][field]
    root = tmp_path / "profiles"
    path = root / KEY.relative_path
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        SubtitleProfileResolver(profiles_root=root).load(KEY)

    message = str(caught.value.__cause__) + caught.value.context.user_message
    assert "render_style.second_voice debe declarar exactamente" in message
    assert f"faltan {field}" in message


def test_solo_video_has_no_marker_and_paints_all_white():
    cues = _cue_texts(
        SubtitleCueTransformer(_profile(), 30).transform(
            "1\n00:00:00,000 --> 00:00:03,000\nEra... algo.\n",
            timing=_timing("Era... algo."),
        )
    )

    # B: «...» is kept as «…» is (here as it is), not taken as full stops.
    assert cues == ["ERA...", "ALGO"]
