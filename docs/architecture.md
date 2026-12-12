# AceMarkdownLive: Architecture

Status: Draft for v1. Last update: 2026-12-12.

This document uses ASD-STE100 Simplified Technical English.
The ADRs in section 4 record each architecture decision.
The `architect` sub-agent must complete the items with the status "Proposed".

## 1. Overview

AceMarkdownLive has three components:

1. **Sublime Text package** (`AceMarkdownLive`). Python. Installed with Package Control.
2. **Preview helper** (`AceMarkdownLive Preview.app`). Swift, AppKit and WebKit. Installed with Homebrew.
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
    P -- "stdin: JSON lines<br/>(render, scroll, show)" --> H
    H -- "stdout: JSON lines<br/>(ready, scroll, open)" --> P
```

## 2. Components

### 2.1 Sublime Text package

- It finds the helper (see ADR-007).
- It starts one helper process for each Sublime Text instance. It starts the helper when the user opens the preview.
- It sends the buffer text of the active Markdown view to the helper.
- It sends the scroll position of the editor to the helper.
- It receives scroll positions and link requests from the helper. It applies them to Sublime Text.
- It identifies a Markdown view by the scope `text.html.markdown`.
- It has a reader thread for the helper output. It applies changes to Sublime Text with `sublime.set_timeout`.

### 2.2 Preview helper

- It is a macOS application bundle. It has no Dock icon (activation policy "accessory").
- It shows one window. The window contains one `WKWebView`.
- It loads the renderer bundle from the application resources.
- It reads commands on stdin. It writes events on stdout.
- When stdin closes, the helper stops. Thus, the helper stops when Sublime Text stops.
- It serves local files (images) to the web view through a custom URL scheme handler.
- It controls link navigation. It does not let the web view navigate away from the preview.
- It does not take the keyboard focus when it updates.

### 2.3 Renderer bundle

- `markdown-it` with these plugins: footnotes, task lists, GitHub alerts, emoji, front matter, GitHub-compatible heading anchors.
- `github-markdown-css` (light).
- `highlight.js` for code blocks.
- `mermaid` for diagrams.
- `DOMPurify` for HTML sanitization.
- Each block element gets a `data-source-line` attribute from the markdown-it source map. Scroll synchronization uses these attributes.
- The bundle is built with `npm` and `esbuild`. The built files are in the repository (see ADR-006).

## 3. Repository layout (proposed)

```
.
├── Makefile                 # Development tasks. Default target: help.
├── docs/                    # Live documentation.
├── plugin/                  # Sublime Text package (the Package Control content).
├── helper/                  # Swift package for the preview helper.
│   └── Resources/renderer/  # Built renderer bundle (committed).
├── renderer/                # Renderer source (JavaScript, package.json, lockfile).
└── tests/                   # Fixtures and tests.
```

The `architect` sub-agent can change this layout. It must update this section if it does.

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

- Status: Proposed. The `architect` sub-agent must complete the message schema.
- Context: The package and the helper must exchange messages in two directions.
- Decision: The package starts the helper as a child process. Each message is one JSON object on one line.
- Reasons:
  - No network port. No socket file. No port conflicts.
  - The life of the helper is the same as the life of the pipe.
- Proposed messages, package to helper:
  - `render`: `{ "type": "render", "rev": int, "path": str, "base_dir": str, "text": str }`
  - `scroll`: `{ "type": "scroll", "line": float, "origin": "editor" }`
  - `show`, `hide`, `config`.
- Proposed messages, helper to package:
  - `ready`: `{ "type": "ready", "version": str, "protocol": int }`
  - `scroll`: `{ "type": "scroll", "line": float, "origin": "preview" }`
  - `open`: `{ "type": "open", "path": str, "fragment": str | null }`
  - `log`, `error`.
- The helper ignores a `render` message with a `rev` that is older than the last `rev`.
- The package compares the `protocol` value. If it is different, the package shows an update message.

### ADR-004: Two-way scroll synchronization with source line numbers

- Status: Proposed. The `architect` sub-agent must complete the algorithm.
- Context: REQ-40 to REQ-43.
- Decision:
  - The renderer adds `data-source-line` to each block element.
  - Editor to preview: the package gets the top visible line (`view.visible_region()`). Sublime Text has no scroll event, so the package also polls the viewport position (about 100 ms) while the preview is visible. The preview interpolates between the two nearest elements.
  - Preview to editor: the web view sends the line at the top of the viewport. The package calls `view.set_viewport_position`.
  - Loop prevention: each `scroll` message has an `origin`. Each side ignores scroll events that it caused itself, for a short time after it applies a remote scroll.
- Consequences: The synchronization is by block. Inside a long block (for example a large code block), the position is interpolated.

### ADR-005: Distribution of the helper as a Homebrew formula with bottles

- Status: Accepted (2026-12-12).
- Context: The project has no Apple Developer ID. Thus, the helper cannot be signed or notarized. macOS Gatekeeper blocks quarantined unsigned applications.
- Decision:
  - Publish a formula `ace-markdown-live` in the tap `bondedloops/homebrew-tap`.
  - Build bottles with GitHub Actions. Attach them to GitHub releases.
- Reasons:
  - `brew install` of a bottle does not set the quarantine attribute.
  - Homebrew gives an ad-hoc signature to the binaries on Apple Silicon.
  - If no bottle is available, Homebrew builds from source. This needs only the Xcode Command Line Tools (`swiftc` and the macOS SDK with AppKit and WebKit). Homebrew needs the Command Line Tools for its own installation. Thus, all Homebrew users have them.
- Rejected options:
  - Homebrew cask. A cask download is quarantined. Unsigned casks are not accepted.
  - Binary in the Package Control package. It is quarantined or blocked, and it is not signed.
  - Compilation by the package. It needs the Command Line Tools without Homebrew. It adds complexity.
- Verification: CI must build the helper on a runner with only the Command Line Tools. CI must not use Xcode for this build.
- Note: Helper unit tests that use XCTest need Xcode. Run them in CI only.
- Note: The repository is private until v1 (D-13). The formula cannot download a private source. Test the formula with a local tap until v1.

### ADR-006: The built renderer bundle is in the repository

- Status: Accepted (2026-12-12).
- Context: The Homebrew build must not need Node.js.
- Decision: Commit the built renderer files to `helper/Resources/renderer/`. Keep the source and the lockfile in `renderer/`. The target `make bundle` builds the files again.
- Consequences: CI must make sure that the committed bundle is the same as a new build.

### ADR-007: The package finds the helper

- Status: Proposed.
- Decision: The package examines these locations, in this sequence:
  1. The setting `helper_path`.
  2. `/opt/homebrew/opt/ace-markdown-live/` (Apple Silicon).
  3. `/usr/local/opt/ace-markdown-live/` (Intel).
- If the package does not find the helper, it shows the installation command (REQ-83).

### ADR-008: Preview window position

- Status: Accepted (2026-12-12).
- Decision:
  - Setting `preview_position`: `"free"` (default), `"attach_right"`, `"attach_left"`.
  - In the mode `"free"`, the helper keeps the window frame with an AppKit frame autosave name.
  - In the attach modes, the helper gets the frame of the Sublime Text window from `CGWindowListCopyWindowInfo`. The window bounds and the owner name are available without permissions. The helper examines the frame at a regular interval and moves its own window.
  - If there are many Sublime Text windows, the helper attaches to the frontmost window.
- Consequences: The package never moves the Sublime Text window (REQ-64). No Accessibility permission is necessary (REQ-65).

### ADR-009: Links

- Status: Accepted (2026-12-12).
- Decision: The helper intercepts all navigation in the web view.
  - Relative link to a `.md` file: the helper sends `open` to the package. The package opens the file. If there is a fragment, the package finds the heading and goes to it.
  - Fragment in the same document: the web view scrolls to the heading.
  - `http` and `https` link: the helper opens the default browser.
  - Other local file: the helper opens it with the default application.

### ADR-010: Security of the rendered document

- Status: Accepted (2026-12-12).
- Decision:
  - DOMPurify removes scripts, event handlers and unsafe elements.
  - The web view page has a strict Content Security Policy.
  - The custom URL scheme handler serves only image files.
- Consequences: A malicious Markdown file cannot run code in the preview.

## 5. Performance

- The package sends a `render` message after a debounce delay (about 50 ms) after a change.
- The package sends the full buffer text. This is satisfactory for typical Markdown files.
- The renderer renders a Mermaid diagram again only when its source changes. It keeps a cache by source text.
- The renderer keeps the scroll position when it updates the content.

## 6. Tests

- Renderer: Markdown fixtures in `tests/fixtures/`, with expected HTML snapshots.
- Fidelity: a manual check of each fixture against the GitHub rendering.
- Package: unit tests for the message protocol and the scroll logic.
- Helper: protocol tests in CI.
- Build: a CI build with only the Command Line Tools (ADR-005).
