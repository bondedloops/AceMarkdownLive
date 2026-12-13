"""Find the preview helper (ADR-007, "Discovery")."""
import os

APP_NAME = "AceMarkdownLive Preview.app"
EXECUTABLE = os.path.join("Contents", "MacOS", "AceMarkdownLivePreview")
# The installer location (ADR-013). "~" is expanded at each search.
DEFAULT_APPS = ("~/Library/Application Support/AceMarkdownLive/" + APP_NAME,)
PACKAGE_NAME = "AceMarkdownLive"


def _executable_in(path):
    """A setting or location can be the .app bundle or the executable."""
    if path.rstrip("/").endswith(".app") or os.path.isdir(path):
        return os.path.join(path, EXECUTABLE)
    return path


def _problem(path):
    """Why this location does not operate, or None."""
    executable = _executable_in(path)
    if not os.path.exists(executable):
        if executable != path and os.path.isdir(path):
            return "no executable in the bundle"
        return "not found"
    if not os.path.isfile(executable):
        return "not a file"
    if not os.access(executable, os.X_OK):
        return "not executable"
    return None


def development_app(packages_path):
    """(app, None) if the package folder is a link to <checkout>/plugin (the
    link of "make dev-install"), else (None, reason)."""
    if not packages_path:
        return None, "the Packages folder is not known"
    link = os.path.join(packages_path, PACKAGE_NAME)
    if not os.path.islink(link):
        return None, "the package folder is not a link"
    target = os.path.realpath(link)
    if os.path.basename(target) != "plugin":
        return None, 'the package link does not point to a "plugin" folder: ' + target
    return os.path.join(os.path.dirname(target), "build", APP_NAME), None


def _locations(helper_path, packages_path, default_apps):
    """(label, path or None, reason if there is no path), in the search order."""
    if helper_path:
        yield "helper_path setting", os.path.expanduser(str(helper_path)), None
    else:
        yield "helper_path setting", None, "not set"
    app, reason = development_app(packages_path)
    yield "development checkout", app, reason
    for app in default_apps:
        yield "installed helper", os.path.expanduser(app), None


def find_helper(helper_path, packages_path=None, default_apps=DEFAULT_APPS):
    """Return (executable or None, skipped). skipped has one (label, path,
    reason) for each location examined that does not operate. Nothing is kept
    between calls: each helper start examines the disk again."""
    skipped = []
    for label, path, reason in _locations(helper_path, packages_path, default_apps):
        if path is not None:
            reason = _problem(path)
            if reason is None:
                return _executable_in(path), skipped
        skipped.append((label, path, reason))
    return None, skipped


def describe(location):
    label, path, reason = location
    if path is None:
        return "%s: %s" % (label, reason)
    return "%s: %s (%s)" % (label, path, reason)


def helper_environment(environ):
    return dict((k, v) for k, v in environ.items() if not k.startswith("PYTHON"))
