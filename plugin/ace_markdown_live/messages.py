"""User messages (ADR-003, ADR-007)."""

_SCRIPTS = "https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/"
# REQ-80: the package and the helper. REQ-81: the helper only.
INSTALL_COMMAND = "curl -fsSL %sinstall.sh | bash" % _SCRIPTS
HELPER_INSTALL_COMMAND = "curl -fsSL %sinstall-helper.sh | bash" % _SCRIPTS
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


def _mismatch(subject, helper_protocol, package_protocol):
    return (
        "AceMarkdownLive: %s (protocol %s, the package needs protocol %s). Run the install "
        "command again in Terminal:\n\n%s"
        % (subject, helper_protocol, package_protocol, INSTALL_COMMAND)
    )


def helper_too_old(helper_protocol, package_protocol):
    return _mismatch("The preview helper is too old", helper_protocol, package_protocol)


def package_too_old(helper_protocol, package_protocol):
    return _mismatch("The package is too old for the preview helper",
                     helper_protocol, package_protocol)


def not_found(locations):
    """locations: one text line for each location that was examined."""
    return (
        "AceMarkdownLive: The preview helper is not installed. Run this command in Terminal:"
        "\n\n" + HELPER_INSTALL_COMMAND + "\n\n"
        "Examined locations:\n" + "".join("- %s\n" % line for line in locations)
    )
