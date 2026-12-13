# AceMarkdownLive: Usage

Status: Draft. The package is not available yet. Last update: 2026-12-12.

This document uses ASD-STE100 Simplified Technical English.

## 1. Requirements

- macOS 26 (Tahoe) or later, on an Apple Silicon Mac. Intel Macs are not supported.
- Sublime Text 4.

## 2. Installation

Run this command in Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash
```

The command installs the Sublime Text package and the preview helper. You do not need Homebrew, Package Control, Xcode or an administrator password.

- Update: run the same command again.
- Install a specific version: add `-s -- --version 0.1.0` after `bash`.
- Remove: add `-s -- --uninstall` after `bash`.

## 3. Open the preview

1. Open a Markdown file in Sublime Text.
2. Do one of these steps:
   - Push ⌘K, then M.
   - Push ⌘⇧P, type `preview`, and select **Markdown Preview: Open in AceMarkdownLive**.
   - Right-click in the file and select **Open in AceMarkdownLive**.

The Command Palette has these commands. They show only when a Markdown file is active:

| Command | Action |
|---|---|
| **Markdown Preview: Open in AceMarkdownLive** | Show the preview. |
| **Markdown Preview: Close AceMarkdownLive** | Hide the preview. |
| **Markdown Preview: Toggle AceMarkdownLive** | Show or hide the preview. ⌘K, M does the same. |

To change the key binding, open **Preferences > Package Settings > AceMarkdownLive > Key Bindings**, or select **Preferences: AceMarkdownLive Key Bindings** in the Command Palette. Write your bindings in the right file (`Packages/User/Default (OSX).sublime-keymap`).

### 3.1 Try a development build

You do not need Homebrew for this. The package finds the helper in the checkout.

```sh
make helper dev-install
```

Then open `docs/architecture.md` in Sublime Text and push ⌘K, then M. To remove the package link, run `make dev-uninstall`.

## 4. Use the preview

- Type in the editor. The preview updates. You do not have to save the file.
- Select a different Markdown tab. The preview shows that file.
- Scroll the editor. The preview scrolls to the same part.
- Scroll the preview. The editor scrolls to the same part.
- Click a link to a different `.md` file. Sublime Text opens that file. If the link has a fragment, Sublime Text goes to the heading.
- If you select a tab that is not Markdown, the preview continues to show the last Markdown file.
- For a file of more than 2 MB (size in bytes of UTF-8), the preview updates when you save or when you stop typing for 1 second.

### 4.1 What the preview shows

The preview shows GitHub Flavored Markdown with the GitHub light style: tables, task lists, strikethrough, autolinks, alerts, footnotes, emoji shortcodes, front matter, highlighted code and Mermaid diagrams.

Differences from GitHub:

- The preview does not link `#123`, `@user` or commit IDs.
- A path that starts with `/` starts at the root of the git repository, as on GitHub. Outside a repository, it is an absolute path on the disk.
- An unsaved file does not show images with a relative path.
- There is no math support.

The preview removes unsafe HTML. Scripts in a document do not run.

## 5. Settings

Do one of these steps:

- Open **Preferences > Package Settings > AceMarkdownLive > Settings**.
- Push ⌘⇧P and select **Preferences: AceMarkdownLive Settings**.

Sublime Text shows two files. The left file contains the defaults and you cannot change it. Write your settings in the right file. That file is `Packages/User/AceMarkdownLive.sublime-settings`. A package upgrade does not change it.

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

- `make test-plugin` runs the package tests. It needs only `python3`. It does not need Sublime Text. After `make helper`, it also runs a test with the real helper. On your Mac, this test uses the invisible test mode: it shows no window and does not take the focus. It is skipped if the built helper is too old for this mode.
- `make package` makes `build/AceMarkdownLive.sublime-package`.
- `make dev-install` links `plugin/` into the Sublime Text `Packages` folder. `make dev-uninstall` removes the link.

### 6.1 Preview helper

