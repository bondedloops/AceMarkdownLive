"""The package state machine (ADR-003, ADR-004, ADR-007).

One Session for each Sublime Text instance. All methods must run on the UI
thread. The host object supplies the Sublime Text functions:

    active_markdown_view() -> view or None
    view_by_id(view_id) -> view or None
    view_text(view) -> str
    settings() -> dict (preview_position, block_remote_images, helper_path)
    packages_path() -> the Sublime Text Packages folder
    status(message), error_dialog(message), not_found_dialog(locations)
    large_file(view, is_large)
    open_link(path, fragment, source_view_id)
    log(message), helper_log(line)

schedule(function, delay_ms) is sublime.set_timeout. It must be thread-safe.
"""
import math
import os
import time

from . import __version__, debounce, discovery, messages, protocol, scrollmath
from .process import HelperProcess
from .restart import RestartPolicy

STOPPED, STARTING, READY = "stopped", "starting", "ready"

HANDSHAKE_MS = 5000
IN_FLIGHT_MS = 2000


def _is_line(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


class Session:
    def __init__(self, host, schedule, clock=time.monotonic,
                 find_helper=discovery.find_helper, process_class=HelperProcess):
        self.host = host
        self._schedule = schedule
        self._clock = clock
        self._find_helper = find_helper
        self._process_class = process_class

        self.state = STOPPED
        self.visible = False
        self.shown_view_id = None
        self.rev = 0
        self._process = None
        self._shown_buffer_id = None
        self._bytes_per_char = 1.0  # of the shown buffer
        self._rendered_view_id = None  # view of the last render message
        self._last_render = None
        self._last_scroll = None
        self._dirty = False
        self._due = False
        self._in_flight = None
        self._polling = False
        self._mismatch_shown = False
        self._debouncer = debounce.Debouncer(self._debounce_done, schedule, clock)
        self._sync = scrollmath.ScrollSync(clock)
        self._restarts = RestartPolicy(clock)

    # ------------------------------------------------------------ user events

    def toggle(self):
        if self.visible:
            self.close()
        else:
            self.open()

    def close(self):
        if not self.visible:
            return
        self._set_hidden()
        if self.state == READY:
            self._send(protocol.hide())

    def open(self):
        """Show the preview. If it is visible already, show it again."""
        self._restarts.reset()
        view = self.host.active_markdown_view()
        if view is not None:
            self._follow(view)
        elif self.shown_view_id is None:
            self.host.status(messages.NO_MARKDOWN)
            return
        self.visible = True
        if self.state == STOPPED:
            self._start()
        elif self.state == READY:
            self._present()

    def view_activated(self, view):
        """A Markdown view became active."""
        self._follow(view)
        self._start_polling()

    def view_modified(self, view):
        """A buffer changed. view can be a clone of the shown view."""
        active = self.host.active_markdown_view()
        if (active is not None and active.id() != self.shown_view_id
                and active.buffer_id() == view.buffer_id()):
            self.view_activated(active)  # for example: the syntax changed to Markdown
        if view.buffer_id() != self._shown_buffer_id:
            return
        shown = self._shown_view()
        if shown is None:
            return
        self._dirty = True
        size = self._byte_size(shown)
        self.host.large_file(shown, debounce.is_large(size))
        if self.visible and self.state == READY:
            self._debouncer.change(size)

    def view_saved(self, view):
        """Save also changes the path and the title of a new file."""
        if view.buffer_id() != self._shown_buffer_id:
            active = self.host.active_markdown_view()
            if active is not None and active.id() == view.id():
                self.view_activated(active)
            return
        self._dirty = True
        self._send_now()

    def view_closed(self, view_id):
        if view_id == self.shown_view_id:
            # The preview keeps the last content.
            self.shown_view_id = None
            self._shown_buffer_id = None
            self._dirty = self._due = False
            self._debouncer.cancel()

    def settings_changed(self):
        if self.state == READY:
            self._send_config()

    def shutdown(self):
        """Plugin unload."""
        self._stop_process()
        self._set_hidden()

    # ------------------------------------------------------------ view follow

    def _shown_view(self):
        if self.shown_view_id is None:
            return None
        return self.host.view_by_id(self.shown_view_id)

    def _follow(self, view):
        if view.id() == self.shown_view_id:
            return
        self.shown_view_id = view.id()
        self._shown_buffer_id = view.buffer_id()
        self._bytes_per_char = 1.0
        # A UTF-8 character has 4 bytes or less. Smaller buffers cannot pass a limit.
        if view.size() * 4 > debounce.SMALL_LIMIT:
            self._measure(view, self.host.view_text(view))
        self.host.large_file(view, debounce.is_large(self._byte_size(view)))
        self._sync.reset(view)
        self._dirty = True
        self._send_now()

    # ------------------------------------------------------------ buffer size

    def _measure(self, view, text):
        self._bytes_per_char = debounce.utf8_size(text) / max(1, view.size())

    def _byte_size(self, view):
        """UTF-8 bytes. Exact at a view change and at a render, estimated
        between them: to encode on each key press is too slow."""
        return int(round(view.size() * self._bytes_per_char))

    # ------------------------------------------------------------ helper life

    def _start(self):
        executable, skipped = self._find_helper(
            self.host.settings().get("helper_path"), self.host.packages_path())
        locations = [discovery.describe(location) for location in skipped]
        for line in locations:
            self.host.log("helper location skipped: " + line)
        if executable is None:
            self._set_hidden()
            self.host.not_found_dialog(locations)
            return
        self.host.log("helper: " + executable)
        token = object()
        process = None

        def on_message(message):
            self._schedule(lambda: self._on_message(token, message), 0)

        def on_exit():
            self._schedule(lambda: self._on_exit(token), 0)

        try:
            process = self._process_class(
                executable, on_message, on_exit, self.host.helper_log, self.host.log)
        except OSError as error:
            self.host.log("cannot start the helper %s: %s" % (executable, error))
            self._set_hidden()
            self.host.error_dialog(messages.DID_NOT_START)
            return
        process.token = token
        self._process = process
        self.state = STARTING
        self._send(protocol.hello(__version__))
        self._schedule(lambda: self._on_handshake_timeout(token), HANDSHAKE_MS)

    def _current(self, token):
        return self._process is not None and self._process.token is token

    def _stop_process(self):
        process, self._process = self._process, None
        self.state = STOPPED
        self._in_flight = None
        self._rendered_view_id = None
        self._debouncer.cancel()
        if process is not None:
            process.close()

    def _on_handshake_timeout(self, token):
        if not self._current(token) or self.state != STARTING:
            return
        self.host.log("no ready message in %d seconds" % (HANDSHAKE_MS // 1000))
        self._stop_process()
        self._set_hidden()
        self.host.error_dialog(messages.DID_NOT_START)

    def _on_exit(self, token):
        if not self._current(token):
            return  # the package stopped it
        self.host.log("the helper stopped")
        self._stop_process()
        if not self._restarts.allow():
            self._set_hidden()
            self.host.error_dialog(messages.STOPPED_TOO_OFTEN)
            return
        self.host.status(messages.STOPPED_RESTARTING)
        self._start()

    def _on_ready(self, message):
        if self.state != STARTING:
            return
        theirs = message.get("protocol")
        if theirs != protocol.PROTOCOL:
            self._mismatch(theirs)
            return
        self.state = READY
        self.host.log("helper %s, renderer %s ready" % (
            message.get("version"), message.get("renderer_version")))
        self._send_config()
        if self.visible:
            self._present()

    def _mismatch(self, theirs):
        older = isinstance(theirs, int) and theirs < protocol.PROTOCOL
        text = (messages.helper_too_old if older else messages.package_too_old)(
            theirs, protocol.PROTOCOL)
        self._stop_process()  # sends quit
        self._set_hidden()
        if self._mismatch_shown:
            self.host.status(text.split("\n")[0])
        else:
            self._mismatch_shown = True
            self.host.error_dialog(text)

    def _present(self):
        """show, then the newest render, then the scroll position."""
        self._send(protocol.show())
        view = self._shown_view()
        if view is not None:
            line = self._sync.reset(view)
            # The view can have changed while the preview was hidden or the
            # helper was down.
            self._dirty = True
            self._send_now()
            if self._rendered_view_id == view.id():
                self._send_scroll(view.id(), line)
        elif self._last_render is not None and self._rendered_view_id is None:
            # A new helper, and the shown view is closed: repeat the cache.
            self.rev += 1
            self._last_render = dict(self._last_render, rev=self.rev)
            self._rendered_view_id = self._last_render["view_id"]
            self._send(self._last_render)
            if self._last_scroll is not None:
                self._send(self._last_scroll)
        self._start_polling()

    def _set_hidden(self):
        self.visible = False
        self._debouncer.cancel()
        self._due = False

    def _send(self, message):
        if self._process is not None:
            self._process.send(message)

    def _send_config(self):
        settings = self.host.settings()
        position = settings.get("preview_position") or "free"
        if position not in protocol.POSITIONS:
            self.host.log("unknown preview_position %r; using \"free\"" % position)
            position = "free"
        self._send(protocol.config(position, bool(settings.get("block_remote_images"))))

    # ------------------------------------------------------------ render

    def _send_now(self):
        """Skip the debounce delay."""
        self._debouncer.cancel()
        self._due = True
        self._try_render()

    def _debounce_done(self):
        self._due = True
        self._try_render()

    def _try_render(self):
        if not (self.visible and self.state == READY and self._dirty and self._due):
            return
        if self._in_flight is not None:
            return  # sent after "rendered" or the timeout
        view = self._shown_view()
        if view is None:
            return
        switched = view.id() != self._rendered_view_id
        line = self._sync.reset(view) if switched else None
        path = view.file_name()
        text = self.host.view_text(view)
        self._measure(view, text)
        self.host.large_file(view, debounce.is_large(self._byte_size(view)))
        self.rev += 1
        message = protocol.render(
            self.rev, view.id(), path,
            os.path.dirname(path) if path else None,
            os.path.basename(path) if path else (view.name() or "untitled"),
            text, line)
        self._dirty = self._due = False
        self._rendered_view_id = view.id()
        self._last_render = message
        if switched:
            self._last_scroll = protocol.scroll(view.id(), line)
        self._in_flight = rev = self.rev
        self._send(message)
        self._schedule(lambda: self._on_render_timeout(rev), IN_FLIGHT_MS)

    def _on_render_timeout(self, rev):
        if self._in_flight == rev:
            self._in_flight = None
            self._try_render()

    def _on_rendered(self, message):
        rev = message.get("rev")
        if message.get("error") is True:
            self.host.log("the render of rev %s failed; see the helper messages" % rev)
        if self._in_flight is not None and isinstance(rev, int) and rev >= self._in_flight:
            self._in_flight = None
            self._try_render()

    # ------------------------------------------------------------ scroll

    def _start_polling(self):
        if not self._polling and self.visible:
            self._polling = True
            self._schedule(self._poll, scrollmath.POLL_MS)

    def _poll(self):
        view = self.host.active_markdown_view() if self.visible else None
        if view is None or view.id() != self.shown_view_id:
            self._polling = False  # view_activated or show starts it again
            return
        line = self._sync.poll(view)
        if line is not None and self.state == READY and self._rendered_view_id == view.id():
            self._send_scroll(view.id(), line)
        self._schedule(self._poll, scrollmath.POLL_MS)

    def _send_scroll(self, view_id, line):
        self._last_scroll = protocol.scroll(view_id, line)
        self._send(self._last_scroll)

    def _on_scroll(self, message):
        line = message.get("line")
        if (not self.visible or message.get("view_id") != self.shown_view_id
                or self._rendered_view_id != self.shown_view_id or not _is_line(line)):
            return
        view = self._shown_view()
        if view is None:
            return
        if self._sync.apply(view, line):
            self._last_scroll = protocol.scroll(view.id(), line)

    # ------------------------------------------------------------ messages

    def _on_message(self, token, message):
        if not self._current(token):
            return
        kind = message["type"]
        if kind == "ready":
            self._on_ready(message)
        elif kind == "log":
            self.host.log("helper %s: %s" % (message.get("level"), message.get("message")))
        elif kind == "error":
            self._on_error(message)
        elif self.state != READY:
            self.host.log("message before ready ignored: %s" % kind)
        elif kind == "rendered":
            self._on_rendered(message)
        elif kind == "scroll":
            self._on_scroll(message)
        elif kind == "open":
            self._on_open(message)
        elif kind == "closed":
            self._set_hidden()
        else:
            self.host.log("unknown message type from helper: %s" % kind)

    def _on_open(self, message):
        path, fragment = message.get("path"), message.get("fragment")
        view_id = message.get("view_id")
        if view_id != self._rendered_view_id or not isinstance(path, str) or not path:
            return
        self.host.open_link(path, fragment if isinstance(fragment, str) else None, view_id)

    def _on_error(self, message):
        text = str(message.get("message"))
        self.host.log("helper error %s: %s" % (message.get("code"), text))
        if message.get("fatal") is True:
            self._stop_process()
            self._set_hidden()
            self.host.error_dialog("AceMarkdownLive: " + text)
