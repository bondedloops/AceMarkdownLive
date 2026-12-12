# AceMarkdownLive: Requirements

Status: Draft for v1. Last update: 2026-12-12.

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

- REQ-80: The user installs the Sublime Text package with Package Control.
- REQ-81: The user installs the preview helper with Homebrew: `brew install bondedloops/tap/ace-markdown-live`.
- REQ-82: The Homebrew installation must not need Xcode. It must not need Apple code signing or notarization.
- REQ-83: If the helper is not installed, the package shows a message with the installation command.

### 3.9 Development

- REQ-90: The repository has a `Makefile`. The default target is `help`.
- REQ-91: The `help` target shows all targets. It gets each description from the `##` comment of the target.

## 4. Out of scope for v1

- Math (KaTeX or MathJax). Decision: not necessary.
- Dark theme. Decision: postponed to a later version.
- Windows and Linux.
- A local compilation fallback inside the package.

## 5. Open questions

None at this time.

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
