from dataclasses import dataclass
from enum import Enum
import math
from pathlib import Path
import re
import tempfile

from app.managers.font_manager import FontManager
from app.modules.subtitles.effects.physics import KineticPhysicsEngine
from app.modules.subtitles.effects.typewriter import TypewriterInterpolator
from app.modules.subtitles.nlp.syllabifier import SyllabifierPolicy
from app.modules.subtitles.policies.timing import (
    approximate_word_timings,
    with_time_for_untimed_words,
)
from app.modules.subtitles.rendering.font_metrics import FontMetricsEngine
from app.modules.video.subtitles.shrink_to_fit import ShrinkToFitLayout


class SubtitleRenderBackend(str, Enum):
    STATIC = "STATIC"
    DYNAMIC = "DYNAMIC"


class SubtitleRenderBackendResolver:

    def resolve(self, render_style):
        return (
            SubtitleRenderBackend.DYNAMIC
            if render_style.dynamic
            else SubtitleRenderBackend.STATIC
        )


@dataclass(frozen=True)
class PreparedSubtitle:
    path: Path
    backend: SubtitleRenderBackend
    force_style: str | None
    temporary_path: Path | None = None

    def cleanup(self):
        if self.temporary_path is not None and self.temporary_path.exists():
            self.temporary_path.unlink()


