# Release runbook

This document uses ASD-STE100 Simplified Technical English. It gives the steps to release a version of AceMarkdownLive. The example version is `0.1.0`. Use the real version.

Related decisions: ADR-005 (Homebrew formula, tap, release workflow), section 3.1 of `docs/architecture.md` (Package Control asset), D-21 (private repository), D-33 (two repositories), D-35 (no private names, release files from CI), D-36 (license texts).

## 1. Rules

- Do the steps in the given sequence. Do not skip a step.
- Steps with **USER OK** change the visibility of a repository or make a new repository. Do these steps only after the user writes an approval for that step (D-21).
- Build all release files on the CI runners. Do not attach files from a local computer (D-35).
- Do not write a private name, a home-folder user name or an absolute path of a local computer into a file, a commit, a tag message, a pull request or a release text (D-35). Use `~` or relative paths.
- Use the account `bondedloops` for `git` and `gh`.

## 2. Before the release

1. Make sure that all pull requests for the version are merged into `main`.
2. Make sure that the last CI run on `main` passed (workflows `CI` and `Release`):

   ```sh
   gh run list -R bondedloops/AceMarkdownLive --branch main --limit 5
   ```

3. Make sure that the versions agree. The file `VERSION` contains `0.1.0`. `helper/scripts/test.sh` compares `VERSION` with the helper, the formula, the package and the renderer. Result: no `FAIL`.
4. Make sure that the `url` line of `packaging/homebrew/ace-markdown-live.rb` contains `v0.1.0/ace-markdown-live-0.1.0.tar.gz`.
5. Make sure that `THIRD_PARTY_NOTICES.md` exists in the repository root (D-36).
6. In `CHANGELOG.md`, change the heading `## 0.1.0 (not released)` to `## 0.1.0 (YYYY-MM-DD)`. The release workflow copies this section into the release notes. Commit this change to `main`.

## 3. Tag the version in AceMarkdownLive

1. Make the tag on the `main` commit of step 2.6, and push it:

   ```sh
   git switch main && git pull --ff-only
   git tag -a v0.1.0 -m "AceMarkdownLive 0.1.0"
   git push origin v0.1.0
   ```

2. The tag starts the workflow `Release` (`.github/workflows/release.yml`). Wait for the result:

   ```sh
   gh run list -R bondedloops/AceMarkdownLive --workflow release.yml --limit 1
   gh run watch -R bondedloops/AceMarkdownLive <run-id> --exit-status
   ```

3. The workflow does these steps on a macOS 26 arm64 runner:
   - It stops if the tag is not `v` + `VERSION`.
   - It makes `AceMarkdownLive.sublime-package` (`make package`) and the source archive `ace-markdown-live-0.1.0.tar.gz` (`make dist`).
   - It writes the release formula `ace-markdown-live.rb` with the release `url` and the `sha256` of the archive (`packaging/homebrew/release-formula.sh`).
   - It installs the release formula from a local tap with the new archive (`brew install --build-from-source`), then runs `brew test` and `brew audit --strict`.
   - It writes `SHA256SUMS`.
   - It makes a **draft** GitHub release `v0.1.0` with these 4 files.
4. If the workflow fails: read the log, correct the problem on `main` with a pull request, delete the tag (`git push origin :refs/tags/v0.1.0` and `git tag -d v0.1.0`), and start again at step 3.1.

## 4. Publish the release

1. Examine the draft release: the notes, the 4 files and `SHA256SUMS`.

   ```sh
   gh release view v0.1.0 -R bondedloops/AceMarkdownLive
   ```

2. Publish the draft:

   ```sh
   gh release edit v0.1.0 -R bondedloops/AceMarkdownLive --draft=false
   ```

   While the repository is private, only collaborators can see the release.

## 5. Make AceMarkdownLive public (USER OK)

- Homebrew downloads the source archive and the bottle without credentials (ADR-005, finding (d)). Package Control also downloads the package without credentials. Thus, users can install only after the repository is public.
- Do this step only with a written approval of the user (D-21):

  ```sh
  gh repo edit bondedloops/AceMarkdownLive --visibility public --accept-visibility-change-consequences
  ```

