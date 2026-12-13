import json
import os
import stat
import tempfile
import unittest
from unittest import mock

import support
from support import FakeClock, FakeView

from ace_markdown_live import debounce, discovery, headings, messages, protocol, restart, scrollmath
from ace_markdown_live.process import OutgoingQueue


class ProtocolTest(unittest.TestCase):
    def test_one_line_per_message(self):
        data = protocol.encode(protocol.render(1, 2, None, None, "t", "a\nb c é", None))
        self.assertEqual(data.count(b"\n"), 1)
        self.assertTrue(data.endswith(b"\n"))
        self.assertEqual(protocol.decode(data)["text"], "a\nb c é")

    def test_lone_surrogate_does_not_raise(self):
        self.assertIsNotNone(protocol.decode(protocol.encode({"type": "x", "text": "a\ud800b"})))

    def test_decode_rejects_bad_lines(self):
        for line in (b"nope\n", b"[1]\n", b"{}\n", b'{"type": 1}\n', b"\xff\n", b"\n"):
            self.assertIsNone(protocol.decode(line), line)

    def test_message_fields_match_adr_003(self):
        self.assertEqual(protocol.hello("1.0"),
                         {"type": "hello", "protocol": 1, "package_version": "1.0"})
        self.assertEqual(set(protocol.config("free", False)),
                         {"type", "preview_position", "block_remote_images"})
        self.assertEqual(set(protocol.render(1, 2, "p", "b", "t", "x", 0.5)),
                         {"type", "rev", "view_id", "path", "base_dir", "title", "text", "line"})


class DebounceTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.fired = []
        self.debouncer = debounce.Debouncer(
            lambda: self.fired.append(round((self.clock.now - 100.0) * 1000)),
            self.clock.schedule, self.clock)

    def type_every(self, gap_ms, count, size):
        for _ in range(count):
            self.debouncer.change(size)
            self.clock.advance(gap_ms)

    def test_table(self):
        self.assertEqual(debounce.timing(0), (0.05, 0.25))
        self.assertEqual(debounce.timing(200 * 1024), (0.05, 0.25))
        self.assertEqual(debounce.timing(200 * 1024 + 1), (0.3, 1.0))
        self.assertEqual(debounce.timing(2 * 1024 * 1024), (0.3, 1.0))
        self.assertEqual(debounce.timing(2 * 1024 * 1024 + 1), (1.0, None))

    def test_trailing_50_ms(self):
        self.debouncer.change(10)
        self.clock.advance(49)
        self.assertEqual(self.fired, [])
        self.clock.advance(2)
        self.assertEqual(len(self.fired), 1)
        self.assertAlmostEqual(self.fired[0], 50, delta=1)

    def test_continuous_typing_fires_each_250_ms(self):
        self.type_every(30, 34, 10)  # about 1 s of typing
        self.clock.advance(100)
        gaps = [b - a for a, b in zip([0] + self.fired, self.fired)]
        self.assertGreaterEqual(len(self.fired), 4)
        self.assertLessEqual(max(gaps), 280)

    def test_medium_buffer(self):
        self.type_every(100, 25, 300 * 1024)
        self.assertEqual(len(self.fired), 2)
        self.assertAlmostEqual(self.fired[0], 1000, delta=2)

    def test_large_buffer_has_no_maximum_wait(self):
        self.type_every(500, 20, 3 * 1024 * 1024)
        self.assertEqual(self.fired, [])
        self.clock.advance(501)
        self.assertEqual(len(self.fired), 1)

    def test_flush_for_save(self):
        self.debouncer.flush()
        self.assertEqual(self.fired, [])
        self.debouncer.change(3 * 1024 * 1024)
        self.debouncer.flush()
        self.clock.advance(5000)
        self.assertEqual(self.fired, [0])

    def test_shorter_delay_after_longer_delay(self):
        self.debouncer.change(3 * 1024 * 1024)
        self.debouncer.change(10)
        self.clock.advance(60)
        self.assertEqual(len(self.fired), 1)


