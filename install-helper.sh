#!/bin/sh
# AceMarkdownLive installer (docs/architecture.md, ADR-013; docs/requirements.md, REQ-80 to REQ-88).
#
#   curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh | bash
#
# install.sh installs the Sublime Text package and the preview helper. install-helper.sh installs only the
# helper. The two files are the same, except for the line with "ace_mode=". Run the command again to update.
#
# Options (after "bash -s --"):
#   --version X.Y.Z  Install this release, not the latest release.
#   --uninstall      Remove what this installer installed.
#   --help           Show this text.
#
# Locations (no sudo, no change outside ~/Library/Application Support/):
#   ~/Library/Application Support/AceMarkdownLive/AceMarkdownLive Preview.app
#   ~/Library/Application Support/Sublime Text/Installed Packages/AceMarkdownLive.sublime-package
#
# Test hooks (for the automatic tests only, tests/installer/):
#   ACE_RELEASE_BASE_URL    Replaces https://github.com/bondedloops/AceMarkdownLive/releases. The installer
#                           reads BASE/latest/download/FILE or BASE/download/vX.Y.Z/FILE. Also http:// and file://.
#   ACE_TEST_ARCH           Replaces the processor type (arm64 on Apple Silicon).
#   ACE_TEST_OS             Replaces the output of "uname -s" (Darwin on macOS).
#   ACE_TEST_MACOS_VERSION  Replaces the macOS version (sw_vers -productVersion).
#   ACE_TEST_SUBLIME_APP    The installer looks for Sublime Text only at this path.
#
# The whole script is in the function ace_install. The last line calls it. Thus, if the download stops
# in the middle, the shell runs no part of the script.

