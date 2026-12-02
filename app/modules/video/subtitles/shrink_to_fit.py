"""Font size at which a subtitle line fits (render_style.shrink_to_fit).

A line fits when, wrapped between the side margins as libass wraps it, it
takes at most ``max_lines`` lines, stays inside the video and touches none
of the ``keep_out`` areas, counting its outline and its shadow. A line that
does not fit at the profile's size is drawn at the largest whole size that
fits, never below ``min_font_size``; at that minimum it is drawn even if it
still does not fit. Lines that fit keep the profile's size.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class _Box:
    left: float
    top: float
    right: float
    bottom: float

    def touches(self, other):
        return (
            self.left < other.right
            and self.right > other.left
            and self.top < other.bottom
            and self.bottom > other.top
        )


class ShrinkToFitLayout:

    # libass fades a \blur of b to nothing about 2·b away from the glyph.
    BLUR_REACH = 2.0

    def __init__(self, font_metrics):
        self.font_metrics = font_metrics

    def font_size(self, text, style, width, height):
        """Size to draw ``text`` at, or None when it fits at the profile's.

        ``style`` is already in the output's pixels (AssVisualScaleNormalizer).
        """
        shrink = style.shrink_to_fit
        rows = [row.split() for row in text.split("\n")]
        rows = [row for row in rows if row]
        if shrink is None or not rows:
            return None
        largest = style.font_size
        if self._fits(rows, style, largest, width, height):
            return None
        smallest = max(1, int(shrink.min_font_size))
        if smallest >= largest:
            return None
        # From the largest down: a smaller size can wrap a wider first line
        # (one more word fits on it), so fitting is not monotonic.
        for size in range(largest - 1, smallest, -1):
            if self._fits(rows, style, size, width, height):
                return size
        return smallest

    def _fits(self, rows, style, size, width, height):
        shrink = style.shrink_to_fit
        lines = [
            line
            for row in rows
            for line in self._wrapped(row, style, size, width)
        ]
        if len(lines) > shrink.max_lines:
            return False
        frame = _Box(0, 0, width, height)
        areas = [
            _Box(
                area.left * width,
                area.top * height,
                area.right * width,
                area.bottom * height,
            )
            for area in shrink.keep_out
        ]
        for box in self._ink_boxes(lines, style, size, width, height):
            outside = (
                box.left < frame.left
                or box.top < frame.top
                or box.right > frame.right
                or box.bottom > frame.bottom
            )
            if outside or any(box.touches(area) for area in areas):
                return False
        return True

    def _wrapped(self, words, style, size, width):
        """The lines libass makes of ``words``: a new line before the word
        that would pass the space between the margins (one word alone stays
        on its line however wide it is)."""
        limit = width - style.margin_l - style.margin_r
        lines = []
        current = []
        for word in words:
            candidate = " ".join(current + [word])
            if current and self._advance(candidate, style, size) > limit:
                lines.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        lines.append(" ".join(current))
        return lines

    def _advance(self, text, style, size):
        return self.font_metrics.row_extent(text, style, size)[0]

    def _ink_boxes(self, lines, style, size, width, height):
        scale = size / style.font_size
        line_height = size * (
            (style.scale_y if style.scale_y is not None else 100.0) / 100.0
        )
        outline = style.outline * scale
        blur = (style.shadow_blur or 0.0) * self.BLUR_REACH
        # A soft shadow keeps the profile's offset (its copy sets it); a
        # plain one shrinks with the text.
        shadow = style.shadow if style.shadow_blur is not None else style.shadow * scale
        before = outline + blur
        after = outline + shadow + blur
        block = line_height * len(lines)
        row = (style.alignment - 1) // 3
        if row == 0:
            top = height - style.margin_v - block
        elif row == 1:
            top = (height - block) / 2
        else:
            top = style.margin_v
        column = (style.alignment - 1) % 3
        for index, line in enumerate(lines):
            advance, ink_left, ink_right = self.font_metrics.row_extent(
                line, style, size
            )
            if column == 0:
                origin = style.margin_l
            elif column == 1:
                origin = (style.margin_l + width - style.margin_r - advance) / 2
            else:
                origin = width - style.margin_r - advance
            line_top = top + index * line_height
            yield _Box(
                origin + ink_left - before,
                line_top - before,
                origin + ink_right + after,
                line_top + line_height + after,
            )