class ScrollTest(unittest.TestCase):
    def view(self, **kwargs):
        kwargs.setdefault("text", "\n".join("line %d" % i for i in range(50)))
        return FakeView(**kwargs)

    def test_top_line_with_word_wrap(self):
        view = self.view(wraps={2: 4})  # line 2 is at y 40..120
        for y, line in ((0, 0.0), (10, 0.5), (40, 2.0), (60, 2.25), (100, 2.75), (120, 3.0)):
            view.position = (0.0, float(y))
            self.assertAlmostEqual(scrollmath.top_line(view), line, msg=y)
            self.assertAlmostEqual(scrollmath.layout_y(view, line), y)

    def test_bottom_sends_line_count(self):
        view = self.view()
        view.position = (0.0, 50 * 20 - 100.0)
        self.assertEqual(scrollmath.top_line(view), 50.0)
        self.assertEqual(scrollmath.layout_y(view, 50.0), 900.0)
        self.assertEqual(scrollmath.layout_y(view, 999.0), 900.0)

    def test_last_line_span(self):
        view = self.view(wraps={49: 3}, viewport_height=20.0)
        view.position = (0.0, 49 * 20 + 30.0)
        self.assertAlmostEqual(scrollmath.top_line(view), 49.5)

    def test_dead_band(self):
        clock = FakeClock()
        sync = scrollmath.ScrollSync(clock)
        view = self.view()
        sync.reset(view)
        view.position = (0.0, 0.5)  # 0.025 lines
        self.assertIsNone(sync.poll(view))
        view.position = (0.0, 1.5)  # 0.075 lines from the last sent line
        self.assertAlmostEqual(sync.poll(view), 0.075)
        self.assertIsNone(sync.poll(view))

    def test_incoming_scroll_does_not_echo(self):
        clock = FakeClock()
        sync = scrollmath.ScrollSync(clock)
        view = self.view()
        sync.reset(view)
        view.position = (7.0, 0.0)
        sync.reset(view)
        self.assertTrue(sync.apply(view, 10.5))
        self.assertEqual(view.position, (7.0, 210.0))
        self.assertIsNone(sync.poll(view))
        view.position = (7.0, 230.0)  # late layout correction
        self.assertIsNone(sync.poll(view), "preview is the leader for 300 ms")
        clock.advance(301)
        view.position = (7.0, 300.0)
        self.assertAlmostEqual(sync.poll(view), 15.0)

    def test_editor_leader_ignores_preview(self):
        clock = FakeClock()
        sync = scrollmath.ScrollSync(clock)
        view = self.view()
        sync.reset(view)
        view.position = (0.0, 200.0)
        sync.poll(view)
        self.assertFalse(sync.apply(view, 3.0))
        self.assertEqual(view.position, (0.0, 200.0))
        clock.advance(301)
        self.assertTrue(sync.apply(view, 3.0))


