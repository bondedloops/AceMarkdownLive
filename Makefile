# AceMarkdownLive development tasks. See docs/architecture.md, section 7.
# Keep this file compatible with GNU make 3.81 (the macOS version).

.DEFAULT_GOAL := help

BUILD       := build
APP_NAME    := AceMarkdownLive Preview.app
PACKAGE     := $(BUILD)/AceMarkdownLive.sublime-package
BUNDLE_DIR  := helper/Resources/renderer
FORMULA     := packaging/homebrew/ace-markdown-live.rb
TAP         := local/ace-test
FILE        ?= tests/plugin/fixtures/run.md
PYTHON      ?= python3
ST_PACKAGES ?= $(HOME)/Library/Application Support/Sublime Text/Packages
VERSION     := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' plugin/ace_markdown_live/__init__.py)
SOURCE_NAME := ace-markdown-live-$(VERSION)
ARCHIVE     := $(BUILD)/$(SOURCE_NAME).tar.gz

export PYTHONDONTWRITEBYTECODE := 1

# Stop with a clear message if a file of a different component does not exist.
# Use: $(call need,<file>,<owner>)
define need
	@test -e "$(1)" || { echo "$@: missing \"$(1)\" (component $(2), ADR-011). It is not in this checkout yet." >&2; exit 1; }
endef

# build/ ignores itself, so no root .gitignore entry is necessary.
define build_dir
	@mkdir -p "$(BUILD)" && echo '*' > "$(BUILD)/.gitignore"
endef

.PHONY: help setup bundle bundle-check helper helper-clt package dev-install dev-uninstall \
	run test test-renderer test-plugin test-helper snapshots lint dist brew-test clean

help: ## Show all targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-z][a-z-]*:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(firstword $(MAKEFILE_LIST))

setup: ## Install the development dependencies (renderer)
	$(call need,renderer/package.json,renderer-bundle)
	npm --prefix renderer ci

bundle: ## Build the renderer bundle into helper/Resources/renderer/
	$(call need,renderer/package.json,renderer-bundle)
	npm --prefix renderer run build

bundle-check: bundle ## Fail if a new bundle build differs from the committed files
	@changes="$$(git status --porcelain -- $(BUNDLE_DIR))"; \
	if [ -n "$$changes" ]; then \
		echo "bundle-check: the committed bundle is out of date:" >&2; echo "$$changes" >&2; exit 1; \
	fi; echo "bundle-check: OK"

helper: ## Build the preview helper app (release)
	$(call need,helper/scripts/build.sh,helper-app)
	helper/scripts/build.sh

helper-clt: ## Build the helper with only the Command Line Tools (no Xcode)
	$(call need,helper/scripts/build.sh,helper-app)
	helper/scripts/build.sh --clt

package: ## Make build/AceMarkdownLive.sublime-package from plugin/
	$(build_dir)
	@rm -f "$(PACKAGE)"
	cd plugin && zip -q -X -r "../$(PACKAGE)" . -x '*__pycache__*' '*.pyc' '*.DS_Store'
	@unzip -Z1 "$(PACKAGE)" | sort

dev-install: ## Link plugin/ into the Sublime Text Packages folder
	@link="$(ST_PACKAGES)/AceMarkdownLive"; \
	test -d "$(ST_PACKAGES)" || { echo "dev-install: no folder $(ST_PACKAGES)" >&2; exit 1; }; \
	if [ -L "$$link" ] && [ "$$(readlink "$$link")" = "$(CURDIR)/plugin" ]; then \
		echo "dev-install: already linked"; \
	elif [ -e "$$link" ] || [ -L "$$link" ]; then \
		echo "dev-install: $$link exists. Remove it first." >&2; exit 1; \
	else \
		ln -s "$(CURDIR)/plugin" "$$link" && echo "dev-install: $$link -> $(CURDIR)/plugin"; \
	fi

