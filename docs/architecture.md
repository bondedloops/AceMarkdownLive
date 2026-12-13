# AceMarkdownLive: Architecture

Status: Draft for v1. Last update: 2026-12-12 (helper implementation: ADR-003, ADR-005, ADR-007 to ADR-011, sections 3 and 6).

This document uses ASD-STE100 Simplified Technical English.
The ADRs in section 4 record each architecture decision.
All ADRs have the status "Accepted". The open questions and risks are in `docs/requirements.md`, section 5.

## 1. Overview

AceMarkdownLive has three components:

1. **Sublime Text package** (`AceMarkdownLive`). Python. Installed by the installer (ADR-013).
2. **Preview helper** (`AceMarkdownLive Preview.app`). Swift, AppKit and WebKit. Installed by the installer (ADR-013).
3. **Renderer bundle**. JavaScript and CSS. It operates inside the WebKit view of the helper.

```mermaid
flowchart LR
    subgraph ST["Sublime Text"]
        P["AceMarkdownLive package<br/>(Python plugin)"]
    end
    subgraph H["AceMarkdownLive Preview.app"]
        W["Native window<br/>(AppKit)"]
        V["WKWebView"]
        R["Renderer bundle<br/>(markdown-it, GitHub CSS,<br/>highlight.js, Mermaid)"]
        W --> V --> R
    end
    P -- "stdin: JSON lines<br/>(hello, config, render, scroll, show, hide, quit)" --> H
    H -- "stdout: JSON lines<br/>(ready, rendered, scroll, open, closed, log, error)" --> P
```

## 2. Components

### 2.1 Sublime Text package

- It finds the helper (see ADR-007).
- It starts one helper process for each Sublime Text instance. It starts the helper when the user opens the preview.
- It sends the buffer text of the active Markdown view to the helper.
- It sends the scroll position of the editor to the helper.
- It receives scroll positions and link requests from the helper. It applies them to Sublime Text.
- It identifies a Markdown view by the scope `text.html.markdown`.
- It has a reader thread for the helper stdout, a reader thread for the helper stderr, and a writer thread for the helper stdin. It applies changes to Sublime Text with `sublime.set_timeout`. It never writes to the pipe on the UI thread.
- The protocol, the helper process control and the scroll mapping are in pure Python modules. These modules do not import `sublime`. Thus, the unit tests run without Sublime Text.

### 2.2 Preview helper

- It is a macOS application bundle. It has no Dock icon (activation policy "accessory", `LSUIElement` in `Info.plist`).
- It shows one window. The window contains one `WKWebView`.
- It loads the renderer bundle from the application resources into memory when it starts (see ADR-007, "Upgrade while the helper runs").
- It reads commands on stdin. It writes events on stdout. It writes diagnostics on stderr.
- When stdin closes, the helper stops. Thus, the helper stops when Sublime Text stops.
- It serves the renderer files and local images to the web view through custom URL scheme handlers.
- It controls link navigation. It does not let the web view navigate away from the preview.
- It does not take the keyboard focus when it updates.
- Source: `helper/`. The pure logic (protocol constants, CSP, link rules, window placement, revision gate) is in the library target `AceMarkdownLiveCore`. It has no AppKit or WebKit dependency. The executable target `AceMarkdownLiveCoreChecks` checks this logic without XCTest.

### 2.3 Renderer bundle

- `markdown-it` with these plugins: footnotes, task lists, GitHub alerts, emoji, front matter, GitHub-compatible heading anchors.
- `github-markdown-css` (light).
- `highlight.js` for code blocks.
- `mermaid` for diagrams.
- `DOMPurify` for HTML sanitization.
- Each block element gets the attributes `data-source-line` and `data-source-line-end` from the markdown-it source map. Scroll synchronization uses these attributes (see ADR-004).
- The bundle is built with `npm` and `esbuild`. The built files are in the repository (see ADR-006).

Source files in `renderer/src/`:

| File | Content |
|---|---|
| `markdown.js` | Markdown to HTML. No DOM. |
| `scroll-math.js` | The mapping between lines and pixels (ADR-004). No DOM. |
| `urls.js` | Image URL changes. No DOM. |
| `sanitize.js` | DOMPurify configuration (ADR-010). |
| `page.js` | `window.AceRenderer`, Mermaid, scroll synchronization, links. |
| `page.css`, `index.html` | The page. |

#### Third-party notices (D-36, change 2026-12-12)

The build writes two files from one data set: `helper/Resources/renderer/LICENSES.txt` and `THIRD_PARTY_NOTICES.md` in the repository root. `build:check` compares both.

A package is in the list only if its code or its style sheet is in the bundle. The build does not use the dependency list for this. It uses two sources:

- Our code: the inputs in the esbuild metafile that put bytes into the output. Also the two packages with a style sheet in `renderer.css`.
- Mermaid: the build adds the prebuilt `mermaid.min.js`, and esbuild cannot see its content. The build reads `mermaid.min.js.map`. The map gives each package and its version. Some of these packages are inside the prebuilt parser files. The build finds them from the path comments in the map.
- Packages inside prebuilt files: some prebuilt files contain other packages and no map shows them. `roughjs` contains `hachure-fill`, `path-data-parser`, `points-on-curve` and `points-on-path`. `@upsetjs/venn.js` contains `fmin`. The table `EMBEDDED` in `renderer/notices.mjs` lists them. The build stops when the version of the outer package changes.

Limit: a package can also have copied source code of other authors in its own files (for example, `cytoscape`). The list has the license of the package. It does not have a separate entry for copied code.

The version in the list is the version in the bundle. It can be different from the installed version (for example, Mermaid contains DOMPurify 3.4.17 and the renderer contains DOMPurify 3.5.1). If a version is not installed, its license files are in `renderer/third-party/`. The command `npm --prefix renderer run licenses:fetch` downloads them from the npm registry. Run it after a dependency update. `fastdom` has no license file: the command takes the "License" section of its README.

Each entry has all license files and `NOTICE` files of the package. The build stops if a package has no license file, has no license name, or has an "OR" license without a choice. Choices:

| Package | License expression | Choice |
|---|---|---|
| DOMPurify | `MPL-2.0 OR Apache-2.0` | Apache-2.0 |
| elkjs | `EPL-2.0 OR GPL-3.0-or-later` | EPL-2.0 |

The source code of elkjs is at <https://github.com/kieler/elkjs>. The build stops if `renderer.js`, `LICENSES.txt` or `THIRD_PARTY_NOTICES.md` contains an absolute home folder path of a build computer.

Versions (2026-12-12): markdown-it 15.0.3, markdown-it-footnote 4.0.0, markdown-it-task-lists 2.1.1, markdown-it-emoji 3.1.0 with the `gemoji` list, github-slugger 2.0.0, github-markdown-css 5.9.0, highlight.js 11.12.0 (all languages), mermaid 12.4.1, DOMPurify 3.5.1, yaml 2.9.1, esbuild 0.28.2. `package.json` pins exact versions. The lockfile is in the repository.

Decisions for GitHub fidelity:

- GitHub alerts, front matter, one-tilde strikethrough and heading IDs are our own small rules. Reason: the available plugins do not agree with GitHub. For example, a GitHub alert needs the marker alone on its line, and it must be at the top level.
- A heading ID uses the shortcode name of an emoji (`## :rocket: Start` gives `rocket-start`), as GitHub does.
- Raw HTML uses the GFM "disallowed raw HTML" filter. Thus, `<script>`, `<style>` or `<iframe>` show as text, and an unclosed tag does not remove the rest of the document.
- Autolinks: URLs with a scheme, `www.` and email addresses. A bare domain is not a link.
- `mermaid.js` is the prebuilt file `dist/mermaid.min.js`, joined before our code. This is the file that the spike verified (R-02).

## 3. Repository layout

Status: Confirmed (2026-12-12).

```
.
├── Makefile                       # Development tasks. Default target: help. See section 7.
├── docs/                          # Live documentation.
├── plugin/                        # Sublime Text package. This folder is the package root.
│   ├── .python-version            # Plugin host selection. Content: "3.8".
│   ├── AceMarkdownLive.py         # Entry point: commands and event listeners.
│   ├── ace_markdown_live/         # Pure Python modules: protocol, helper process, scroll mapping.
│   ├── AceMarkdownLive.sublime-settings
│   ├── AceMarkdownLive.sublime-commands
│   ├── Default (OSX).sublime-keymap
│   ├── Context.sublime-menu
│   └── Main.sublime-menu
├── helper/                        # Swift package for the preview helper.
│   ├── Package.swift              # SwiftPM. Deployment target macOS 26. No XCTest.
│   ├── Info.plist                 # Bundle metadata. Copied into the .app bundle.
│   ├── Sources/AceMarkdownLiveCore/        # Pure logic. No AppKit, no WebKit.
│   ├── Sources/AceMarkdownLivePreview/     # The helper executable (AppKit, WebKit).
│   ├── Sources/AceMarkdownLiveCoreChecks/  # Self-checks of the pure logic. Not installed.
│   ├── scripts/build.sh           # Build the .app bundle (ADR-011 entry point).
│   ├── scripts/test.sh            # Build and run all helper checks (ADR-011 entry point).
│   ├── scripts/test_helper.py     # The self-verifying test driver that test.sh runs.
│   ├── scripts/stub-renderer/     # Small page with the ADR-011 interface. Tests only.
│   ├── scripts/release-files.sh   # Makes the release files of ADR-013 from a build.
│   ├── scripts/verify-install.sh  # Runs install.sh against release files in a temporary HOME.
│   ├── Sources/AceMarkdownLiveIconRender/  # Renders AppIcon.svg into an iconset. build.sh runs it. Not installed.
│   ├── Resources/AppIcon.svg      # Application icon. A copy of docs/assets/icon.svg (D-34).
│   └── Resources/renderer/        # Built renderer bundle (committed, ADR-006).
├── renderer/                      # Renderer source (JavaScript, package.json, package-lock.json).
├── install.sh                     # curl installer: package and helper (ADR-013).
├── install-helper.sh              # curl installer: helper only. Same file as install.sh, except the mode line.
├── .github/workflows/ci.yml       # CI: helper build with the Command Line Tools, helper tests, renderer bundle check.
├── .github/workflows/release.yml  # Release files on a v* tag (draft release). Dry run on pull requests. docs/release.md.
├── tests/
│   ├── fixtures/                  # Markdown fixtures and expected HTML snapshots.
│   ├── installer/                 # Tests of install.sh and install-helper.sh (ADR-013).
│   └── plugin/                    # Package tests, fake helper and the `make run` driver.
└── build/                         # Build output. Not in git.
```