class HeadingTest(unittest.TestCase):
    def test_github_slugs(self):
        for source, slug in (
                ("Hello, World!", "hello-world"),
                ("A  B", "a--b"),
                ("`foo_bar()` and **bold** _em_", "foo_bar-and-bold-em"),
                ("snake_case_name", "snake_case_name"),
                ("[Link](http://x.test/a_(b)) here", "link-here"),
                ("![logo](a.png) Title", "title"),
                ("<sub>low</sub> &amp; high", "low--high"),
                (":tada: Release 1.2.3", "tada-release-123"),
                ("Été – déjà vu", "été--déjà-vu"),
                ("`<T>` generics", "t-generics"),
                ("C++ / C#", "c--c"),
        ):
            self.assertEqual(headings.slugify(headings.heading_text(source)), slug, source)

    DOC = "\n".join([
        "---",                      # 0
        "title: x",                 # 1
        "# not a heading",          # 2
        "---",                      # 3
        "# Intro #",                # 4
        "```sh",                    # 5
        "# comment",                # 6
        "```",                      # 7
        "Setext",                   # 8
        "======",                   # 9
        "",                         # 10
        "## Intro",                 # 11
        "",                         # 12
        "    # indented code",      # 13
        "<!--",                     # 14
        "# hidden",                 # 15
        "-->",                      # 16
        "> ## Quoted",              # 17
        "- item",                   # 18
        "---",                      # 19
        '<a name="Custom"></a>',    # 20
        "Two",                      # 21
        "lines",                    # 22
        "---",                      # 23
        "## Intro-1",               # 24
    ])

    def test_headings_skip_code_and_front_matter(self):
        self.assertEqual(headings.anchors(self.DOC), [
            ("intro", 4), ("setext", 8), ("intro-1", 11), ("quoted", 17),
            ("two-lines", 21), ("intro-1-1", 24)])

    def test_find(self):
        find = headings.find_heading_line
        self.assertEqual(find(self.DOC, "intro"), 4)
        self.assertEqual(find(self.DOC, "#Intro-1"), 11)
        self.assertEqual(find(self.DOC, "user-content-setext"), 8)
        self.assertEqual(find(self.DOC, "custom"), 20)
        self.assertEqual(find("# Été\n", "%C3%A9t%C3%A9"), 0)
        self.assertEqual(find("a\r\n\r\n# Win\r\n", "win"), 2)
        for missing in ("nope", "", None, "comment", "hidden"):
            self.assertIsNone(find(self.DOC, missing), missing)


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = os.path.realpath(temp.name)

    def app(self, name, mode=0o755):
        app = os.path.join(self.temp, name, discovery.APP_NAME)
        executable = os.path.join(app, discovery.EXECUTABLE)
        os.makedirs(os.path.dirname(executable))
        with open(executable, "w") as stream:
            stream.write("#!/bin/sh\n")
        os.chmod(executable, mode)
        return app, executable

    def checkout(self, name="checkout", folder="plugin", mode=0o755):
        """A checkout with a build and a Packages folder with the dev link."""
        source = os.path.join(self.temp, name, folder)
        os.makedirs(source)
        packages = os.path.join(self.temp, name + "-Packages")
        os.makedirs(packages)
        os.symlink(source, os.path.join(packages, "AceMarkdownLive"))
        app, executable = self.app(os.path.join(name, "build"), mode)
        return packages, app, executable

    def find(self, setting=None, packages=None, apps=()):
        return discovery.find_helper(setting, packages, apps)[0]

    def test_setting_wins_app_or_executable(self):
        app, executable = self.app("a")
        other, _ = self.app("b")
        packages = self.checkout()[0]
        for setting in (app, app + "/", executable):
            self.assertEqual(os.path.normpath(self.find(setting, packages, (other,))), executable)

    def test_tilde_in_setting(self):
        _, executable = self.app("home/x")
        with mock.patch.dict(os.environ, {"HOME": os.path.join(self.temp, "home")}):
            self.assertEqual(self.find("~/x/" + discovery.APP_NAME), executable)

    def test_development_checkout_before_installed_helper(self):
        packages, _, executable = self.checkout()
        installed, _ = self.app("installed")
        self.assertEqual(self.find(None, packages, (installed,)), executable)

    def test_development_link_through_links(self):
        packages, _, executable = self.checkout()
        alias = os.path.join(self.temp, "alias")
        os.symlink(os.path.realpath(os.path.join(packages, "AceMarkdownLive")), alias)
        os.remove(os.path.join(packages, "AceMarkdownLive"))
        os.symlink(alias, os.path.join(packages, "AceMarkdownLive"))
        self.assertEqual(self.find(None, packages), executable)

    def test_not_a_development_link(self):
        installed, executable = self.app("installed")
        other = self.checkout("other", folder="not-plugin")[0]
        folder = os.path.join(self.temp, "real-Packages")
        os.makedirs(os.path.join(folder, "AceMarkdownLive"))
        self.app(os.path.join("real-Packages", "build"))
        for packages in (other, folder, os.path.join(self.temp, "empty"), None):
            found, skipped = discovery.find_helper(None, packages, (installed,))
            self.assertEqual(found, executable, packages)
            self.assertEqual(skipped[1][0], "development checkout")
            self.assertIsNone(skipped[1][1])

    def test_bad_locations_fall_back_with_reasons(self):
        installed, executable = self.app("installed")
        _, not_executable = self.app("b", 0o644)
        empty = os.path.join(self.temp, "empty", discovery.APP_NAME)
        os.makedirs(empty)
        packages = self.checkout(mode=0o644)[0]
        for setting, reason in (("/no/such", "not found"), (not_executable, "not executable"),
                                (empty, "no executable in the bundle"), ("", "not set")):
            found, skipped = discovery.find_helper(setting, packages, (installed,))
            self.assertEqual(found, executable)
            self.assertEqual([item[2] for item in skipped], [reason, "not executable"])

    def test_not_found_lists_each_location(self):
        packages = os.path.join(self.temp, "Packages")
        found, skipped = discovery.find_helper("/no/such", packages, ("/no/such.app",))
        self.assertIsNone(found)
        self.assertEqual([discovery.describe(item) for item in skipped], [
            "helper_path setting: /no/such (not found)",
            "development checkout: the package folder is not a link",
            "installed helper: /no/such.app (not found)"])
        message = messages.not_found([discovery.describe(item) for item in skipped])
        for item in skipped:
            self.assertIn("- " + discovery.describe(item) + "\n", message)
        self.assertIn(messages.HELPER_INSTALL_COMMAND, message)

    def test_each_call_examines_the_disk_again(self):
        packages = os.path.join(self.temp, "Packages")
        os.makedirs(packages)
        app = os.path.join(self.temp, "installed", discovery.APP_NAME)
        self.assertIsNone(self.find(None, packages, (app,)))
        executable = self.app("installed")[1]
        self.assertEqual(self.find(None, packages, (app,)), executable)

    def test_default_location_is_the_installer_location(self):
        self.assertEqual(discovery.DEFAULT_APPS, (
            "~/Library/Application Support/AceMarkdownLive/AceMarkdownLive Preview.app",))

    def test_default_location_follows_home_at_each_call(self):
        for home in ("one", "two"):
            path = os.path.join(self.temp, home)
            with mock.patch.dict(os.environ, {"HOME": path}):
                found, skipped = discovery.find_helper(None)
                self.assertIsNone(found)
                self.assertEqual(skipped[-1][:2], ("installed helper", os.path.join(
                    path, "Library", "Application Support", "AceMarkdownLive",
                    discovery.APP_NAME)))
                executable = self.app(os.path.join(
                    home, "Library", "Application Support", "AceMarkdownLive"))[1]
                self.assertEqual(discovery.find_helper(None)[0], executable)

    def test_environment(self):
        self.assertEqual(discovery.helper_environment(
            {"PATH": "/bin", "PYTHONPATH": "x", "PYTHONHOME": "y"}), {"PATH": "/bin"})


