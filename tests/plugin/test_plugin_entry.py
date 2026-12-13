"""Load AceMarkdownLive.py with stub sublime modules and drive it end to end."""
import ast
import glob
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest

import support
from support import FakeSettings, FakeView, Region, UiLoop

ST_LIB = "/Applications/Sublime Text.app/Contents/MacOS/Lib"


class FakeWindow:
    def __init__(self, stub):
        self.stub = stub
        self.views = []
        self.active = None

    def active_view(self):
        return self.active

    def add(self, view):
        view._window = self
        self.views.append(view)
        self.stub.views[view.id()] = view
        self.active = view
        return view

    def open_file(self, path):
        for view in self.views:
            if view.file_name() == path:
                self.active = view
                return view
        with open(path, encoding="utf-8") as stream:
            view = FakeView(stream.read(), path=path)
        view.loading = True
        return self.add(view)


def make_stubs(loop):
    sublime = types.ModuleType("sublime")
    sublime.views = {}
    sublime.settings_object = FakeSettings()
    sublime.dialogs, sublime.clipboard, sublime.statuses, sublime.errors = [], [], [], []
    sublime.window = FakeWindow(sublime)

    class MissingView:
        def is_valid(self):
            return False

    sublime.View = lambda view_id: sublime.views.get(view_id) or MissingView()
    sublime.Region = Region
    sublime.active_window = lambda: sublime.window
    sublime.load_settings = lambda name: sublime.settings_object
    sublime.set_timeout = loop.schedule
    sublime.status_message = sublime.statuses.append
    sublime.error_message = sublime.errors.append
    sublime.set_clipboard = sublime.clipboard.append
    sublime.packages = None
    sublime.packages_path = lambda: sublime.packages
    sublime.ok_cancel_dialog = lambda text, button: sublime.dialogs.append((text, button)) or True

    sublime_plugin = types.ModuleType("sublime_plugin")
    sublime_plugin.WindowCommand = type("WindowCommand", (), {})
    sublime_plugin.EventListener = type("EventListener", (), {})
    return sublime, sublime_plugin


