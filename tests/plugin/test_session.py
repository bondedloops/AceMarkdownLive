"""Session state machine with a fake process and virtual time."""
import unittest

from support import FakeClock, FakeHost, FakeView

from ace_markdown_live import messages
from ace_markdown_live.session import Session

LINES = "\n".join("line %d" % i for i in range(60))


class FakeProcess:
    def __init__(self, executable, on_message, on_exit, on_stderr, log):
        self.on_message, self.on_exit = on_message, on_exit
        self.sent = []
        self.closed = False

    def send(self, message):
        self.sent.append(message)

    def close(self):
        self.closed = True


class SessionCase(unittest.TestCase):
    helper = "/fake/helper"

    def setUp(self):
        self.clock = FakeClock()
        self.view = FakeView(LINES, path="/tmp/doc/a.md")
        self.host = FakeHost(self.view)
        self.processes = []

        def spawn(*args):
            process = FakeProcess(*args)
            self.processes.append(process)
            return process

        self.session = Session(self.host, self.clock.schedule, self.clock,
                               find_helper=lambda path, packages: (self.helper, []), process_class=spawn)

    @property
    def process(self):
        return self.processes[-1]

    def types(self, start=0):
        return [m["type"] for m in self.process.sent[start:]]

    def of(self, kind):
        return [m for m in self.process.sent if m["type"] == kind]

    def receive(self, **message):
        self.process.on_message(message)
        self.clock.advance(0)

    def ready(self, protocol=1):
        self.receive(type="ready", protocol=protocol, version="1", renderer_version="1")

    def rendered(self):
        last = self.of("render")[-1]
        self.receive(type="rendered", rev=last["rev"], view_id=last["view_id"], ms=1)

    def open_preview(self):
        self.session.toggle()
        self.ready()
        self.rendered()

    def edit(self, view=None):
        view = view or self.view
        view.text += "x"
        self.session.view_modified(view)


class HandshakeTest(SessionCase):
    def test_sequence(self):
        self.session.toggle()
        self.assertEqual(self.types(), ["hello"], "nothing before ready")
        self.edit()
        self.clock.advance(1000)
        self.assertEqual(self.types(), ["hello"])
        self.ready()
        self.assertEqual(self.types(), ["hello", "config", "show", "render", "scroll"])
        render = self.of("render")[0]
        self.assertEqual(
            (render["rev"], render["view_id"], render["path"], render["base_dir"],
             render["title"], render["line"]),
            (1, self.view.id(), "/tmp/doc/a.md", "/tmp/doc", "a.md", 0.0))

    def test_unsaved_buffer(self):
        self.view.path = None
        self.open_preview()
        render = self.of("render")[0]
        self.assertEqual((render["path"], render["base_dir"], render["title"]),
                         (None, None, "untitled"))

    def test_timeout_after_five_seconds(self):
        self.session.toggle()
        self.clock.advance(4999)
        self.assertFalse(self.process.closed)
        self.clock.advance(2)
        self.assertTrue(self.process.closed)
        self.assertEqual(self.host.errors, [messages.DID_NOT_START])
        self.assertFalse(self.session.visible)
        self.session.toggle()
        self.assertEqual(len(self.processes), 2)

    def test_mismatch_dialog_one_time(self):
        for theirs in (0, 0):
            self.session.toggle()
            self.ready(theirs)
            self.assertTrue(self.process.closed)
            self.assertEqual(self.types(), ["hello"])
        self.assertEqual(len(self.host.errors), 1)
        self.assertIn("too old (protocol 0", self.host.errors[0])
        self.assertEqual(len(self.host.statuses), 1)

    def test_newer_helper(self):
        self.session.toggle()
        self.ready(2)
        self.assertIn("package is too old", self.host.errors[0])

    def test_not_found(self):
        self.helper = None
        self.session.toggle()
        self.assertEqual((self.host.not_found, self.processes, self.session.visible),
                         (1, [], False))

    def test_no_markdown_view(self):
        self.view.markdown = False
        self.session.toggle()
        self.assertEqual(self.host.statuses, [messages.NO_MARKDOWN])
        self.assertEqual(self.processes, [])

    def test_config_values_and_change(self):
        self.host.config = {"preview_position": "sideways", "block_remote_images": 1}
        self.open_preview()
        self.assertEqual(self.of("config")[0], {
            "type": "config", "preview_position": "free", "block_remote_images": True})
        self.host.config = {"preview_position": "attach_left"}
        self.session.settings_changed()
        self.assertEqual(self.of("config")[-1]["preview_position"], "attach_left")


