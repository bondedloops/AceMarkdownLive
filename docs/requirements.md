# AceMarkdownLive: Requirements

Status: Draft for v1. Last update: 2026-12-12 (helper tests for R-01 to R-06).

This document uses ASD-STE100 Simplified Technical English.

## 1. Purpose

AceMarkdownLive is a Sublime Text package. It shows a live preview of a Markdown file.
The preview must look the same as the GitHub rendering of the file.
The preview must also show Mermaid diagrams.

## 2. Problem statement

- The Sublime Text "minihtml" engine cannot run JavaScript. It supports only a small set of CSS.
- Thus, a preview inside a Sublime Text view cannot show Mermaid diagrams or the GitHub layout.
- All current Sublime Text Markdown preview packages have this problem.
- QuickMD (https://github.com/b451c/quickmd) renders well. But it is a separate application:
  - It opens one file at a time. It cannot open a folder.
  - It does not synchronize the scroll position with the editor.
  - The user must change between two applications.

## 3. Scope of v1

### 3.1 Platform

- REQ-01: The package operates on macOS only.
- REQ-01a: The minimum macOS version is macOS 26 (Tahoe).
- REQ-01b: The package supports Apple Silicon Macs only. It does not support Intel Macs.
- REQ-02: The package operates on Sublime Text 4.

### 3.2 Rendering

- REQ-10: The preview uses the GitHub CSS (light theme).
- REQ-11: The preview supports GitHub Flavored Markdown: tables, task lists, strikethrough, autolinks.
- REQ-12: The preview supports GitHub alerts (`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`, `> [!CAUTION]`).
- REQ-13: The preview supports footnotes.
- REQ-14: The preview shows YAML front matter as a table, as GitHub does.
- REQ-15: The preview shows local images. A relative path is relative to the Markdown file.
- REQ-16: The preview applies syntax highlighting to fenced code blocks.
- REQ-17: The preview renders Mermaid diagrams from `mermaid` fenced code blocks.
- REQ-18: The preview gives each heading an anchor ID. The ID is the same as the GitHub ID.
- REQ-19: The preview supports GitHub emoji shortcodes (for example `:tada:`).
- REQ-20: The preview removes unsafe HTML, as GitHub does. Scripts in the document must not run.

### 3.3 Live behavior

- REQ-30: The preview shows the text of the editor buffer. The user does not have to save the file.
- REQ-31: The preview updates while the user types.
- REQ-32: There is one preview window for each Sublime Text instance.
- REQ-33: The preview shows the Markdown view that is active. When the user selects a different Markdown view, the preview changes to that view.
- REQ-34: When the active view is not Markdown, the preview continues to show the last Markdown view.
- REQ-35: The preview window must not take the keyboard focus when it updates.

### 3.4 Scroll synchronization

- REQ-40: Scroll synchronization operates in two directions. This is mandatory.
- REQ-41: When the user scrolls the editor, the preview scrolls to the same part of the document.
- REQ-42: When the user scrolls the preview, the editor scrolls to the same part of the document.
- REQ-43: The two directions must not cause a loop or a jitter.

### 3.5 Links

- REQ-50: When the user clicks a relative link to a `.md` file, Sublime Text opens that file.
- REQ-51: If the link has a fragment (`#heading`), Sublime Text goes to that heading.
- REQ-52: When the user clicks a link to a heading in the same file, the preview scrolls to that heading.
- REQ-53: When the user clicks an `http` or `https` link, the default web browser opens the link.

### 3.6 Preview window

- REQ-60: By default, the preview window is free-floating.
- REQ-61: The preview window keeps its last position and size.
- REQ-62: A setting can attach the preview window to the left or right side of the Sublime Text window.
- REQ-63: In the attached mode, the preview window moves when the Sublime Text window moves.
- REQ-64: The package must not move or resize the Sublime Text window.
- REQ-65: The package must not need Accessibility or Screen Recording permissions.

### 3.7 Privacy and network

- REQ-70: All renderer code (JavaScript, CSS, fonts) is in the package. The renderer operates offline.
- REQ-71: The package must not send document content to a network service. It does not use the GitHub Markdown API.
- REQ-72: By default, the preview loads remote images (`http` and `https`) in the document, as GitHub does.
- REQ-73: A setting (`block_remote_images`) stops the preview from loading remote images.

### 3.8 Installation

Changed 2026-12-12 (D-37). Homebrew and Package Control are not used.

- REQ-80: The user installs the package and the helper with one command: `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash`.
- REQ-81: `install-helper.sh` installs only the helper: `curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash`.
- REQ-82: The installation must not need Homebrew, Package Control, Xcode, `sudo`, Apple code signing or notarization. macOS must not show a Gatekeeper warning.
- REQ-83: If the helper is not installed, the package shows a message with the `install-helper.sh` command and a "Copy Command" button.
- REQ-84: The installer verifies each downloaded file with the SHA-256 checksums of the release. If a checksum is wrong, it stops and changes nothing.
- REQ-86: The installer has the options `--uninstall` and `--version X.Y.Z`. When the user runs it again, it updates to the latest release.
- REQ-87: The installer installs the helper to `~/Library/Application Support/AceMarkdownLive/AceMarkdownLive Preview.app` and the package to `~/Library/Application Support/Sublime Text/Installed Packages/AceMarkdownLive.sublime-package`.
- REQ-88: The installer checks the platform (macOS 26 or later, Apple Silicon) and that Sublime Text is installed. It warns if a development link (`make dev-install`) is active.
- REQ-85: The repository becomes public only after the user approves it. Ask the user before each change of visibility.

### 3.9 Development

### 3.10 Commands and discovery (added 2026-12-12)

- REQ-100: The package registers as a Markdown previewer in the Command Palette (⌘⇧P). Sublime Text has no formal previewer API. Thus, "registered" means: the preview commands show only when the active view is Markdown (scope `text.html.markdown`).
- REQ-101: The Command Palette has these entries:
  - `Markdown Preview: Open in AceMarkdownLive`
  - `Markdown Preview: Close AceMarkdownLive`
  - `Markdown Preview: Toggle AceMarkdownLive`
- REQ-102: When the active view is not Markdown, these entries do not show.
- REQ-103: The default key binding ⌘K, M (`["super+k", "m"]`: push ⌘K, release, then push M) toggles the preview. It operates only in a Markdown view. Change 2026-12-12 (D-40): before, ⌘⌥M.
- REQ-104: The context menu (right click) of a Markdown view has the entry `Open in AceMarkdownLive`. The entry does not show in other views.
- REQ-105: The package finds the helper without user configuration. This is critical. See ADR-007.
- REQ-106: If the package does not find the helper, the message lists each location that the package examined, and the installation command.

### 3.11 Development

- REQ-90: The repository has a `Makefile`. The default target is `help`.
- REQ-91: The `help` target shows all targets. It gets each description from the `##` comment of the target.

## 4. Out of scope for v1

- Math (KaTeX or MathJax). Decision: not necessary.
- Dark theme. Decision: postponed to a later version.
- Windows and Linux.
- Intel Macs.
- macOS versions before 26.
- A local compilation fallback inside the package.
- A shell command (`ace-markdown-preview`). Deferred (D-28).
- "Open With" in Finder and the default application for `.md` files. Deferred (D-29).

## 5. Open questions

The `architect` sub-agent added these items on 2026-12-12. They are not answered.

### 5.1 Questions

Q-02 to Q-07 are closed. See D-17 to D-22.

### 5.2 Risks

The `spike` sub-agent examined R-01, R-02 and R-05 with a prototype on 2026-12-12. The prototype and the evidence were in `spike/` (`spike/README.md`). The `helper-app` sub-agent removed `spike/` after `helper/scripts/test.sh` had the same checks. The files are in the git history (commit `65baa0d`, PR #1).

- R-01: `http` images. App Transport Security blocks `http` loads in `WKWebView` by default. ADR-010 sets `NSAllowsArbitraryLoadsInWebContent`. A prototype must confirm that `http` images load from a page with a custom URL scheme.
  - **Status: Resolved (2026-12-12).** With the ATS key, `http` images from a qualified host name, from `127.0.0.1` and from a remote server load. WebKit does not upgrade them to `https`. Without the ATS key, `http` images from host names do not load. Thus, the key is necessary. The `block_remote_images` policy blocks all remote images, and no request goes to the server. Evidence: `spike/README.md`, `spike/evidence/r01-*.png` (git history).
  - Helper tests (2026-12-12): `helper/scripts/test.sh` repeats these checks with the real helper: `http` image from `127.0.0.1` and from the host name `ace-test.localtest.me` load, no `Referer`, `block_remote_images` blocks both and the server gets no request. Status: `PASS`.
- R-02: Mermaid and the CSP. ADR-010 blocks `'unsafe-eval'`. If the Mermaid version needs `eval` or `new Function`, diagrams do not render. A prototype must confirm this. A change of the CSP needs an ADR update.
  - **Status: Resolved (2026-12-12).** `mermaid@12.4.1` renders a flowchart and a sequence diagram under the ADR-010 CSP. There are no CSP violations. The CSP does not change. `style-src 'unsafe-inline'` is necessary: without it, the diagrams are broken. Mermaid must use `securityLevel: "strict"`. Evidence: `spike/evidence/r02-*.png` (git history).
  - Helper tests (2026-12-12): with the renderer bundle `0.1.0` of the `renderer-bundle` branch, the real helper renders a flowchart and a sequence diagram with 0 CSP violations (`test.sh --renderer-dir`). Status: `PASS`. CI runs this check when the bundle is in `helper/Resources/renderer/`.
  - Remaining action: each Mermaid upgrade must run the same check again (a renderer test under the CSP). The test is `npm --prefix renderer run test:webkit` (added 2026-12-12).
- R-03: Ad-hoc signature of the bundle. If Homebrew changes the executable after the build (relocation), the ad-hoc bundle signature becomes invalid. The formula test must run `codesign --verify` on the installed bundle.
  - **Status: Resolved for source builds (2026-12-12).** The formula test runs `codesign --verify --strict`. A local `brew install --build-from-source` and `brew test` passed (ADR-005, "Local formula check"). Not tested yet: a bottle (possible only after the repository is public, D-21).
- R-06: macOS 26 runners. The bottle must be built on macOS 26 (D-18). A first CI run must confirm that GitHub Actions has a hosted macOS 26 arm64 runner.
  - **Status: Resolved (2026-12-12).** The CI label `macos-26` gives macOS 26.7.3 (build 25G342), `arm64` (CI run 49020445472, PR #4).
- R-04: Command Line Tools on GitHub Actions runners. CI must build with `DEVELOPER_DIR=/Library/Developer/CommandLineTools`. A first CI run must confirm that the hosted macOS runners have the Command Line Tools.
  - **Status: Resolved (2026-12-12).** The `macos-26` runner has the Command Line Tools. With `DEVELOPER_DIR=/Library/Developer/CommandLineTools`, `swiftc` is `/Library/Developer/CommandLineTools/usr/bin/swiftc` (Swift 6.3.3). The helper builds, and `helper/scripts/test.sh` passes (CI run 49020445472).
- R-05: Start of an AppKit bundle executable outside LaunchServices. ADR-007 starts the executable directly with pipes. A prototype must confirm that the window, `WKWebView` and "no focus on update" (REQ-35) operate in this mode.
  - **Status: Resolved (2026-12-12)** with the CI run of the real helper (see the last item). First spike result: partly resolved. Confirmed: the direct start with pipes, `Bundle.main`, the activation policy `accessory`, the window, `WKWebView`, the scheme handlers, the JavaScript round trip, and the stop when stdin closes (less than 30 ms).
  - Not confirmed: "no focus on update". The helper stayed inactive and its window never became key. But the screen was locked during the run, and a locked screen also blocks an explicit activation (the positive control did not pass).
  - **Deferred (D-25).** The automatic tests of the real helper must include the focus check with a positive control. They must run on a machine with an unlocked console session (local run or CI).
  - Helper tests (2026-12-12): `helper/scripts/test.sh` has the focus check with the positive control. Local run: the console was locked again, thus the result is `INCONCLUSIVE` (no focus events, the helper never active or key, but the control is not possible). CI run 49020445472 (PR #4, `macos-26`, console not locked): the positive control is `PASS` (the explicit activation makes the app active and the window key, and the detector sees `app_became_active` and `window_became_key`). The no-focus check is `PASS`: during `show` and 5 updates there were no focus events, and the helper was never active, key or frontmost. All other R-05 items are confirmed again with the real helper (direct start, `Bundle.main`, policy `accessory`, window, stop on stdin end-of-file in 5 ms, stop on parent death in approximately 1.2 s).

## 6. Decisions log

| ID | Date | Decision | Reason |
|---|---|---|---|
| D-01 | 2026-12-12 | Use a separate native preview window, not a Sublime Text view. | The minihtml engine cannot show Mermaid or the GitHub layout. |
| D-02 | 2026-12-12 | macOS only. | User requirement. |
| D-03 | 2026-12-12 | No math. Dark theme later. | User requirement. |
| D-04 | 2026-12-12 | Offline renderer. No GitHub API. | Privacy. |
| D-05 | 2026-12-12 | Distribute the package with Package Control. | User requirement. |
| D-06 | 2026-12-12 | Distribute the helper as a Homebrew formula with bottles in the tap `bondedloops/homebrew-tap`. | The project has no Apple Developer ID. Formula bottles are not quarantined. A source build needs only the Command Line Tools. |
| D-07 | 2026-12-12 | No local compilation fallback in the package. | Homebrew bottles make it unnecessary. |
| D-08 | 2026-12-12 | Two-way scroll synchronization is mandatory. | User requirement. |
| D-09 | 2026-12-12 | Relative `.md` links open in Sublime Text. | User requirement. |
| D-10 | 2026-12-12 | One preview window. It follows the active view. | User requirement. |
| D-11 | 2026-12-12 | The preview window is free-floating by default. Attach left or right is a setting. | User requirement. |
| D-12 | 2026-12-12 | Package name: `AceMarkdownLive`. Repository: `bondedloops/AceMarkdownLive`. | User requirement. The name is not in the Package Control registry (checked 2026-12-12). |
| D-13 | 2026-12-12 | The repository is private until v1 operates correctly. Then it becomes public. | User requirement. Package Control and Homebrew need a public repository. |
| D-14 | 2026-12-12 | All git and GitHub work uses the `bondedloops` account. | User rule for all projects in `~/contrib`. |
| D-15 | 2026-12-12 | The project has a self-documenting `Makefile`. | User requirement. |
| D-16 | 2026-12-12 | The preview loads remote images by default. A setting blocks them. (Closes Q-01.) | Same result as GitHub. The user can stop the network requests. |
| D-17 | 2026-12-12 | No support for Intel Macs. No Intel bottles. No Intel discovery path. (Closes Q-02.) | User decision. Intel Macs are at end of life. |
| D-18 | 2026-12-12 | The minimum macOS version is 26. The deployment target is macOS 26. The bottle is built on macOS 26. (Closes Q-03.) | User decision. |
| D-19 | 2026-12-12 | For a buffer of more than 2 MB, the preview updates only on save or after 1 s without a change. (Closes Q-04.) | User decision. Accepts the ADR-003 proposal. |
| D-20 | 2026-12-12 | The minimum Sublime Text build is 4107. Tests use the current stable build. (Closes Q-05.) | User decision. |
| D-21 | 2026-12-12 | The repository stays private. The agent asks the user before it makes any repository public, also for a release candidate. Until then, bottles are tested with a local tap only. (Closes Q-06.) | User decision. |
| D-22 | 2026-12-12 | For users without the Command Line Tools: a note in the README and in `usage.md`, and the "helper not found" dialog suggests `xcode-select --install`. (Closes Q-07.) | User decision. |
| D-23 | 2026-12-12 | License: MIT. | User decision. |
| D-24 | 2026-12-12 | The user cannot test prototypes manually. Each prototype and each test must verify itself automatically and give evidence (logs, snapshots). | User constraint. |
| D-25 | 2026-12-12 | Merge the spike (PR #1). Defer the "no focus" check (R-05) to the automatic tests of the real helper. | User decision. The console was locked during the spike runs. |
| D-26 | 2026-12-12 | Build the v1 components in parallel: `renderer-bundle` (sonnet), `helper-app` (opus), `st-plugin` (sonnet). Each has its own worktree, branch and PR. The interface between the helper and the renderer is ADR-011. | User decision. |
| D-27 | 2026-12-12 | The package registers as the Markdown previewer through Command Palette entries that show only in Markdown views (REQ-100 to REQ-102). Names start with `Markdown Preview:`. | User requirement. Sublime Text has no previewer API (examined in the `Default` and `Markdown` packages of the installed Sublime Text). |
| D-28 | 2026-12-12 | No shell command in v1. | User decision. |
| D-29 | 2026-12-12 | No Finder "Open With" integration in v1. | User decision. The helper is in the Homebrew prefix. LaunchServices does not find it there. |
| D-30 | 2026-12-12 | Default key binding ⌘⌥M in Markdown views. Context menu entry in Markdown views. | User decision. |
| D-31 | 2026-12-12 | The package finds a helper in the development checkout when the package folder is a link made by `make dev-install`. | User requirement: helper discovery is critical. |
| D-32 | 2026-12-12 | The author name of merge commits on `main` is made the same as the current account display name (history rewrite, force push). Merged branches are deleted. Old commits that stay reachable from the hidden GitHub pull request refs are accepted. | User decision. |
| D-33 | 2026-12-12 | Two repositories: `bondedloops/AceMarkdownLive` and the tap `bondedloops/homebrew-tap`. Install command: `brew install bondedloops/tap/ace-markdown-live`. | User decision. The one-line install is cleaner than a custom-URL tap. |
| D-34 | 2026-12-12 | The project has an application icon: the "split view" design (editor, preview with a diagram, sync arrows). Source: `docs/assets/icon.svg`. | User decision (variant B). |
| D-35 | 2026-12-12 | No private names (the user's personal names and personal account names) in any file, commit, branch, pull request text or release. Paths in documents and evidence use `~` or relative paths. Release files are built on CI runners. | User requirement. |
| D-36 | 2026-12-12 | Third-party notices: `THIRD_PARTY_NOTICES.md` in the repository, `LICENSES.txt` in the helper, and the notices in `share/doc` of the Homebrew installation. No code from QuickMD is used. No credit line for QuickMD. | User decision. License obligations of the bundled packages. |
| D-37 | 2026-12-12 | Distribute with a `curl` installer (`install.sh`, `install-helper.sh`) and GitHub release files. Remove Homebrew (formula, tap) and Package Control. Supersedes D-05, D-06, D-07, D-33 and REQ-80 to REQ-84 (old text). One repository. | User decision. Fewer tools for the user. `curl` does not set the quarantine attribute, so the unsigned helper starts without a Gatekeeper warning. |
| D-38 | 2026-12-12 | The helper location is `~/Library/Application Support/AceMarkdownLive/`. | User decision. The helper is not an application that the user opens. |
| D-39 | 2026-12-12 | Updates in v1: the user runs the install command again. An update notice in the package is a later item. | User decision. |
| D-40 | 2026-12-12 | The default key binding changes from ⌘⌥M to the chord ⌘K, M. Supersedes the key part of D-30. Release 0.1.1. | User decision. The LSP package binds ⌘⌥M (`primary+alt+m`, diagnostics panel) and loads after this package, so ⌘⌥M did not operate. ⌘K, M is free in Sublime Text and in the examined packages (1322 bindings). |
