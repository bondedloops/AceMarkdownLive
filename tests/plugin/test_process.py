"""Integration: Session + real process and threads + the fake helper script."""
import json
import os
import tempfile
import time
import unittest

import support
from support import FakeHost, FakeView, UiLoop

from ace_markdown_live import discovery, messages, protocol
from ace_markdown_live.process import HelperProcess
from ace_markdown_live.session import READY, Session


class ProcessCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = temp.name
        self.log_file = os.path.join(self.temp, "received.jsonl")
        self.environ("FAKE_ACE_LOG", self.log_file)
        self.environ("FAKE_ACE_MODE", "normal")
        self.environ("PYTHONHASHSEED", "0")
        self.loop = UiLoop()
        self.view = FakeView("# Title\n" * 40, path=os.path.join(self.temp, "a.md"))
        self.host = FakeHost(self.view, {"helper_path": support.FAKE_HELPER})
        self.processes = []

        def spawn(*args):
            process = HelperProcess(*args, quit_timeout=0.3)
            self.processes.append(process)
            return process

        self.session = Session(
            self.host, self.loop.schedule, process_class=spawn,
            find_helper=lambda path, packages: discovery.find_helper(path, packages, ()))
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.session.shutdown()
        for process in self.processes:
            process.join()

    def environ(self, name, value):
        old = os.environ.get(name)
        os.environ[name] = value
        self.addCleanup(lambda: os.environ.pop(name, None) if old is None
                        else os.environ.__setitem__(name, old))

    def received(self, kind=None):
        try:
            with open(self.log_file, encoding="utf-8") as stream:
                items = [json.loads(line) for line in stream if line.endswith("\n")]
        except OSError:
            return []
        return [i for i in items if kind is None or i["type"] == kind]

    def wait(self, predicate, timeout=10.0):
        self.loop.run_until(predicate, timeout)


class HelperTest(ProcessCase):
    def test_full_session(self):
        self.session.toggle()
        self.wait(lambda: self.received("scroll"))
        start = self.received("_start")[0]
        self.assertEqual(start["cwd"], os.path.realpath(os.path.expanduser("~")))
        self.assertNotIn("PYTHONHASHSEED", start["python_vars"])
        self.assertEqual([i["type"] for i in self.received()][1:6],
                         ["hello", "config", "show", "render", "scroll"])
        self.view.text = "# é ✓ \U0001F389\n" + "x" * 3000000
        self.session.view_saved(self.view)
        self.session.view_modified(self.view)
        self.wait(lambda: any(len(r["text"]) > 3000000 for r in self.received("render")))
        self.assertEqual(self.received("render")[-1]["text"], self.view.text)
        self.wait(lambda: self.host.helper_logs)
        self.assertEqual(self.host.helper_logs[0], "fake helper started")
        self.session.shutdown()
        self.processes[0].join()
        self.assertEqual(self.processes[0].popen.returncode, 0)
        self.assertEqual(self.received("_exit")[0]["reason"], "quit")

    def test_events_from_helper(self):
        self.view.text = "\n".join(
            ["line"] * 30
            + ['!!emit {"type": "scroll", "line": 7}',
               '!!emit {"type": "open", "path": "/tmp/b.md", "fragment": "f"}',
               '!!emit {"type": "closed"}'])
        self.session.toggle()
        self.wait(lambda: self.host.opened and not self.session.visible)
        self.assertEqual(self.view.position, (0.0, 140.0))
        self.assertEqual(self.host.opened, [("/tmp/b.md", "f", self.view.id())])

    def test_garbage_and_unknown_messages(self):
        self.environ("FAKE_ACE_MODE", "garbage")
        self.session.toggle()
        self.wait(lambda: self.received("render"))
        text = "\n".join(self.host.logs)
        self.assertEqual(text.count("invalid line from helper"), 3)
        self.assertIn("from_the_future", text)
        self.assertEqual(self.session.state, READY)

    def test_crash_once_restarts(self):
        self.view.text = "!!crash-once %s\nbody" % os.path.join(self.temp, "marker")
        self.session.toggle()
        self.wait(lambda: len(self.received("_start")) == 2 and self.received("scroll")
                  and len(self.received("render")) == 2)
        self.assertEqual(self.host.statuses, [messages.STOPPED_RESTARTING])
        self.assertEqual(self.host.errors, [])

    def test_crash_loop_stops_after_three_restarts(self):
        self.view.text = "!!crash"
        self.session.toggle()
        self.wait(lambda: self.host.errors, 20)
        self.assertEqual(self.host.errors, [messages.STOPPED_TOO_OFTEN])
        self.assertEqual(len(self.received("_start")), 4)

    def test_exit_before_ready(self):
        self.environ("FAKE_ACE_MODE", "exit_now")
        self.session.toggle()
        self.wait(lambda: self.host.errors, 20)
        self.assertEqual(self.host.errors, [messages.STOPPED_TOO_OFTEN])

    def test_fatal(self):
        self.environ("FAKE_ACE_MODE", "fatal")
        self.session.toggle()
        self.wait(lambda: self.host.errors)
        self.processes[0].join()
        self.assertEqual(self.host.errors, ["AceMarkdownLive: bundle missing"])
        self.assertEqual(len(self.processes), 1)

    def test_mismatch_sends_quit(self):
        self.environ("FAKE_ACE_MODE", "protocol_2")
        self.session.toggle()
        self.wait(lambda: self.host.errors and self.received("_exit"))
        self.assertEqual([i["type"] for i in self.received()],
                         ["_start", "hello", "quit", "_exit"])

    def test_handshake_timeout_stops_helper(self):
        self.environ("FAKE_ACE_MODE", "no_ready")
        self.session.toggle()
        started = time.monotonic()
        self.wait(lambda: self.host.errors)
        self.assertGreaterEqual(time.monotonic() - started, 4.9)
        self.processes[0].join()
        self.assertEqual(self.host.errors, [messages.DID_NOT_START])

    def test_hung_helper_is_killed(self):
        self.environ("FAKE_ACE_MODE", "ignore_quit")
        self.session.toggle()
        self.wait(lambda: self.received("render"))
        started = time.monotonic()
        self.session.shutdown()
        self.assertLess(time.monotonic() - started, 0.1, "shutdown must not block")
        self.processes[0].join()
        self.assertLess(self.processes[0].popen.returncode, 0)

    def check_message_is_dropped(self, bad_value, error_name):
        self.session.toggle()
        self.wait(lambda: self.received("scroll"))
        process = self.processes[0]
        process.send({"type": "scroll", "view_id": 1, "line": bad_value})
        self.wait(lambda: any(error_name in line for line in self.host.logs))
        process.send(protocol.hide())
        self.wait(lambda: self.received("hide"), 3)
        self.assertEqual(len(self.processes), 1, "no restart")
        self.assertIsNone(process.popen.poll())
        self.assertIn("dropped scroll", "\n".join(self.host.logs))

    def test_value_error_payload_is_dropped(self):
        self.check_message_is_dropped(float("nan"), "ValueError")

    def test_type_error_payload_is_dropped(self):
        self.check_message_is_dropped({1, 2}, "TypeError")

    def test_spawn_error(self):
        bad = os.path.join(self.temp, "bad")
        with open(bad, "w") as stream:
            stream.write("not a program")
        os.chmod(bad, 0o755)
        self.host.config = {"helper_path": bad}
        self.session.toggle()
        self.assertEqual(self.host.errors, [messages.DID_NOT_START])


if __name__ == "__main__":
    unittest.main()
