"""Scroll position mapping and loop prevention (ADR-004).

The view argument is a sublime.View or an object with the same methods:
viewport_position, viewport_extent, layout_extent, layout_to_text,
text_to_layout, text_point, rowcol, size, line_height, set_viewport_position.
"""
import math

POLL_MS = 100
DEAD_BAND = 0.05
LEADER_SECONDS = 0.3


def line_count(view):
    return view.rowcol(view.size())[0] + 1


def _row_top(view, row):
    return view.text_to_layout(view.text_point(row, 0))[1]


def _row_span(view, row, rows):
    """Layout (top, bottom) of one source line, with all its wrapped rows."""
    top = _row_top(view, row)
    if row + 1 < rows:
        return top, _row_top(view, row + 1)
    return top, view.text_to_layout(view.size())[1] + view.line_height()


def top_line(view):
    """The source line at the top of the viewport, as a float."""
    y_top = view.viewport_position()[1]
    if y_top <= 0:
        return 0.0
    rows = line_count(view)
    if y_top + view.viewport_extent()[1] >= view.layout_extent()[1] - 0.5:
        return float(rows)
    row = view.rowcol(view.layout_to_text((0, y_top)))[0]
    y_row, y_next = _row_span(view, row, rows)
    fraction = (y_top - y_row) / (y_next - y_row) if y_next > y_row else 0.0
    return row + min(1.0, max(0.0, fraction))


def layout_y(view, line):
    """The layout position of a float source line."""
    rows = line_count(view)
    line = max(0.0, line)
    if line >= rows:
        return max(0.0, view.layout_extent()[1] - view.viewport_extent()[1])
    row = int(math.floor(line))
    y_row, y_next = _row_span(view, row, rows)
    return y_row + (line - row) * (y_next - y_row)


class ScrollSync:
    """Editor side of the two-way synchronization for the shown view."""

    def __init__(self, clock):
        self._clock = clock
        self._position = None
        self._line = None
        self._editor_until = 0.0
        self._preview_until = 0.0

    def reset(self, view):
        """Take the current position as known. Return the current line."""
        self._position = view.viewport_position()
        self._line = top_line(view)
        self._editor_until = self._preview_until = 0.0
        return self._line

    def poll(self, view):
        """Return the line to send, or None."""
        position = view.viewport_position()
        if position == self._position:
            return None
        self._position = position
        line = top_line(view)
        now = self._clock()
        if now < self._preview_until:
            self._line = line
            return None
        self._editor_until = now + LEADER_SECONDS
        if self._line is not None and abs(line - self._line) < DEAD_BAND:
            return None
        self._line = line
        return line

    def apply(self, view, line):
        """Apply a preview scroll. Return True if the editor moved."""
        now = self._clock()
        if now < self._editor_until:
            return False
        self._preview_until = now + LEADER_SECONDS
        if self._line is not None and abs(line - self._line) < DEAD_BAND:
            return False
        self._line = line
        x = view.viewport_position()[0]
        view.set_viewport_position((x, layout_y(view, line)), False)
        self._position = view.viewport_position()
        return True
