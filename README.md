<p align="center"><img src="docs/assets/icon-256.png" width="128" height="128" alt="AceMarkdownLive icon"></p>

# AceMarkdownLive

Live Markdown preview for Sublime Text. The preview looks like GitHub and shows Mermaid diagrams.

Status: pre-release (0.1.0).

## Features

- GitHub CSS and GitHub Flavored Markdown: tables, task lists, alerts, footnotes, front matter, emoji, syntax highlighting.
- Mermaid diagrams.
- Live update while you type. You do not have to save the file.
- Two-way scroll synchronization between the editor and the preview.
- One preview window. It follows the active Markdown tab.
- Click a relative `.md` link to open that file in Sublime Text.
- Offline. The package does not send your document to a network service.

## Requirements

- macOS 26 (Tahoe) or later, on an Apple Silicon Mac.
- Sublime Text 4 (build 4107 or later).
- Homebrew.

## Installation

1. Install the preview helper:

   ```sh
   brew install bondedloops/tap/ace-markdown-live
   ```

2. In Sublime Text, install the package **AceMarkdownLive** with Package Control.

You do not need Xcode.

> **Note:** If no prebuilt helper is available for your Mac, Homebrew compiles the helper. Compilation needs the Xcode Command Line Tools. If the installation fails with a compiler error, run `xcode-select --install`. Then do step 1 again.

## Use

Open a Markdown file and push ⌘⌥M. Or push ⌘⇧P, type `preview`, and select **Markdown Preview: Open in AceMarkdownLive**. Or right-click in the file and select **Open in AceMarkdownLive**.

## Documentation

- [Usage](docs/usage.md)
- [Requirements](docs/requirements.md)
- [Architecture](docs/architecture.md)

## Third-party software

The preview helper contains open-source JavaScript and CSS: markdown-it and its plugins, Mermaid and its dependencies, highlight.js, DOMPurify, github-markdown-css and gemoji. Each package keeps its own license. The full license texts are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and in the helper application (`Contents/Resources/renderer/LICENSES.txt`).

"GitHub" in this document describes the look of the preview. This project is not related to GitHub, Inc.

## License

MIT. See [LICENSE](LICENSE).