class RenderTest(SessionCase):
    def test_debounce_and_one_in_flight(self):
        self.open_preview()
        self.edit()
        self.clock.advance(60)
        self.assertEqual(len(self.of("render")), 2)
        self.assertIsNone(self.of("render")[-1]["line"])
        self.edit()
        self.clock.advance(500)
        self.assertEqual(len(self.of("render")), 2, "in flight")
        self.rendered()
        self.assertEqual(len(self.of("render")), 3)
        self.assertTrue(self.of("render")[-1]["text"].endswith("xx"))
        self.assertEqual([m["rev"] for m in self.of("render")], [1, 2, 3])

    def test_in_flight_timeout_two_seconds(self):
        self.open_preview()
        self.edit()
        self.clock.advance(60)
        self.edit()
        self.clock.advance(1900)
        self.assertEqual(len(self.of("render")), 2)
        self.clock.advance(200)
        self.assertEqual(len(self.of("render")), 3)

    def test_failed_render_releases_the_slot(self):
        self.open_preview()
        self.edit()
        self.clock.advance(60)
        self.edit()
        self.clock.advance(60)
        self.assertEqual(len(self.of("render")), 2, "in flight")
        rev = self.of("render")[-1]["rev"]
        self.receive(type="rendered", rev=rev, view_id=self.view.id(), ms=1, error=True)
        self.assertEqual(len(self.of("render")), 3, "no wait for the 2 s timeout")
        self.assertIn("render of rev %d failed" % rev, "\n".join(self.host.logs))

    def test_updates_during_continuous_typing(self):
        self.open_preview()
        for _ in range(40):
            self.edit()
            self.clock.advance(30)
            if len(self.of("render")) > 1:
                self.rendered()
        self.assertGreaterEqual(len(self.of("render")), 5)

    def test_large_file_save_and_status(self):
        self.view.text = "a" * (2 * 1024 * 1024 + 1)
        self.open_preview()
        self.assertIn("ace_markdown_live", self.view.status)
        for _ in range(5):
            self.edit()
            self.clock.advance(500)
        self.assertEqual(len(self.of("render")), 1)
        self.session.view_saved(self.view)
        self.assertEqual(len(self.of("render")), 2)
        self.rendered()
        self.edit()
        self.clock.advance(1001)
        self.assertEqual(len(self.of("render")), 3)

    def test_large_limit_counts_utf8_bytes(self):
        self.view.text = "\u4e2d" * 800_000  # 0.8 M characters, 2.4 MB
        self.open_preview()
        self.assertIn("ace_markdown_live", self.view.status)
        for _ in range(5):  # typing with pauses of less than 1 s
            self.edit()
            self.clock.advance(500)
        self.assertEqual(len(self.of("render")), 1)
        self.clock.advance(600)
        self.assertEqual(len(self.of("render")), 2)

    def test_small_limit_counts_utf8_bytes(self):
        self.view.text = "\u4e2d" * 100_000  # 300 KB: the 300 ms tier
        self.open_preview()
        self.edit()
        self.clock.advance(250)
        self.assertEqual(len(self.of("render")), 1)
        self.clock.advance(60)
        self.assertEqual(len(self.of("render")), 2)

    def test_byte_size_follows_the_content(self):
        self.open_preview()
        self.view.text = "\U0001F389" * 600_000  # pasted: 2.4 MB in 0.6 M characters
        self.session.view_modified(self.view)
        self.clock.advance(1100)
        self.rendered()
        self.assertIn("ace_markdown_live", self.view.status)
        self.edit()
        self.clock.advance(900)
        self.assertEqual(len(self.of("render")), 2, "large tier after the render")

    def test_follow_active_markdown_view(self):
        self.open_preview()
        other = FakeView("# Other\n" + LINES, path="/tmp/doc/b.md")
        other.position = (0.0, 40.0)
        self.host.activate(other)
        self.session.view_activated(other)
        render = self.of("render")[-1]
        self.assertEqual((render["view_id"], render["line"], render["rev"]), (other.id(), 2.0, 2))
        self.rendered()
        # The old view changes in the background: nothing is sent.
        self.edit(self.view)
        self.clock.advance(1000)
        self.assertEqual(len(self.of("render")), 2)

    def test_non_markdown_active_view_keeps_last(self):
        self.open_preview()
        code = FakeView("x = 1", markdown=False)
        self.host.activate(code)
        self.edit(code)
        self.clock.advance(1000)
        self.assertEqual(self.session.shown_view_id, self.view.id())
        self.edit(self.view)  # for example: a second window changes it
        self.clock.advance(100)
        self.assertEqual(len(self.of("render")), 2)

    def test_clone_edit_updates_shown_view(self):
        self.open_preview()
        clone = FakeView(LINES, buffer_id=self.view.buffer_id())
        self.view.text += "clone"
        self.session.view_modified(clone)
        self.clock.advance(60)
        self.assertTrue(self.of("render")[-1]["text"].endswith("clone"))

    def test_syntax_set_after_activation(self):
        self.open_preview()
        new = FakeView("# new", markdown=False)
        self.host.activate(new)
        new.markdown = True
        self.session.view_modified(new)
        self.assertEqual(self.session.shown_view_id, new.id())

    def test_closed_view_keeps_preview(self):
        self.open_preview()
        self.view.valid = False
        self.session.view_closed(self.view.id())
        self.clock.advance(1000)
        self.assertEqual(len(self.of("render")), 1)
        self.receive(type="scroll", view_id=self.view.id(), line=3)
        self.receive(type="open", view_id=self.view.id(), path="/tmp/x.md", fragment=None)
        self.assertEqual(len(self.host.opened), 1)


