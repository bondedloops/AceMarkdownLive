# Renderer fixtures

This document uses ASD-STE100 Simplified Technical English.

Each `*.md` file in this folder tests one group of features.
`expected/<name>.html` is the HTML that `renderHtml` returns (before sanitization, Mermaid and image URL changes).

| Fixture | Requirements | Content |
|---|---|---|
| `gfm.md` | REQ-11 | Tables with alignment, task lists, strikethrough, autolinks. |
| `alerts.md` | REQ-12 | The five GitHub alerts and quotes that are not alerts. |
| `footnotes.md` | REQ-13 | References, repeated references, a definition in the middle. |
| `front-matter.md`, `front-matter-invalid.md` | REQ-14 | YAML table with nested values; invalid YAML. |
| `images.md`, `images/` | REQ-15 | Relative, encoded, parent, remote, data and missing images. |
| `code.md` | REQ-16 | Highlighting, unknown language, indented code, long lines. |
| `mermaid.md` | REQ-17 | Flowchart, sequence, class diagram and a syntax error. |
| `headings.md` | REQ-18, REQ-52 | Duplicate, Unicode and punctuation headings. |
| `emoji.md` | REQ-19 | Emoji shortcodes. |
| `html.md`, `unsafe.md` | REQ-20 | Permitted HTML and unsafe HTML. |
| `nested-lists.md` | ADR-004 | Nested blocks and their source lines. |
| `links.md` | REQ-52, ADR-009 | Each type of link. |

## Automatic tests

```sh
npm --prefix renderer test              # Snapshots and pure functions (Node.js).
npm --prefix renderer run test:webkit   # The committed bundle in WKWebView with the ADR-010 CSP.
npm --prefix renderer run snapshots     # Write the snapshots again after an intended change.
```

Examine the difference of the snapshots before you commit them.

## Manual comparison with GitHub (optional)

The automatic tests do not compare the pictures with GitHub. To compare one fixture manually:

1. Make a secret gist with the fixture: `gh gist create tests/fixtures/alerts.md`. A secret gist is visible to all persons who have its URL.
2. Open the URL of the gist in a browser.
3. Open the same file in Sublime Text and open the preview.
4. Compare the two windows.
5. Delete the gist: `gh gist delete <url>`.

A gist has no repository files. Thus, relative images do not show on GitHub.

## Known differences from GitHub

- The preview does not link `#123`, `@user` or commit IDs. These links need a repository.
- A path that starts with `/` starts at the root of the git repository, as on GitHub. Outside a repository, it is an absolute path on the disk.
- Headings in raw HTML get no anchor ID.
- There is no math support (see the requirements, section 4).
- Custom emoji that are images on GitHub (for example `:octocat:`) show as text.
