"""User messages (ADR-003, ADR-007)."""

INSTALL_COMMAND = "brew install bondedloops/tap/ace-markdown-live"
COPY_BUTTON = "Copy Command"

DID_NOT_START = (
    "AceMarkdownLive: The preview helper did not start. "
    "See the Sublime Text console for details."
)
STOPPED_RESTARTING = "AceMarkdownLive: The preview helper stopped. Restarting."
STOPPED_TOO_OFTEN = (
    "AceMarkdownLive: The preview helper stopped 3 times. "
    "See the Sublime Text console for details."
)
LARGE_FILE = "AceMarkdownLive: large file, slow updates"
NO_MARKDOWN = "AceMarkdownLive: Open a Markdown file first."


def helper_too_old(helper_protocol, package_protocol):
    return (
        "AceMarkdownLive: The preview helper is too old (protocol %s, the package needs "
        "protocol %s). Run this command in Terminal:\n\nbrew upgrade ace-markdown-live"
        % (helper_protocol, package_protocol)
    )


def package_too_old(helper_protocol, package_protocol):
    return (
        "AceMarkdownLive: The package is too old for the preview helper (protocol %s, the "
        "package needs protocol %s). Open the Command Palette and select "
        '"Package Control: Upgrade Package".' % (helper_protocol, package_protocol)
    )


def not_found(locations):
    """locations: one text line for each location that was examined."""
    return (
        "AceMarkdownLive: The preview helper is not installed. Run this command in Terminal:"
        "\n\n" + INSTALL_COMMAND + "\n\n"
        "Examined locations:\n" + "".join("- %s\n" % line for line in locations) + "\n"
        "If the installation fails with a compiler error, run `xcode-select --install` first. "
        "Then run the command again."
    )
