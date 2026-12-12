# AceMarkdownLive

Live Markdown preview for Sublime Text. The preview looks like GitHub and shows Mermaid diagrams.

Status: in development. Not released.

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

## Documentation

- [Usage](docs/usage.md)
- [Requirements](docs/requirements.md)
- [Architecture](docs/architecture.md)

## License

MIT. See [LICENSE](LICENSE).
