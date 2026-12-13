"""The package session against the real helper and renderer. Opt-in.

Skipped when the app is not built. A local run uses the invisible test mode
(architecture section 6.1): no window shows and the focus does not change.

  ACE_TEST_INVISIBLE  1 or 0 selects the mode. Without it, the mode is visible
                      only if CI is set. Do not use 0 on your own Mac.
  ACE_HELPER_APP    the .app bundle. Default: build/AceMarkdownLive Preview.app
  ACE_RENDERER_DIR  renderer folder, if not the one in the app or in helper/
"""
import os
import time
import unittest

import support
from support import FakeHost, FakeView, UiLoop

from ace_markdown_live import discovery, protocol
from ace_markdown_live.process import HelperProcess
from ace_markdown_live.session import Session

ROOT = os.path.dirname(support.PLUGIN)
APP = os.environ.get("ACE_HELPER_APP") or os.path.join(ROOT, "build", discovery.APP_NAME)
EXECUTABLE = discovery.find_helper(APP, default_apps=())[0]


INVISIBLE_ARGUMENT = "--test-invisible"


def invisible_mode(environ=os.environ):
    """The same selection as helper/scripts/test_helper.py."""
    value = environ.get("ACE_TEST_INVISIBLE", "")
    if value in ("0", "1"):
        return value == "1"
    return not environ.get("CI")


def knows_invisible_mode(executable):
    """A helper ignores an unknown argument. An older build then shows its
    window. Thus, read the binary before the test starts it."""
    with open(executable, "rb") as stream:
        return INVISIBLE_ARGUMENT.encode() in stream.read()


def helper_arguments():
    arguments = renderer_arguments()
    return arguments + [INVISIBLE_ARGUMENT] if invisible_mode() else arguments


def renderer_arguments():
    """Return the helper arguments, or None if there is no renderer."""
    override = os.environ.get("ACE_RENDERER_DIR")
    if override:
        return ["--renderer-dir", os.path.abspath(override)]
    if os.path.isfile(os.path.join(APP, "Contents", "Resources", "renderer", "index.html")):
        return []
    source = os.path.join(ROOT, "helper", "Resources", "renderer")
    if os.path.isfile(os.path.join(source, "index.html")):
        return ["--renderer-dir", source]
    return None


class ModeTest(unittest.TestCase):
    def test_selection(self):
        for environ, expected in (
                ({}, True), ({"CI": "true"}, False),
                ({"CI": "true", "ACE_TEST_INVISIBLE": "1"}, True),
                ({"ACE_TEST_INVISIBLE": "0"}, False)):
            self.assertEqual(invisible_mode(environ), expected, environ)


@unittest.skipUnless(EXECUTABLE, "the helper app is not built (make helper)")
@unittest.skipIf(renderer_arguments() is None, "no renderer bundle")
class RealHelperTest(unittest.TestCase):
    def test_session_with_the_real_helper(self):
        if invisible_mode() and not knows_invisible_mode(EXECUTABLE):
            self.skipTest("the helper has no invisible test mode; build it again (make helper)")
        loop = UiLoop()
        view = FakeView("# Title\n\n" + "A paragraph.\n\n" * 100,
                        path=os.path.join(support.HERE, "fixtures", "run.md"))
        host = FakeHost(view, {"helper_path": APP})
        messages, processes, sent = [], [], []

        def spawn(executable, on_message, *args):
            def record(message):
                messages.append(message)
                on_message(message)

            process = HelperProcess(executable, record, *args, extra_args=helper_arguments())
            send = process.send

            def record_send(message):
                sent.append(message)
                send(message)

            process.send = record_send
            processes.append(process)
            return process

        session = Session(host, loop.schedule, process_class=spawn,
                          find_helper=lambda path, packages: (EXECUTABLE, []))

        def cleanup():
            session.shutdown()
            for process in processes:
                process.join()

        self.addCleanup(cleanup)

        def of(kind):
            return [m for m in messages if m["type"] == kind]

        def settle(seconds):
            end = time.monotonic() + seconds
            loop.run_until(lambda: time.monotonic() > end)

        def rendered():
            return [(m["rev"], m["view_id"]) for m in of("rendered")]

        session.toggle()
        loop.run_until(lambda: rendered(), 30)
        self.assertEqual(of("ready")[0]["protocol"], protocol.PROTOCOL)
        self.assertTrue(of("ready")[0]["renderer_version"])
        self.assertEqual(rendered(), [(1, view.id())])

        # A package scroll makes no echo.
        view.position = (0.0, 800.0)
        loop.run_until(lambda: protocol.scroll(view.id(), 40.0) in sent, 5)
        settle(1.0)  # an echo would arrive in this time
        self.assertEqual(of("scroll"), [])

        # A stale rev gets no "rendered".
        processes[0].send(protocol.render(1, view.id(), None, None, "t", "stale", None))
        settle(1.0)
        self.assertEqual(rendered(), [(1, view.id())])

        # An edit gets one "rendered", and the session releases the slot.
        for rev in (2, 3):
            view.text += "more\n"
            session.view_modified(view)
            loop.run_until(lambda: rendered()[-1][0] == rev, 1.5)
        self.assertEqual([r for r, _ in rendered()], [1, 2, 3])

        session.shutdown()
        processes[0].join()
        self.assertEqual(processes[0].popen.returncode, 0)
        self.assertEqual((host.errors, len(processes)), ([], 1))
        self.assertFalse([line for line in host.logs if "invalid line" in line])


if __name__ == "__main__":
    unittest.main()