def load_plugin():
    package = types.ModuleType("AceMarkdownLive")
    package.__path__ = [support.PLUGIN]
    sys.modules["AceMarkdownLive"] = package
    spec = importlib.util.spec_from_file_location(
        "AceMarkdownLive.AceMarkdownLive", os.path.join(support.PLUGIN, "AceMarkdownLive.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class EntryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = os.path.realpath(temp.name)
        self.log_file = os.path.join(self.temp, "received.jsonl")
        os.environ["FAKE_ACE_LOG"] = self.log_file
        os.environ["FAKE_ACE_MODE"] = "normal"
        self.addCleanup(os.environ.pop, "FAKE_ACE_LOG", None)
        self.addCleanup(os.environ.pop, "FAKE_ACE_MODE", None)
        self.loop = UiLoop()
        self.sublime, sublime_plugin = make_stubs(self.loop)
        saved = dict(sys.modules)
        self.addCleanup(self.restore_modules, saved)
        sys.modules["sublime"] = self.sublime
        sys.modules["sublime_plugin"] = sublime_plugin
        self.plugin = load_plugin()
        self.plugin.plugin_loaded()
        self.addCleanup(self.plugin.plugin_unloaded)
        self.listener = self.plugin.AceMarkdownLiveListener()
        self.command = self.new_command("Toggle")
        self.sublime.packages = os.path.join(self.temp, "Packages")
        self.sublime.settings_object["helper_path"] = support.FAKE_HELPER

    def new_command(self, name):
        command = getattr(self.plugin, "AceMarkdownLive%sPreviewCommand" % name)()
        command.window = self.sublime.window
        return command

    @staticmethod
    def restore_modules(saved):
        for name in list(sys.modules):
            if name not in saved and name.startswith(("AceMarkdownLive", "sublime")):
                del sys.modules[name]

    def received(self, kind):
        try:
            with open(self.log_file, encoding="utf-8") as stream:
                items = [json.loads(line) for line in stream if line.endswith("\n")]
        except OSError:
            return []
        return [i for i in items if i["type"] == kind]

    def write(self, name, text):
        path = os.path.join(self.temp, name)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        return path

    def test_toggle_edit_scroll_link_and_heading(self):
        other = self.write("b.md", "# One\n" + "text\n" * 20 + "## Deep Heading\n" + "t\n" * 20)
        source = "\n".join([
            "# Doc",
            '!!emit {"type": "open", "path": "%s", "fragment": "deep-heading"}' % other,
        ] + ["line"] * 30)
        view = self.sublime.window.add(FakeView(source, path=os.path.join(self.temp, "a.md")))
        self.listener.on_activated(view)  # before the first toggle: ignored
        self.command.run()
        self.loop.run_until(lambda: len(self.sublime.window.views) == 2)
        opened = self.sublime.window.active
        opened.loading = False
        self.listener.on_load(opened)
        self.loop.run_until(lambda: opened.position[1] == 420.0)
        self.assertEqual(opened.selection[0].a, opened.text_point(21, 0))
        self.loop.run_until(
            lambda: any(r["view_id"] == opened.id() for r in self.received("render")))

        opened.text += "typed"
        self.listener.on_modified(opened)
        self.loop.run_until(lambda: self.received("render")[-1]["text"].endswith("typed"))
        opened.position = (0.0, 200.0)
        self.loop.run_until(
            lambda: any(s["line"] == 10.0 for s in self.received("scroll")))

        self.sublime.settings_object["block_remote_images"] = True
        for callback in self.sublime.settings_object.callbacks.values():
            callback()
        self.loop.run_until(
            lambda: self.received("config")[-1]["block_remote_images"] is True)
        self.command.run()
        self.loop.run_until(lambda: self.received("hide"))
        self.listener.on_post_save(opened)
        self.listener.on_close(opened)
        self.plugin.plugin_unloaded()
        self.loop.run_until(lambda: self.received("quit"))
        self.assertEqual(self.sublime.errors, [])

    def test_not_found_dialog_copies_command(self):
        self.sublime.window.add(FakeView())
        self.sublime.settings_object["helper_path"] = "/no/such/helper"
        session = self.plugin._get_session()
        session._find_helper = lambda path, packages: discovery.find_helper(path, packages, ())
        discovery = sys.modules["AceMarkdownLive.ace_markdown_live.discovery"]
        self.command.run()
        self.loop.run_until(lambda: self.sublime.clipboard)
        self.assertEqual(self.sublime.clipboard,
                         ["curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/"
                          "main/install-helper.sh | bash"])
        text, button = self.sublime.dialogs[0]
        self.assertEqual(button, "Copy Command")
        self.assertIn(self.sublime.clipboard[0] + "\n", text)
        for gone in ("brew", "xcode-select"):
            self.assertNotIn(gone, text)
        self.assertIn("- helper_path setting: /no/such/helper (not found)", text)
        self.assertIn("- development checkout: the package folder is not a link", text)

    def test_commands_show_only_for_markdown(self):
        commands = [self.new_command(name) for name in ("Open", "Close", "Toggle")]
        loading = FakeView()
        loading.loading = True
        widget = FakeView()
        widget.settings()["is_widget"] = True
        for view in (None, FakeView(markdown=False), loading, widget):
            self.sublime.window.active = view
            for command in commands:
                self.assertEqual((command.is_visible(), command.is_enabled()), (False, False))
        self.sublime.window.add(FakeView())
        for command in commands:
            self.assertEqual((command.is_visible(), command.is_enabled()), (True, True))

    def test_open_and_close_commands(self):
        self.sublime.window.add(FakeView())
        opener, closer = self.new_command("Open"), self.new_command("Close")
        closer.run()  # the preview was never opened: no session
        self.assertIsNone(self.plugin._session)
        opener.run()
        self.loop.run_until(lambda: self.received("render"))
        opener.run()  # visible already: shows again, does not hide
        self.loop.run_until(lambda: len(self.received("show")) == 2)
        self.assertEqual(self.received("hide"), [])
        self.sublime.window.add(FakeView(markdown=False))
        self.assertEqual((closer.is_visible(), closer.is_enabled()), (False, True))
        closer.run()
        self.loop.run_until(lambda: self.received("hide"))
        self.assertFalse(closer.is_enabled())
        closer.run()
        self.assertEqual(self.sublime.errors, [])

    def test_open_missing_file(self):
        self.plugin.SublimeHost().open_link("/no/such.md", None, 1)
        self.assertIn("File not found", self.sublime.statuses[0])
        self.assertEqual(self.sublime.window.views, [])


@unittest.skipUnless(os.path.isdir(ST_LIB), "Sublime Text is not installed")
class RealApiTest(unittest.TestCase):
    """The sublime API names that the package uses exist in the installed build."""

    def sources(self):
        import zipfile
        found = {}
        for path in glob.glob(ST_LIB + "/python3*/*.py"):
            with open(path, encoding="utf-8") as stream:
                found.setdefault(os.path.basename(path), stream.read())
        for path in glob.glob(ST_LIB + "/python3*.zip"):
            with zipfile.ZipFile(path) as archive:
                for name in ("sublime.py", "sublime_plugin.py"):
                    if name in archive.namelist():
                        found.setdefault(name, archive.read(name).decode("utf-8"))
        return found

    def test_names(self):
        sources = self.sources()
        if "sublime.py" not in sources:
            self.skipTest("sublime.py is not readable in this build")
        classes, functions = {}, set()
        for node in ast.parse(sources["sublime.py"]).body:
            if isinstance(node, ast.FunctionDef):
                functions.add(node.name)
            elif isinstance(node, ast.ClassDef):
                classes[node.name] = {
                    n.name for n in node.body if isinstance(n, ast.FunctionDef)}
        for name in ("active_window", "load_settings", "set_timeout", "status_message", "packages_path",
                     "error_message", "set_clipboard", "ok_cancel_dialog"):
            self.assertIn(name, functions)
        for name in ("id", "buffer_id", "file_name", "name", "is_valid", "is_loading", "window",
                     "settings", "match_selector", "set_status", "erase_status", "sel", "size",
                     "substr", "rowcol", "text_point", "line_height", "text_to_layout",
                     "layout_to_text", "layout_extent", "viewport_extent", "viewport_position",
                     "set_viewport_position"):
            self.assertIn(name, classes["View"], name)
        self.assertTrue({"active_view", "open_file"} <= classes["Window"])
        self.assertTrue({"add_on_change", "clear_on_change", "get"} <= classes["Settings"])


if __name__ == "__main__":
    unittest.main()
