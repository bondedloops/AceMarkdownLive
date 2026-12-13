"""The Sublime Text resource files agree with the commands (ADR-012)."""
import json
import os
import re
import unittest

import support

PREFIX = "ace_markdown_live_"


def load(name):
    """Sublime Text resources are JSON with // comment lines."""
    with open(os.path.join(support.PLUGIN, name), encoding="utf-8") as stream:
        return json.loads("".join(l for l in stream if not l.lstrip().startswith("//")))


def defined_commands():
    with open(os.path.join(support.PLUGIN, "AceMarkdownLive.py"), encoding="utf-8") as stream:
        names = re.findall(r"^class (AceMarkdownLive\w+)Command\(", stream.read(), re.M)
    return {re.sub(r"(?<!^)(?=[A-Z])", "_", n).lower() for n in names}


class ResourceTest(unittest.TestCase):
    def test_palette(self):
        entries = [(e["caption"], e["command"]) for e in load("AceMarkdownLive.sublime-commands")
                   if e["command"].startswith(PREFIX)]
        self.assertEqual(entries, [
            ("Markdown Preview: Open in AceMarkdownLive", PREFIX + "open_preview"),
            ("Markdown Preview: Close AceMarkdownLive", PREFIX + "close_preview"),
            ("Markdown Preview: Toggle AceMarkdownLive", PREFIX + "toggle_preview")])
        self.assertEqual({command for _, command in entries}, defined_commands())

    def test_key_binding_only_in_markdown(self):
        self.assertEqual(load("Default (OSX).sublime-keymap"), [{
            "keys": ["super+alt+m"], "command": PREFIX + "toggle_preview",
            "context": [{"key": "selector", "operator": "equal",
                         "operand": "text.html.markdown"}]}])

    def test_one_keymap(self):
        keymaps = [n for n in os.listdir(support.PLUGIN) if n.endswith(".sublime-keymap")]
        self.assertEqual(keymaps, ["Default (OSX).sublime-keymap"])

    def test_context_menu(self):
        self.assertEqual(load("Context.sublime-menu"), [
            {"caption": "Open in AceMarkdownLive", "command": PREFIX + "open_preview"}])

    # edit_settings shows the package file read-only next to the file in
    # Packages/User, which gets the changes of the user.
    PREFERENCES = [
        ("AceMarkdownLive.sublime-settings", "{\n\t$0\n}\n"),
        ("Default (OSX).sublime-keymap", "[\n\t$0\n]\n")]

    def check_preferences(self, entries):
        self.assertEqual([e["command"] for e in entries], ["edit_settings"] * 2)
        self.assertEqual([e["args"] for e in entries], [
            {"base_file": "${packages}/AceMarkdownLive/" + name, "default": default}
            for name, default in self.PREFERENCES])
        for name, _ in self.PREFERENCES:
            self.assertTrue(os.path.isfile(os.path.join(support.PLUGIN, name)), name)

    def test_main_menu_uses_edit_settings(self):
        package = load("Main.sublime-menu")[0]["children"][0]["children"][0]
        self.assertEqual(package["caption"], "AceMarkdownLive")
        self.assertEqual([e["caption"] for e in package["children"]],
                         ["Settings", "Key Bindings"])
        self.check_preferences(package["children"])

    def test_palette_preferences(self):
        entries = [e for e in load("AceMarkdownLive.sublime-commands")
                   if not e["command"].startswith(PREFIX)]
        self.assertEqual([e["caption"] for e in entries], [
            "Preferences: AceMarkdownLive Settings",
            "Preferences: AceMarkdownLive Key Bindings"])
        self.check_preferences(entries)

    def test_install_message(self):
        messages = load("messages.json")
        self.assertEqual(messages, {"install": "messages/install.txt"})
        with open(os.path.join(support.PLUGIN, messages["install"]), encoding="utf-8") as stream:
            text = stream.read()
        self.assertIn("brew install bondedloops/tap/ace-markdown-live", text)
        self.assertIn("\u2318\u2325M", text)

    def test_channel_entry(self):
        path = os.path.join(support.PLUGIN, "..", "packaging", "package-control", "entry.json")
        with open(path, encoding="utf-8") as stream:
            entry = json.load(stream)
        self.assertEqual(entry["name"], "AceMarkdownLive")
        self.assertEqual(entry["details"], "https://github.com/bondedloops/AceMarkdownLive")
        self.assertEqual(entry["labels"], ["markdown", "preview"])
        self.assertEqual(entry["releases"], [{
            "sublime_text": ">=4107", "platforms": ["osx-arm64"],
            "asset": "AceMarkdownLive.sublime-package"}])


if __name__ == "__main__":
    unittest.main()
