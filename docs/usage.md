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

The key binding is to be decided.

## 4. Use the preview

- Type in the editor. The preview updates. You do not have to save the file.
- Select a different Markdown tab. The preview shows that file.
- Scroll the editor. The preview scrolls to the same part.
- Scroll the preview. The editor scrolls to the same part.
- Click a link to a different `.md` file. Sublime Text opens that file.

### 4.1 What the preview shows

The preview shows GitHub Flavored Markdown with the GitHub light style: tables, task lists, strikethrough, autolinks, alerts, footnotes, emoji shortcodes, front matter, highlighted code and Mermaid diagrams.

Differences from GitHub:

- The preview does not link `#123`, `@user` or commit IDs.
- A path that starts with `/` starts at the root of the git repository, as on GitHub. Outside a repository, it is an absolute path on the disk.
- An unsaved file does not show images with a relative path.
- There is no math support.

The preview removes unsafe HTML. Scripts in a document do not run.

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

## 7. Troubleshooting

- **The package shows "helper not found".** Install the helper with Homebrew (step 1 of section 2).
- **`brew install` fails with a compiler error.** Run `xcode-select --install`. Then run `brew install bondedloops/tap/ace-markdown-live` again.