class ToggleTest(SessionCase):
    def test_hide_and_show(self):
        self.open_preview()
        self.session.toggle()
        self.assertEqual(self.types()[-1], "hide")
        count = len(self.process.sent)
        self.edit()
        self.view.position = (0.0, 60.0)
        self.clock.advance(1000)
        self.assertEqual(len(self.process.sent), count, "nothing while hidden")
        self.session.toggle()
        self.assertEqual(self.types(count), ["show", "render", "scroll"])
        self.assertEqual(self.of("scroll")[-1]["line"], 3.0)
        self.assertEqual(len(self.processes), 1)

    def test_closed_window(self):
        self.open_preview()
        self.receive(type="closed")
        self.assertFalse(self.session.visible)
        self.edit()
        self.clock.advance(1000)
        self.assertEqual(len(self.of("render")), 1)
        self.session.toggle()
        self.assertEqual(self.types()[-3:], ["show", "render", "scroll"])

    def test_toggle_off_during_start(self):
        self.session.toggle()
        self.session.toggle()
        self.ready()
        self.assertEqual(self.types(), ["hello", "config"])

    def test_shutdown(self):
        self.open_preview()
        self.session.shutdown()
        self.assertTrue(self.process.closed)
        self.process.on_exit()
        self.clock.advance(100)
        self.assertEqual(len(self.processes), 1)


