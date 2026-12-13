"""Automatic tests of install.sh and install-helper.sh (ADR-013, REQ-80 to REQ-88, D-24).

Each test runs the installer as "curl ... | bash" does: the script text goes to the shell on stdin.
HOME is a new temporary folder. The release is a fake local release (file:// or http://127.0.0.1) that
helper/scripts/release-files.sh makes from the real build (build/AceMarkdownLive Preview.app).
PATH has only the macOS folders /usr/bin, /bin, /usr/sbin and /sbin: the installer must not need other tools.

Run:  python3 -m unittest discover -s tests/installer -t tests/installer -v
Needs: helper/scripts/build.sh first. Without the build, the tests are skipped, except if the environment
variable ACE_INSTALLER_TESTS_REQUIRE_BUILD=1 is set (CI): then a missing build is an error.
"""
import functools
import hashlib
import http.server
import os
import plistlib
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_NAME = "AceMarkdownLive Preview.app"
EXE = "Contents/MacOS/AceMarkdownLivePreview"
PKG = "AceMarkdownLive.sublime-package"
BUILT_APP = os.path.join(ROOT, "build", APP_NAME)
INSTALL = os.path.join(ROOT, "install.sh")
INSTALL_HELPER = os.path.join(ROOT, "install-helper.sh")
HELPER_REL = os.path.join("Library", "Application Support", "AceMarkdownLive", APP_NAME)
PKG_REL = os.path.join("Library", "Application Support", "Sublime Text", "Installed Packages", PKG)
DEV_LINK_REL = os.path.join("Library", "Application Support", "Sublime Text", "Packages", "AceMarkdownLive")
OLD_VERSION = "0.0.9"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

with open(os.path.join(ROOT, "VERSION")) as _f:
    VERSION = _f.read().strip()

WORK = None  # module temporary folder
SRC = {}  # version -> folder with the three release files


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_sums(folder):
    names = sorted(n for n in os.listdir(folder) if n != "SHA256SUMS")
    with open(os.path.join(folder, "SHA256SUMS"), "w") as f:
        for n in names:
            f.write("%s  %s\n" % (sha256(os.path.join(folder, n)), n))


def tar_app(app_parent, out, keep_xattrs=False):
    env = dict(os.environ)
    args = ["tar", "-czf", out, "-C", app_parent, APP_NAME]
    if not keep_xattrs:
        env["COPYFILE_DISABLE"] = "1"
        args.insert(1, "--no-mac-metadata")
    subprocess.run(args, check=True, env=env)


def setUpModule():
    global WORK
    if not os.access(os.path.join(BUILT_APP, EXE), os.X_OK):
        msg = "no helper build: run helper/scripts/build.sh first"
        if os.environ.get("ACE_INSTALLER_TESTS_REQUIRE_BUILD") == "1":
            raise RuntimeError(msg)
        raise unittest.SkipTest(msg)
    WORK = tempfile.mkdtemp(prefix="ace-installer-")
    # The real release files of this build.
    cur = os.path.join(WORK, "src", VERSION)
    subprocess.run([os.path.join(ROOT, "helper", "scripts", "release-files.sh"), "--app", BUILT_APP, "--out", cur],
                   check=True, capture_output=True)
    SRC[VERSION] = cur
    # An older release: the same bundle with version OLD_VERSION, signed ad hoc again.
    old_parent = os.path.join(WORK, "old-app")
    os.makedirs(old_parent)
    old_app = os.path.join(old_parent, APP_NAME)
    shutil.copytree(BUILT_APP, old_app, symlinks=True)
    subprocess.run(["plutil", "-replace", "CFBundleShortVersionString", "-string", OLD_VERSION,
                    os.path.join(old_app, "Contents", "Info.plist")], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", old_app], check=True,
                   capture_output=True)
    old = os.path.join(WORK, "src", OLD_VERSION)
    os.makedirs(old)
    tar_app(old_parent, os.path.join(old, "AceMarkdownLive-Preview-%s-arm64.tar.gz" % OLD_VERSION))
    shutil.copy(os.path.join(cur, PKG), os.path.join(old, PKG))
    write_sums(old)
    SRC[OLD_VERSION] = old


