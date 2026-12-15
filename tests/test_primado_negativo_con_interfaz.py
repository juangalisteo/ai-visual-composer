"""«Primado Negativo | Con interfaz», the STUDIO vertical style of PN1.

The subtitle goes in the black band under the clip of the film-strip frame:
Gotham Narrow Bold, white, no border, box or shadow, the text as it comes,
centred, without effects. SOLO VIDEO groups the words in cues of 2-3 words
with the grouping of «Modo Conciencia | Podcast»; SRT + VIDEO paints each SRT
line whole. The first line always has
its centre at ~1368 px of 1920 (~71 %) and its capital letters ~45 px high;
a phrase wider than the profile's margins wraps to two lines of the same
size, the second one below. Every value comes from the profile's config.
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
from app.modules.subtitles.modes.three_two_words import ThreeTwoWordsModel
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
    profile_id="primado_negativo_con_interfaz",
)
PROFILE_PATH = Path(
    "config/profiles/studio/vertical/primado_negativo/subtitulos/"
    "primado_negativo_con_interfaz.json"
)
WIDTH, HEIGHT = 1080, 1920
SHORT = "Esto es Primado Negativo."
LONG = "Esto es Primado Negativo, y esta frase es demasiado larga para una línea."
PHRASE = (
    "Dame un minuto y soy bueno, dame una hora y no hay quien me pare, "
    "dame seis meses y soy invencible."
)
PODCAST_PATH = Path(
    "config/profiles/studio/vertical/design/subtitulos/modo_conciencia_podcast.json"
)
GROUPING_KEYS = (
    "mode",
    "max_chars_per_line",
    "min_duration",
    "max_duration",
    "significant_gap_threshold",
)


def _profile():
    return SubtitleProfileResolver().load(KEY)


def _style_in_pixels():
    style = SubtitleConfigLoader().load_render_style(_profile().render_style)
    return AssVisualScaleNormalizer().normalize(style, WIDTH, HEIGHT)


def _srt(*texts):
    return "\n".join(
        f"{index}\n00:00:0{index - 1},000 --> 00:00:0{index - 1},900\n{text}\n"
        for index, text in enumerate(texts, start=1)
    )


def test_it_is_the_first_style_of_its_family_with_its_menu_name():
    profiles = SubtitleProfileResolver().discover_profiles_for_family(
        "studio", "vertical", "primado_negativo"
    )
    assert [profile.display_name for profile in profiles] == [
        "Primado Negativo | Con interfaz",
        "Primado Negativo | Sin interfaz",
    ]
    assert profiles[0].key == KEY
    assert SubtitleProfileResolver().resolve(KEY) == PROFILE_PATH


def test_its_look_comes_from_its_config():
    profile = _profile()
    style = SubtitleConfigLoader().load_render_style(profile.render_style)
    assert FontManager().declaration(style.font).name == "Gotham Narrow Bold"
    # The font is already the bold one: libass would make it thicker.
    assert style.bold is False
    assert style.primary_colour == "&H00FFFFFF"
    assert (style.border_style, style.outline, style.shadow) == (1, 0, 0)
    assert style.shadow_blur is None and style.rule is None
    # Top centre: the first line hangs from margin_v whatever the lines.
    assert style.alignment == 8
    assert style.dynamic is True
    assert style.cue_effect is None and style.word_effect is None
    # Never smaller: a long phrase wraps with the same size.
    assert style.shrink_to_fit is None
    assert not StudioWordTimes.lights_up_words(profile)
    assert profile.cue_policy["text_case"] == "original"
    assert profile.cue_policy["mode"] == "three_two_words"


def test_it_groups_the_words_as_the_podcast_style():
    podcast = json.loads(PODCAST_PATH.read_text(encoding="utf-8"))["cue_policy"]
    cue_policy = _profile().cue_policy
    assert {key: cue_policy[key] for key in GROUPING_KEYS} == {
        key: podcast[key] for key in GROUPING_KEYS
    }
    assert "fixed_chunk_size" not in cue_policy
    # The text as it comes: unlike the podcast style, it keeps its commas.
    assert cue_policy["punctuation"]["remove_commas"] is False
    assert cue_policy["punctuation"]["remove_periods"] is False


def test_in_1080x1920_the_first_line_hangs_at_its_place_within_996_px():
    style = _style_in_pixels()
    # em 64 px: the ASS size (usWinAscent + usWinDescent) is 73 px at 105 %.
    assert style.font_size == 73
    assert (style.scale_x, style.scale_y) == (105.0, 105.0)
    assert style.margin_v == 1327
    assert WIDTH - style.margin_l - style.margin_r == 996


@pytest.mark.parametrize(
    ("section", "key"),
    (
        ("render_style", "font"),
        ("render_style", "font_size"),
        ("render_style", "primary_colour"),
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
    assert context.recommended_action == (
        "Corrija cue_policy y render_style del perfil indicado."
    )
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
    assert caught.value.context.resource == str(path)


def test_srt_video_paints_the_text_as_it_comes(tmp_path):
    base = tmp_path / "subtitles" / "base.srt"
    base.parent.mkdir()
    base.write_bytes(_srt(SHORT, "y otra frase en minúsculas").encode("utf-8"))

    painted = StudioExecutionCoordinator.persist_render_subtitle(
        base_subtitle_path=base,
        output_path=tmp_path / "video" / "base.mp4",
        subtitle_profile=_profile(),
        render_fps=30,
        original=True,
    )

    assert painted.read_bytes() == base.read_bytes()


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


@pytest.mark.parametrize("key", GROUPING_KEYS[1:])
def test_grouping_without_a_value_stops_with_a_spanish_error(key):
    cue_policy = dict(_profile().cue_policy)
    del cue_policy[key]

    with pytest.raises(ValueError) as caught:
        ThreeTwoWordsModel(cue_policy)

    assert str(caught.value) == (
        f"Falta la configuración obligatoria: cue_policy.{key}."
    )


def test_solo_video_groups_the_phrase_in_2_or_3_words_as_it_comes():
    timing = _timing(PHRASE)
    source = "1\n00:00:00,000 --> 00:00:07,000\n" + PHRASE + "\n"

    cues = _cue_texts(
        SubtitleCueTransformer(_profile(), 30).transform(source, timing=timing)
    )

    # A comma or a full stop closes the group. SUB-T: a short word («me»,
    # «y») never stays alone, so its group may pass 16 letters by the extra
    # characters of config/three_two_words.json. SUB-T2: 3 words at most.
    assert cues == [
        "Dame un minuto",
        "y soy bueno,",
        "dame una hora",
        "y no",
        "hay quien",
        "me pare,",
        "dame seis meses",
        "y soy invencible.",
    ]
    assert " ".join(cues) == PHRASE


def test_solo_video_cues_follow_the_voice():
    timing = _timing(SHORT)
    source = "1\n00:00:00,000 --> 00:00:05,000\n" + SHORT + "\n"

    blocks = (
        SubtitleCueTransformer(_profile(), 30)
        .transform(source, timing=timing)
        .strip()
        .split("\n\n")
    )

    # Each cue lasts from its first word to its last one.
    assert [block.splitlines()[1:] for block in blocks] == [
        ["00:00:00,000 --> 00:00:01,150", "Esto es Primado"],
        ["00:00:01,200 --> 00:00:01,550", "Negativo."],
    ]


def test_each_srt_line_is_one_plain_dialogue_with_the_profile_size(tmp_path):
    subtitle = tmp_path / "captions.srt"
    subtitle.write_text(_srt(SHORT, LONG), encoding="utf-8")
    profile = _profile()
    prepared = SubtitleRenderPreparation().prepare(
        subtitle_path=subtitle,
        render_style=SubtitleConfigLoader().load_render_style(profile.render_style),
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
    style = next(line for line in document.splitlines() if line.startswith("Style: "))
    fields = style[len("Style: ") :].split(",")
    # Without its file (as in GitHub) the catalog's fallback is written.
    assert fields[1:3] == [FontManager().resolve_name("gotham narrow bold"), "73"]
    assert fields[11:13] == ["105.0", "105.0"]
    assert fields[18:22] == ["8", "42", "42", "1327"]
    dialogues = [
        line for line in document.splitlines() if line.startswith("Dialogue: ")
    ]
    # No tags: no animation, no lit word and no smaller size for the long one.
    assert [line.split(",,", 1)[1].split(",,", 1)[1] for line in dialogues] == [
        SHORT,
        LONG,
    ]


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
    def _painted_lines(tmp_path, text):
        subtitle = tmp_path / "captions.srt"
        subtitle.write_text(
            f"1\n00:00:00,000 --> 00:00:01,000\n{text}\n", encoding="utf-8"
        )
        profile = _profile()
        prepared = SubtitleRenderPreparation().prepare(
            subtitle_path=subtitle,
            render_style=SubtitleConfigLoader().load_render_style(profile.render_style),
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
                    f"color=black:s={WIDTH}x{HEIGHT}:d=1",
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
        ink = np.asarray(Image.open(frame).convert("L")) > 128
        rows = np.flatnonzero(ink.any(axis=1))
        lines = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
        result = []
        for line in lines:
            columns = np.flatnonzero(ink[line[0] : line[-1] + 1].any(axis=0))
            result.append(
                (int(line[0]), int(line[-1]), int(columns[0]), int(columns[-1]))
            )
        return result

    def test_the_first_line_is_centred_at_1368_with_capitals_of_45_px(self, tmp_path):
        # Capitals only: from their top to the baseline.
        [(top, bottom, left, right)] = self._painted_lines(tmp_path, "HHHH")
        assert abs((top + bottom) / 2 - 1368) <= 4
        assert abs((bottom - top + 1) - 44) <= 2
        assert abs((left + right) / 2 - WIDTH / 2) <= 2

    def test_a_long_phrase_wraps_to_two_lines_of_the_same_size(self, tmp_path):
        [first] = self._painted_lines(tmp_path, "HHHH")
        words = " ".join(["HHHHH"] * 6)
        wrapped = self._painted_lines(tmp_path, words)
        assert len(wrapped) == 2
        (top, bottom, _, _), (second_top, second_bottom, left, right) = wrapped
        # The first line stays where a short one is; the second goes below.
        assert (top, bottom) == first[:2]
        # The same size (libass may round one row differently).
        assert abs((second_bottom - second_top) - (bottom - top)) <= 1
        assert second_top > bottom
        # The line spacing follows the size: 76 px from line to line.
        assert abs((second_top - top) - 76) <= 2
        assert left >= 42 and right <= WIDTH - 42