class RestartTest(unittest.TestCase):
    def test_three_in_sixty_seconds(self):
        clock = FakeClock()
        policy = restart.RestartPolicy(clock)
        self.assertEqual([policy.allow() for _ in range(4)], [True, True, True, False])
        clock.advance(60001)
        self.assertTrue(policy.allow())
        policy.reset()
        self.assertEqual([policy.allow() for _ in range(4)], [True, True, True, False])


class QueueTest(unittest.TestCase):
    def drain(self, queue):
        queue.close()
        items = []
        while True:
            item = queue.get()
            if item is None:
                return items
            items.append(item)

    def test_coalescing_keeps_newest_render_and_scroll(self):
        queue = OutgoingQueue()
        queue.put(protocol.config("free", False))
        queue.put(protocol.render(1, 7, None, None, "t", "a", 4.0))
        queue.put(protocol.scroll(7, 1.0))
        queue.put(protocol.show())
        queue.put(protocol.render(2, 7, None, None, "t", "b", None))
        queue.put(protocol.scroll(7, 2.0))
        items = self.drain(queue)
        self.assertEqual([i["type"] for i in items], ["config", "show", "render", "scroll"])
        self.assertEqual((items[2]["rev"], items[2]["line"], items[3]["line"]), (2, 4.0, 2.0))


class PackageFilesTest(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(support.PLUGIN, name), encoding="utf-8") as stream:
            return stream.read()

    def jsonc(self, name):
        lines = [line for line in self.read(name).split("\n")
                 if not line.lstrip().startswith("//")]
        return json.loads("\n".join(lines))

    def test_resources_parse(self):
        self.assertEqual(self.read(".python-version").strip(), "3.8")
        self.assertEqual(self.jsonc("AceMarkdownLive.sublime-settings"), {
            "preview_position": "free", "block_remote_images": False, "helper_path": None})

    def test_pure_modules_do_not_import_sublime(self):
        folder = os.path.join(support.PLUGIN, "ace_markdown_live")
        for name in os.listdir(folder):
            if name.endswith(".py"):
                text = self.read(os.path.join("ace_markdown_live", name))
                self.assertNotRegex(text, r"(?m)^\s*(import|from) sublime", name)

    def test_messages(self):
        command = ("curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/"
                   "main/install.sh | bash")
        self.assertEqual(messages.INSTALL_COMMAND, command)
        for text in (messages.helper_too_old(0, 1), messages.package_too_old(2, 1)):
            self.assertIn("Run the install command again", text)
            self.assertIn("\n" + command, text)
        for text in (messages.helper_too_old(0, 1), messages.package_too_old(2, 1),
                     messages.not_found(["x: y"])):
            for gone in ("brew", "Package Control", "xcode-select"):
                self.assertNotIn(gone, text)
        self.assertTrue(stat.S_IMODE(os.stat(support.FAKE_HELPER).st_mode) & 0o100)


if __name__ == "__main__":
    unittest.main()