class AssSubtitleBuilder:
    """Construye una representacion ASS temporal de cues SRT ya tratados."""

    _TIMESTAMP = re.compile(
        r"^(?P<hours>\d+):(?P<minutes>\d{2}):(?P<seconds>\d{2})[,.](?P<milliseconds>\d{3})$"
    )

    def __init__(
        self,
        font_manager=None,
        font_metrics=None,
        typewriter=None,
        physics=None,
        shrink_to_fit=None,
    ):
        self.font_manager = font_manager or FontManager()
        self.font_metrics = font_metrics or FontMetricsEngine(
            font_manager=self.font_manager,
        )
        self.shrink_to_fit = shrink_to_fit or ShrinkToFitLayout(self.font_metrics)
        self.typewriter = typewriter or TypewriterInterpolator()
        self.physics = physics or KineticPhysicsEngine()

    def build_temporary(
        self,
        subtitle_path,
        render_style,
        width,
        height,
        timing=None,
        cue_policy=None,
        preserve_cues=False,
    ):
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".ass",
            prefix="ai_visual_composer_subtitles_",
            delete=False,
            newline="\n",
        ) as stream:
            target = Path(stream.name)
        try:
            self.build(
                subtitle_path=subtitle_path,
                render_style=render_style,
                width=width,
                height=height,
                output_path=target,
                timing=timing,
                cue_policy=cue_policy,
                preserve_cues=preserve_cues,
            )
        except Exception:
            if target.exists():
                target.unlink()
            raise
        return target

    def build(
        self,
        subtitle_path,
        render_style,
        width,
        height,
        output_path,
        timing=None,
        cue_policy=None,
        preserve_cues=False,
    ):
        subtitle_path = Path(subtitle_path)
        output_path = Path(output_path)
        cues = self._read_srt(subtitle_path)
        output_path.write_text(
            self._document(
                cues,
                render_style,
                width,
                height,
                timing=timing,
                cue_policy=cue_policy,
                preserve_cues=preserve_cues,
            ),
            encoding="utf-8",
            newline="\n",
        )
        return output_path

    def _document(
        self,
        cues,
        style,
        width,
        height,
        timing=None,
        cue_policy=None,
        preserve_cues=False,
    ):
        if width <= 0 or height <= 0:
            raise ValueError("La resolución ASS debe ser positiva.")
        timing = with_time_for_untimed_words(timing)
        font = self.font_manager.resolve_name(style.font)
        secondary = style.secondary_colour or style.primary_colour
        values = (
            "Default",
            font,
            style.font_size,
            style.primary_colour,
            secondary,
            style.outline_colour,
            style.back_colour,
            -1 if style.bold else 0,
            -1 if style.italic else 0,
            -1 if style.underline else 0,
            -1 if style.strikeout else 0,
            style.scale_x if style.scale_x is not None else 100,
            style.scale_y if style.scale_y is not None else 100,
            style.spacing if style.spacing is not None else 0,
            0,
            style.border_style,
            style.outline,
            # With a soft shadow the text draws none; its blurred copy does.
            0 if style.shadow_blur is not None else style.shadow,
            style.alignment,
            style.margin_l if style.margin_l is not None else 20,
            style.margin_r if style.margin_r is not None else 20,
            style.margin_v,
            1,
        )
        lines = [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {width}",
            f"PlayResY: {height}",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
            "Style: " + ",".join(str(value) for value in values),
            "",
            "[Events]",
            "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
        ]
        cues, second_voice_cues = self._without_second_voice_marker(cues, style)
        dialogues = (
            None
            if preserve_cues
            else self._roll_up_dialogues(
                cues, style, width, height, cue_policy, second_voice_cues
            )
        )
        if dialogues is None:
            dialogues = []
            for position, (start, end, text) in enumerate(cues):
                cue_dialogues = self._cue_dialogues(
                    start,
                    end,
                    text,
                    style,
                    timing,
                    width,
                    height,
                    cue_policy,
                )
                size = self.shrink_to_fit.font_size(text, style, width, height)
                if size is not None:
                    cue_dialogues = tuple(
                        self._with_font_size(dialogue, size, style)
                        for dialogue in cue_dialogues
                    )
                if position in second_voice_cues:
                    cue_dialogues = tuple(
                        self._with_second_voice_colour(dialogue, style)
                        for dialogue in cue_dialogues
                    )
                dialogues.extend(cue_dialogues)
        lines.extend(self._decorated(dialogues, cues, style, width))
        return "\n".join(lines) + "\n"

    def _cue_dialogues(
        self, start, end, text, style, timing, width, height, cue_policy
    ):
        kinetic = self._kinetic_dialogues(
            start,
            end,
            text,
            style,
            width,
            height,
        )
        if kinetic:
            return kinetic
        in_sentence = self._in_sentence_dialogues(
            start,
            end,
            text,
            style,
            timing,
            width,
            height,
            cue_policy,
        )
        if in_sentence:
            return in_sentence
        return (
            "Dialogue: 0,"
            f"{self._ass_time(start)},{self._ass_time(end)},Default,,0,0,0,,"
            f"{self._effect_tags(style.cue_effect, start, end)}"
            f"{self._word_effect_tags(style.word_effect)}"
            f"{self._escape_text(text)}",
        )

    def _decorated(self, dialogues, cues, style, width):
        """Add the declared decorations (rule, soft shadow) to the dialogues.

        Without them the dialogues come back unchanged, in the same order.
        """
        dialogues = list(dialogues)
        if style.rule is not None:
            dialogues.extend(
                self._rule_dialogue(start, end, style, width)
                for start, end, _ in cues
                if end > start
            )
        if style.shadow_blur is None:
            return dialogues
        return self._with_soft_shadow(dialogues, style)

    @staticmethod
    def _without_second_voice_marker(cues, style):
        """The cues without the second voice marker, and which had it.

        With render_style.second_voice, a cue whose text starts with its
        marker (with or without spaces after it) belongs to the second voice:
        the marker and those spaces are not painted (PN3). Without it, the
        cues come back as they are.
        """
        second_voice = style.second_voice
        if second_voice is None:
            return cues, frozenset()
        marker = second_voice.marker
        kept = []
        marked = set()
        for position, (start, end, text) in enumerate(cues):
            if text.startswith(marker):
                text = text[len(marker) :].lstrip(" \t")
                marked.add(position)
            kept.append((start, end, text))
        return tuple(kept), frozenset(marked)

    def _with_second_voice_colour(self, dialogue, style):
        """The dialogue with its text in the colour of the second voice."""
        match = self._DIALOGUE.match(dialogue)
        if match is None:
            raise ValueError("Diálogo ASS inesperado al pintar la segunda voz.")
        colour, alpha = self._colour_and_alpha(style.second_voice.primary_colour)
        return (
            f"Dialogue: {match['layer']},{match['fields']}"
            f"{{\\1c{colour}\\1a{alpha}}}{match['text']}"
        )

    def _with_font_size(self, dialogue, size, style):
        """The dialogue drawn at ``size`` (shrink_to_fit), with its outline,
        and a plain shadow, made smaller in the same proportion.

        A soft shadow keeps its own offset and blur: its copy sets them.
        """
        match = self._DIALOGUE.match(dialogue)
        if match is None:
            raise ValueError("Diálogo ASS inesperado al encoger el texto.")
        scale = size / style.font_size
        tags = f"\\fs{self._number(size)}"
        if style.outline:
            tags += f"\\bord{self._number(round(style.outline * scale, 2))}"
        if style.shadow and style.shadow_blur is None:
            tags += f"\\shad{self._number(round(style.shadow * scale, 2))}"
        return (
            f"Dialogue: {match['layer']},{match['fields']}"
            f"{{{tags}}}{match['text']}"
        )

    def _rule_dialogue(self, start, end, style, width):
        """A thin filled rectangle above the text while the line is shown.

        The text hangs from margin_v (alignment 7, 8 or 9, checked by the
        loader), so the rule ends gap above it whatever the number of lines.
        Like the text, it is placed between the side margins, which the
        loader requires with a rule.
        """
        rule = style.rule
        column = (style.alignment - 1) % 3
        if column == 0:
            left = style.margin_l
        elif column == 1:
            left = (style.margin_l + width - style.margin_r - rule.width) / 2
        else:
            left = width - style.margin_r - rule.width
        right = left + rule.width
        bottom = style.margin_v - rule.gap
        top = bottom - rule.thickness
        colour, alpha = self._colour_and_alpha(rule.colour)
        drawing = "m " + " l ".join(
            f"{self._number(round(x, 2))} {self._number(round(y, 2))}"
            for x, y in ((left, top), (right, top), (right, bottom), (left, bottom))
        )
        return (
            "Dialogue: 0,"
            f"{self._ass_time(start)},{self._ass_time(end)},Default,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\bord0\\1c{colour}\\1a{alpha}\\p1}}{drawing}"
        )

    _DIALOGUE = re.compile(
        r"^Dialogue: (?P<layer>\d+),(?P<fields>(?:[^,]*,){8})(?P<text>.*)$"
    )
    _FILL_AND_BORDER_ALPHA = re.compile(r"\\([123])a&H[0-9A-Fa-f]{2}&")

    def _with_soft_shadow(self, dialogues, style):
        """Draw each dialogue's shadow blurred, in a layer under all the text.

        Each dialogue gets a copy with invisible fill and border (also where
        the dialogue itself sets their alpha) that keeps only the shadow,
        blurred; the dialogues move up above every copy. The text, its
        border and any drawing stay sharp.
        """
        matches = [self._DIALOGUE.match(dialogue) for dialogue in dialogues]
        if not matches:
            return []
        if any(match is None for match in matches):
            raise ValueError("Diálogo ASS inesperado al añadir la sombra suave.")
        raised_by = max(int(match["layer"]) for match in matches) + 1
        # libass draws no glyph, and so no shadow, when the fill is fully
        # transparent and there is no border: the copy's fill keeps 1/255 of
        # opacity, invisible and covered by the text drawn above it.
        hidden = {"1": "&HFE&", "2": "&HFF&", "3": "&HFF&"}
        prefix = (
            "{"
            + "".join(f"\\{index}a{alpha}" for index, alpha in hidden.items())
            + f"\\shad{self._number(style.shadow)}"
            f"\\blur{self._number(style.shadow_blur)}"
            "}"
        )
        shadows = [
            f"Dialogue: {match['layer']},{match['fields']}{prefix}"
            + self._FILL_AND_BORDER_ALPHA.sub(
                lambda tag: "\\" + tag[1] + "a" + hidden[tag[1]],
                match["text"],
            )
            for match in matches
        ]
        texts = [
            f"Dialogue: {int(match['layer']) + raised_by},"
            f"{match['fields']}{match['text']}"
            for match in matches
        ]
        return shadows + texts

    @staticmethod
    def _colour_and_alpha(ass_colour):
        """Split &HAABBGGRR into the override tags' &HBBGGRR& and &HAA&."""
        digits = ass_colour[2:]
        return f"&H{digits[2:]}&", f"&H{digits[:2]}&"

    def _roll_up_dialogues(
        self, cues, style, width, height, cue_policy, second_voice_cues=frozenset()
    ):
        if not isinstance(cue_policy, dict):
            return None
        mode = cue_policy.get("mode")
        if not isinstance(mode, str) or mode.strip().lower() != "roll_up":
            return None
        if style.scroll_duration_ms is None or len(cues) < 2:
            # A single line has no vertical update; preserve the ordinary ASS
            # dialogue as the declared fallback.
            return None
        visible_lines = cue_policy.get("visible_lines")
        if isinstance(visible_lines, bool) or visible_lines not in (2, 3, 4):
            raise ValueError("cue_policy.visible_lines debe ser 2, 3 o 4.")
        threshold = cue_policy.get("significant_gap_threshold")
        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not math.isfinite(threshold)
            or threshold <= 0
        ):
            raise ValueError(
                "cue_policy.significant_gap_threshold debe ser superior a cero."
            )
        line_height = self.font_metrics.line_height(style)
        base_x, base_y = self._base_position(style, width, height)
        buffer = []
        dialogues = []
        for index, (start, end, text) in enumerate(cues):
            if end <= start:
                continue
            if buffer and start - buffer[-1][1] >= threshold * 1_000:
                buffer = []
            buffer.append((start, end, text, index in second_voice_cues))
            buffer = buffer[-visible_lines:]
            following = cues[index + 1] if index + 1 < len(cues) else None
            follows_after_pause = (
                following is not None
                and following[0] - end >= threshold * 1_000
            )
            state_end = end if follows_after_pause or following is None else following[0]
            if state_end <= start:
                state_end = end
            if state_end <= start:
                continue
            duration = state_end - start
            scroll = min(style.scroll_duration_ms, duration)
            for line_index, (_, _, line_text, is_second_voice) in enumerate(buffer):
                target_y = base_y - line_height * (len(buffer) - line_index - 1)
                source_y = target_y + line_height
                dialogue = (
                    "Dialogue: 0,"
                    f"{self._ass_time(start)},{self._ass_time(state_end)},"
                    "Default,,0,0,0,,"
                    f"{{\\move({self._number(base_x)},{self._number(source_y)},"
                    f"{self._number(base_x)},{self._number(target_y)},0,{scroll})}}"
                    f"{self._escape_text(line_text.replace(chr(10), ' '))}"
                )
                if is_second_voice:
                    dialogue = self._with_second_voice_colour(dialogue, style)
                dialogues.append(dialogue)
        return tuple(dialogues)

    def _kinetic_dialogues(self, start, end, text, style, width, height):
        effect = style.cue_effect
        if effect is None or effect.name != "gravity_drop":
            return ()
        base_x, base_y = self._base_position(style, width, height)
        segments = self.physics.gravity_drop(
            start,
            end,
            base_y,
            effect.parameters["drop_height_px"],
            effect.parameters["bounce_elasticity"],
        )
        return tuple(
            "Dialogue: 0,"
            f"{self._ass_time(segment.start)},{self._ass_time(segment.end)},"
            "Default,,0,0,0,,"
            f"{{\\move({self._number(base_x)},{self._number(segment.from_y)},"
            f"{self._number(base_x)},{self._number(segment.to_y)},0,"
            f"{segment.end - segment.start})}}{self._escape_text(text)}"
            for segment in segments
        )

    def _in_sentence_dialogues(
        self, start, end, text, style, timing, width, height, cue_policy
    ):
        effect = style.word_effect
        if effect is None or effect.name not in {
            "highlight_in_sentence",
            "active_pill",
            "pop_in_sentence",
            "continuous_karaoke",
            "typewriter",
            "alpha_fade",
        }:
            return ()
        words = self._words_for_cue(start, end, text, timing) or (
            approximate_word_timings(
                start / 1000.0,
                end / 1000.0,
                text.replace("\n", " ").split(),
            )
        )
        if not words:
            return ()
        if effect.name == "typewriter":
            return self._typewriter_dialogues(
                text,
                words,
                start,
                end,
                effect.parameters,
            )
        if effect.name == "continuous_karaoke":
            return self._continuous_karaoke_dialogues(
                start,
                end,
                text,
                words,
                cue_policy,
            )

        boxes = (
            self.font_metrics.word_boxes(text, style, width, height)
            if effect.name == "active_pill"
            else ()
        )
        if effect.name == "active_pill" and len(boxes) != len(words):
            return ()

        boundaries = {start, end}
        for word in words:
            boundaries.add(max(start, self._milliseconds_from_seconds(word.start)))
            boundaries.add(min(end, self._milliseconds_from_seconds(word.end)))
        boundaries = sorted(boundaries)
        dialogues = []
        for interval_start, interval_end in zip(boundaries, boundaries[1:]):
            if interval_end <= interval_start:
                continue
            active_index = next(
                (
                    index
                    for index, word in enumerate(words)
                    if self._milliseconds_from_seconds(word.start) <= interval_start
                    and self._milliseconds_from_seconds(word.end) >= interval_end
                ),
                None,
            )
            if effect.name == "active_pill" and active_index is not None:
                dialogues.append(
                    self._pill_dialogue(
                        interval_start,
                        interval_end,
                        boxes[active_index],
                        effect.parameters,
                    )
                )
            layer = 1 if effect.name == "active_pill" else 0
            if effect.name == "pop_in_sentence":
                rendered_text = self._popped_text(
                    text,
                    active_index,
                    interval_end - interval_start,
                    effect.parameters["word_pop_scale"],
                )
            elif effect.name == "alpha_fade":
                rendered_text = self._alpha_faded_text(
                    text,
                    words,
                    interval_start,
                    effect.parameters["fade_duration_ms"],
                )
            else:
                rendered_text = self._highlighted_text(text, active_index, style)
            dialogues.append(
                f"Dialogue: {layer},"
                f"{self._ass_time(interval_start)},{self._ass_time(interval_end)},"
                "Default,,0,0,0,,"
                f"{rendered_text}"
            )
        return tuple(dialogues)

    def _continuous_karaoke_dialogues(self, start, end, text, words, cue_policy):
        syllabifier = SyllabifierPolicy.from_cue_policy(cue_policy)
        rendered_words = text.replace("\n", " ").split()
        event_start_cs = start // 10
        event_end_cs = end // 10
        cursor_cs = 0
        rendered = []
        for index, (rendered_word, word) in enumerate(zip(rendered_words, words)):
            word_start_cs = max(0, self._milliseconds_from_seconds(word.start) // 10 - event_start_cs)
            word_end_cs = min(
                event_end_cs - event_start_cs,
                self._milliseconds_from_seconds(word.end) // 10 - event_start_cs,
            )
            if index:
                gap = max(0, word_start_cs - cursor_cs)
                if gap:
                    rendered.append(f"{{\\k{gap}}}")
                rendered.append(" ")
            elif word_start_cs > cursor_cs:
                rendered.append(f"{{\\k{word_start_cs - cursor_cs}}}")
            duration = max(0, word_end_cs - word_start_cs)
            for syllable in syllabifier.timed_syllables(rendered_word, duration):
                rendered.append(
                    f"{{\\kf{syllable.duration_centiseconds}}}"
                    f"{self._escape_text(syllable.text)}"
                )
            cursor_cs = max(cursor_cs, word_end_cs)
        return (
            "Dialogue: 0,"
            f"{self._ass_time(start)},{self._ass_time(end)},Default,,0,0,0,,"
            f"{''.join(rendered)}",
        )

    def _alpha_faded_text(self, text, words, interval_start, fade_duration):
        rendered = []
        for rendered_word, word in zip(text.replace("\n", " ").split(), words):
            word_start = self._milliseconds_from_seconds(word.start)
            escaped = self._escape_text(rendered_word)
            if word_start > interval_start:
                rendered.append(f"{{\\1a&HFF&}}{escaped}{{\\1a&H00&}}")
            elif word_start == interval_start:
                rendered.append(
                    f"{{\\1a&HFF&\\t(0,{fade_duration},\\1a&H00&)}}"
                    f"{escaped}{{\\1a&H00&}}"
                )
            else:
                rendered.append(escaped)
        return " ".join(rendered)

    def _typewriter_dialogues(self, text, words, start, end, parameters):
        steps = self.typewriter.interpolate(
            words,
            text.replace("\n", " ").split(),
            start,
            end,
            cursor=parameters["typewriter_cursor"],
            cursor_char=parameters["cursor_char"],
        )
        return tuple(
            "Dialogue: 0,"
            f"{self._ass_time(step.start)},{self._ass_time(step.end)},"
            "Default,,0,0,0,,"
            f"{self._escape_text(step.text)}"
            for step in steps
        )

    def _popped_text(self, text, active_index, duration, scale):
        words = text.replace("\n", " ").split()
        if active_index is None:
            return self._escape_text(" ".join(words))
        midpoint = max(1, duration // 2)
        rendered = []
        for index, word in enumerate(words):
            escaped = self._escape_text(word)
            if index == active_index:
                rendered.append(
                    f"{{\\t(0,{midpoint},\\fscx{scale}\\fscy{scale})"
                    f"\\t({midpoint},{duration},\\fscx100\\fscy100)}}"
                    f"{escaped}{{\\fscx100\\fscy100}}"
                )
            else:
                rendered.append(escaped)
        return " ".join(rendered)

    def _pill_dialogue(self, start, end, box, parameters):
        padding = parameters["pill_padding"]
        left = box.left - padding
        top = box.top - padding
        right = box.right + padding
        bottom = box.bottom + padding
        drawing = self._rounded_rectangle(
            left,
            top,
            right,
            bottom,
            parameters["pill_radius"],
        )
        return (
            "Dialogue: 0,"
            f"{self._ass_time(start)},{self._ass_time(end)},Default,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\p1\\1c{parameters['pill_colour']}}}"
            f"{drawing}"
        )

    def _rounded_rectangle(self, left, top, right, bottom, radius):
        radius = min(float(radius), (right - left) / 2, (bottom - top) / 2)
        curve = radius * 0.55228475
        return (
            f"m {self._number(left + radius)} {self._number(top)} "
            f"l {self._number(right - radius)} {self._number(top)} "
            f"b {self._number(right - radius + curve)} {self._number(top)} "
            f"{self._number(right)} {self._number(top + radius - curve)} "
            f"{self._number(right)} {self._number(top + radius)} "
            f"l {self._number(right)} {self._number(bottom - radius)} "
            f"b {self._number(right)} {self._number(bottom - radius + curve)} "
            f"{self._number(right - radius + curve)} {self._number(bottom)} "
            f"{self._number(right - radius)} {self._number(bottom)} "
            f"l {self._number(left + radius)} {self._number(bottom)} "
            f"b {self._number(left + radius - curve)} {self._number(bottom)} "
            f"{self._number(left)} {self._number(bottom - radius + curve)} "
            f"{self._number(left)} {self._number(bottom - radius)} "
            f"l {self._number(left)} {self._number(top + radius)} "
            f"b {self._number(left)} {self._number(top + radius - curve)} "
            f"{self._number(left + radius - curve)} {self._number(top)} "
            f"{self._number(left + radius)} {self._number(top)}"
        )

    def cues_without_word_times(self, subtitle_path, timing):
        """How many lines of the SRT the word times do not fit.

        A line uses them when its words are the timed words inside its time
        (``_words_for_cue``); the others split their time by letters.
        """
        timing = with_time_for_untimed_words(timing)
        return sum(
            1
            for start, end, text in self._read_srt(Path(subtitle_path))
            if text.split() and not self._words_for_cue(start, end, text, timing)
        )

    def _words_for_cue(self, start, end, text, timing):
        if timing is None or not getattr(timing, "is_usable", lambda: False)():
            return ()
        words = tuple(
            word
            for word in timing.words
            if self._milliseconds_from_seconds(word.start) >= start
            # with_time_for_untimed_words gives a 0-s word 1 ms; a last
            # word at the cue end can pass it by that millisecond.
            and self._milliseconds_from_seconds(word.end) <= end + 1
            and word.end > word.start
        )
        rendered_words = text.replace("\n", " ").split()
        if len(words) != len(rendered_words):
            return ()
        if any(
            self._normalised_word(word.text) != self._normalised_word(rendered)
            for word, rendered in zip(words, rendered_words)
        ):
            return ()
        return words

    def _highlighted_text(self, text, active_index, style):
        inactive = style.secondary_colour or style.primary_colour
        words = text.replace("\n", " ").split()
        rendered = []
        for index, word in enumerate(words):
            escaped = self._escape_text(word)
            if index == active_index:
                rendered.append(
                    f"{{\\1c{style.primary_colour}}}{escaped}"
                    f"{{\\1c{inactive}}}"
                )
            else:
                rendered.append(escaped)
        return f"{{\\1c{inactive}}}" + " ".join(rendered)

    @staticmethod
    def _milliseconds_from_seconds(seconds):
        return int(math.floor(float(seconds) * 1000.0 + 0.5))

    @staticmethod
    def _normalised_word(text):
        return "".join(character for character in text.casefold() if character.isalnum())

    def _read_srt(self, subtitle_path):
        if not subtitle_path.is_file():
            raise FileNotFoundError(f"No existe el SRT: {subtitle_path}")
        content = subtitle_path.read_text(encoding="utf-8-sig")
        blocks = re.split(r"\r?\n\s*\r?\n", content.strip())
        cues = []
        for block in blocks:
            lines = block.splitlines()
            if len(lines) < 3:
                raise ValueError("El SRT contiene un cue incompleto para ASS.")
            if "-->" not in lines[1]:
                raise ValueError("El SRT contiene un tiempo inválido para ASS.")
            start, end = (part.strip() for part in lines[1].split("-->", 1))
            cues.append((
                self._milliseconds(start),
                self._milliseconds(end),
                "\n".join(lines[2:]),
            ))
        return tuple(cues)

    def _milliseconds(self, value):
        match = self._TIMESTAMP.fullmatch(value)
        if match is None:
            raise ValueError(f"Marca de tiempo SRT inválida para ASS: {value!r}.")
        parts = {key: int(item) for key, item in match.groupdict().items()}
        if parts["minutes"] >= 60 or parts["seconds"] >= 60:
            raise ValueError(f"Marca de tiempo SRT inválida para ASS: {value!r}.")
        return (
            parts["hours"] * 3_600_000
            + parts["minutes"] * 60_000
            + parts["seconds"] * 1_000
            + parts["milliseconds"]
        )

    @staticmethod
    def _ass_time(milliseconds):
        centiseconds = milliseconds // 10
        hours, remainder = divmod(centiseconds, 360_000)
        minutes, remainder = divmod(remainder, 6_000)
        seconds, centiseconds = divmod(remainder, 100)
        return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"

    @staticmethod
    def _escape_text(text):
        return (
            text.replace("\\", r"\\")
            .replace("{", r"\{")
            .replace("}", r"\}")
            .replace("\n", r"\N")
        )

    def _effect_tags(self, effect, start, end):
        if effect is None:
            return ""
        if end - start <= 0:
            raise ValueError("El cue ASS debe tener duración positiva.")
        if effect.name == "gravity_drop":
            # Handled as coordinated micro-dialogues by _kinetic_dialogues.
            # A cue shorter than the kinetic safety window falls back to static.
            return ""
        raise ValueError(f"Efecto ASS no soportado: {effect.name!r}.")

    def _word_effect_tags(self, effect):
        if effect is None:
            return ""
        if effect.name in {
            "highlight_in_sentence",
            "active_pill",
            "pop_in_sentence",
            "continuous_karaoke",
            "typewriter",
            "alpha_fade",
        }:
            # Handled by _in_sentence_dialogues; without usable words the cue
            # falls back to a plain dialogue.
            return ""
        raise ValueError(f"Word effect ASS no soportado: {effect.name!r}.")

    @staticmethod
    def _base_position(style, width, height):
        alignment = style.alignment
        column = (alignment - 1) % 3
        row = (alignment - 1) // 3
        if column == 0:
            x = style.margin_l if style.margin_l is not None else 20
        elif column == 1:
            x = width / 2
        else:
            x = width - (style.margin_r if style.margin_r is not None else 20)
        if row == 0:
            y = height - style.margin_v
        elif row == 1:
            y = height / 2
        else:
            y = style.margin_v
        return x, y

    @staticmethod
    def _number(value):
        return str(int(value)) if float(value).is_integer() else str(value)