ace_install() {
  set -eu
  ace_mode="helper"

  ace_releases="https://github.com/bondedloops/AceMarkdownLive/releases"
  ace_app="AceMarkdownLive Preview.app"
  ace_exe="Contents/MacOS/AceMarkdownLivePreview"
  ace_pkg="AceMarkdownLive.sublime-package"
  ace_support="$HOME/Library/Application Support"
  ace_helper_dir="$ace_support/AceMarkdownLive"
  ace_st_dir="$ace_support/Sublime Text"
  ace_pkg_dir="$ace_st_dir/Installed Packages"
  ace_dev_link="$ace_st_dir/Packages/AceMarkdownLive"
  ace_new="$ace_helper_dir/.$ace_app.new"
  ace_old="$ace_helper_dir/.$ace_app.old"
  ace_tmp=""

  ace_say() { printf '%s\n' "$*"; }
  ace_warn() { printf 'WARNING: %s\n' "$*" >&2; }
  ace_fail() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
  }
  # Show a path with "~" for the home folder.
  ace_short() {
    case "$1" in
      "$HOME"/*) printf '~%s' "${1#"$HOME"}" ;;
      *) printf '%s' "$1" ;;
    esac
  }
  ace_usage() {
    ace_say "Usage: install.sh [--version X.Y.Z] [--uninstall] [--help]"
    ace_say "  curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install.sh | bash -s -- --uninstall"
  }
  ace_cleanup() {
    # If the script stopped between the two renames, put the old helper back.
    if [ -d "$ace_old" ] && [ ! -d "$ace_helper_dir/$ace_app" ]; then
      mv "$ace_old" "$ace_helper_dir/$ace_app" 2>/dev/null || true
    fi
    rm -rf "$ace_new" "$ace_old"
    [ -z "$ace_tmp" ] || rm -rf "$ace_tmp"
    rm -f "$ace_pkg_dir/.$ace_pkg.new"
  }

  if [ "$ace_mode" = helper ]; then
    ace_title="AceMarkdownLive helper installer"
  else
    ace_title="AceMarkdownLive installer"
  fi

  # Options.
  ace_action=install
  ace_version=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --uninstall) ace_action=uninstall ;;
      --version)
        [ $# -ge 2 ] || { ace_usage >&2; exit 2; }
        ace_version="$2"
        shift
        ;;
      --version=*) ace_version="${1#--version=}" ;;
      -h | --help)
        ace_usage
        exit 0
        ;;
      *)
        printf 'ERROR: unknown option: %s\n' "$1" >&2
        ace_usage >&2
        exit 2
        ;;
    esac
    shift
  done
  if [ -n "$ace_version" ]; then
    printf '%s\n' "$ace_version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' ||
      ace_fail "The version must have the form X.Y.Z (for example 0.1.0), not '$ace_version'."
    [ "$ace_action" = install ] || { ace_usage >&2; exit 2; }
  fi

  ace_say "$ace_title"

  # A development link (make dev-install) has priority over the installed package and helper (ADR-007).
  if [ -L "$ace_dev_link" ]; then
    ace_warn "A development link is active: $(ace_short "$ace_dev_link")."
    ace_warn "Sublime Text loads the linked folder, and the package uses the helper of that checkout."
    ace_warn "To use the installed version, run 'make dev-uninstall' in the checkout."
  fi

  trap ace_cleanup EXIT
  trap 'exit 130' INT TERM HUP

  if [ "$ace_action" = uninstall ]; then
    ace_removed=0
    if [ -e "$ace_helper_dir/$ace_app" ]; then
      rm -rf "${ace_helper_dir:?}/${ace_app:?}"
      ace_say "Removed: $(ace_short "$ace_helper_dir/$ace_app")"
      ace_removed=1
    fi
    rmdir "$ace_helper_dir" 2>/dev/null || true
    if [ "$ace_mode" = all ] && [ -e "$ace_pkg_dir/$ace_pkg" ]; then
      rm -f "$ace_pkg_dir/$ace_pkg"
      ace_say "Removed: $(ace_short "$ace_pkg_dir/$ace_pkg")"
      ace_removed=1
    fi
    if [ "$ace_removed" = 0 ]; then
      ace_say "AceMarkdownLive is not installed. Nothing was removed."
    else
      ace_say "Done. A preview window that is open stays open until Sublime Text stops it."
    fi
    exit 0
  fi

  # Platform: macOS 26 or later on Apple Silicon (REQ-88).
  ace_os="${ACE_TEST_OS:-$(uname -s)}"
  [ "$ace_os" = Darwin ] || ace_fail "AceMarkdownLive needs macOS. This computer has $ace_os."
  ace_arch="${ACE_TEST_ARCH:-}"
  if [ -z "$ace_arch" ]; then
    ace_arch="$(uname -m)"
    # A shell that runs with Rosetta shows x86_64 on Apple Silicon.
    if [ "$ace_arch" != arm64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ]; then
      ace_arch=arm64
    fi
  fi
  [ "$ace_arch" = arm64 ] || ace_fail "AceMarkdownLive needs a Mac with Apple Silicon. This Mac has $ace_arch."
  ace_macos="${ACE_TEST_MACOS_VERSION:-$(sw_vers -productVersion)}"
  ace_major="${ace_macos%%.*}"
  case "$ace_major" in
    '' | *[!0-9]*) ace_fail "Cannot read the macOS version ('$ace_macos')." ;;
  esac
  [ "$ace_major" -ge 26 ] || ace_fail "AceMarkdownLive needs macOS 26 or later. This Mac has macOS $ace_macos."
  ace_say "- Platform: macOS $ace_macos, $ace_arch"

  # Sublime Text (REQ-88).
  if [ -n "${ACE_TEST_SUBLIME_APP:-}" ]; then
    [ -d "$ACE_TEST_SUBLIME_APP" ] && ace_st=1 || ace_st=0
  elif [ -d "/Applications/Sublime Text.app" ] || [ -d "$HOME/Applications/Sublime Text.app" ] ||
    [ -d "$ace_st_dir" ]; then
    ace_st=1
  else
    ace_st=0
  fi
  if [ "$ace_st" = 0 ]; then
    if [ "$ace_mode" = all ]; then
      ace_fail "Sublime Text is not installed. Install Sublime Text 4 from https://www.sublimetext.com, then run this command again."
    fi
    ace_warn "Sublime Text is not installed. The helper operates only with the Sublime Text package."
  fi

  # Download into a temporary folder. Nothing changes before all checksums are correct (REQ-84).
  if [ -n "${ACE_RELEASE_BASE_URL:-}" ]; then
    ace_base="${ACE_RELEASE_BASE_URL%/}"
    ace_proto="=https,http,file"
  else
    ace_base="$ace_releases"
    ace_proto="=https"
  fi
  if [ -n "$ace_version" ]; then
    ace_url="$ace_base/download/v$ace_version"
    ace_say "- Release: $ace_version"
  else
    ace_url="$ace_base/latest/download"
    ace_say "- Release: latest"
  fi
  ace_tmp="$(mktemp -d "${TMPDIR:-/tmp}/acemarkdownlive.XXXXXX")"
  ace_fetch() {
    curl -fsSL --proto "$ace_proto" --retry 2 -o "$ace_tmp/$1" "$ace_url/$1" ||
      ace_fail "Cannot download $1 from $ace_url. Nothing was changed."
  }
  ace_fetch SHA256SUMS
  ace_helper_tgz="$(awk '{ n = $2; sub(/^\*/, "", n) }
    n ~ /^AceMarkdownLive-Preview-[0-9]+\.[0-9]+\.[0-9]+-arm64\.tar\.gz$/ { print n }' "$ace_tmp/SHA256SUMS")"
  case "$ace_helper_tgz" in
    '' | *"