The helper needs only the Xcode Command Line Tools. Xcode is not necessary.

- Build `build/AceMarkdownLive Preview.app`:

  ```sh
  helper/scripts/build.sh          # add --clt to use only the Command Line Tools
  ```

- Run all automatic helper checks:

  ```sh
  helper/scripts/test.sh           # options: --clt, --no-build, --skip-focus-control, --renderer-dir DIR, --out DIR
  ```

  - On your Mac, the run uses the invisible test mode (architecture section 6.1). It shows no window, it does not activate an application, and it does not take the focus.
  - In the invisible mode, the checks that need a visible window are `SKIP`: window on screen, focus, frame persistence, and attach. CI runs them.
  - Do not set `ACE_TEST_INVISIBLE=0` on your Mac. The visible mode shows windows and activates the helper one time. It is for CI only.
  - In the visible mode, the focus check activates the helper one time, then gives the focus back. Use `--skip-focus-control` to prevent this. The focus result is then `INCONCLUSIVE`. If the screen is locked, the focus result is `INCONCLUSIVE`.
  - The results and the snapshots are in `build/helper-test/` (or in the `--out` folder).
  - If `helper/Resources/renderer/` exists (or with `--renderer-dir DIR`), the scroll, link and image checks also run with the real renderer. Their names start with `real renderer:`.

- Change the version:
  1. Edit the file `VERSION` in the repository root (one line, for example `0.2.0`). It is the source of the version. `build.sh` writes it into the helper bundle.
  2. Write the same value into `plugin/ace_markdown_live/__init__.py` (`__version__`) and into `renderer/package.json` and the two root `version` fields of `renderer/package-lock.json`. Then run `make bundle`. Only the version strings in `helper/Resources/renderer/` change.
  3. Run `helper/scripts/test.sh`. The check "version: other components agree with VERSION" fails if a value is different.

- Run the renderer checks in `WKWebView`:

  ```sh
  npm --prefix renderer run test:webkit
  ```

  The window is invisible and the process does not take the focus. You can continue your work during the run. CI also runs the checks with an opaque window.

- Test the installer (`install.sh`, `install-helper.sh`) after a build. The tests use a temporary HOME and a fake local release. They do not change your installation:

  ```sh
  python3 -m unittest discover -s tests/installer -t tests/installer -v
  ```

- Make the release files from a build, and run `install.sh` against them in a temporary HOME:

  ```sh
  helper/scripts/release-files.sh          # writes build/release/
  helper/scripts/verify-install.sh build/release
  ```

- Change the application icon: change `docs/assets/icon.svg`, copy it to `helper/Resources/AppIcon.svg`, and run `helper/scripts/test.sh`. `build.sh` makes `AppIcon.icns` from the SVG.

- Make a release: follow `docs/release.md`.

- Show the version of an installed helper:

  ```sh
  ~/Library/Application\ Support/AceMarkdownLive/AceMarkdownLive\ Preview.app/Contents/MacOS/AceMarkdownLivePreview --version
  ```

## 7. Troubleshooting

- **The package shows "The preview helper is not installed".** The message shows each location that the package examined, and the reason. Install the helper: `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash`. For a development build, run `make helper`. If the helper is in a different location, set `helper_path`. Then open the preview again. A restart of Sublime Text is not necessary.
- **The package shows "The preview helper did not start" or "stopped 3 times".** Open the Sublime Text console (**View > Show Console**). Lines from the helper start with `AceMarkdownLive helper:`. Then open the preview again (section 3).
- **A click on a link to a local file shows the file in Finder, but does not open it.** This is a safety rule. The preview opens only some file types directly (for example images, PDF, text, CSV, office documents, audio and video). It shows all other files in Finder, for example HTML files, SVG files and scripts. Open the file from Finder if you trust it.
- **The console shows "The preview page did not start".** The preview page did not load in 5 seconds. The message contains the page error. Run the install command again (section 2). If the problem stays, report the message.
