"""AceMarkdownLive: Sublime Text entry point. All logic is in ace_markdown_live/."""
import os
import sys

import sublime
import sublime_plugin

# Sublime Text reloads only this file after a package upgrade. Remove the old
# submodules so that the import below reads the new code.
_PREFIX = __name__.rpartition(".")[0] + ".ace_markdown_live"
for _name in [n for n in sys.modules if n == _PREFIX or n.startswith(_PREFIX + ".")]:
    del sys.modules[_name]

from .ace_markdown_live import headings, messages  # noqa: E402
from .ace_markdown_live.session import Session  # noqa: E402

SETTINGS_FILE = "AceMarkdownLive.sublime-settings"
_KEY = "ace_markdown_live"

_session = None
_pending_fragments = {}  # view id -> fragment, while the file loads


def _log(message):
    print("AceMarkdownLive: " + message)


def _is_markdown(view):
    return (view is not None and view.is_valid() and not view.is_loading()
            and not view.settings().get("is_widget")
            and view.match_selector(0, "text.html.markdown"))


class SublimeHost:
    def active_markdown_view(self):
        window = sublime.active_window()
        view = window.active_view() if window else None
        return view if _is_markdown(view) else None

    def view_by_id(self, view_id):
        view = sublime.View(view_id)
        return view if view.is_valid() else None

    def view_text(self, view):
        return view.substr(sublime.Region(0, view.size()))

    def settings(self):
        settings = sublime.load_settings(SETTINGS_FILE)
        return dict((name, settings.get(name))
                    for name in ("preview_position", "block_remote_images", "helper_path"))

    def packages_path(self):
        return sublime.packages_path()

    def status(self, message):
        sublime.status_message(message)

    def error_dialog(self, message):
        # Later, so that the dialog does not interrupt a state change.
        sublime.set_timeout(lambda: sublime.error_message(message), 0)

    def not_found_dialog(self, locations):
        def ask():
            if sublime.ok_cancel_dialog(messages.not_found(locations), messages.COPY_BUTTON):
                sublime.set_clipboard(messages.HELPER_INSTALL_COMMAND)

        sublime.set_timeout(ask, 0)

    def large_file(self, view, is_large):
        if is_large:
            view.set_status(_KEY, messages.LARGE_FILE)
        else:
            view.erase_status(_KEY)

    def open_link(self, path, fragment, source_view_id):
        if not os.path.isfile(path):
            self.status("AceMarkdownLive: File not found: " + path)
            return
        source = sublime.View(source_view_id)
        window = (source.window() if source.is_valid() else None) or sublime.active_window()
        view = window.open_file(path)
        if not fragment:
            return
        if view.is_loading():
            _pending_fragments[view.id()] = fragment
        else:
            _go_to_heading_later(view, fragment)

    def log(self, message):
        _log(message)

    def helper_log(self, line):
        print("AceMarkdownLive helper: " + line)


def _go_to_heading_later(view, fragment):
    # A new or newly selected view needs one layout pass before it can scroll.
    sublime.set_timeout(lambda: _go_to_heading(view, fragment), 50)


def _go_to_heading(view, fragment):
    if not view.is_valid():
        return
    row = headings.find_heading_line(view.substr(sublime.Region(0, view.size())), fragment)
    if row is None:
        sublime.status_message("AceMarkdownLive: Heading not found: #" + fragment)
        return
    point = view.text_point(row, 0)
    selection = view.sel()
    selection.clear()
    selection.add(sublime.Region(point))
    x = view.viewport_position()[0]
    view.set_viewport_position((x, view.text_to_layout(point)[1]), False)


def _get_session():
    global _session
    if _session is None:
        _session = Session(SublimeHost(), sublime.set_timeout)
    return _session


def plugin_loaded():
    settings = sublime.load_settings(SETTINGS_FILE)
    settings.clear_on_change(_KEY)
    settings.add_on_change(_KEY, lambda: _session and _session.settings_changed())


def plugin_unloaded():
    global _session
    sublime.load_settings(SETTINGS_FILE).clear_on_change(_KEY)
    if _session is not None:
        _session.shutdown()
        _session = None


class _MarkdownCommand(sublime_plugin.WindowCommand):
    """A command that shows only when the active view is Markdown (ADR-012)."""

    def is_visible(self):
        return bool(_is_markdown(self.window.active_view()))

    def is_enabled(self):
        return self.is_visible()


class AceMarkdownLiveOpenPreviewCommand(_MarkdownCommand):
    def run(self):
        _get_session().open()


class AceMarkdownLiveClosePreviewCommand(_MarkdownCommand):
    def is_enabled(self):
        return self.is_visible() or (_session is not None and _session.visible)

    def run(self):
        if _session is not None:
            _session.close()


class AceMarkdownLiveTogglePreviewCommand(_MarkdownCommand):
    def run(self):
        _get_session().toggle()


class AceMarkdownLiveListener(sublime_plugin.EventListener):
    # Without a session (the preview was never opened) the events do nothing.

    def on_activated(self, view):
        if _session is not None and _is_markdown(view):
            _session.view_activated(view)

    def on_load(self, view):
        fragment = _pending_fragments.pop(view.id(), None)
        if fragment:
            _go_to_heading_later(view, fragment)
        active = view.window() and view.window().active_view()
        if active and active.id() == view.id():
            self.on_activated(view)

    def on_modified(self, view):
        if _session is not None:
            _session.view_modified(view)

    def on_post_save(self, view):
        if _session is not None and _is_markdown(view):
            _session.view_saved(view)

    def on_close(self, view):
        _pending_fragments.pop(view.id(), None)
        if _session is not None:
            _session.view_closed(view.id())
