# AceMarkdownLive

<p><img width="3414" height="1964" alt="Screenshot" src="https://github.com/user-attachments/assets/05b33609-a26e-4d9a-968c-1fea72347502" /></p>

Possibly the only Live, Github-Flavored Markdown preview plugin for [Sublime Text](https://www.sublimetext.com) that 
renders complex .md files in a stunningly beautiful way. It even supports [Mermaid](https://mermaid.js.org) 
diagrams out of the box. The preview intentionally looks the way your markdown will look 
on GitHub, which is where they usually end-up anyway. You never need to wonder.

Version 0.1.1.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash
```

Then restart Sublime Text, open a Markdown file and push ⌘K, then M.

You do not need Homebrew, Package Control, Xcode or an administrator password. Requirements: macOS 26 or later on an Apple Silicon Mac, and Sublime Text 4.

## Use

Open a Markdown file and push ⌘K, then M. Or push ⌘⇧P, type `preview`, and select **Markdown Preview: Open in AceMarkdownLive**. Or right-click in the file and select **Open in AceMarkdownLive**.

## Features

- GitHub CSS and GitHub Flavored Markdown: tables, task lists, alerts, footnotes, front 
  matter, emoji, syntax highlighting.
- Mermaid diagrams.
- Live update while you type. You do not have to save the file.
- Two-way scroll synchronization between the editor and the preview.
- One preview window. It follows the active Markdown tab.
- Click a relative `.md` link to open that file in Sublime Text.
- Offline. The package does not send your document to a network service.

## Requirements

- macOS 26 (Tahoe) or later, on an Apple Silicon Mac.
- Sublime Text 4 (build 4107 or later).

## Update or remove

To update, run the install command again. To remove AceMarkdownLive:

```bash
curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash -s -- --uninstall
```

## Documentation

- [Usage](docs/usage.md)
- [Requirements](docs/requirements.md)
- [Architecture](docs/architecture.md)

## Third-party software

The preview helper contains open-source JavaScript and CSS: markdown-it and its plugins, Mermaid and its dependencies, highlight.js, DOMPurify, github-markdown-css and gemoji. Each package keeps its own license. The full license texts are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and in the helper application (`Contents/Resources/renderer/LICENSES.txt`).

"GitHub" in this document describes the look of the preview. This project is not related to GitHub, Inc.

## License

MIT. See [LICENSE](LICENSE).