class ScrollTest(SessionCase):
    def scrolls(self):
        return [m["line"] for m in self.of("scroll")]

    def test_poll_sends_editor_scroll(self):
        self.open_preview()
        count = len(self.scrolls())
        self.view.position = (0.0, 100.0)
        self.clock.advance(100)
        self.assertEqual(self.scrolls()[count:], [5.0])
        self.clock.advance(500)
        self.assertEqual(len(self.scrolls()), count + 1)

    def test_preview_scroll_moves_editor_without_echo(self):
        self.open_preview()
        count = len(self.scrolls())
        self.receive(type="scroll", view_id=self.view.id(), line=10.5)
        self.assertEqual(self.view.position, (0.0, 210.0))
        self.clock.advance(500)
        self.assertEqual(len(self.scrolls()), count)

    def test_ignored_scrolls(self):
        self.open_preview()
        for message in ({"view_id": 999, "line": 5}, {"view_id": self.view.id(), "line": None},
                        {"view_id": self.view.id(), "line": float("nan")},
                        {"view_id": self.view.id(), "line": "5"}):
            self.receive(type="scroll", **message)
        self.assertEqual(self.view.position, (0.0, 0.0))

    def test_no_polling_when_hidden_or_not_markdown(self):
        self.open_preview()
        calls = []
        self.view.viewport_position = lambda: calls.append(1) or (0.0, 0.0)
        self.clock.advance(1000)
        self.assertGreaterEqual(len(calls), 9)
        self.host.active = FakeView(markdown=False)
        self.clock.advance(200)
        del calls[:]
        self.clock.advance(1000)
        self.assertEqual(calls, [])
        self.host.active = self.view
        self.session.view_activated(self.view)
        self.session.view_activated(self.view)
        self.clock.advance(1000)
        self.assertTrue(9 <= len(calls) <= 11, "one poll chain: %d" % len(calls))
        self.session.toggle()
        self.clock.advance(200)
        del calls[:]
        self.clock.advance(1000)
        self.assertEqual(calls, [])


class MessageTest(SessionCase):
    def test_open(self):
        self.open_preview()
        self.receive(type="open", view_id=self.view.id(), path="/tmp/b.md", fragment="x")
        self.receive(type="open", view_id=999, path="/tmp/c.md", fragment=None)
        self.assertEqual(self.host.opened, [("/tmp/b.md", "x", self.view.id())])

    def test_log_unknown_and_nonfatal_error(self):
        self.open_preview()
        self.receive(type="log", level="info", message="hi")
        self.receive(type="new_thing")
        self.receive(type="error", code="x", message="soft", fatal=False)
        self.assertFalse(self.process.closed)
        text = "\n".join(self.host.logs)
        for part in ("hi", "new_thing", "soft"):
            self.assertIn(part, text)

    def test_fatal_error_no_restart(self):
        self.open_preview()
        self.receive(type="error", code="b", message="bundle missing", fatal=True)
        self.process.on_exit()
        self.clock.advance(10000)
        self.assertEqual(len(self.processes), 1)
        self.assertEqual(self.host.errors, ["AceMarkdownLive: bundle missing"])


class CrashTest(SessionCase):
    def crash(self):
        self.process.on_exit()
        self.clock.advance(0)

    def test_restart_resends_state(self):
        self.open_preview()
        self.view.position = (0.0, 100.0)
        self.clock.advance(100)
        self.crash()
        self.assertEqual(len(self.processes), 2)
        self.assertEqual(self.host.statuses, [messages.STOPPED_RESTARTING])
        self.ready()
        self.assertEqual(self.types(), ["hello", "config", "show", "render", "scroll"])
        self.assertEqual(self.of("render")[0]["line"], 5.0)
        self.assertEqual(self.of("render")[0]["rev"], 2)

    def test_restart_after_view_closed_uses_cache(self):
        self.open_preview()
        self.view.valid = False
        self.session.view_closed(self.view.id())
        self.crash()
        self.ready()
        self.assertEqual(self.types(), ["hello", "config", "show", "render", "scroll"])
        self.assertEqual(self.of("render")[0]["rev"], 2)

    def test_restart_while_hidden_does_not_show(self):
        self.open_preview()
        self.session.toggle()
        self.crash()
        self.ready()
        self.assertEqual(self.types(), ["hello", "config"])

    def test_limit_and_reset(self):
        self.open_preview()
        for _ in range(3):
            self.crash()
        self.assertEqual(len(self.processes), 4)
        self.crash()
        self.assertEqual(len(self.processes), 4)
        self.assertEqual(self.host.errors, [messages.STOPPED_TOO_OFTEN])
        self.assertFalse(self.session.visible)
        self.session.toggle()
        self.crash()
        self.assertEqual(len(self.processes), 6)


if __name__ == "__main__":
    unittest.main()
