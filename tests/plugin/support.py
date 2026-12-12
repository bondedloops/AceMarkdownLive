"""Test doubles: a clock, a UI scheduler, a fake view and a fake host."""
import heapq
import itertools
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.abspath(os.path.join(HERE, "..", "..", "plugin"))
FAKE_HELPER = os.path.join(HERE, "fake_helper.py")
if PLUGIN not in sys.path:
    sys.path.insert(0, PLUGIN)


class FakeClock:
    """Virtual time. schedule() and advance() replace sublime.set_timeout."""

    def __init__(self):
        self.now = 100.0
        self._timers = []
        self._order = itertools.count()

    def __call__(self):
        return self.now

    def schedule(self, function, delay_ms=0):
        heapq.heappush(self._timers, (self.now + delay_ms / 1000.0, next(self._order), function))

    def advance(self, ms=0):
        end = self.now + ms / 1000.0
        while self._timers and self._timers[0][0] <= end + 1e-9:
            due, _, function = heapq.heappop(self._timers)
            self.now = max(self.now, due)
            function()
        self.now = end


class UiLoop:
    """Real time, thread-safe scheduler for tests with a real child process."""

    def __init__(self):
        self._timers = []
        self._order = itertools.count()
        self._condition = threading.Condition()

    def schedule(self, function, delay_ms=0):
        with self._condition:
            heapq.heappush(
                self._timers, (time.monotonic() + delay_ms / 1000.0, next(self._order), function))
            self._condition.notify()

    def run_until(self, predicate, timeout=10.0):
        end = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() > end:
                raise AssertionError("condition not met in %s s" % timeout)
            function = None
            with self._condition:
                if self._timers and self._timers[0][0] <= time.monotonic():
                    function = heapq.heappop(self._timers)[2]
                else:
                    self._condition.wait(0.01)
            if function:
                function()


class Region:
    def __init__(self, a, b=None):
        self.a, self.b = a, a if b is None else b


class Selection(list):
    def add(self, region):
        self.append(region)


class FakeSettings(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.callbacks = {}

    def add_on_change(self, key, callback):
        self.callbacks[key] = callback

    def clear_on_change(self, key):
        self.callbacks.pop(key, None)


class FakeView:
    """A view with a simple layout: line_height 20, wraps = {line: rows}."""

    LINE = 20.0
    _ids = itertools.count(1)

    def __init__(self, text="# Title\n\nbody\n", path=None, markdown=True, wraps=None,
                 viewport_height=100.0, buffer_id=None):
        self._id = next(self._ids)
        self._buffer_id = buffer_id or 1000 + self._id
        self.text = text
        self.path = path
        self.markdown = markdown
        self.wraps = wraps or {}
        self.viewport_height = viewport_height
        self.position = (0.0, 0.0)
        self.valid = True
        self.loading = False
        self.selection = Selection()
        self.status = {}
        self._settings = FakeSettings()
        self._window = None

    # identity
    def id(self):
        return self._id

    def buffer_id(self):
        return self._buffer_id

    def file_name(self):
        return self.path

    def name(self):
        return ""

    def is_valid(self):
        return self.valid

    def is_loading(self):
        return self.loading

    def window(self):
        return self._window

    def settings(self):
        return self._settings

    def match_selector(self, point, selector):
        return self.markdown and selector == "text.html.markdown"

    def set_status(self, key, value):
        self.status[key] = value

    def erase_status(self, key):
        self.status.pop(key, None)

    def sel(self):
        return self.selection

    # text
    def size(self):
        return len(self.text)

    def substr(self, region):
        return self.text[region.a:region.b]

    def _lines(self):
        return self.text.split("\n")

    def rowcol(self, point):
        before = self.text[:point]
        return before.count("\n"), len(before) - (before.rfind("\n") + 1)

    def text_point(self, row, col):
        lines = self._lines()
        if row >= len(lines):
            return self.size()
        return sum(len(line) + 1 for line in lines[:row]) + col

    # layout
    def line_height(self):
        return self.LINE

    def _top(self, row):
        return sum(self.wraps.get(i, 1) for i in range(row)) * self.LINE

    def text_to_layout(self, point):
        row, col = self.rowcol(point)
        y = self._top(row)
        if col and col == len(self._lines()[row]):
            y += (self.wraps.get(row, 1) - 1) * self.LINE  # end of a wrapped line
        return (0.0, y)

    def layout_to_text(self, vector):
        lines = self._lines()
        for row in range(len(lines)):
            if vector[1] < self._top(row + 1):
                return self.text_point(row, 0)
        return self.size()

    def layout_extent(self):
        return (500.0, self._top(len(self._lines())))

    def viewport_extent(self):
        return (500.0, self.viewport_height)

    def viewport_position(self):
        return self.position

    def set_viewport_position(self, position, animate=True):
        assert animate is False
        self.position = (float(position[0]), float(position[1]))


class FakeHost:
    def __init__(self, active=None, settings=None):
        self.views = {}
        self.active = None
        self.config = settings or {}
        self.statuses, self.errors, self.logs, self.helper_logs, self.opened = [], [], [], [], []
        self.not_found = 0
        self.not_found_locations = []
        self.packages = None
        if active:
            self.activate(active)

    def activate(self, view):
        self.views[view.id()] = view
        self.active = view

    def active_markdown_view(self):
        view = self.active
        return view if view and view.valid and view.markdown else None

    def view_by_id(self, view_id):
        view = self.views.get(view_id)
        return view if view and view.valid else None

    def view_text(self, view):
        return view.text

    def settings(self):
        return self.config

    def status(self, message):
        self.statuses.append(message)

    def error_dialog(self, message):
        self.errors.append(message)

    def packages_path(self):
        return self.packages

    def not_found_dialog(self, locations):
        self.not_found += 1
        self.not_found_locations = locations

    def large_file(self, view, is_large):
        if is_large:
            view.set_status("ace_markdown_live", "large")
        else:
            view.erase_status("ace_markdown_live")

    def open_link(self, path, fragment, source_view_id):
        self.opened.append((path, fragment, source_view_id))

    def log(self, message):
        self.logs.append(message)

    def helper_log(self, line):
        self.helper_logs.append(line)
