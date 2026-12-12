# AceMarkdownLive: Usage

Status: Draft. The package is not available yet. Last update: 2026-12-12.

This document uses ASD-STE100 Simplified Technical English.

## 1. Requirements

- macOS 26 (Tahoe) or later, on an Apple Silicon Mac. Intel Macs are not supported.
- Sublime Text 4.
- Homebrew.

## 2. Installation

1. Install the preview helper:

   ```sh
   brew install bondedloops/tap/ace-markdown-live
   ```

2. In Sublime Text, open the Command Palette.
3. Select **Package Control: Install Package**.
4. Select **AceMarkdownLive**.

You do not need Xcode.

> **Note:** Usually, Homebrew installs a prebuilt helper. If no prebuilt helper is available for your Mac, Homebrew compiles the helper. Compilation needs the Xcode Command Line Tools. If the installation fails with a compiler error, run `xcode-select --install`. Then do step 1 again.

## 3. Open the preview

1. Open a Markdown file in Sublime Text.
2. Open the Command Palette.
3. Select **AceMarkdownLive: Toggle Preview**.

The command shows the preview. Select the command again to hide the preview.

The package sets no key binding. To add one, open **Preferences > Package Settings > AceMarkdownLive > Key Bindings** and add, for example:

```json
[
    { "keys": ["super+alt+m"], "command": "ace_markdown_live_toggle_preview" }
]
```

If the preview never showed a Markdown file and the active file is not Markdown, the command shows a status message only.

## 4. Use the preview

- Type in the editor. The preview updates. You do not have to save the file.
- Select a different Markdown tab. The preview shows that file.
- Scroll the editor. The preview scrolls to the same part.
- Scroll the preview. The editor scrolls to the same part.
- Click a link to a different `.md` file. Sublime Text opens that file. If the link has a fragment, Sublime Text goes to the heading.
- If you select a tab that is not Markdown, the preview continues to show the last Markdown file.
- For a file of more than 2 MB (size in bytes of UTF-8), the preview updates when you save or when you stop typing for 1 second.

## 5. Settings

Open **Preferences > Package Settings > AceMarkdownLive > Settings**.

| Setting | Default | Description |
|---|---|---|
| `preview_position` | `"free"` | `"free"`, `"attach_right"` or `"attach_left"`. |
| `block_remote_images` | `false` | Set to `true` to stop the preview from loading `http` and `https` images. |
| `helper_path` | `null` | The path of the helper. Use it only if the package does not find the helper. |

## 6. Development

The repository has a `Makefile`. To see all targets, run:

```sh
make
```

Useful targets:

- `make test-plugin` runs the package tests. It needs only `python3`. It does not need Sublime Text. After `make helper`, it also runs a test with the real helper. This test shows the preview window for some seconds.
- `make package` makes `build/AceMarkdownLive.sublime-package`.
- `make dev-install` links `plugin/` into the Sublime Text `Packages` folder. `make dev-uninstall` removes the link.

## 7. Troubleshooting

- **The package shows "The preview helper is not installed".** Install the helper with Homebrew (step 1 of section 2). If the helper is in a different location, set `helper_path`.
- **The package shows "The preview helper did not start" or "stopped 3 times".** Open the Sublime Text console (**View > Show Console**). Lines from the helper start with `AceMarkdownLive helper:`. Then select **AceMarkdownLive: Toggle Preview** again.
- **`brew install` fails with a compiler error.** Run `xcode-select --install`. Then run `brew install bondedloops/tap/ace-markdown-live` again.
