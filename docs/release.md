# AceMarkdownLive: Release

This document uses ASD-STE100 Simplified Technical English.

## Package Control

Status: not submitted. Do not open a pull request to the channel before the items in "Before you submit" are complete.

### Files

| File | Purpose |
|---|---|
| `packaging/package-control/entry.json` | The entry for `repository/a.json` of the channel. |
| `plugin/messages.json`, `plugin/messages/install.txt` | The message that Package Control shows after the installation. |

### Release asset

1. Run `make package`.
2. Attach `build/AceMarkdownLive.sublime-package` to the GitHub release. The file name must not change, because `entry.json` uses it.
3. The release tag must be a semantic version with an optional `v` at the start, for example `v0.1.0`. A draft release is ignored.
4. For a new version with a message to the user, add the version and a text file to `plugin/messages.json`.

### Blocker: the channel check rejects `asset`

Examined on 2026-12-12:

- The channel is `sublimehq/package_control_channel` (`wbond/package_control_channel` goes to it). Its branch `master` uses `schema_version` `3.0.0`. No entry uses `asset`.
- A pull request to the channel runs `packagecontrol/st-schema-reviewer-action` (commit `aa8d4a6`). For a release in the default channel, it permits only the keys `base`, `tags`, `branch`, `sublime_text`, `platforms`, `dependencies`, `version`, `date` and `url`, and it requires `tags` or `branch`. Thus, `entry.json` fails with `Unknown key "asset"`. This result comes from the source of the check. The check was not run.
- The crawler that builds the channel (`packagecontrol/thecrawl`) supports `asset`.
- The change to schema `4.0.0` is open: channel pull request 9261 (draft) and reviewer pull request 13. There is no date.

Options:

1. Wait for schema `4.0.0`. Then submit `entry.json` without changes.
2. Ask the channel maintainers to accept `entry.json` before that. The check stays red.
3. Use tags, which the check accepts today. A tag can point to a commit that contains only the content of `plugin/` (`git subtree split --prefix=plugin`). Then the root of the tag archive is the package root. The release workflow must push tags such as `st-0.1.0`, and `messages.json` and the README stay correct. No third repository is necessary. Replace the release in `entry.json` with:

   ```json
   { "sublime_text": ">=4107", "platforms": ["osx-arm64"], "tags": "st-" }
   ```

   This option changes the decision in architecture section 3.1. The user must select it. It was not tested.

### Before you submit

- The repository is public (D-13). The channel cannot read a private repository.
- A release with the asset exists (or the tag of option 3).
- The channel asks the author to write the pull request text. Use the template in the channel repository.
- Two items of the template conflict with decision D-30. The template says that a package does not add context menu entries or key bindings. Explain in the pull request: the menu entry and ⌘⌥M operate only in Markdown views. The reviewers can ask for a commented binding instead.
- The template asks for similar packages. The channel has `MarkdownPreview`, `MarkdownLivePreview`, `MarkdownPreviewOverlay` and `Markmon real-time markdown preview`. The difference: a native live preview window with GitHub style, Mermaid and two-way scroll synchronization.

### Sources

- Channel: https://github.com/sublimehq/package_control_channel (readme, `.github/`, `repository/`)
- Guide: https://docs.sublimetext.io/guide/package-control/submitting.html
- Keys of a release: https://github.com/wbond/package_control/blob/master/example-repository.json
- Messages: https://packagecontrol.io/docs/messaging
- Check: https://github.com/packagecontrol/st-schema-reviewer-action
