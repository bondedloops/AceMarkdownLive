"""The package session against the real helper and renderer. Opt-in.

Skipped when the app is not built. The test shows the preview window for some
seconds and does not take the focus.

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


@unittest.skipUnless(EXECUTABLE, "the helper app is not built (make helper)")
@unittest.skipIf(renderer_arguments() is None, "no renderer bundle")
class RealHelperTest(unittest.TestCase):
    def test_session_with_the_real_helper(self):
        loop = UiLoop()
        view = FakeView("# Title\n\n" + "A paragraph.\n\n" * 100,
                        path=os.path.join(support.HERE, "fixtures", "run.md"))
        host = FakeHost(view, {"helper_path": APP})
        messages, processes = [], []

        def spawn(executable, on_message, *args):
            def record(message):
                messages.append(message)
                on_message(message)

            process = HelperProcess(executable, record, *args, extra_args=renderer_arguments())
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
        settle(1.0)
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
