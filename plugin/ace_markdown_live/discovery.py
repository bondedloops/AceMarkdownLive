"""Find the preview helper (ADR-007)."""
import os

APP_NAME = "AceMarkdownLive Preview.app"
EXECUTABLE = os.path.join("Contents", "MacOS", "AceMarkdownLivePreview")
DEFAULT_APPS = ("/opt/homebrew/opt/ace-markdown-live/" + APP_NAME,)


def _is_executable_file(path):
    return os.path.isfile(path) and os.access(path, os.X_OK)


def _executable_in(path):
    """A setting or location can be the .app bundle or the executable."""
    if path.rstrip("/").endswith(".app") or os.path.isdir(path):
        return os.path.join(path, EXECUTABLE)
    return path


def find_helper(helper_path, log=None, default_apps=DEFAULT_APPS):
    """Return the executable path, or None."""
    if helper_path:
        candidate = _executable_in(os.path.expanduser(str(helper_path)))
        if _is_executable_file(candidate):
            return candidate
        if log:
            log("helper_path has no executable helper: %s" % helper_path)
    for app in default_apps:
        candidate = _executable_in(app)
        if _is_executable_file(candidate):
            return candidate
    return None


def helper_environment(environ):
    return dict((k, v) for k, v in environ.items() if not k.startswith("PYTHON"))