def tearDownModule():
    if WORK:
        shutil.rmtree(WORK, ignore_errors=True)


def snapshot(top):
    """All entries below top: relative path -> (kind, content hash or link target)."""
    out = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, top)
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p))
                if n in dirs:
                    dirs.remove(n)
            elif os.path.isdir(p):
                out[rel] = ("dir", None)
            else:
                out[rel] = ("file", sha256(p))
    return out


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class InstallerTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t-", dir=WORK)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.tmp, "tmp"))
        self.st_app = os.path.join(self.tmp, "Sublime Text.app")
        os.makedirs(self.st_app)
        self.base = self.make_release({VERSION: SRC[VERSION], OLD_VERSION: SRC[OLD_VERSION]}, latest=VERSION)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_release(self, versions, latest, name="rel"):
        """A folder with the URL layout of GitHub: latest/download/F and download/vX.Y.Z/F."""
        root = os.path.join(self.tmp, name)
        for v, src in versions.items():
            shutil.copytree(src, os.path.join(root, "download", "v" + v))
        shutil.copytree(versions[latest], os.path.join(root, "latest", "download"))
        return root

    def run_installer(self, *args, script=INSTALL, shell="/bin/bash", base=None, env=None, text=None):
        e = {"PATH": SYSTEM_PATH, "HOME": self.home, "TMPDIR": os.path.join(self.tmp, "tmp"), "LANG": "C",
             "ACE_RELEASE_BASE_URL": base if (base or "").startswith("http") else "file://" + (base or self.base),
             "ACE_TEST_SUBLIME_APP": self.st_app}
        if env:
            e.update(env)
        if text is None:
            with open(script, "rb") as f:
                text = f.read()
        r = subprocess.run([shell, "-s", "--"] + list(args), input=text, capture_output=True, env=e, timeout=120)
        r.out = r.stdout.decode(errors="replace")
        r.err = r.stderr.decode(errors="replace")
        return r

    def helper_path(self):
        return os.path.join(self.home, HELPER_REL)

    def installed_version(self):
        with open(os.path.join(self.helper_path(), "Contents", "Info.plist"), "rb") as f:
            return plistlib.load(f)["CFBundleShortVersionString"]

    def helper_version_output(self):
        r = subprocess.run([os.path.join(self.helper_path(), EXE), "--version"], capture_output=True, text=True,
                           timeout=20)
        return r.stdout.strip()

    def assert_ok(self, r):
        self.assertEqual(r.returncode, 0, "stdout=%s\nstderr=%s" % (r.out, r.err))

    def assert_fails_unchanged(self, r, before, needle):
        self.assertEqual(r.returncode, 1, "stdout=%s\nstderr=%s" % (r.out, r.err))
        self.assertIn(needle, r.err)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "tmp")), [], "temporary files stay")

    def assert_installed(self, version, package=True):
        app = self.helper_path()
        self.assertEqual(self.installed_version(), version)
        self.assertIn('"version":"%s"' % version, self.helper_version_output())
        v = subprocess.run(["codesign", "--verify", "--strict", app], capture_output=True)
        self.assertEqual(v.returncode, 0, v.stderr)
        attrs = subprocess.run(["xattr", "-r", app], capture_output=True, text=True).stdout
        self.assertNotIn("com.apple.quarantine", attrs)
        pkg = os.path.join(self.home, PKG_REL)
        if package:
            self.assertEqual(sha256(pkg), sha256(os.path.join(SRC[VERSION], PKG)))
        else:
            self.assertFalse(os.path.exists(pkg))

    # --- Install, update, version, uninstall ---

    def test_fresh_install(self):
        r = self.run_installer()
        self.assert_ok(r)
        self.assert_installed(VERSION)
        self.assertIn("Installed %s" % VERSION, r.out)
        # D-40: the key binding is the chord Command-K, then M.
        self.assertIn("Done. Restart Sublime Text. Then open a Markdown file and push Command-K, then M.\n", r.out)
        self.assertNotIn("Option", r.out)
        # Only the two locations of REQ-87 (and their parent folders) are new. No temporary files stay.
        entries = snapshot(self.home)
        outside = [p for p in entries if not (p.startswith(HELPER_REL) or p == PKG_REL)
                   and not HELPER_REL.startswith(p) and not PKG_REL.startswith(p)]
        self.assertEqual(outside, [])
        self.assertEqual(os.listdir(os.path.join(self.tmp, "tmp")), [])
        # D-35: the output shows "~", not the absolute home path.
        self.assertNotIn(self.home, r.out + r.err)
        self.assertIn("~/Library/Application Support/AceMarkdownLive/" + APP_NAME, r.out)

    def test_rerun_updates(self):
        self.assert_ok(self.run_installer("--version", OLD_VERSION))
        self.assert_installed(OLD_VERSION)
        r = self.run_installer()
        self.assert_ok(r)
        self.assert_installed(VERSION)
        self.assertIn("Updated %s" % VERSION, r.out)
        r = self.run_installer()  # idempotent
        self.assert_ok(r)
        self.assert_installed(VERSION)
        helper_dir = os.path.dirname(self.helper_path())
        self.assertEqual(os.listdir(helper_dir), [APP_NAME], "staging folders stay")

    def test_version_option(self):
        r = self.run_installer("--version", OLD_VERSION)
        self.assert_ok(r)
        self.assert_installed(OLD_VERSION)
        self.assertIn("Release: %s" % OLD_VERSION, r.out)
        before = snapshot(self.home)
        self.assert_fails_unchanged(self.run_installer("--version", "9.9.9"), before, "Cannot download SHA256SUMS")
        self.assert_fails_unchanged(self.run_installer("--version", "1.2"), before, "must have the form X.Y.Z")
        r = self.run_installer("--version")
        self.assertEqual(r.returncode, 2)
        r = self.run_installer("--bad-option")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown option", r.err)

    def test_uninstall(self):
        self.assert_ok(self.run_installer())
        r = self.run_installer("--uninstall", script=INSTALL_HELPER)  # helper only
        self.assert_ok(r)
        self.assertFalse(os.path.exists(self.helper_path()))
        self.assertTrue(os.path.exists(os.path.join(self.home, PKG_REL)))
        self.assert_ok(self.run_installer())
        r = self.run_installer("--uninstall")
        self.assert_ok(r)
        self.assertFalse(os.path.exists(self.helper_path()))
        self.assertFalse(os.path.exists(os.path.dirname(self.helper_path())))
        self.assertFalse(os.path.exists(os.path.join(self.home, PKG_REL)))
        self.assertIn("Removed: ~/Library/Application Support/AceMarkdownLive/" + APP_NAME, r.out)
        r = self.run_installer("--uninstall")
        self.assert_ok(r)
        self.assertIn("Nothing was removed", r.out)
        self.assertEqual(self.run_installer("--uninstall", "--version", VERSION).returncode, 2)

    def test_install_helper_only(self):
        r = self.run_installer(script=INSTALL_HELPER)
        self.assert_ok(r)
        self.assert_installed(VERSION, package=False)
        self.assertIn("helper installer", r.out)
        self.assertIn("Done. The package starts the new helper", r.out)

    # --- Checksums: a wrong file changes nothing (REQ-84) ---

    def tampered_release(self, change):
        src = os.path.join(self.tmp, "tampered-src")
        shutil.copytree(SRC[VERSION], src)
        change(src)
        return self.make_release({VERSION: src}, latest=VERSION, name="tampered")

    def test_bad_checksum_changes_nothing(self):
        def bad_helper(src):
            with open(os.path.join(src, "AceMarkdownLive-Preview-%s-arm64.tar.gz" % VERSION), "ab") as f:
                f.write(b"x")

        def bad_package(src):
            with open(os.path.join(src, PKG), "ab") as f:
                f.write(b"x")

        def no_line(src):
            with open(os.path.join(src, "SHA256SUMS")) as f:
                lines = [l for l in f if PKG not in l]
            with open(os.path.join(src, "SHA256SUMS"), "w") as f:
                f.writelines(lines)

        def missing_file(src):
            os.remove(os.path.join(src, PKG))

        cases = [(bad_helper, "checksum of AceMarkdownLive-Preview"), (bad_package, "checksum of " + PKG),
                 (no_line, "no correct line for " + PKG), (missing_file, "Cannot download " + PKG)]
        # First on an empty home, then over an installed older version.
        for setup in ("fresh", "installed"):
            if setup == "installed":
                self.assert_ok(self.run_installer("--version", OLD_VERSION))
            before = snapshot(self.home)
            for change, needle in cases:
                with self.subTest(setup=setup, case=change.__name__):
                    base = self.tampered_release(change)
                    self.assert_fails_unchanged(self.run_installer(base=base), before, needle)
                    shutil.rmtree(os.path.join(self.tmp, "tampered-src"))
                    shutil.rmtree(base)
            if setup == "fresh":
                self.assertEqual(before, {})

    def test_failed_check_after_swap_restores_old_helper(self):
        # The archive name says VERSION, but the bundle in it is OLD_VERSION: the check after the swap fails.
        self.assert_ok(self.run_installer("--version", OLD_VERSION))
        before = snapshot(self.home)
        src = os.path.join(self.tmp, "mismatch")
        os.makedirs(src)
        shutil.copy(os.path.join(SRC[OLD_VERSION], "AceMarkdownLive-Preview-%s-arm64.tar.gz" % OLD_VERSION),
                    os.path.join(src, "AceMarkdownLive-Preview-%s-arm64.tar.gz" % VERSION))
        shutil.copy(os.path.join(SRC[VERSION], PKG), src)
        write_sums(src)
        base = self.make_release({VERSION: src}, latest=VERSION, name="mismatch-rel")
        self.assert_fails_unchanged(self.run_installer(base=base), before, "The old state is back")

    # --- Checks before the installation (REQ-88) ---

    def test_missing_sublime_text(self):
        env = {"ACE_TEST_SUBLIME_APP": os.path.join(self.tmp, "no-such.app")}
        self.assert_fails_unchanged(self.run_installer(env=env), {}, "Sublime Text is not installed")
        # install-helper.sh only warns.
        r = self.run_installer(script=INSTALL_HELPER, env=env)
        self.assert_ok(r)
        self.assertIn("WARNING: Sublime Text is not installed", r.err)
        self.assert_installed(VERSION, package=False)

    def test_wrong_platform(self):
        cases = [({"ACE_TEST_ARCH": "x86_64"}, "needs a Mac with Apple Silicon"),
                 ({"ACE_TEST_MACOS_VERSION": "15.6"}, "needs macOS 26 or later"),
                 ({"ACE_TEST_MACOS_VERSION": "abc"}, "Cannot read the macOS version"),
                 ({"ACE_TEST_OS": "Linux"}, "needs macOS")]
        for script in (INSTALL, INSTALL_HELPER):
            for env, needle in cases:
                with self.subTest(script=os.path.basename(script), env=env):
                    self.assert_fails_unchanged(self.run_installer(script=script, env=env), {}, needle)

    def test_dev_link_warning(self):
        target = os.path.join(self.tmp, "checkout", "plugin")
        os.makedirs(target)
        link = os.path.join(self.home, DEV_LINK_REL)
        os.makedirs(os.path.dirname(link))
        os.symlink(target, link)
        r = self.run_installer()
        self.assert_ok(r)
        self.assertIn("WARNING: A development link is active: ~/" + DEV_LINK_REL, r.err)
        self.assertIn("make dev-uninstall", r.err)
        self.assertEqual(os.readlink(link), target, "the installer must not change the link")
        self.assert_installed(VERSION)

    def test_quarantine_removed(self):
        parent = os.path.join(self.tmp, "q-app")
        os.makedirs(parent)
        app = os.path.join(parent, APP_NAME)
        shutil.copytree(BUILT_APP, app, symlinks=True)
        for p in (app, os.path.join(app, EXE)):
            subprocess.run(["xattr", "-w", "com.apple.quarantine", "0081;00000000;Safari;", p], check=True)
        src = os.path.join(self.tmp, "q-src")
        os.makedirs(src)
        tgz = os.path.join(src, "AceMarkdownLive-Preview-%s-arm64.tar.gz" % VERSION)
        tar_app(parent, tgz, keep_xattrs=True)
        # Proof that the archive brings the attribute: a plain tar extraction has it.
        probe = os.path.join(self.tmp, "probe")
        os.makedirs(probe)
        subprocess.run(["tar", "-xzf", tgz, "-C", probe], check=True)
        self.assertIn("com.apple.quarantine", subprocess.run(["xattr", os.path.join(probe, APP_NAME)],
                                                             capture_output=True, text=True).stdout)
        shutil.copy(os.path.join(SRC[VERSION], PKG), src)
        write_sums(src)
        base = self.make_release({VERSION: src}, latest=VERSION, name="q-rel")
        r = self.run_installer(base=base)
        self.assert_ok(r)
        self.assert_installed(VERSION)  # includes: no com.apple.quarantine below the installed bundle

    # --- Script form ---

    def test_partial_download_does_not_run(self):
        with open(INSTALL, "rb") as f:
            text = f.read()
        last_line_start = text.rstrip(b"\n").rfind(b"\n") + 1
        self.assertEqual(text[last_line_start:], b'ace_install "$@"\n')
        cuts = set(range(0, last_line_start + 1, 41))
        cuts.update(i + 1 for i, c in enumerate(text[:last_line_start]) if c == 0x0A)  # each line end
        for shell in ("/bin/bash", "/bin/zsh"):
            for cut in sorted(cuts):
                r = self.run_installer(shell=shell, text=text[:cut])
                self.assertEqual(snapshot(self.home), {}, "%s cut at %d changed HOME" % (shell, cut))
                self.assertNotIn("installer", r.out, "%s cut at %d printed output" % (shell, cut))
        self.assertGreater(len(cuts), 200)

    def test_shells(self):
        for shell in ("/bin/sh", "/bin/zsh", "/bin/dash"):
            if not os.path.exists(shell):
                continue
            with self.subTest(shell=shell):
                shutil.rmtree(self.home)
                os.makedirs(self.home)
                r = self.run_installer(shell=shell)
                self.assert_ok(r)
                self.assert_installed(VERSION)

    def test_http_download(self):
        root = self.base
        handler = functools.partial(QuietHandler, directory=root)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            r = self.run_installer(base="http://127.0.0.1:%d" % srv.server_address[1])
        finally:
            srv.shutdown()
            srv.server_close()
        self.assert_ok(r)
        self.assert_installed(VERSION)

    def test_scripts_are_the_same_except_the_mode(self):
        with open(INSTALL) as a, open(INSTALL_HELPER) as b:
            la, lb = a.read().splitlines(), b.read().splitlines()
        diff = [(x, y) for x, y in zip(la, lb) if x != y]
        self.assertEqual(len(la), len(lb))
        self.assertEqual(diff, [('  ace_mode="all"', '  ace_mode="helper"')])
        for path in (INSTALL, INSTALL_HELPER):
            self.assertTrue(os.access(path, os.X_OK))
            with open(path) as f:
                body = f.read()
            self.assertNotIn("sudo ", body)
            self.assertIn("\nace_install() {\n", body)
            self.assertTrue(body.endswith('\nace_install "$@"\n'))
            self.assertIn("set -eu", body)
            self.assertEqual(subprocess.run(["/bin/sh", "-n", path]).returncode, 0)

    @unittest.skipUnless(shutil.which("shellcheck"), "shellcheck is not installed")
    def test_shellcheck(self):
        for mode in ("sh", "bash"):
            r = subprocess.run(["shellcheck", "-s", mode, INSTALL, INSTALL_HELPER], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_release_files(self):
        names = sorted(os.listdir(SRC[VERSION]))
        self.assertEqual(names, ["AceMarkdownLive-Preview-%s-arm64.tar.gz" % VERSION, PKG, "SHA256SUMS"])
        r = subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=SRC[VERSION], capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        listing = subprocess.run(["tar", "-tvzf", os.path.join(SRC[VERSION], names[0])], capture_output=True,
                                 text=True).stdout
        entries = [l.split(None, 8)[-1] for l in listing.splitlines()]
        self.assertTrue(all(e.startswith(APP_NAME + "/") for e in entries), entries[:3])
        self.assertFalse(any("/._" in e or e.startswith("._") for e in entries))
        # D-35: owner names in the archive are root/wheel, not the name of the build user.
        self.assertTrue(all(l.split()[2:4] == ["root", "wheel"] for l in listing.splitlines()), listing[:200])


if __name__ == "__main__":
    unittest.main()