- The spike prototype (`spike/`, PR #1) is removed. `helper/scripts/test.sh` has all its checks (2026-12-12). The spike results stay in ADR-007, ADR-010 and in `docs/requirements.md`, section 5.2. The two `INFO` experiments of the spike are not repeated (see ADR-010, "Implementation"). The spike code is in the git history (commit `65baa0d`).

### 3.1 Package file

- Our package root is `plugin/`, not the repository root.
- `make package` makes `build/AceMarkdownLive.sublime-package`. This is a zip file of the content of `plugin/`.
- The release has this file. The installer puts it into `Installed Packages` (ADR-013).
- Change (2026-12-12, D-37): Package Control is not used. The install message files and the channel entry are removed.
- The package must operate when it is a zipped `.sublime-package` file. Thus, the plugin must not read its own files with `open()`. It uses `sublime.load_resource` if it must read a package file.

### 3.2 Python version of the plugin host

- `plugin/.python-version` contains `3.8`.
- Sublime Text build 4213 and later replaces the Python 3.8 plugin host with Python 3.14. Plugins that select 3.8 operate on 3.14 on these builds. Python 3.3 is disabled by default on these builds.
- Thus, the plugin code must operate on Python 3.8 and on Python 3.14. Use only Python 3.8 syntax. Do not use standard library modules that Python 3.12 or later removed.
- Sources: https://www.sublimetext.com/blog/articles/2025/05, https://www.sublimetext.com/download (build 4213 changelog), https://www.sublimetext.com/blog/articles/2021/05 (`.python-version`).

### 3.3 Minimum Sublime Text build

- Minimum build: 4107 (the first Sublime Text 4 stable build).
- Reason: all the APIs that the package uses are in build 4107: `ViewEventListener`, `view.viewport_position()`, `view.set_viewport_position()`, `view.layout_to_text()`, `view.text_to_layout()`, `view.visible_region()`, `sublime.set_timeout`, `sublime.set_clipboard`.
- The test matrix contains only the current stable build (D-20).

## 4. Architecture decision records

### ADR-001: Native preview window, not a Sublime Text view

- Status: Accepted (2026-12-12).
- Context: The minihtml engine of Sublime Text has no JavaScript and little CSS. It has no real tables.
- Decision: Show the preview in a separate native window with a WebKit view.
- Consequences: The preview is outside the Sublime Text window. Two-way scroll synchronization and the "follow active view" function compensate for this.
- Rejected options:
  - minihtml HTML sheet with Mermaid as pre-rendered PNG files. The quality is too low. It needs Node and a headless browser.
  - Local HTTP server and a browser tab. It operates, but the preview is a browser tab among other tabs.
  - JavaScript for Automation (`osascript`) window. It needs no binary, but it is fragile.

### ADR-002: Renderer is markdown-it inside WKWebView

- Status: Accepted (2026-12-12).
- Context: QuickMD has a native Swift parser. It has no interface for other applications. Its renderer is not the GitHub renderer.
- Decision: Use markdown-it with plugins and the GitHub CSS. Run Mermaid in the same web view.
- Consequences: The output is near to GitHub. Differences from GitHub are possible in edge cases. Tests compare fixtures with the GitHub output (see section 6).

### ADR-003: Communication through stdin and stdout with JSON lines

- Status: Accepted (2026-12-12).
- Context: The package and the helper must exchange messages in two directions.
- Decision: The package starts the helper as a child process (ADR-007). Each message is one JSON object on one line.
- Reasons:
  - No network port. No socket file. No port conflicts.
  - The life of the helper is the same as the life of the pipe.

#### Framing

- Each message is one UTF-8 JSON object, followed by one line feed (`\n`).
- The JSON encoder escapes line feeds in strings. Thus, a message never contains a raw line feed.
- Each message has the field `type`. The receiver ignores fields that it does not know.
- The receiver ignores a message with an unknown `type`. It writes a log entry. This lets a newer side add optional messages without a protocol change.
- The receiver ignores a line that is not valid JSON. It writes a log entry. It does not stop.
- stdout of the helper contains only protocol messages. At start, the helper duplicates file descriptor 1 for the protocol. Then it connects file descriptor 1 to stderr. Thus, a stray print from a library cannot corrupt the protocol.
- stderr of the helper contains diagnostics in plain text. The package copies each stderr line to the Sublime Text console with the prefix `AceMarkdownLive helper:`.

#### Versioning and handshake

- The protocol version is one integer, `protocol`. v1 uses `1`.
- A change that adds an optional field or an optional message type does not change `protocol`.
- A change that removes or changes the meaning of a field or a message increases `protocol`.
- The two sides must have the same `protocol` value. There is no negotiation.
- Sequence:
  1. The package starts the helper.
  2. The package sends `hello`.
  3. The helper sends `ready`. It always sends `ready`, also if the `protocol` values are different.
  4. If the values are the same, the package sends `config`, then `show`, then `render`, then `scroll`.
  5. If the values are different, the package sends `quit` and shows the mismatch message (ADR-007).
- If `ready` does not arrive in 5 seconds, the package stops the helper. It shows: "AceMarkdownLive: The preview helper did not start. See the Sublime Text console for details."
- The package sends no other message before `ready`.

#### Messages from the package to the helper

| `type` | Fields | Description |
|---|---|---|
| `hello` | `protocol: int`, `package_version: str` | The first message. |
| `config` | `preview_position: "free" \| "attach_right" \| "attach_left"`, `block_remote_images: bool` | Settings. The package sends it after `ready` and each time a setting changes. |
| `render` | `rev: int`, `view_id: int`, `path: str \| null`, `base_dir: str \| null`, `title: str`, `text: str`, `line: float \| null` | Full buffer text. `path` and `base_dir` are `null` for an unsaved buffer. `line` is the editor top line. It is not `null` only when `view_id` is different from the last `render`. |
| `scroll` | `view_id: int`, `line: float` | The editor top line (ADR-004). |
| `show` | (none) | Show the window. Do not take the focus. |
| `hide` | (none) | Hide the window. The process continues. |
| `quit` | (none) | Stop the process in an orderly sequence. |

#### Messages from the helper to the package

| `type` | Fields | Description |
|---|---|---|
| `ready` | `protocol: int`, `version: str`, `renderer_version: str` | The reply to `hello`. |
| `rendered` | `rev: int`, `view_id: int`, `ms: int`, `error: true` (optional) | The renderer is done with this `rev`. `ms` is the render time. It is also sent after a failed render (see "Render failure"). Then the field `error` is `true` (change 2026-12-12: optional field, no protocol change). The package releases the in-flight slot and writes a log entry. |
| `scroll` | `view_id: int`, `line: float` | The preview top line, after a user scroll in the preview (ADR-004). |
| `open` | `path: str`, `fragment: str \| null`, `view_id: int` | The user clicked a relative link to a `.md` file (ADR-009). `path` is absolute. |
| `closed` | (none) | The user closed the preview window. The helper hides the window. It does not stop. |
| `log` | `level: "debug" \| "info" \| "warning"`, `message: str` | The package writes it to the console. |
| `error` | `code: str`, `message: str`, `fatal: bool` | If `fatal` is `true`, the helper stops after this message. Codes: `renderer_missing` (fatal), `page_load_failed` (not fatal), `page_not_ready` (not fatal, see ADR-011 "pageReady watchdog"). |

- Line numbers are zero-based source line numbers, the same as markdown-it and `view.rowcol()`. A `float` value has a fractional part for a position inside a line (ADR-004).
- The draft field `origin` is removed. The direction of the pipe gives the origin.

#### Revisions and stale messages

- `rev` is one counter for each package session. It increases by one for each `render`, for all views. Thus, the order is also correct when the user changes the view.
- The helper ignores a `render` with a `rev` that is not larger than the last `rev` that it received.
- The renderer can render asynchronously (Mermaid). Before it changes the page, it compares its `rev` with the last received `rev`. If a newer `rev` arrived, it discards its result.
- Render failure: if the render of the newest `rev` fails, the page sends `error` and then `rendered` with `error: true` (ADR-011). Thus, the package sends the next `render` without the 2 second delay. The page keeps the previous content. The package releases the in-flight slot and writes a log entry for `error: true`. `protocol` does not change.
- The package ignores a `scroll` or `open` event with a `view_id` that is not the view that the preview shows now.

#### Debounce and flow control

- The package uses a trailing debounce of 50 ms after the last change. During continuous typing, it sends a `render` at least each 250 ms. Thus, the preview updates while the user types (REQ-31).
- Not more than one `render` is in flight. The package sends the next `render` only after it receives `rendered` for the previous `rev`, or after 2 seconds.
- The writer thread keeps only the newest pending `render` and the newest pending `scroll`. It discards older pending messages of the same type.
- If the writer thread cannot encode a message (for example a non-finite number or a value that JSON does not have), it writes a log entry and drops only that message. stdin stays open and the thread continues. Only a write error on the pipe stops the writer thread.

#### Large buffers

- The package always sends the full buffer text. A pipe transfers 1 MB in a few milliseconds. The writer thread does the write, so a large write does not block the UI thread.
- The debounce delay increases with the buffer size:

  | Buffer size (UTF-8 bytes) | Debounce |
  |---|---|
  | Up to 200 KB | 50 ms (maximum wait 250 ms) |
  | 200 KB to 2 MB | 300 ms (maximum wait 1 s) |
  | More than 2 MB | The package sends `render` only when the user saves the file, or after 1 s without a change. The status bar shows "AceMarkdownLive: large file, slow updates". |

- These values are constants in the package. They are not settings (D-19).

#### Helper lifecycle

- Start: the package starts the helper when the user opens the preview for the first time in this Sublime Text session.
- Hide: when the user toggles the preview off, the package sends `hide`. The helper continues to run. Thus, the next "show" is fast.
- Plugin reload or package removal (`plugin_unloaded`): the package sends `quit` and closes stdin. If the helper does not stop in 1 second, the package terminates it (`SIGTERM`).
- Sublime Text exit or crash: the pipe closes. The helper reads end-of-file on stdin and stops in less than 1 second. As a second protection, the helper examines its parent process ID each 2 seconds. If the parent process ID changes, the helper stops.
- Helper crash: the stdout reader thread reads end-of-file. The package shows in the status bar: "AceMarkdownLive: The preview helper stopped. Restarting." Then it starts the helper again, and does the handshake again. Then it sends `config`, `show` (if the preview was visible), the newest `render` of the shown view and the last `scroll`.
- Restart limit: not more than 3 restarts in 60 seconds. After this limit, the package does not restart the helper. It shows: "AceMarkdownLive: The preview helper stopped 3 times. See the Sublime Text console for details." The next command that shows the preview (open or toggle) resets the counter.
- Fatal error: after an `error` with `fatal: true` (for example, the renderer bundle is missing), the package does not restart the helper. It shows the `message` of the error.

#### Test hooks (helper implementation, 2026-12-12)

- With the option `--test-hooks`, the helper also accepts messages with a `type` that starts with `test_` (for example `test_state`, `test_eval`, `test_snapshot`, `test_set_frame`, `test_activate_control`). It sends events with a `type` that starts with `test_`.
- With `--test-hooks`, the helper does not open a browser, a file or Finder. It sends `test_external` instead. Thus, the tests do not open other applications.
- Without `--test-hooks`, the helper ignores `test_` messages as unknown types. The package never uses this option.
- Only `helper/scripts/test_helper.py` uses the test hooks.

#### Implementation notes (2026-12-12)

- The helper sends `rendered` only one time for each `rev`. When it loads the page again (for example after a `block_remote_images` change), it applies the last `render` again, but it does not send `rendered` again.
- A `render` without an integer `rev` is ignored, with a `log` warning.
- JSON numbers decode as `NSNumber`. In Swift, the `NSNumber` values 0 and 1 also match the type `Bool`. Thus, the helper identifies a Boolean by its Core Foundation type, not with `is Bool` (a test found this error: `rev: 1` was rejected).
- If the protocol output pipe closes (`EPIPE`), the helper stops.

- Rejected options:
  - Local TCP or WebSocket server. It needs a port. Other local processes can connect to it.
  - Unix domain socket. It needs a socket file and a separate lifecycle.
  - Length-prefixed binary frames. JSON lines are sufficient and easy to debug.

### ADR-004: Two-way scroll synchronization with source line numbers

- Status: Accepted (2026-12-12).
- Context: REQ-40 to REQ-43. Sublime Text has no scroll event.
- Decision: Both sides exchange the source line at the top of the viewport, as a `float`. The renderer maps source lines to pixel positions with a table of anchors.

#### Editor position (package)

- While the preview is visible and the active view is a Markdown view, the package polls the viewport each 100 ms. It uses a chain of `sublime.set_timeout` calls on the UI thread.
- Each poll calls `view.viewport_position()` and compares the result with the last value. If the value is the same, the poll stops there.
- Cost: when the user does not scroll, each poll is one API call and one comparison. This is less than 0.1 ms, 10 times each second. When the preview is hidden, the polling stops.
- If the value changed, the package calculates the top line:
  1. `y_top` is the vertical viewport position.
  2. `pt = view.layout_to_text((0, y_top))`. `row = view.rowcol(pt)[0]`.
  3. `y_row` is the layout position of the start of `row`. `y_next` is the layout position of the start of `row + 1` (`view.text_to_layout(view.text_point(...))`).
  4. `line = row + (y_top - y_row) / (y_next - y_row)`, limited to the range 0 to 1 for the fraction.
- This calculation is correct with word wrap. One source line can have more than one layout row.
- Special cases:
  - If `y_top` is 0, the package sends `line = 0`.
  - If the bottom of the viewport is at the end of the layout, the package sends the line count of the buffer. The preview then scrolls to its bottom.
- The package sends `scroll` only if the change is 0.05 lines or more.

#### Anchor table (renderer)

- The renderer gives these attributes to each block element that has a markdown-it source map: `data-source-line` (first line) and `data-source-line-end` (first line after the block). Block elements: paragraph, heading, list item, blockquote, table row, fenced code block, indented code block, HTML block, horizontal rule, alert, footnote, front matter table, Mermaid container.
- After each render, the renderer makes a table of anchors. Each anchor has: `start`, `end`, `top`, `bottom` (pixel positions in the document).
- If anchors overlap (for example a list and its list items), the renderer uses the innermost anchor.
- The renderer makes the table again when the layout changes: a `ResizeObserver` on the content root calls the rebuild, one time for each animation frame. Layout changes include: an image loads, Mermaid completes a diagram, a font loads, the window size changes.

#### Editor line to preview position

- Find the anchor with `start <= line < end`. Then:
  - Fenced or indented code block: the code lines have the same height. GitHub CSS does not wrap lines in `pre`. Thus, `y = pre_content_top + (line - first_code_line) * code_line_height`. The fence lines map to the top and the bottom of the block.
  - All other blocks, including Mermaid: linear interpolation. `y = top + (line - start) / (end - start) * (bottom - top)`. A Mermaid diagram that has 40 source lines and is 300 px high maps the 40 lines to the 300 px.
- If the line is between two anchors (for example a blank line), interpolate between `bottom` of the previous anchor and `top` of the next anchor.
- If the line is before the first anchor, `y = 0`. If the line is after the last anchor, `y` is the maximum scroll position.
- The preview scrolls with `window.scrollTo` and no animation.

Implementation (`scroll-math.js`):

- The anchors become one list of points `(line, y)`. Both values never decrease. The two directions use this list. Thus, they are inverse.
- Innermost rule: a container gives a point only for a line that no inner anchor contains.
- Some blocks do not render in source order (a footnote that the file defines in the middle). The list does not include them.
- An HTML block element can contain later Markdown blocks (`<details>`). Its anchor ends at the top of the first of these blocks.
- A code block has the attribute `data-code-line` (the source line of its first code line). The line height is the measured content height divided by the number of code lines.

#### Preview position to editor line

- The renderer listens for scroll events. It sends not more than one `scroll` for each animation frame.
- It uses the inverse of the mapping above. Find the anchor with `top <= y < bottom`. Calculate `line` with the inverse formula. For a code block, use the code line height. Between anchors, interpolate between `end` of the previous anchor and `start` of the next anchor.
- The package receives `line`. It calculates the layout position: `row = floor(line)`, `y = y_row + (line - row) * (y_next - y_row)`. Then it calls `view.set_viewport_position((x, y), False)`. It keeps the horizontal position `x`.

#### Loop and jitter prevention

- Programmatic scrolls do not send events:
  - Preview: after a programmatic `scrollTo(y_target)`, the renderer ignores each scroll event with `abs(scrollY - y_target) < 2` px until a user input event occurs. There is no time limit, because an occluded window delivers events late.
  - Editor: after `set_viewport_position`, the package reads `view.viewport_position()` at once and stores it as the last value. Thus, the next poll sees no change.
- Leader rule: the side with the last user scroll is the leader for 300 ms. During this time, the other side does not send `scroll`.
- Dead band: a side does not send a change of less than 0.05 lines.
- Page details: user input events are `wheel`, `keydown`, `pointerdown` and `touchstart`. A fragment link click is also user input.
- Page details: the browser also scrolls, for example when the content shrinks and it limits the position. A scroll event is from the browser if the layout (document height or window size) changed and there was no user input in the last 500 ms. Then the page does not send `scroll` and applies the editor line again.
- Page details: all other scroll events are from the user. A scroll bar drag gives no input event in WebKit. Thus, a scroll with an unchanged layout must count as a user scroll (REQ-42). The first user scroll clears the programmatic target.
- Page details: if `scrollToLine` arrives while the preview is the leader, the page applies it at the end of the 300 ms. A new user scroll cancels it. Thus, the last editor position is not lost.
- Page details: a user scroll also changes the line that the page keeps for the next `render`.
- The `scroll` message is sent on the next frame, or after 100 ms if the window produces no frames.
- No smooth scroll animation on either side. An animation makes intermediate positions, and these can cause feedback.

#### Content updates

- The page builds the anchor table when it needs it, not on each frame. A `ResizeObserver`, an image load, a window resize or a change of the document height makes the table invalid.
- An open `<details>` element stays open after a `render` of the same view.
- After each `render`, the renderer does not keep the pixel position. It scrolls to the last editor line that it received. Thus, the preview stays aligned when content above the viewport changes height. This scroll is programmatic and does not send an event.
- When Mermaid or an image changes the layout after the render, the renderer applies the last editor line again, but only if the preview is not the leader.
- When the shown view changes, `render` contains the field `line`. The renderer uses it for the first paint.

- Consequences: The synchronization is exact at block boundaries and in code blocks. Inside other long blocks (paragraphs, tables, Mermaid diagrams), the position is interpolated.
- Rejected options:
  - Scroll percentage. It is not correct when the rendered heights of the blocks are different from the source heights (images, Mermaid, tables).
  - Sync of the cursor position only. REQ-41 needs scroll synchronization without a cursor change.
  - `on_selection_modified` as a scroll signal. The mouse wheel does not change the selection.

#### Package implementation decisions (2026-12-12)

- The package applies the leader rule to incoming messages also. It ignores a `scroll` from the helper if the user scrolled the editor in the last 300 ms. This is a second protection against an echo.
- A change of the editor position during the 300 ms after a helper `scroll` sends no `scroll`. The package stores the position.
- When the shown view changes, the package stores the new position and does not send `scroll`. The `render` field `line` gives the position to the helper.
- For the last source line, `y_next` is the layout position of the end of the buffer plus one line height.
- If the helper sends a `line` equal to or larger than the line count, the editor scrolls to its bottom.
- A `rendered` message with `error: true` (optional field, the render failed) releases the render slot as each `rendered` does. The package writes one console line. It does not send the same text again. The next change sends a new `render`.

### ADR-005: Distribution of the helper as a Homebrew formula with bottles

- **Superseded by ADR-013 (2026-12-12, D-37).** The text below is history.
- The files `packaging/homebrew/` (formula, tap files, scripts) are removed (2026-12-12). These parts stay valid: the findings (a) and (c) (no quarantine attribute from `curl`; the Command Line Tools build), "Application icon", and the root file `VERSION` as the one source of the version. The formula parts of "Version: one source of truth" are not valid. The release files must have the `VERSION` version (`helper/scripts/release-files.sh` checks the helper bundle).

- Status: Accepted (2026-12-12). Verification findings added (2026-12-12).
- Context: The project has no Apple Developer ID. Thus, the helper cannot be signed or notarized. macOS Gatekeeper blocks quarantined unsigned applications.
- Decision:
  - Publish a formula `ace-markdown-live` in the tap `bondedloops/homebrew-tap`.
  - Build bottles with GitHub Actions. Attach them to GitHub releases.
- Reasons:
  - `brew install` of a bottle does not set the quarantine attribute.
  - Homebrew gives an ad-hoc signature to the binaries on Apple Silicon.
  - If no bottle is available, Homebrew builds from source. This needs only the Xcode Command Line Tools (`swiftc` and the macOS SDK with AppKit and WebKit). Homebrew needs the Command Line Tools for its own installation. Thus, all Homebrew users have them. (See finding F-1: this last statement is not correct on Apple Silicon.)
- Rejected options:
  - Homebrew cask. A cask download is quarantined. Unsigned casks are not accepted.
  - Binary in the Package Control package. It is quarantined or blocked, and it is not signed.
  - Compilation by the package. It needs the Command Line Tools without Homebrew. It adds complexity.
- Verification: CI must build the helper on a runner with only the Command Line Tools. CI must not use Xcode for this build.
- Note: Helper unit tests that use XCTest need Xcode. Run them in CI only.
- Note: The repository is private until v1 (D-13). The formula cannot download a private source. Test the formula with a local tap until v1.

#### Verification results (2026-12-12)

Local evidence: Apple Silicon (arm64), Homebrew 7.0.21, Command Line Tools 27.2.

- (a) Bottles are not quarantined and run with an ad-hoc signature. **Confirmed.**
  - On the test machine, the binaries of the formulae `fd`, `bash` and `ast-grep` have no `com.apple.quarantine` attribute. They have only `com.apple.provenance`. This attribute does not cause a Gatekeeper block. `codesign -dv` shows `Signature=adhoc`.
  - Homebrew downloads with `curl`. `curl` does not set the quarantine attribute. Apple DTS: the Gatekeeper alert shows only if the file has the quarantine attribute, and Homebrew does not set it. Source: https://developer.apple.com/forums/thread/723134.
  - Apple Silicon needs a signature on each executable, but an ad-hoc signature is sufficient. Homebrew signs relocated Mach-O files ad hoc on Apple Silicon. Sources: https://github.com/Homebrew/brew/pull/23429, https://users.rust-lang.org/t/distributing-cli-apps-on-macos/70223.
  - A test executable that `swiftc` linked with only the Command Line Tools has the flags `adhoc,linker-signed`. Thus, the linker signs our executable. Homebrew does not have to sign it.
- (b) Policy on unsigned casks and `--no-quarantine`. **Confirmed. The rejection of the cask option is stronger now.**
  - Homebrew 5.0.0 (2025-11-12) deprecated `--no-quarantine` and `--quarantine`, "as Homebrew does not wish to easily provide circumvention to macOS security features". Casks without code signing are deprecated. Homebrew disables the `homebrew/cask` casks that fail Gatekeeper checks from September 2026. Source: https://brew.sh/2025/11/12/homebrew-5.0.0/.
  - "Acceptable Casks": executables that Gatekeeper can assess "must pass Homebrew's Gatekeeper checks and must not require System Integrity Protection or Gatekeeper to be disabled or bypassed". Source: https://docs.brew.sh/Acceptable-Casks.
- (c) `swiftc` and the macOS SDK with AppKit and WebKit are in the Command Line Tools. **Confirmed.**
  - `/Library/Developer/CommandLineTools/usr/bin/swiftc` exists. The SDK `/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk` contains `AppKit.framework` and `WebKit.framework`.
  - A test program that imports AppKit and WebKit and makes a `WKWebView` compiled and linked with `DEVELOPER_DIR=/Library/Developer/CommandLineTools`. SwiftPM (`swift build`, Swift 6.4.2) is also in the Command Line Tools.
  - Not in the Command Line Tools: `xctest`, `actool`, `ibtool`. Consequences: the XCTest note above is correct. The helper must not use asset catalogs or Interface Builder files. The application icon is an `.icns` file made with `iconutil` (part of macOS).
  - Homebrew: "Xcode or the CLT is required to build formulae from source". Source: https://docs.brew.sh/Installation.
- (d) Bottles in a third-party tap built by GitHub Actions. **Confirmed, with a limit while the repository is private.**
  - `brew tap-new bondedloops/homebrew-tap` makes the GitHub Actions workflows. On a pull request, `brew test-bot` builds the bottles. `brew pr-pull` (from the command line, from a label, or from the "brew pr-pull" workflow) uploads the bottles to GitHub Releases of the tap and writes the `bottle do` block. Use `--head-sha` for security. Sources: https://docs.brew.sh/How-to-Create-and-Maintain-a-Tap, https://brew.sh/2020/11/18/homebrew-tap-with-bottles-uploaded-to-github-releases/, https://docs.brew.sh/BrewTestBot.
  - `root_url` in the `bottle do` block sets the bottle download location. Source: https://docs.brew.sh/Bottles.
  - Limit: a user's `brew` downloads the formula `url` and the bottles without credentials. A private source repository and private release assets are not downloadable. Homebrew has tokens only for GitHub Packages (`HOMEBREW_GITHUB_PACKAGES_TOKEN`) and for OCI registries (`HOMEBREW_DOCKER_REGISTRY_TOKEN`). Source: https://docs.brew.sh/Manpage. Thus, the end-to-end bottle flow can operate only after the repositories become public (D-13).
  - Simpler alternative (fallback, not the default): one workflow in the source repository, on each tag: `brew install --build-bottle`, `brew bottle --json --root-url=<release URL>`, `brew bottle --merge --write`, upload the bottle to the release, push the formula to the tap. Use it only if `test-bot` and `pr-pull` cause problems.
  - Plan until v1: (1) CI of the source repository builds the helper with only the Command Line Tools. (2) `make brew-test` installs the formula from a local tap and a local source archive, with `--build-from-source`, then runs `brew test` and `brew audit`. (3) At v1, make the repositories public and run the `tap-new` workflows.

#### Local formula check (2026-12-12)

The repository is private (D-21). Thus, the check used a temporary local tap and a local source archive (`file://` URL). Homebrew 7.0.21, macOS 27.2.1, arm64.

- `brew style`: no offenses.
- `brew audit --strict`: no problems.
- `brew audit --strict --new --online`: 1 problem: "The homepage URL https://github.com/bondedloops/AceMarkdownLive is not reachable (HTTP status code 404)". Reason: the repository is private. This problem goes away when the repository becomes public.
- `brew install --build-from-source`: the build in the Homebrew build sandbox operates (F-4). Time: 11 seconds. Homebrew shows "Tier 3 configuration" on this machine (macOS 27.2.1).
- `brew test`: passes (`--version`, `codesign --verify --strict`). The installed binary has no quarantine attribute (only `com.apple.provenance`) and `Signature=adhoc`.
- Homebrew removes empty folders. A bundle without the renderer has no `Contents/Resources`. The signature stays valid.
- After the check, the formula, the tap and the trust entry were removed.

#### Findings (2026-12-12)

- **F-1: The Command Line Tools are not always installed with Homebrew.** On Apple Silicon, Homebrew installs bottles and casks without developer tools. "Xcode Command Line Tools are not required when installing bottles or casks on Apple Silicon." Sources: https://docs.brew.sh/Installation, https://docs.brew.sh/Support-Tiers. Thus, the claim "all Homebrew users have them" is not correct. Consequence: a user without a matching bottle must install the Command Line Tools for the source build. Mitigation: always publish an `arm64` bottle for the oldest supported macOS version. Homebrew uses a bottle for an older macOS version on a newer macOS version. The decision D-06 does not change.
- **F-2: Intel Macs are Tier 3.** Homebrew does not build new bottles for Intel macOS. macOS Tahoe 26 is the last macOS for Intel. Homebrew stops on Intel in or after September 2027. Sources: https://docs.brew.sh/Support-Tiers, https://brew.sh/2026/09/13/homebrew-7.0.0/. Consequence: v1 publishes only `arm64` bottles. Intel Macs are not supported (D-17).
- **F-3: Tap trust (Homebrew 6.0.0 and later).** Homebrew does not load a non-official tap that the user did not trust. `brew install user/repository/formula` with the full name trusts only that formula. Thus, the command of REQ-81 (`brew install bondedloops/tap/ace-markdown-live`) operates without an additional step. If a user runs `brew tap` and then a short name, the user must run `brew trust --formula bondedloops/tap/ace-markdown-live` first. Sources: https://docs.brew.sh/Tap-Trust, https://brew.sh/2026/06/11/homebrew-6.0.0/.
- **F-4: Build sandbox (Homebrew 7.0.0).** The build sandbox blocks reads of the home directory. The formula must not use files in the home directory. SwiftPM in a formula must use `swift build --disable-sandbox`, because a sandbox inside the Homebrew sandbox is not possible. `make brew-test` must prove that the source build operates. Source: https://brew.sh/2026/09/13/homebrew-7.0.0/.

#### Formula and bundle details

- The formula source is `packaging/homebrew/ace-markdown-live.rb`. At release time, `packaging/homebrew/release-formula.sh` writes the release `url` and `sha256` into a copy. The release workflow attaches this copy to the release. A person copies it into the tap (`docs/release.md`).
- `install`: `helper/scripts/build.sh --out buildpath/build` (SwiftPM, release configuration, `--disable-sandbox`), then `prefix.install "build/AceMarkdownLive Preview.app"`. No Node.js (ADR-006). Change (2026-12-12): the formula calls `build.sh` directly, not `make helper`. Reason: the formula then does not depend on the `Makefile`. The `Makefile` target `helper` calls the same script.
- `test`: run the executable with `--version`. It must print one JSON line with `version` and `protocol`. For a stable build, `version` must be the formula version. Then `codesign --verify --strict` on the bundle (R-03). The bundle name has a space: the test puts the executable path in quotes.
- `depends_on arch: :arm64` and `depends_on macos: :tahoe` (D-17, D-18).
- The `url` and `sha256` lines are placeholders until the first release tag. `make brew-test` replaces them with a local archive.
- `url` is the release asset `ace-markdown-live-VERSION.tar.gz` (`.../releases/download/vVERSION/ace-markdown-live-VERSION.tar.gz`). Change (2026-12-12): before, `url` was the tag archive of GitHub (`.../archive/refs/tags/vVERSION.tar.gz`). Reason: GitHub makes the tag archive on request and does not promise the same bytes for all time. A changed archive breaks the `sha256` of the formula. The release workflow makes the asset one time on the CI runner (`make dist`, `git archive`) and keeps it.
- `install` also puts the license texts into `share/doc/ace-markdown-live` (`doc.install`, D-36): `LICENSE`, `helper/Resources/renderer/LICENSES.txt` and `THIRD_PARTY_NOTICES.md`. `THIRD_PARTY_NOTICES.md` is optional until the renderer component adds it. The formula `test` makes sure that `LICENSE`, `LICENSES.txt` and `AppIcon.icns` exist.

#### Application icon (2026-12-12, D-34)

- Source: `helper/Resources/AppIcon.svg`. It is a copy of `docs/assets/icon.svg`. `test.sh` makes sure that the two files are the same.
- `build.sh` builds the tool `AceMarkdownLiveIconRender` (SwiftPM, AppKit). The tool reads the SVG with `NSImage` and writes the 10 PNG files of an iconset (16, 32, 128, 256 and 512 points, each at 1x and 2x, from 16 to 1024 pixels). It draws into an `NSBitmapImageRep` (sRGB). It needs no window server connection. Then `iconutil -c icns` makes `Contents/Resources/AppIcon.icns`. `Info.plist` has `CFBundleIconFile` = `AppIcon`.
- Only tools of macOS and of the Command Line Tools are used. No asset catalog (`actool` is not in the Command Line Tools, finding (c)).
- The output is the same for the same input. Two runs gave the same PNG files and the same `.icns` file, byte for byte.
- `test.sh` checks: `CFBundleIconFile`, the `.icns` file, the 10 image sizes (`iconutil -c iconset`), and 4 pixels of the 1024-pixel image (transparent corner, dark editor half, light preview half, blue sync circle).

#### Tap repository and release workflow (2026-12-12, D-33)

- `packaging/homebrew/tap/` has the files of the tap repository `bondedloops/homebrew-tap`: `README.md`, `.github/workflows/tests.yml`, `.github/workflows/publish.yml`, `.github/workflows/verify-install.yml` and `.github/dependabot.yml`. The workflows come from the templates of `brew tap-new` (Homebrew 7.0.21). Changes to the templates: `tests.yml` uses only `macos-26` (no Linux job, D-17, D-18). No `autobump.yml`: the release runbook changes the formula.
- `tests.yml`: on a pull request, `brew test-bot` builds and tests the bottle. `publish.yml`: `brew pr-pull` uploads the bottle to a GitHub release of the tap, writes the `bottle do` block and pushes to `main`. A person starts it from the Actions tab with the pull request number and the head commit SHA (`--head-sha`). Source: https://docs.brew.sh/How-to-Create-and-Maintain-a-Tap. `verify-install.yml` (added for D-24, not from a template): on a new `macos-26` runner, it installs the published formula as a user does. It fails if Homebrew does not pour a bottle, if `brew test` fails, if the signature does not verify, if the bundle has the quarantine attribute, or if the icon is missing.
- `packaging/homebrew/prepare-tap.sh TAP_CHECKOUT FORMULA` copies these files and the release formula into a tap checkout. It does not commit. It refuses a formula with the placeholder `sha256`.
- `.github/workflows/release.yml` in this repository:
  - On a tag `vMAJOR.MINOR.PATCH`: it stops if the tag is not `v` + `VERSION`. It makes `AceMarkdownLive.sublime-package` (`make package`), the source archive (`make dist`), the release formula (`release-formula.sh`) and `SHA256SUMS`. It installs the release formula from a local tap with the new archive (`--build-from-source`), then runs `brew test` and `brew audit --strict`. Then it makes a draft GitHub release with these files. The release notes come from the `CHANGELOG.md` section of the version.
  - On a pull request that changes release files, and from the Actions tab: the same build and checks (dry run). The files are a workflow artifact. It makes no release.
  - All release files are built on the CI runner (D-35).
- The runbook is `docs/release.md`.
- The build signs the bundle ad hoc (`codesign --force --sign -`). See R-03 in `docs/requirements.md`.
- The deployment target is macOS 26 (D-18). CI builds the `arm64` bottle on macOS 26. Homebrew uses this bottle on macOS 26 and later. See R-06 in `docs/requirements.md`.

#### Version: one source of truth (2026-12-12)

- The file `VERSION` in the repository root is the only source of the product version. Format: one line `MAJOR.MINOR.PATCH` (for example `0.1.0`), with a line end.
- `helper/scripts/build.sh` writes the value into `CFBundleShortVersionString` of the bundle. `helper/Info.plist` has the placeholder `0.0.0`. `--version` and `ready.version` read the bundle value. `build.sh` stops if `VERSION` is not valid.
- The formula `install` stops if `VERSION` is not the formula version (stable builds). The formula `test` compares `--version` with the formula version. The `url` tag must be `v` + `VERSION`.
- Request to `st-plugin` (owner of `Makefile` and `plugin/`): `make dist` must name the archive from `VERSION`. The package version (`plugin/ace_markdown_live/__init__.py`) must be the same value, or must be read from `VERSION`. Request to `renderer-bundle`: `renderer/package.json` uses the same value.
- `test.sh` checks: `VERSION` = `Info.plist` = `--version`, the formula `url` and the install check. If `plugin/` or `renderer/` exist, it also checks that their versions are the same as `VERSION`.
- To change the version: edit `VERSION`, then the formula `url` tag. Then run `helper/scripts/test.sh`.

### ADR-006: The built renderer bundle is in the repository

- Status: Accepted (2026-12-12).
- Context: The Homebrew build must not need Node.js.
- Decision: Commit the built renderer files to `helper/Resources/renderer/`. Keep the source and the lockfile in `renderer/`. The target `make bundle` builds the files again.
- Consequences: CI must make sure that the committed bundle is the same as a new build (`make bundle-check`). The check compares in memory and does not change the working tree (entry point `npm --prefix renderer run build:check`, owner `renderer-bundle`).

### ADR-007: The package finds and starts the helper

- Status: Accepted (2026-12-12).

#### Discovery

- The helper is the application bundle `AceMarkdownLive Preview.app`. Its executable is `Contents/MacOS/AceMarkdownLivePreview`. The executable name has no space.
- The package examines these locations, in this sequence. It uses the first location that has an executable file:
  1. The setting `helper_path`. The value can be the `.app` bundle or the executable in it. A `~` at the start is expanded.
  2. Development checkout (D-31, change 2026-12-12): if the package folder (`sublime.packages_path()/AceMarkdownLive`) is a symbolic link, the package resolves it. If the target is `<checkout>/plugin`, the package uses `<checkout>/build/AceMarkdownLive Preview.app`.
  3. `~/Library/Application Support/AceMarkdownLive/AceMarkdownLive Preview.app` (the installer location, ADR-013, change 2026-12-12).
  - The Homebrew location is removed (D-37).
- The package examines the locations again at each start of the helper. It does not keep a result from an earlier start. Thus, an installation or `make helper` after a failed start operates without a restart of Sublime Text.
- A location operates only if the executable exists and has execute permission. A `.app` bundle without the executable is skipped, and the package writes the reason to the console.
- The package does not use `PATH`. A Sublime Text process that starts from the Dock does not have the shell `PATH`.

#### Start

- The package starts the executable directly as a child process:

  ```python
  subprocess.Popen(
      [executable, "--stdio"],
      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
      close_fds=True, cwd=os.path.expanduser("~"), env=env,
  )
  ```

- `env` is the environment of Sublime Text without the variables that start with `PYTHON`.
- The package does not use `open -a`. Reasons:
  - `open` starts the application through LaunchServices. The application is then not a child process. It has no pipes to the package.
  - The life of the application is not connected to Sublime Text.
  - LaunchServices can start a second instance or bring an old instance to the front.
- An AppKit application operates correctly when its bundle executable starts directly. `Bundle.main` finds the bundle from the executable path. `LSUIElement` and the activation policy "accessory" prevent a Dock icon.
- Without `--stdio`, the helper does not use the protocol. If the user opens the application in Finder, it shows this message:
  > AceMarkdownLive Preview starts from Sublime Text. Open a Markdown file in Sublime Text and push ⌘K, then M, or select "Markdown Preview: Open in AceMarkdownLive" in the Command Palette.

  Then it stops. Change (2026-12-12): the message names the key binding and the command caption of ADR-012.
- `--version` prints one JSON line (`{"version": "...", "protocol": 1}`) and stops. The installer uses it to examine the installed helper (ADR-013).
- Without `--stdio`, the helper writes the message to stderr, shows it in a dialog, and stops with the exit code 2.
- The version comes from `CFBundleShortVersionString` in the bundle. `build.sh` writes it from the root file `VERSION` (ADR-005, "Version: one source of truth"). The bundle ID is `dev.bondedloops.acemarkdownlive.preview`.

#### Command-line options (2026-12-12)

| Option | User | Description |
|---|---|---|
| `--stdio` | Package | Use the protocol on stdin and stdout (ADR-003). |
| `--version` | Formula test | Print one JSON line and stop. |
| `--test-hooks` | Tests only | Enable the `test_` messages (ADR-003, "Test hooks"). |
| `--renderer-dir DIR` | Tests only | Load the renderer from `DIR`, not from the bundle. The tests use the stub page or the renderer of another worktree. |
| `--frame-name NAME` | Tests only | Use another user defaults key for the free frame. Two helpers can then run at the same time. |
| `--no-alert` | Tests only | Without `--stdio`: do not show the dialog. |
| `--page-ready-timeout SECONDS` | Tests only | The time of the `pageReady` watchdog (ADR-011). Default: 5 seconds. |
| `--test-invisible` | Tests only | Invisible test mode (section 6.1, "Invisible test mode"). The window is transparent, it ignores the mouse, and it is off all screens. The helper never activates itself. |

- If the renderer files are missing, the helper sends `ready` (with `renderer_version: ""`), then `error` with `code: "renderer_missing"` and `fatal: true`. Then it stops with the exit code 3.

#### Verification with the spike (2026-12-12, R-05)

Evidence: `spike/README.md`. The test driver starts the bundle executable with `subprocess.Popen` and pipes, as above.

- Confirmed: `Bundle.main` is the `.app` bundle. The bundle ID and the `Info.plist` keys are available. `LSUIElement` and the activation policy `accessory` operate. `ready` arrives in approximately 400 ms.
- Confirmed: the window shows, and `WKWebView` renders. The scheme handlers, `callAsyncJavaScript` and `WKScriptMessageHandler` operate.
- Confirmed: when stdin closes, the helper stops in less than 30 ms.
- `show` uses `orderFrontRegardless()`. It does not call `NSApp.activate`. During `show` and 5 updates, the app stayed inactive and the window never became key or main.
- Not confirmed: the screen was locked during the run. A locked screen also blocks an explicit activation. Thus, the focus result is weak. The spike must run again with an unlocked screen (R-05 in `docs/requirements.md`).
- The helper must observe `NSApplication.didBecomeActiveNotification` and `NSWindow.didBecomeKeyNotification` in debug builds and write a `log` message. This makes a focus change visible in tests.
  - Implementation (2026-12-12): the helper always observes these notifications and `NSWindow.didBecomeMainNotification`. It writes each change to stderr, not as a `log` message: a user click on the preview correctly activates the helper, and a `log` message for each click is noise in the console. With `--test-hooks`, it also sends `test_focus_event`.
  - The test of REQ-35 has a positive control (D-25): the test activates the helper one time, explicitly. The no-focus result is `PASS` only if the detector sees this activation. If the console is locked or the control fails, the result is `INCONCLUSIVE`. After the control, the helper gives the focus back to the previous application.

#### Upgrade while the helper runs

- The installer replaces the bundle while the old helper can run (ADR-013). It renames the old bundle and then removes it. The process continues, but it cannot read files from the removed bundle.
- Thus, the helper reads all renderer files into memory when it starts. The scheme handler serves the renderer from memory.
- The next helper start uses the new bundle at the same path. Change (2026-12-12, D-37): before, this was the Homebrew `opt` path.
- If the renderer files are missing, the `renderer_missing` message gives the `install-helper.sh` command (change 2026-12-12, D-37; before: `brew reinstall`).

#### Messages

- Helper not found (REQ-83). A dialog with the buttons "Copy Command" and "Cancel":

  > AceMarkdownLive: The preview helper is not installed. Run this command in Terminal:
  >
  > `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash`
  >
  > Examined locations: (one line for each location of the discovery list, with the reason, for example "not set", "not found", "not executable") (REQ-106).

  "Copy Command" puts the `curl` command on the clipboard (D-22).
- Protocol mismatch, helper older than the package (helper `protocol` smaller):

  > AceMarkdownLive: The preview helper is too old (protocol H, the package needs protocol P). Run the install command again in Terminal:
  >
  > `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash`

- Protocol mismatch, helper newer than the package (helper `protocol` larger):

  > AceMarkdownLive: The package is too old for the preview helper (protocol H, the package needs protocol P). Run the install command again in Terminal:
  >
  > `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash`

- The package shows a mismatch message one time for each Sublime Text session. It stops the helper. The next command that shows the preview does the discovery and the handshake again.

### ADR-008: Preview window position

- Status: Accepted (2026-12-12).
- Decision:
  - Setting `preview_position`: `"free"` (default), `"attach_right"`, `"attach_left"`.
  - In the mode `"free"`, the helper keeps the window frame with an AppKit frame autosave name.
  - In the attach modes, the helper gets the frame of the Sublime Text window from `CGWindowListCopyWindowInfo`. The window bounds and the owner name are available without permissions. The helper examines the frame at a regular interval and moves its own window.
  - If there are many Sublime Text windows, the helper attaches to the frontmost window.
- Consequences: The package never moves the Sublime Text window (REQ-64). No Accessibility permission is necessary (REQ-65).

#### Implementation (2026-12-12)

- Free mode: the helper saves the window frame in the user defaults key `FreeFrame.main` each time the window moves or changes size, and before it stops. At start, it restores this frame if the frame is on a screen. Else it centers the window.
  - Change: the helper does not use the AppKit frame autosave name. Reason: a test found that AppKit moves a restored frame to a different screen when the screen configuration is different (two displays, locked console). The own key gives the same frame each time.
- Attach modes: a timer examines the target window each 100 ms. The timer operates only while the window is visible and the mode is an attach mode.
- Target window: the frontmost normal window (layer 0) of an ancestor process of the helper. The helper is a child of the Sublime Text plugin host, and the plugin host is a child of Sublime Text. Thus, the helper attaches to the window of its own Sublime Text instance (REQ-32). If no ancestor has a window, the helper uses the frontmost window with the owner name `Sublime Text`.
- Placement (`Placement.attachedFrame` in `AceMarkdownLiveCore`, Core Graphics coordinates):
  - The preview has the same top and height as the target, limited to the visible frame of the screen. The minimum height is 200 points.
  - The screen is the screen with the largest part of the target.
  - The width is the last width that the user set in an attach mode (user defaults key `AttachedWidth`, default 600 points), limited to the range 320 points to the screen width.
  - `attach_right`: the left edge of the preview is the right edge of the target. `attach_left`: the right edge of the preview is the left edge of the target.
  - If the preview does not fit on the screen, it moves to the screen edge and overlaps the target. The helper never moves or resizes the target (REQ-64).
- When the mode changes from an attach mode to `"free"`, the saved free frame comes back.
- Test finding: with a locked console, the window server bounds (`CGWindowListCopyWindowInfo`) and the AppKit frames can differ by a scale of approximately 0.98. The helper uses the window server bounds of the target, so the tests also use them.

### ADR-009: Links

- Status: Accepted (2026-12-12).
- Decision: The helper intercepts all navigation in the web view.
  - Relative link to a `.md` file: the helper sends `open` to the package. The package opens the file. If there is a fragment, the package finds the heading and goes to it.
  - Fragment in the same document: the web view scrolls to the heading.
  - `http` and `https` link: the helper opens the default browser.
  - Other local file: the helper opens it with the default application.

#### Heading search in the package (2026-12-12)

- The package finds the heading for a fragment in the text of the opened view. It does not use the renderer.
- It reads ATX headings and setext headings. It ignores fenced code blocks, indented code blocks, front matter and HTML comments.
- It makes the slug with the GitHub rules: remove inline Markdown syntax and HTML tags, change to lower case, remove all characters that are not letters, numbers, marks, `_`, `-` or space, then change each space to `-`. A second heading with the same slug gets `-1`, the next one `-2`.
- The match is not sensitive to case. The package decodes percent encoding and removes a `user-content-` prefix.
- If no heading matches, it looks for an HTML `id` or `name` attribute with the same value. If it finds nothing, it opens the file and shows a status message.
- If the file does not exist, the package does not make an empty view. It shows a status message.

#### Implementation and safety rules (2026-12-12)

- The rules are in `LinkResolver` (`AceMarkdownLiveCore`).
- The helper decodes the percent-encoded path one time. It removes the query (`?...`). It resolves `.` and `..`.
- A path that starts with `/` is relative to the root of the git repository that contains `base_dir` (a folder with `.git`), as on GitHub. Without a repository, it is an absolute path.
- The Markdown file extensions are: `md`, `markdown`, `mdown`, `mkd`, `mkdn`, `mdwn`, `mdtxt`, `mdtext`.
- A protocol-relative URL (`//host/path`) is an `https` URL (change 2026-12-12). The renderer uses the same rule for images.
- Only `http` and `https` URLs open in the browser. The helper ignores all other schemes (for example `javascript:`, `mailto:`, custom application schemes). Reason: a document must not start other applications through a URL scheme.
- `file:` URLs are local paths.
- Change for "other local file" (allowlist, 2026-12-12): the helper opens the file with the default application only if its extension is on an allowlist (`SafeOpen` in `AceMarkdownLiveCore`). All other local files are shown in Finder. Reason: a malicious document could otherwise start a script (for example a `.command` file) or open active content (for example an `.html` file that runs JavaScript in the browser from `file://`) with one click. A blocklist cannot list all such types.
  - Allowlist: images (`png`, `jpg`, `jpeg`, `gif`, `webp`, `heic`, `heif`, `tif`, `tiff`, `bmp`, `avif`), documents and plain data (`pdf`, `txt`, `text`, `csv`, `tsv`, `log`, `rtf`, `docx`, `xlsx`, `pptx`, `pages`, `numbers`, `key`, `odt`, `ods`, `odp`, `epub`), audio and video (`mp3`, `m4a`, `aac`, `wav`, `aif`, `aiff`, `flac`, `mp4`, `m4v`, `mov`).
  - Not on the allowlist, for example: `html`, `htm`, `xhtml`, `svg`, `xml`, `webarchive`, macro documents (`docm`, `xlsm`), `ics`, `vcf`, scripts, applications, installers.
  - The file must also be a regular file, not a package, and not executable. The helper applies the checks to the link name and to the final target of symbolic links.
- If the local file does not exist, the helper sends a `log` message.
- A relative link in an unsaved buffer (`base_dir` is `null`) is ignored.

### ADR-010: Security of the rendered document

- Status: Accepted (2026-12-12). Content Security Policy updated for D-16 (2026-12-12). Verified with the spike (2026-12-12).
- Decision:
  - DOMPurify removes scripts, event handlers and unsafe elements.
  - The web view page has a strict Content Security Policy.
  - The custom URL scheme handler for local files serves only image files.
  - The renderer runs no code from the document. The document cannot add scripts, styles from remote locations, frames, forms or objects.

#### URL schemes

- `ace-app:` serves the renderer files (HTML, JavaScript, CSS, fonts) from memory (ADR-007).
- `ace-file:` serves local images. It serves a file only if the file extension is one of: `png`, `jpg`, `jpeg`, `gif`, `webp`, `avif`, `bmp`, `ico`, `svg`. For all other files, it returns an error.
- An SVG file in an `<img>` element cannot run scripts.
- The renderer changes each relative image path to an `ace-file:` URL, relative to `base_dir`.
- markdown-it gives an encoded URL (for example `img%20dir/a.png`). The renderer decodes the relative path one time, then encodes the full path one time. Otherwise the path is encoded two times (`%2520`), and the image does not load (spike finding, 2026-12-12).

#### Content Security Policy

- The scheme handler sends `index.html` with a `Content-Security-Policy` HTTP header. The helper makes the header from the `block_remote_images` setting. A `<meta>` element is not used, because the policy changes with the setting.
- Policy with `block_remote_images: false` (default, D-16, REQ-72):

  ```
  default-src 'none';
  script-src ace-app:;
  style-src ace-app: 'unsafe-inline';
  img-src ace-app: ace-file: data: https: http:;
  font-src ace-app: data:;
  connect-src 'none';
  frame-src 'none';
  object-src 'none';
  base-uri 'none';
  form-action 'none'
  ```

- Policy with `block_remote_images: true` (REQ-73): the same, but `img-src ace-app: ace-file: data:`.
- `style-src 'unsafe-inline'` is necessary because Mermaid adds `<style>` elements and `style` attributes to its SVG. Scripts stay blocked. DOMPurify removes `<style>` elements and `style` attributes from the document HTML.
- `script-src` does not contain `'unsafe-inline'` or `'unsafe-eval'`. See R-02 in `docs/requirements.md`.
- Mermaid uses `securityLevel: "strict"`. Do not use `"sandbox"`: it renders into an `iframe`, and `frame-src 'none'` blocks it.
- The helper calls the renderer with `callAsyncJavaScript`. The page CSP does not apply to script that the native code injects. Thus, this call operates under `script-src ace-app:`.
- When the setting `block_remote_images` changes, the helper loads the page again with the new header. Then it applies the last `render` and the last `scroll`.
- When remote images are blocked, the renderer also changes each remote `<img>` into a placeholder that shows the `alt` text. The CSP is the protection. The placeholder only gives a better view. The page does not know the setting. It finds the blocked images from the `securitypolicyviolation` event.
- The page has `<meta name="referrer" content="no-referrer">`. Remote image requests do not send a `Referer` header.

#### App Transport Security

- App Transport Security blocks `http` loads in `WKWebView` by default. GitHub shows `http` images through its `https` image proxy. To show the same result, `Info.plist` sets `NSAppTransportSecurity` > `NSAllowsArbitraryLoadsInWebContent` to `true`. This affects only the web view. The CSP controls which loads the page can do.

- ATS does not apply to IP addresses. Thus, a test with `http://127.0.0.1` only cannot prove the ATS setting. Tests must also use a host name.

#### Verification with the spike (2026-12-12, R-01 and R-02)

Evidence: `spike/README.md` and `spike/evidence/` in the git history (commit `65baa0d`, PR #1). The prototype serves `index.html` from a `WKURLSchemeHandler` with the policy above as an HTTP header.

- The CSP header from the scheme handler is enforced. `eval` and `new Function` fail with `EvalError`.
- `mermaid@12.4.1` (`dist/mermaid.min.js`) renders a flowchart and a sequence diagram. There are 0 CSP violations. The policy does not change.
- Without `'unsafe-inline'` in `style-src`, Mermaid causes 71 `style-src` violations, and the diagrams are broken. Thus, `'unsafe-inline'` for styles is necessary.
- With the ATS key, `http` images from `127.0.0.1`, from a qualified host name and from a remote server load. `currentSrc` stays `http:`. WebKit does not upgrade the request to `https`.
- Without the ATS key (control bundle), `http` images from host names do not load. Thus, `NSAllowsArbitraryLoadsInWebContent` is necessary.
- Remote image requests have no `Referer` header.
- With `block_remote_images: true`, all remote images are blocked, the server receives no request, and local `ace-file:` images still load.
- `ace-file:` refuses a file that is not an image.
- Each Mermaid upgrade must pass the same check (a renderer test under this CSP). This test is `npm --prefix renderer run test:webkit`.

#### Sanitization (renderer)

- DOMPurify 3.5.1 sanitizes the full HTML into an inert document. The page changes the image URLs there, then moves the nodes into the page. Thus, no resource loads before the change.
- Removed elements: `script`, `style`, `link`, `meta`, `base`, `iframe`, `frame`, `frameset`, `object`, `embed`, `form`, `button`, `textarea`, `select`, `option`, `optgroup`, `dialog`, `template`, `math`, `svg` and each `input` that is not a checkbox. Checkboxes are always disabled.
- Removed attributes: event handlers, `style`, `action`, `formaction`, `background`, `ping`, `autofocus`. Table alignment thus uses the attribute `align`.
- `SANITIZE_NAMED_PROPS` adds the prefix `user-content-` to each `id` and `name`, as GitHub does. This prevents DOM clobbering, and a heading such as `## Title` keeps its ID. A link `#title` finds `user-content-title`.
- The alert icons are SVG. The page adds them after sanitization. Thus, a document cannot supply an SVG that stays.
- Mermaid output is not sanitized again. Mermaid `securityLevel: "strict"` sanitizes it.

#### Implementation (2026-12-12)

- `ace-file:` refuses a URL with a host (`ace-file://host/...`) or with a NUL character. It reads the file on a background queue with `LocalImage.read` (`AceMarkdownLiveCore`). Change (2026-12-12, review of PR #4): the checks apply to the final target of symbolic links. Before this change, a symbolic link `a.png` to a text file or to a large file was served. The steps:
  1. The requested name must have an allowed image extension.
  2. `realpath(3)` resolves all symbolic links and `..`. A symbolic link loop gives the refusal "symbolic link loop".
  3. The resolved name must also have an allowed image extension.
  4. The helper opens the resolved path with `O_NOFOLLOW | O_NONBLOCK`. `fstat` on the open file must give a regular file of not more than 64 MB. A FIFO or a device does not block the read.
  5. The read is bounded (not more than 64 MB + 1 byte). A file that grows after `fstat` is refused.
- The checks and the read use the same open file. A change of the path between the check and the read has no effect.
- All scheme responses have `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.
- The web view uses a non-persistent website data store. The helper keeps no cookies or caches on disk.
- The page messages are accepted only from the main frame with the origin scheme `ace-app`.
- Test finding: after a change from `block_remote_images: true` to `false`, WebKit can show a remote image from its memory cache without a new request. With `true`, the CSP also blocks cached images (verified).
- `helper/scripts/test.sh` has all the spike checks of R-01 and R-02 that had a `PASS` or `FAIL` status. The Mermaid check runs with the real renderer bundle. Two spike experiments with the status `INFO` are not repeated, because they only proved that a setting is necessary: the bundle without the ATS key, and Mermaid without `style-src 'unsafe-inline'`. Their results stay above. The optional check with remote internet images (`httpbin.org`) is replaced by the local host name `ace-test.localtest.me`, so that the tests do not need the internet.

- Consequences: A malicious Markdown file cannot run code in the preview. With the default setting, a document with remote images causes network requests, as on GitHub (D-16).

### ADR-011: Interface between the helper and the renderer bundle

- Status: Accepted (2026-12-12).
- Context: The `helper-app` and `renderer-bundle` sub-agents work at the same time. They need one fixed interface.

#### Files

- The renderer bundle is in `helper/Resources/renderer/`:
  - `index.html`: the page. It loads `renderer.css` and `renderer.js` with relative URLs.
  - `renderer.js`: one file. It contains markdown-it, the plugins, DOMPurify, highlight.js, Mermaid and the renderer code.
  - `renderer.css`: the GitHub CSS (light), the highlight.js GitHub theme and the page CSS.
  - `VERSION`: one line with the renderer version. The helper sends it as `renderer_version` in `ready`.
  - `LICENSES.txt`: the license and notice texts of the libraries in the bundle (added by `renderer-bundle`; the licenses require this). See "Third-party notices" in section 2.3.
- The bundle has no fonts. The GitHub CSS uses system fonts.
- The helper serves the page as `ace-app:///index.html`. It sets the Content Security Policy as an HTTP header (ADR-010).

#### Calls from the helper to the page

The page defines one global object, `window.AceRenderer`. The helper calls it with `callAsyncJavaScript` or `evaluateJavaScript`.

| Call | Description |
|---|---|
| `AceRenderer.render({rev, viewId, text, baseDir, repoRoot, line})` | Render `text`. `baseDir` is an absolute folder path or `null`. `repoRoot` is the root of the git repository that contains `baseDir` (the nearest folder with `.git`), or `null` (no repository or unsaved buffer). Change 2026-12-12. `line` is a `float` or `null` (ADR-003 `render`). The page discards a result if a newer `rev` arrived (ADR-003). |
| `AceRenderer.scrollToLine(line)` | Scroll to the editor line (ADR-004). This scroll is programmatic. It sends no `scroll` event. |
| `AceRenderer.version` | The renderer version (a string). |

- `block_remote_images` is not a call. The helper sets the CSP header, then it loads the page again and sends the last `render` again.

#### Messages from the page to the helper

The page sends each message with `window.webkit.messageHandlers.ace.postMessage(object)`. Each object has the field `type`.

| `type` | Fields | Description |
|---|---|---|
| `pageReady` | `version` | The page loaded. The helper sends `render` only after this message. |
| `rendered` | `rev`, `viewId`, `ms`, `error` (optional) | The page is done with this `rev`. `error: true` means that the render failed. The helper sends `rendered` to the package, with `error: true` if the page sent it. |
| `scroll` | `viewId`, `line` | A user scroll in the preview (ADR-004). The helper sends `scroll` to the package. |
| `link` | `viewId`, `href` | The user clicked a link that is not a fragment in the same document. `href` is the raw value of the attribute. |
| `log` | `level`, `message` | The helper writes it to stderr. |
| `error` | `message` | A renderer error. The helper sends `log` with the level `warning` to the package. |

#### Links

- The page intercepts each click on an `a` element. It calls `preventDefault()`.
- A fragment in the same document (`#name`): the page scrolls to the element with the ID `user-content-name` (ADR-010). This is a user scroll. It sends `scroll`.
- All other links: the page sends `link`. The helper resolves `href` against `base_dir` and applies ADR-009.
- The helper `WKNavigationDelegate` also cancels each navigation away from `ace-app:///index.html`. This is a second protection.

#### Local images

- The page changes the `src` of each local image to an `ace-file:` URL: `ace-file://` followed by the absolute path, percent-encoded.
- markdown-it encodes URLs. The page decodes the URL one time before it encodes the path. Without this step, a space becomes `%2520` (spike finding).
- A relative path is relative to `baseDir`. If `baseDir` is `null` (unsaved buffer), the page does not show relative images.
- A path that starts with `/` is relative to `repoRoot`, as for links (ADR-009) and as on GitHub. Without `repoRoot`, it is an absolute file system path. The helper gives `repoRoot` with the same rule that it uses for links.
- A protocol-relative URL (`//host/path`) is an `https` URL.
- The helper serves only image files from `ace-file:` (ADR-010).

#### Helper implementation notes (2026-12-12)

- The helper calls `AceRenderer.render` only after `pageReady` from the current page load. A `pageReady` from an old page is ignored.

#### pageReady watchdog (2026-12-12)

- Problem: if `renderer.js` fails while it loads, the page sends no `pageReady`. The helper keeps each `render` and never calls the page. The package gets no `rendered`, and the user sees an empty window with no message.
- The helper adds a native user script at document start. It sends each page `error` event as an `error` message. A native user script is not subject to the page CSP. Thus, the helper also gets errors that occur before the renderer registers its own listener.
- When the helper loads the page, it starts a timer (5 seconds, `--page-ready-timeout`). If no `pageReady` arrives from this page load, the helper sends one `error` with `code: "page_not_ready"`, `fatal: false`, and a message with the last page error. The helper does not stop. A later `pageReady` operates as usual.
- Change (2026-12-12, flaky check in CI run 49070985746): on a slow machine, the time ended before the page had run its scripts. The report then said "No page error was reported", although the page failed some time later. Now, if the page load has not ended (`didFinish` or `didFail`) when the time ends, the helper waits for the end of the load and then sends the report. Thus the report has the page errors of the load. If the load does not end, the helper sends the report 5 seconds later (fixed time, not `--page-ready-timeout`: a short test time must not also cut this wait). The helper sends one report for each page load. Regression check: `page watchdog: timer ends before the page loads` (time 0.001 s).
- Reason for "not fatal": the package shows the message. A fatal error would stop the restart logic, but a new page load (for example after `block_remote_images` changes) can succeed.
- The test stub page (`helper/scripts/stub-renderer/`) implements this interface. Each source line is one block of 40 px.
- Finding for the renderer (ADR-004, "Loop and jitter prevention"): when the window is occluded (for example, a locked console), WebKit delivers scroll events at a later rendering update, sometimes much later than 200 ms. A programmatic scroll can then send a `scroll` event after the 200 ms window. The stub page ignores a scroll event at the target position of the last programmatic scroll, with no time limit. The renderer should do the same.
- Verified on 2026-12-12 with the renderer bundle `0.1.0` from the `renderer-bundle` branch (`test.sh --renderer-dir`): handshake `renderer_version`, flowchart and sequence diagram render, 0 CSP violations, local image loads.
- Change (2026-12-12, review of PR #4): when the renderer bundle exists (`helper/Resources/renderer/` or `--renderer-dir`), `test.sh` runs the scroll, link and image checks a second time with the real renderer. The names of these checks start with `real renderer:`. The checks measure the page (`data-source-line` elements, link texts, image `alt` texts), not the stub geometry. CI runs them when the bundle is on the branch.

#### Testable core

- `renderer/src/markdown.js` exports `renderHtml(text, options)`. It returns the HTML string before sanitization, Mermaid and image URL changes. It has no DOM dependency.
- A Mermaid block is in the HTML as `<div class="mermaid-block" data-source-line="..." data-source-line-end="..."><pre class="mermaid-source">...</pre></div>`. The page renders it in the browser.
- The snapshot tests (`make test-renderer`) use `renderHtml` with Node.js.

#### Build entry points

The `Makefile` (owned by `st-plugin`) calls these entry points. The other components supply them:

| Entry point | Owner | Description |
|---|---|---|
| `npm --prefix renderer ci` | `renderer-bundle` | Install the renderer dependencies. |
| `npm --prefix renderer run build` | `renderer-bundle` | Write the bundle to `helper/Resources/renderer/`. |
| `npm --prefix renderer test` | `renderer-bundle` | Run the snapshot tests. |
| `npm --prefix renderer run snapshots` | `renderer-bundle` | Write the snapshots again. |
| `npm --prefix renderer run build:check` | `renderer-bundle` | Fail if the committed bundle is different from a new build (`make bundle-check`). |
| `npm --prefix renderer run test:webkit` | `renderer-bundle` | Run the committed bundle in `WKWebView` under the ADR-010 CSP. Needs a macOS GUI session and only the Command Line Tools. The window is invisible by default (see "Invisible WebKit checks"). |
| `helper/scripts/build.sh [--clt]` | `helper-app` | Build `build/AceMarkdownLive Preview.app`. `--clt` uses only the Command Line Tools. |
| `helper/scripts/test.sh` | `helper-app` | Run the automatic helper checks (protocol, window, focus, images, links). |

#### Ownership of files during the parallel build (D-26)

| Owner | Files |
|---|---|
| `renderer-bundle` | `renderer/`, `helper/Resources/renderer/`, `tests/fixtures/` |
| `helper-app` | `helper/` (not `helper/Resources/renderer/`), `install.sh`, `install-helper.sh`, `tests/installer/`, `.github/workflows/` (change 2026-12-12, D-37: before, also `packaging/homebrew/`) |
| `st-plugin` | `plugin/`, `tests/plugin/`, `Makefile` |

- Each sub-agent changes only its own files and its own sections in `docs/`. The lead agent merges the pull requests and resolves conflicts in `docs/`.

#### Package modules (2026-12-12)

- `plugin/AceMarkdownLive.py` contains only the Sublime Text code: commands, listeners and the host adapter.
- `plugin/ace_markdown_live/` contains the logic. It does not import `sublime`: `session` (state machine), `process` (child process and threads), `protocol`, `debounce`, `scrollmath`, `headings`, `discovery`, `restart`, `messages`.
- All session state changes occur on the UI thread. The reader threads give each message to the UI thread with `sublime.set_timeout`. Only the writer queue uses a lock.
- The large-buffer limits of ADR-003 are in bytes of UTF-8. 1 KB is 1024. The package measures the bytes when the shown view changes and at each `render`. Between these, it multiplies `view.size()` by the last bytes for each character. Reason: to encode the buffer on each key press is too slow.
- The package shows a mismatch dialog one time. After that, the next failure shows only a status message.
- Key bindings: see ADR-012. Change (2026-12-12, D-30, D-40): the package sets ⌘K, M (before: ⌘⌥M). The binding operates only in a Markdown view.

### ADR-012: Commands, Command Palette, key binding and context menu

- Status: Accepted (2026-12-12).
- Context: REQ-100 to REQ-104. Sublime Text has no API to register a previewer for a file type.
- Decision:
  - Window commands: `ace_markdown_live_open_preview`, `ace_markdown_live_close_preview`, `ace_markdown_live_toggle_preview` (kept).
  - Each command has `is_visible()` and `is_enabled()`. They return `true` only if the active view matches the scope `text.html.markdown`. The close command is also enabled when the preview is visible.
  - `AceMarkdownLive.sublime-commands` has the three captions of REQ-101.
  - `Default (OSX).sublime-keymap`: the chord `["super+k", "m"]` (D-40; before: `super+alt+m`, which the LSP package also binds) runs the toggle command with the context `{"key": "selector", "operator": "equal", "operand": "text.html.markdown"}`.
  - `Context.sublime-menu`: the entry `Open in AceMarkdownLive` runs the open command. It uses the same `is_visible()`, so it shows only in Markdown views.
- Implementation (2026-12-12):
  - "Active view is Markdown" also means: the view is not a widget and is not loading.
  - The close command does not show in a view that is not Markdown (REQ-102). It is enabled there while the preview is visible, so that `run_command` can close the preview.
  - The open command shows the preview again if it is visible already. It does not hide it.
  - The toggle command does not operate in a view that is not Markdown.
  - `find_helper` returns the executable and, for each location that does not operate, the location and the reason. The package writes these lines to the console and puts them in the dialog. The reasons are: "not set", "not found", "not executable", "not a file", "no executable in the bundle", "the package folder is not a link", `the package link does not point to a "plugin" folder`, and "the Packages folder is not known".
  - The console also shows the helper that the package uses.
- Consequences: In a Markdown view, ⌘⇧P and the word "preview" show these commands together with the commands of other preview packages.
- Key conflicts: Sublime Text uses the binding of the package that loads last (alphabetical order). A package cannot win against a later package. Thus, the default key must be free. The User key bindings always win.
- Rejected options: a separate "previewer" registry. It does not exist in Sublime Text. ⌘⌥M (conflict with LSP, D-40). ⌘K ⌘M (Sublime Text `set_mark`).

### ADR-013: Installation with a curl installer and GitHub release files

- Status: Accepted (2026-12-12, D-37). Supersedes ADR-005.
- Context: Homebrew needs a separate tap repository. The Package Control channel check does not accept release assets. The user wants one command and no package manager.
- Decision:
  - Install command: `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash`.
  - Helper only: `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash`. `install.sh` uses the same helper steps.
  - Release files (built by CI on a `v*` tag, on the GitHub runner): `AceMarkdownLive-Preview-X.Y.Z-arm64.tar.gz` (the helper bundle), `AceMarkdownLive.sublime-package`, `SHA256SUMS`.
  - The installer downloads from `https://github.com/bondedloops/AceMarkdownLive/releases/latest/download/...` (or the release of `--version`).
  - It verifies each file with `SHA256SUMS` (`shasum -a 256`) before it changes anything.
  - It installs to a temporary folder, then moves the result into place in one step (`mv`). Thus, a failed download leaves the old installation unchanged.
  - The installer does not stop a running helper. The package starts the new helper at the next start (ADR-007, "Upgrade while the helper runs").
  - Locations: REQ-87. No `sudo`. No change outside `~/Library/Application Support/`.
  - It removes the attribute `com.apple.quarantine` from the installed helper if it is present (for example, if the user downloaded the file with a browser). `curl` itself does not set it.
  - The script is POSIX `sh` compatible with `bash` and the macOS `zsh`. It uses only tools that macOS has: `curl`, `shasum`, `tar`, `uname`, `sw_vers`, `xattr`, `codesign`.
  - The whole script is inside a function that runs on the last line. Thus, a download that stops in the middle does not run part of the script.
- Why there is no Gatekeeper warning: Gatekeeper examines only files with the quarantine attribute. `curl` and `tar` do not set it. The helper has an ad-hoc signature, which Apple Silicon needs.
- Consequences:
  - The repository must be public (REQ-85, user approval).
  - There is no automatic update in v1 (D-39).
  - The files `packaging/homebrew/` and `packaging/package-control/` are removed.
- Rejected options: Homebrew formula and tap (ADR-005); Package Control channel (blocked by the channel check); a `.dmg` or `.zip` for a browser download (the browser sets the quarantine attribute, and Gatekeeper blocks the unsigned helper).


#### Implementation (2026-12-12)

- `install.sh` and `install-helper.sh` are the same file, except the line `ace_mode="all"` or `ace_mode="helper"`. A test makes sure of this. Thus, the helper steps are the same in the two scripts.
- Sequence of `install.sh`:
  1. Options: `--version X.Y.Z`, `--uninstall`, `--help`. An unknown option gives exit code 2.
  2. A warning if `~/Library/Application Support/Sublime Text/Packages/AceMarkdownLive` is a symbolic link (`make dev-install`). This link has priority over the installed package, and the package then uses the helper of the checkout (ADR-007). The installer does not change the link.
  3. Platform: `uname -s` is `Darwin`; Apple Silicon (`uname -m` is `arm64`, or `sysctl hw.optional.arm64` is `1` in a Rosetta shell); `sw_vers -productVersion` is 26 or more.
  4. Sublime Text: `/Applications/Sublime Text.app`, `~/Applications/Sublime Text.app` or `~/Library/Application Support/Sublime Text`. If none exists, `install.sh` stops. `install-helper.sh` shows a warning and continues.
  5. Download into a new temporary folder (`mktemp -d`): `SHA256SUMS`, then the helper archive (its name comes from `SHA256SUMS`), then the package (`install.sh` only). `curl` uses only `https` (`--proto =https`).
  6. Verify each file with its line in `SHA256SUMS`. With `--version`, the archive version must be the requested version.
  7. Examine the archive: each entry must be in `AceMarkdownLive Preview.app/` and must not contain `..`. Unpack it in the temporary folder. Remove `com.apple.quarantine`. `codesign --verify --strict`.
  8. Only now, change the installation. Move the new bundle to `.AceMarkdownLive Preview.app.new` next to the target. Rename the old bundle to `.AceMarkdownLive Preview.app.old`. Rename the new bundle to the target name. These renames occur in one folder.
  9. Examine the installed bundle: `codesign --verify --strict`, `--version` is the release version, no quarantine attribute. If a check fails, the installer removes the new bundle and puts the old bundle back.
  10. Remove the old bundle. Copy the package next to its target (`.AceMarkdownLive.sublime-package.new`) and rename it (`mv -f`).
- When the script stops (also with Ctrl-C), a trap removes the temporary folder and the staging names. If the old bundle is renamed and the target does not exist, the trap puts the old bundle back.
- `--uninstall` removes the helper bundle (and its folder, if it is empty) and, with `install.sh`, the package. It does not change a development link.
- The output shows paths with `~`, not the absolute home path (D-35).
- Exit codes: 0 = done; 1 = error, nothing changed (or the old state is back); 2 = wrong options.
- Test hooks (environment variables, for the tests only): `ACE_RELEASE_BASE_URL` replaces `https://github.com/bondedloops/AceMarkdownLive/releases`. The installer then reads `BASE/latest/download/FILE` or `BASE/download/vX.Y.Z/FILE`, and also accepts `http://` and `file://`. `ACE_TEST_ARCH`, `ACE_TEST_OS` and `ACE_TEST_MACOS_VERSION` replace the platform values. `ACE_TEST_SUBLIME_APP` is the only path where the installer looks for Sublime Text.
- Release files: `helper/scripts/release-files.sh` makes them from a build. The helper archive has no extended attributes and no AppleDouble files (`COPYFILE_DISABLE=1`, `--no-mac-metadata`). The owner names in the archive are `root` and `wheel` (D-35). The package is the output of `make package`. `SHA256SUMS` has the `shasum -a 256` format.
- D-35 in the executable: `build.sh` builds with `-file-prefix-map <helper folder>=helper` and runs `strip -S`. Thus, the executable contains no absolute build path. `test.sh` checks this.
- Release workflow (`.github/workflows/release.yml`): on a `v*` tag, it stops if the tag is not `v` + `VERSION`. It builds with the Command Line Tools only, makes the release files, and runs `helper/scripts/verify-install.sh` against them. Then it makes a **draft** release. Then a second job downloads the files of the draft and runs `verify-install.sh` again. On pull requests that change release files, it runs the first job only (dry run).
- `verify-install.sh DIR`: install (latest), install with `--version`, `--uninstall`, in a temporary HOME with only `/usr/bin:/bin:/usr/sbin:/sbin` in `PATH`. It examines `--version`, the signature, the quarantine attribute and the package bytes.
- Tests (`tests/installer/test_installer.py`, run: `python3 -m unittest discover -s tests/installer -t tests/installer -v`): the script text goes to the shell on stdin, as with `curl | bash`. HOME is a new temporary folder. The fake release is made from the real build. Tests: fresh install; update by a second run (from an older release that the test makes from the same build); `--version`; `--uninstall` (`install.sh` and `install-helper.sh`); helper only; wrong checksum, missing `SHA256SUMS` line and missing file (nothing changes, on an empty HOME and over an installation); a failed check after the swap (the old helper comes back); Sublime Text missing; wrong platform; development link warning; quarantine attribute removed; partial download (the script cut at more than 200 positions, with `bash` and `zsh`, changes nothing); `sh`, `zsh` and `dash`; download over `http://127.0.0.1`; the two scripts are the same except the mode line; `shellcheck`; the release files.
- The tests are skipped if there is no build. CI sets `ACE_INSTALLER_TESTS_REQUIRE_BUILD=1`: then a missing build is an error.

## 5. Performance

- The package sends a `render` message after a debounce delay (50 ms for typical files). The delay increases for large buffers (ADR-003).
- The package sends the full buffer text. This is satisfactory for typical Markdown files.
- Not more than one `render` is in flight (ADR-003).
- The renderer renders a Mermaid diagram again only when its source changes. It keeps a cache by source text.
- The renderer keeps the scroll position aligned with the editor line when it updates the content (ADR-004).
- The viewport poll costs less than 0.1 ms each 100 ms when the user does not scroll (ADR-004).

## 6. Tests

- Renderer: Markdown fixtures in `tests/fixtures/`, with expected HTML snapshots. Unit tests of the scroll mapping and of the image URLs (Node.js).
- Renderer in WebKit: `renderer/test/webkit/` loads the committed bundle from a custom URL scheme with the ADR-010 CSP. It examines sanitization, images, Mermaid, links and scroll synchronization. The window is off screen. It writes snapshots (PNG) to `renderer/.build/`. The test has an `eval` probe that causes one `script-src eval` violation on purpose. Each other script violation fails the test. WebKit can report a blocked URL more than one time (macOS 26 CI runner). Thus, the test compares the set of blocked URLs, not the number of violations.
- Fidelity: a manual check of each fixture against the GitHub rendering.
- Package: unit tests for the message protocol and the scroll logic. They run with `python3` (3.8 or later) without Sublime Text (section 2.1).
- Package resources: `tests/plugin/test_resources.py` reads the command, keymap and menu files. It checks the captions, the command names, the selector context of the key binding, and that there is only one keymap file.
- Package integration: the tests in `tests/plugin/` start a fake helper (`tests/plugin/fake_helper.py`) with the real process and thread code. They also load `AceMarkdownLive.py` with stub `sublime` modules, import the built `.sublime-package`, and compare the used API names with the `sublime.py` of an installed Sublime Text. The tests do not run inside the Sublime Text plugin host.
- Package with the real helper: `tests/plugin/test_real_helper.py` drives the package session against the built helper and renderer (handshake, `render` and `rendered`, stale `rev`, no scroll echo, `quit`). It is skipped if `build/AceMarkdownLive Preview.app` does not exist. Thus, `make test` runs it after `make helper`. `ACE_HELPER_APP` and `ACE_RENDERER_DIR` select a different app or renderer. It selects the test mode as `test.sh` does ("Invisible test mode" below): a local run is invisible, `ACE_TEST_INVISIBLE=1` or `0` overrides. A helper ignores an unknown argument. Thus, in the invisible mode, the test first looks for `--test-invisible` in the binary, and it is skipped for an older build. Finding (2026-12-13): a visible preview window under the mouse pointer gets the scroll wheel of the person who uses the Mac. The preview then sends a correct `scroll` (for example `line: 0` after a scroll up), and the check "no echo" fails. On CI, injected scroll wheel events gave this failure in 10 of 10 visible runs and in 0 of 10 invisible runs. The invisible window ignores the mouse.
- Helper: `helper/scripts/test.sh` (see below). It runs locally (invisible test mode) and in CI (visible and invisible test mode).
- Renderer in `WKWebView` (`test:webkit`), "Invisible WebKit checks" (change 2026-12-12, user requirement: a local test must not show a window or take the focus):
  - The default window is invisible: alpha 0, off every display, it ignores the mouse. The process has the activation policy "prohibited" and never activates.
  - CI (`CI=true`) runs the checks two times: one time with the opaque window (also off every display), then in the invisible mode.
  - In the invisible mode, the harness examines the state each 50 ms. The checks fail if the process becomes active or frontmost, or if the window server shows a window that is not transparent on a display.
  - In the CI window mode, a control check makes sure that the same test sees the opaque window. No test forces the focus.
- Build: a CI build with only the Command Line Tools (ADR-005).
- CI (`.github/workflows/ci.yml`): the helper job (build, `test.sh` with a visible window, `test.sh` in the invisible test mode), the renderer job (`npm test`, `build:check`, `test:webkit`) and the package job (`python3 -m unittest discover -s tests/plugin -t tests/plugin`). Each renderer and package step is skipped while its files do not exist.
- Installer: `tests/installer/` (ADR-013, "Implementation"). The CI helper job runs them after the build.
- Release (`.github/workflows/release.yml`): a dry run on each pull request that changes release files. It builds the release files and runs `install.sh` against them in a temporary HOME (ADR-013).
- Lint: `actionlint .github/workflows/*.yml` and `shellcheck -s sh install.sh install-helper.sh` (no findings). The CI job `shell-lint` (Ubuntu) runs `shellcheck`, because the macOS runner does not have it.

### 6.1 Helper tests

- The Command Line Tools have no XCTest (ADR-005). Thus, the helper has no XCTest tests. Change (2026-12-12): the folder `helper/Tests/` is not used.
- `helper/scripts/test.sh` builds the bundle, builds `AceMarkdownLiveCoreChecks`, and runs `helper/scripts/test_helper.py`. Exit code 0 means no `FAIL`.
- `AceMarkdownLiveCoreChecks` checks the pure logic: protocol constants, revision gate, JSON number decoding, CSP strings, `ace-file:` rules, link rules, window placement math.
- `test_helper.py` starts the real bundle executable with pipes, as the package does (ADR-007). It checks: bundle keys, ad-hoc signature, `arm64`, deployment target, the application icon (D-34), no absolute build path in the executable (D-35), `--version`, one version source (`VERSION`), start without `--stdio`, missing renderer, `pageReady` watchdog (also when the time ends before the page loads), handshake, protocol mismatch, `quit`, bad input, the fd 1 guard, the CSP, render round trip, stale `rev`, scroll in both directions, links (`open`, browser, `//host`, ignored schemes, local files, the open allowlist), the navigation guard, `ace-file:` images and refusals (symbolic links to non-images and to large files, symbolic link loops, `..`, percent-encoding, `/path` from the repository root), the render payload (`repoRoot`), `rendered.error`, remote images (`127.0.0.1` and a host name, ATS), no `Referer`, `block_remote_images` in both directions, window show, hide and close, the invisible test mode, no focus with a positive control, frame persistence, attach right and left (with an independent Python model of the placement), the target is not moved, a 2 MB buffer, the real renderer (Mermaid under the CSP; `SKIP` if the bundle is missing), stdin end-of-file, and parent death.
- Status values: `PASS`, `FAIL`, `SKIP`, `INCONCLUSIVE`, `INFO`. A check that cannot prove its result (for example the focus check with a locked console) is `INCONCLUSIVE`, never `PASS` (D-24, D-25).
- Evidence: `build/helper-test/` (`results.json`, PNG snapshots, one log file for each helper process).
- The run writes test keys in the user defaults of the bundle and removes them at the end.

#### Invisible test mode (2026-12-12)

- Problem: a local test run showed preview windows and activated the helper (the focus positive control). The windows took the focus and the Mac was not usable during the run.
- Rule: a local run must not show a window, activate an application, or take the focus. Checks that need a visible window run only in CI.
- `test_helper.py` selects the mode:
  - `ACE_TEST_INVISIBLE=1`: invisible.
  - `ACE_TEST_INVISIBLE=0`: visible. Use this only in CI.
  - Else: visible if the environment variable `CI` is set (GitHub Actions sets it), else invisible.
- In the invisible mode, the driver starts each helper with `--test-invisible`. The helper then:
  - sets the window alpha to 0 and ignores mouse events;
  - keeps the window frame off all screens (also after `setFrame`, `center` and the attach logic);
  - orders the window to the back (`orderBack`), never to the front;
  - never activates itself: it refuses `test_activate_control`, and without `--stdio` it shows no dialog;
  - does not save the free frame or the attached width;
  - turns off the WebKit window occlusion detection (a private WebKit property, only if it exists), so that WebKit renders the page although the window is not on a screen.
- In the invisible mode, these checks are `SKIP` with the reason, because they need a visible window on a screen: the on-screen part of "window: show, hide, close", the focus positive control and "no focus on show and update" (no proof without the control), the free frame after a restart, and window attach.
- The check "invisible mode: ..." runs in both modes. It starts a helper with `--test-invisible`, shows the window and renders a document. It checks: the application is not active, the window is not key or main, the helper is not the frontmost application, no focus event, alpha 0, mouse events ignored, the window frame and the window server bounds are off all screens, and a snapshot has dark text pixels (WebKit renders).
- The CI helper job runs `test.sh` two times: in the visible mode (all checks) and with `ACE_TEST_INVISIBLE=1` (proof of the invisible mode on CI). The evidence is in `build/helper-test/` and `build/helper-test-invisible/`.

## 7. Makefile targets

The `Makefile` has these targets. Each target has a `##` comment. `help` prints the targets with these comments.

| Target | Description |
|---|---|
| `help` | Default target. Show all targets with their `##` descriptions. |
| `setup` | Install the development dependencies (`npm ci` in `renderer/`). |
| `bundle` | Build the renderer bundle into `helper/Resources/renderer/`. |
| `bundle-check` | Fail if the committed renderer bundle is different from a new build (`npm --prefix renderer run build:check`). It writes no file in the working tree. |
| `helper` | Build `build/AceMarkdownLive Preview.app` with SwiftPM (release configuration). |
| `helper-clt` | Build the helper with `DEVELOPER_DIR=/Library/Developer/CommandLineTools` to prove that Xcode is not necessary. |
| `package` | Make `build/AceMarkdownLive.sublime-package` from `plugin/`. |
| `dev-install` | Link `plugin/` into the Sublime Text `Packages` folder as `AceMarkdownLive`. |
| `dev-uninstall` | Remove the link that `dev-install` made. |
| `run` | Build the helper and start it with a fixture file (`FILE=...`), for a manual check without Sublime Text. It uses the package protocol code. |
| `test` | Run all tests that do not need Xcode (`test-renderer`, `test-plugin`). |
| `test-renderer` | Render the fixtures and compare them with the HTML snapshots. |
| `test-plugin` | Run the unit tests of the pure Python modules. |
| `test-helper` | Run `helper/scripts/test.sh` (section 6.1). Does not need Xcode. |
| `snapshots` | Write the HTML snapshots of the fixtures again. |
| `lint` | Run the linters for Python, JavaScript and Swift. |
| `test-installer` | Build the helper, then run the tests in `tests/installer/` (owner `helper-app`). |
| `release-files` | Build the helper and the package, then make the release files in `build/release/` with `helper/scripts/release-files.sh` (ADR-013). |
| `clean` | Remove `build/` and other generated files. |

- A target that uses a file of a different component stops with a message if that file does not exist.
- Version contract (2026-12-12): the root file `VERSION` (owner `helper-app`, ADR-005) is the only source of the version. `helper/scripts/release-files.sh` reads the version of the release files from it. The `Makefile` has no copy. The package keeps `__version__` in `plugin/ace_markdown_live/__init__.py`, because the installed package does not contain the root file. A package test and `helper/scripts/test.sh` fail if the two values are different.
- `lint` skips a linter that is not installed and reports the skip.
- Note: the bundle name has a space. The `Makefile` must put each path with the bundle name in quotes. A `make` target name must not contain the bundle name.