## 6. Make the tap repository (USER OK)

1. Do this step only with a written approval of the user. The tap must be public, because users download the formula and the bottles from it:

   ```sh
   gh repo create bondedloops/homebrew-tap --public --description "Homebrew tap for AceMarkdownLive"
   ```

2. Clone it into a temporary folder:

   ```sh
   git clone https://github.com/bondedloops/homebrew-tap.git ~/tmp/homebrew-tap
   ```

## 7. Push the tap files

1. Put the tap files without the formula on `main` of the tap. Run these commands in the AceMarkdownLive checkout:

   ```sh
   cp packaging/homebrew/tap/README.md ~/tmp/homebrew-tap/
   cp -R packaging/homebrew/tap/.github ~/tmp/homebrew-tap/
   git -C ~/tmp/homebrew-tap add -A
   git -C ~/tmp/homebrew-tap commit -m "Add the README and the workflows"
   git -C ~/tmp/homebrew-tap push origin main
   ```

2. In the tap settings (**Settings > Actions > General > Workflow permissions**), select **Read and write permissions**. `brew pr-pull` must push to `main` and make a release.

## 8. Bottle pull request

1. Download the release formula and copy it into a new branch of the tap:

   ```sh
   gh release download v0.1.0 -R bondedloops/AceMarkdownLive -p ace-markdown-live.rb -D ~/tmp/release-0.1.0
   git -C ~/tmp/homebrew-tap switch -c ace-markdown-live-0.1.0
   packaging/homebrew/prepare-tap.sh ~/tmp/homebrew-tap ~/tmp/release-0.1.0/ace-markdown-live.rb
   git -C ~/tmp/homebrew-tap add -A
   git -C ~/tmp/homebrew-tap commit -m "ace-markdown-live 0.1.0"
   git -C ~/tmp/homebrew-tap push -u origin ace-markdown-live-0.1.0
   gh pr create -R bondedloops/homebrew-tap --fill
   ```

2. The pull request starts `brew test-bot` (`tests.yml`) on `macos-26`. It builds the bottle and runs `brew test` and `brew audit`. Wait for a green result. The bottle is the artifact `bottles_macos-26`.
3. Get the head commit SHA of the pull request:

   ```sh
   gh pr view <number> -R bondedloops/homebrew-tap --json headRefOid -q .headRefOid
   ```

4. Start `brew pr-pull` (`publish.yml`):

   ```sh
   gh workflow run publish.yml -R bondedloops/homebrew-tap -f pull_request=<number> -f head_sha=<sha>
   ```

5. The workflow uploads the bottle to a GitHub release of the tap, adds the `bottle do` block to the formula and pushes the commits to `main`. Make sure that the pull request is closed and that `Formula/ace-markdown-live.rb` on `main` has a `bottle do` block with `arm64_tahoe`.

## 9. Verify the installation on a clean machine

1. Start the workflow `verify install` (`verify-install.yml`) of the tap. It uses a new macOS 26 arm64 runner:

   ```sh
   gh workflow run verify-install.yml -R bondedloops/homebrew-tap
   gh run watch -R bondedloops/homebrew-tap <run-id> --exit-status
   ```

2. The workflow runs `brew install bondedloops/tap/ace-markdown-live` and makes sure that:
   - Homebrew poured the bottle (`Pouring ace-markdown-live--0.1.0...`). There was no source build.
   - `brew test` passes (`--version`, license texts, icon, signature).
   - `codesign --verify --strict` passes and the bundle has no quarantine attribute.
   - `share/doc/ace-markdown-live` contains the license texts.
3. Optional: on a Mac with macOS 26 and without the Command Line Tools, run the same command. Homebrew must pour the bottle and must not ask for the Command Line Tools (finding F-1).

## 10. Package Control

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

## 11. After the release

1. In `CHANGELOG.md`, add the heading of the next version with `(not released)`.
2. Remove the temporary folders `~/tmp/homebrew-tap` and `~/tmp/release-0.1.0`.
