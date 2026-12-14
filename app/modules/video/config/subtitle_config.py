from dataclasses import dataclass


@dataclass(frozen=True)
class CueEffectConfig:

    name: str
    parameters: dict[str, object]


@dataclass(frozen=True)
class WordEffectConfig:

    name: str
    parameters: dict[str, object]


@dataclass(frozen=True)
class SubtitleRuleConfig:
    """A thin line drawn above each subtitle line (render_style.rule).

    width is horizontal; thickness and gap (space between the line and the
    top of the text) are vertical. colour is an ASS &HAABBGGRR colour.
    """

    width: float
    thickness: float
    gap: float
    colour: str


@dataclass(frozen=True)
class SubtitleSecondVoiceConfig:
    """The second voice of a dialogue (render_style.second_voice, PN3).

    A subtitle whose text starts with marker is painted in primary_colour
    (an ASS &HAABBGGRR colour) and without the marker.
    """

    marker: str
    primary_colour: str


@dataclass(frozen=True)
class SubtitleKeepOutArea:
    """A part of the video the subtitle must not touch (shrink_to_fit).

    left, top, right and bottom are fractions of the video's width and
    height, from its top left corner: 0 is one edge and 1 the other.
    """

    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class SubtitleShrinkToFitConfig:
    """Make a line smaller when it does not fit (render_style.shrink_to_fit).

    A line fits when, wrapped between the side margins, it takes at most
    max_lines lines, stays inside the video and touches none of the
    keep_out areas. If it does not fit, its font size goes down, at most to
    min_font_size (in the same units as font_size).
    """

    min_font_size: float
    max_lines: int
    keep_out: tuple[SubtitleKeepOutArea, ...]


@dataclass(frozen=True)
class SubtitleConfig:

    font: str

    font_size: int

    bold: bool

    primary_colour: str

    outline_colour: str

    back_colour: str

    border_style: int

    outline: int

    shadow: int

    alignment: int

    margin_v: int

    offset: float

    italic: bool | None = None

    underline: bool | None = None

    strikeout: bool | None = None

    secondary_colour: str | None = None

    margin_l: int | None = None

    margin_r: int | None = None

    scale_x: float | None = None

    scale_y: float | None = None

    spacing: float | None = None

    dynamic: bool = False

    cue_effect: CueEffectConfig | None = None

    word_effect: WordEffectConfig | None = None

    scroll_duration_ms: int | None = None

    # Soft shadow: the shadow is drawn blurred by this amount, in its own
    # layer under the text, so the text itself stays sharp.
    shadow_blur: float | None = None

    rule: SubtitleRuleConfig | None = None

    shrink_to_fit: SubtitleShrinkToFitConfig | None = None

    second_voice: SubtitleSecondVoiceConfig | None = None