"*) ace_fail "SHA256SUMS of the release does not name one helper archive. Nothing was changed." ;;
  esac
  ace_rel="${ace_helper_tgz#AceMarkdownLive-Preview-}"
  ace_rel="${ace_rel%-arm64.tar.gz}"
  if [ -n "$ace_version" ] && [ "$ace_rel" != "$ace_version" ]; then
    ace_fail "The release has version $ace_rel, not $ace_version. Nothing was changed."
  fi
  # Compare the SHA-256 of a downloaded file with its line in SHA256SUMS.
  ace_verify() {
    ace_want="$(awk -v f="$1" '{ n = $2; sub(/^\*/, "", n) } n == f { print $1 }' "$ace_tmp/SHA256SUMS")"
    printf '%s\n' "$ace_want" | grep -Eq '^[0-9a-f]{64}$' ||
      ace_fail "SHA256SUMS has no correct line for $1. Nothing was changed."
    ace_have="$(shasum -a 256 "$ace_tmp/$1" | awk '{ print $1 }')"
    [ "$ace_have" = "$ace_want" ] ||
      ace_fail "The checksum of $1 is wrong. The download is damaged or changed. Nothing was changed."
  }
  # No loop over a word list: zsh does not split words in "$var".
  ace_fetch "$ace_helper_tgz"
  [ "$ace_mode" = helper ] || ace_fetch "$ace_pkg"
  ace_verify "$ace_helper_tgz"
  [ "$ace_mode" = helper ] || ace_verify "$ace_pkg"
  ace_say "- Checksums: correct"

  # Unpack and examine the helper in the temporary folder.
  ace_list="$(tar -tzf "$ace_tmp/$ace_helper_tgz")" || ace_fail "Cannot read $ace_helper_tgz. Nothing was changed."
  ace_bad="$(printf '%s\n' "$ace_list" | awk -v a="$ace_app" 'index($0, a) != 1 || /(^|\/)\.\.(\/|$)/ { print; exit }')"
  [ -z "$ace_bad" ] || ace_fail "$ace_helper_tgz has an unexpected entry ($ace_bad). Nothing was changed."
  mkdir "$ace_tmp/x"
  tar -xzf "$ace_tmp/$ace_helper_tgz" -C "$ace_tmp/x" || ace_fail "Cannot unpack $ace_helper_tgz. Nothing was changed."
  [ -x "$ace_tmp/x/$ace_app/$ace_exe" ] || ace_fail "The helper archive has no helper executable. Nothing was changed."
  # A browser download sets the quarantine attribute. curl and tar do not. Remove it if it is there.
  xattr -dr com.apple.quarantine "$ace_tmp/x/$ace_app" 2>/dev/null || true
  codesign --verify --strict "$ace_tmp/x/$ace_app" 2>/dev/null ||
    ace_fail "The signature of the helper is not valid. Nothing was changed."

  # Install the helper: stage it next to the old one, then swap with two renames in the same folder.
  mkdir -p "$ace_helper_dir"
  rm -rf "$ace_new" "$ace_old"
  mv "$ace_tmp/x/$ace_app" "$ace_new"
  if [ -e "$ace_helper_dir/$ace_app" ]; then
    ace_verb=Updated
    mv "$ace_helper_dir/$ace_app" "$ace_old"
  else
    ace_verb=Installed
  fi
  mv "$ace_new" "$ace_helper_dir/$ace_app"

  # Examine the installed helper. If it is not correct, put the old helper back.
  ace_got="$("$ace_helper_dir/$ace_app/$ace_exe" --version 2>/dev/null |
    sed -n 's/.*"version" *: *"\([^"]*\)".*/\1/p')" || ace_got=""
  ace_attrs="$(xattr -r "$ace_helper_dir/$ace_app" 2>/dev/null || true)"
  if ! codesign --verify --strict "$ace_helper_dir/$ace_app" 2>/dev/null || [ "$ace_got" != "$ace_rel" ] ||
    printf '%s\n' "$ace_attrs" | grep -q com.apple.quarantine; then
    rm -rf "${ace_helper_dir:?}/${ace_app:?}"
    [ ! -d "$ace_old" ] || mv "$ace_old" "$ace_helper_dir/$ace_app"
    ace_fail "The installed helper did not pass the check (version '$ace_got', expected $ace_rel). The old state is back."
  fi
  rm -rf "$ace_old"
  ace_say "- Helper: $ace_verb $ace_rel in $(ace_short "$ace_helper_dir/$ace_app")"

  # Install the package (install.sh only): copy next to the target, then rename.
  if [ "$ace_mode" = all ]; then
    mkdir -p "$ace_pkg_dir"
    cp "$ace_tmp/$ace_pkg" "$ace_pkg_dir/.$ace_pkg.new"
    mv -f "$ace_pkg_dir/.$ace_pkg.new" "$ace_pkg_dir/$ace_pkg"
    ace_say "- Package: $ace_rel in $(ace_short "$ace_pkg_dir/$ace_pkg")"
    ace_say "Done. Restart Sublime Text. Then open a Markdown file and push Command-K, then M."
  else
    ace_say "Done. The package starts the new helper when it opens the preview the next time."
  fi
  ace_say "To update, run the same command again."
}

ace_install "$@"
