# Release runbook

This document uses ASD-STE100 Simplified Technical English. It gives the steps to release a version of AceMarkdownLive. The example version is `0.1.0`. Use the real version.

Related decisions: ADR-013 (curl installer and release files), D-21 and REQ-85 (the repository is private until the user approves), D-35 (no private names, release files from CI), D-37 (no Homebrew, no Package Control), D-39 (updates: run the install command again).

Change (2026-12-12, D-37): this runbook replaces the Homebrew and Package Control runbook. There is no tap repository and no Package Control channel entry.

## 1. Rules

- Do the steps in the given sequence. Do not skip a step.
- A step with **USER OK** changes the visibility of the repository. Do this step only after the user writes an approval for it (REQ-85).
- Build all release files on the CI runner. Do not attach files from a local computer (D-35).
- Do not write a private name, a home-folder user name or an absolute path of a local computer into a file, a commit, a tag message, a pull request or a release text (D-35). Use `~` or relative paths.
- Use the account `bondedloops` for `git` and `gh`.

## 2. The release files

The workflow `Release` (`.github/workflows/release.yml`) makes these files on a macOS 26 arm64 runner. The installer downloads them.

| File | Content |
|---|---|
| `AceMarkdownLive-Preview-0.1.0-arm64.tar.gz` | The helper bundle `AceMarkdownLive Preview.app` (`helper/scripts/release-files.sh`). |
| `AceMarkdownLive.sublime-package` | The Sublime Text package (`make package`). |
| `SHA256SUMS` | The SHA-256 of the two files. The installer verifies each file with it. |

## 3. Before the release

1. Make sure that all pull requests for the version are merged into `main`.
2. Make sure that the last runs of the workflows `CI` and `Release` on `main` passed:

   ```sh
   gh run list -R bondedloops/AceMarkdownLive --branch main --limit 5
   ```

3. Make sure that the file `VERSION` contains `0.1.0`. `helper/scripts/test.sh` compares `VERSION` with the helper, the package and the renderer. Result: no `FAIL`.
4. Make sure that `THIRD_PARTY_NOTICES.md` exists in the repository root (D-36).
5. In `CHANGELOG.md`, change the heading `## 0.1.0 (not released)` to `## 0.1.0 (YYYY-MM-DD)`. The workflow copies this section into the release notes. Commit this change to `main`.

## 4. Tag the version

1. Make the tag on the `main` commit of step 3.5, and push it:

   ```sh
   git switch main && git pull --ff-only
   git tag -a v0.1.0 -m "AceMarkdownLive 0.1.0"
   git push origin v0.1.0
   ```

2. The tag starts the workflow `Release`. Wait for the result:

   ```sh
   gh run list -R bondedloops/AceMarkdownLive --workflow release.yml --limit 1
   gh run watch -R bondedloops/AceMarkdownLive <run-id> --exit-status
   ```

3. The workflow does these steps:
   - Job `build` (macOS 26 arm64): it stops if the tag is not `v` + `VERSION`. It builds the helper with the Command Line Tools only. It makes the 3 release files. It runs `install.sh` against them in a temporary HOME (`helper/scripts/verify-install.sh`).
   - Job `release`: it makes a **draft** GitHub release `v0.1.0` with the 3 files. The notes come from `CHANGELOG.md`.
   - Job `verify-draft` (macOS 26 arm64): it downloads the 3 files of the draft release and runs `install.sh` against them again.
4. If the workflow fails: read the log. Correct the problem on `main` with a pull request. Delete the draft release (`gh release delete v0.1.0 -R bondedloops/AceMarkdownLive`) if it exists. Delete the tag (`git push origin :refs/tags/v0.1.0` and `git tag -d v0.1.0`). Then start again at step 4.1.

## 5. Publish the release

1. Examine the draft release: the notes, the 3 files and `SHA256SUMS`.

   ```sh
   gh release view v0.1.0 -R bondedloops/AceMarkdownLive
   ```

2. Publish the draft. After this step, `releases/latest/download/` points to this release:

   ```sh
   gh release edit v0.1.0 -R bondedloops/AceMarkdownLive --draft=false --latest
   ```

   While the repository is private, only collaborators can see the release. The install command operates only after step 6.

## 6. Make the repository public (USER OK, first release only)

- `curl` downloads `install.sh` and the release files without credentials. Thus, users can install only after the repository is public (REQ-85).
- Do this step only with a written approval of the user:

  ```sh
  gh repo edit bondedloops/AceMarkdownLive --visibility public --accept-visibility-change-consequences
  ```

## 7. Verify the installation

1. On a Mac with macOS 26 or later, Apple Silicon and Sublime Text, run the command of `README.md`:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash
   ```

2. Expected output: `- Checksums: correct`, `- Helper: Installed 0.1.0 ...` (or `Updated`), `- Package: 0.1.0 ...`, `Done.` Exit code 0.
3. Examine the helper:

   ```sh
   ~/Library/Application\ Support/AceMarkdownLive/AceMarkdownLive\ Preview.app/Contents/MacOS/AceMarkdownLivePreview --version
   ```

   Expected: `{"protocol":1,"version":"0.1.0"}`.
4. Restart Sublime Text, open a Markdown file and push ⌘K, then M. The preview window opens without a Gatekeeper warning.
5. Optional: run the command again. Expected: `Updated 0.1.0`. Then run it with `-s -- --uninstall` after `bash`. Expected: the two files are removed.

The automatic checks of step 4.3 (`verify-install.sh`) and `tests/installer/` do the same checks with a temporary HOME. Step 7 adds the real download from GitHub and the real Sublime Text.

## 8. After the release

1. In `CHANGELOG.md`, add the heading of the next version with `(not released)`.
2. To make the next version, change `VERSION` (see `docs/usage.md`, section 6.1).
