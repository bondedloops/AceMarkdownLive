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

### 6.1 Preview helper

The helper needs only the Xcode Command Line Tools. Xcode is not necessary.

- Build `build/AceMarkdownLive Preview.app`:

  ```sh
  helper/scripts/build.sh          # add --clt to use only the Command Line Tools
  ```

- Run all automatic helper checks:

  ```sh
  helper/scripts/test.sh           # options: --clt, --no-build, --skip-focus-control, --renderer-dir DIR
  ```

  - The run shows a preview window for some seconds.
  - The focus check activates the helper one time, then gives the focus back. Use `--skip-focus-control` to prevent this. The focus result is then `INCONCLUSIVE`.
  - If the screen is locked, the focus result is `INCONCLUSIVE`.
  - The results and the snapshots are in `build/helper-test/`.

- Show the version of an installed helper:

  ```sh
  "/opt/homebrew/opt/ace-markdown-live/AceMarkdownLive Preview.app/Contents/MacOS/AceMarkdownLivePreview" --version
  ```

## 7. Troubleshooting

- **The package shows "helper not found".** Install the helper with Homebrew (step 1 of section 2).
- **`brew install` fails with a compiler error.** Run `xcode-select --install`. Then run `brew install bondedloops/tap/ace-markdown-live` again.
