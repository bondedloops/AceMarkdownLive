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
        entries = [(e["caption"], e["command"]) for e in load("AceMarkdownLive.sublime-commands")]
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

    def test_main_menu_files_exist(self):
        def files(item):
            if isinstance(item, dict):
                base = item.get("args", {}).get("base_file")
                if base:
                    yield base.replace("${packages}/AceMarkdownLive/", "")
                item = item.get("children", [])
            for child in item if isinstance(item, list) else []:
                yield from files(child)

        names = list(files(load("Main.sublime-menu")))
        self.assertEqual(len(names), 2)
        for name in names:
            self.assertTrue(os.path.isfile(os.path.join(support.PLUGIN, name)), name)


if __name__ == "__main__":
    unittest.main()