dev-uninstall: ## Remove the link that dev-install made
	@link="$(ST_PACKAGES)/AceMarkdownLive"; \
	if [ -L "$$link" ] && [ "$$(readlink "$$link")" = "$(CURDIR)/plugin" ]; then \
		rm "$$link" && echo "dev-uninstall: removed $$link"; \
	elif [ -e "$$link" ] || [ -L "$$link" ]; then \
		echo "dev-uninstall: $$link is not the link of this checkout. Not removed." >&2; exit 1; \
	else \
		echo "dev-uninstall: nothing to remove"; \
	fi

run: helper ## Build the helper and start it with FILE=<markdown file>
	$(PYTHON) tests/plugin/run_helper.py "$(FILE)" --helper "$(BUILD)/$(APP_NAME)"

test: test-plugin test-renderer ## Run all tests that do not need Xcode

test-renderer: ## Compare the rendered fixtures with the HTML snapshots
	$(call need,renderer/package.json,renderer-bundle)
	npm --prefix renderer test

test-plugin: ## Run the unit tests of the Sublime Text package
	$(PYTHON) -m unittest discover -s tests/plugin -t tests/plugin

test-helper: ## Run the automatic helper checks
	$(call need,helper/scripts/test.sh,helper-app)
	helper/scripts/test.sh

snapshots: ## Write the HTML snapshots of the fixtures again
	$(call need,renderer/package.json,renderer-bundle)
	npm --prefix renderer run snapshots

lint: ## Run the linters that are installed (Python, JavaScript, Swift)
	$(PYTHON) -c 'import ast,pathlib,sys; [ast.parse(p.read_text("utf-8"), str(p), feature_version=(3,8)) for d in ("plugin","tests/plugin") for p in pathlib.Path(d).rglob("*.py")]; print("lint: Python 3.8 syntax OK")'
	@if command -v ruff >/dev/null; then ruff check plugin tests/plugin; else echo "lint: SKIP ruff (not installed)"; fi
	@if [ -e renderer/package.json ]; then npm --prefix renderer run lint --if-present; else echo "lint: SKIP JavaScript (no renderer/ yet)"; fi
	@if [ -d helper/Sources ] && command -v swift-format >/dev/null; then swift-format lint -r helper/Sources; else echo "lint: SKIP Swift (no helper/ or no swift-format)"; fi

dist: ## Make the source archive for a local Homebrew test
	$(build_dir)
	git archive --format=tar.gz --prefix="$(SOURCE_NAME)/" -o "$(ARCHIVE)" HEAD
	@echo "dist: $(ARCHIVE) (committed files only)"

brew-test: ## Install the formula from a local tap, then brew test and audit
	$(call need,$(FORMULA),helper-app)
	@grep -q '^  url ' "$(FORMULA)" && grep -q '^  sha256 ' "$(FORMULA)" || \
		{ echo "brew-test: $(FORMULA) needs a 'url' line and a 'sha256' line" >&2; exit 1; }
	$(MAKE) dist
	@set -e; \
	brew tap | grep -qx "$(TAP)" || brew tap-new --no-git "$(TAP)"; \
	trap 'brew uninstall --force "$(TAP)/ace-markdown-live"; brew untap --force "$(TAP)"' EXIT; \
	sha="$$(shasum -a 256 "$(ARCHIVE)" | cut -d' ' -f1)"; \
	sed -e "s|^  url .*|  url \"file://$(CURDIR)/$(ARCHIVE)\"|" \
	    -e "s|^  sha256 .*|  sha256 \"$$sha\"|" "$(FORMULA)" > "$$(brew --repository "$(TAP)")/Formula/ace-markdown-live.rb"; \
	HOMEBREW_NO_AUTO_UPDATE=1 brew install --build-from-source "$(TAP)/ace-markdown-live"; \
	brew test "$(TAP)/ace-markdown-live"; \
	brew audit --formula "$(TAP)/ace-markdown-live"

clean: ## Remove build/ and other generated files
	rm -rf "$(BUILD)" helper/.build
	find plugin tests -type d -name __pycache__ -prune -exec rm -rf {} +
