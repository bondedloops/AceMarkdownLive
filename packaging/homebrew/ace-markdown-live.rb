class AceMarkdownLive < Formula
  desc "Live Markdown preview window for the AceMarkdownLive Sublime Text package"
  homepage "https://github.com/bondedloops/AceMarkdownLive"
  url "https://github.com/bondedloops/AceMarkdownLive/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  license "MIT"
  head "https://github.com/bondedloops/AceMarkdownLive.git", branch: "main"

  depends_on arch: :arm64
  depends_on macos: :tahoe

  def install
    # One source of truth: the root VERSION file. build.sh writes it into Info.plist (ADR-005).
    source_version = File.read("VERSION").strip
    if build.stable? && source_version != version.to_s
      odie "VERSION (#{source_version}) is not the formula version (#{version})"
    end
    # SwiftPM cannot use its own sandbox inside the Homebrew build sandbox: build.sh passes
    # --disable-sandbox. The build needs only the Command Line Tools (no Xcode). See ADR-005.
    system "helper/scripts/build.sh", "--out", buildpath/"build"
    prefix.install "build/AceMarkdownLive Preview.app"
  end

  def caveats
    <<~EOS
      The preview helper starts from Sublime Text. Install the Sublime Text package
      "AceMarkdownLive" with Package Control. Then open a Markdown file and push Cmd+Option+M,
      or select "Markdown Preview: Open in AceMarkdownLive" in the Command Palette.
    EOS
  end

  test do
    app = prefix/"AceMarkdownLive Preview.app"
    # The bundle name has a space: quote the path for the shell.
    output = shell_output("'#{app}/Contents/MacOS/AceMarkdownLivePreview' --version")
    info = JSON.parse(output)
    assert_equal 1, info["protocol"]
    assert_equal version.to_s, info["version"] if build.stable?
    # R-03: the ad-hoc signature of the bundle must stay valid after the installation.
    system "codesign", "--verify", "--strict", app
  end
end
