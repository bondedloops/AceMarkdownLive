# bondedloops Homebrew tap

This tap has the formula `ace-markdown-live`: the preview helper of the Sublime Text package
[AceMarkdownLive](https://github.com/bondedloops/AceMarkdownLive).

## Install

```sh
brew install bondedloops/tap/ace-markdown-live
```

Requirements: macOS 26 (Tahoe) or later, on an Apple Silicon Mac.

Then install the Sublime Text package "AceMarkdownLive" with Package Control.
Open a Markdown file and push ⌘⌥M.

If you run `brew tap bondedloops/tap` first and then use the short name, trust the formula first:

```sh
brew trust --formula bondedloops/tap/ace-markdown-live
```

## Licenses

The formula installs the license texts in `$(brew --prefix)/share/doc/ace-markdown-live/`.

## Maintenance

The source of the files in this repository is the folder `packaging/homebrew/` of AceMarkdownLive.
Do not change the formula here by hand. Follow `docs/release.md` of AceMarkdownLive.

- `.github/workflows/tests.yml`: `brew test-bot` builds and tests the bottle on each pull request (macOS 26, arm64).
- `.github/workflows/publish.yml`: `brew pr-pull` uploads the bottle to a GitHub release of this tap and merges
  the pull request. Start it from the Actions tab with the pull request number and its head commit SHA.
- `.github/workflows/verify-install.yml`: installs the published formula on a new macOS 26 runner and makes
  sure that Homebrew poured the bottle. Start it from the Actions tab.
