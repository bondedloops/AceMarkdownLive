"""The `make run` driver and the Makefile."""
import contextlib
import io
import os
import shutil
import subprocess
import unittest

import support

import run_helper
from ace_markdown_live import discovery

ROOT = os.path.dirname(support.PLUGIN)
FIXTURE = os.path.join(support.HERE, "fixtures", "run.md")


class RunDriverTest(unittest.TestCase):
    def run_driver(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = run_helper.main(list(args))
        return status, out.getvalue()

    def test_renders_fixture(self):
        status, out = self.run_driver(FIXTURE, "--helper", support.FAKE_HELPER, "--seconds", "2")
        self.assertEqual(status, 0, out)
        self.assertIn("'rendered'", out)

    def test_missing_helper(self):
        status, out = self.run_driver(FIXTURE, "--helper", "/no/such")
        self.assertEqual(status, 1)
        self.assertIn("make helper", out)


@unittest.skipUnless(shutil.which("make") and shutil.which("zip"), "no make or zip")
class ZippedPackageTest(unittest.TestCase):
    """ADR-003 and section 3.1: the package operates as a .sublime-package file."""

    def test_built_package_imports_from_the_zip(self):
        import sys
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            build = os.path.join(temp, "build")
            env = dict((k, v) for k, v in os.environ.items()
                       if not k.startswith(("MAKE", "MFLAGS")))
            archive = os.path.join(build, "AceMarkdownLive.sublime-package")
            subprocess.run(
                ["make", "-C", ROOT, "package", "BUILD=" + os.path.relpath(build, ROOT)],
                env=env, check=True, stdout=subprocess.DEVNULL)
            code = "\n".join([
                "import sys, types",
                "for name in ('sublime', 'sublime_plugin'):",
                "    m = types.ModuleType(name); sys.modules[name] = m",
                "m = sys.modules['sublime_plugin']",
                "m.WindowCommand = m.EventListener = object",
                "package = types.ModuleType('AceMarkdownLive')",
                "package.__path__ = [sys.argv[1]]",
                "sys.modules['AceMarkdownLive'] = package",
                "import AceMarkdownLive.AceMarkdownLive as entry",
                "print(entry.Session.__module__, entry.__file__)",
            ])
            out = subprocess.run(
                [sys.executable, "-I", "-B", "-c", code, archive], cwd=temp, check=True,
                stdout=subprocess.PIPE, universal_newlines=True).stdout
            self.assertIn("AceMarkdownLive.ace_markdown_live.session", out)
            self.assertIn(".sublime-package/AceMarkdownLive.py", out)


@unittest.skipUnless(shutil.which("make") and shutil.which("zip"), "no make or zip")
class PackageContentTest(unittest.TestCase):
    def test_messages_included_and_no_machine_paths(self):
        import tempfile
        import zipfile
        with tempfile.TemporaryDirectory() as temp:
            env = dict((k, v) for k, v in os.environ.items()
                       if not k.startswith(("MAKE", "MFLAGS")))
            build = os.path.relpath(os.path.join(temp, "build"), ROOT)
            subprocess.run(["make", "-C", ROOT, "package", "BUILD=" + build],
                           env=env, check=True, stdout=subprocess.DEVNULL)
            path = os.path.join(temp, "build", "AceMarkdownLive.sublime-package")
            # Built from parts, so that a scan of the sources finds no match here.
            home_root = "/".join(["", "Users", ""])
            machine = [home_root, os.path.expanduser("~") + "/", os.path.realpath(ROOT)]
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                for name in names:
                    data = archive.read(name) + name.encode("utf-8")
                    for text in machine:
                        self.assertNotIn(text.encode("utf-8"), data, name)
                    self.assertFalse(name.startswith("/") or ".." in name, name)
                    self.assertNotIn("__pycache__", name)
                    self.assertEqual(archive.getinfo(name).extra, b"", name)  # no user ids
        for name in ("messages.json", "messages/install.txt"):
            self.assertIn(name, names)


@unittest.skipUnless(shutil.which("make"), "no make")
class MakefileTest(unittest.TestCase):
    TARGETS = [
        "help", "setup", "bundle", "bundle-check", "helper", "helper-clt", "package",
        "dev-install", "dev-uninstall", "run", "test", "test-renderer", "test-plugin",
        "test-helper", "snapshots", "lint", "dist", "brew-test", "clean"]

    def make(self, *args):
        # MAKEFLAGS of an outer make must not change the result.
        env = dict((k, v) for k, v in os.environ.items() if not k.startswith(("MAKE", "MFLAGS")))
        return subprocess.run(
            ["make", "--no-print-directory", "-C", ROOT] + list(args), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)

    def test_help_is_default_and_lists_all_targets(self):
        default = self.make()
        self.assertEqual(default.returncode, 0, default.stdout)
        listed = [line.split()[0] for line in default.stdout.splitlines() if line.startswith("  ")]
        self.assertEqual(listed, self.TARGETS)

    def test_bundle_check_only_compares(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            shutil.copy(os.path.join(ROOT, "Makefile"), temp)
            os.makedirs(os.path.join(temp, "renderer"))
            open(os.path.join(temp, "renderer", "package.json"), "w").close()
            calls = os.path.join(temp, "npm-calls")
            npm = os.path.join(temp, "npm")
            with open(npm, "w") as stream:
                stream.write('#!/bin/sh\necho "$@" >> "%s"\n' % calls)
            os.chmod(npm, 0o755)
            env = dict((k, v) for k, v in os.environ.items()
                       if not k.startswith(("MAKE", "MFLAGS", "GIT")))
            env["PATH"] = temp + os.pathsep + env["PATH"]
            result = subprocess.run(
                ["make", "-C", temp, "bundle-check"], env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, universal_newlines=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            with open(calls) as stream:
                self.assertEqual(stream.read().splitlines(), ["--prefix renderer run build:check"])

    def test_dist_takes_the_version_from_the_version_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            shutil.copy(os.path.join(ROOT, "Makefile"), temp)
            env = dict((k, v) for k, v in os.environ.items()
                       if not k.startswith(("MAKE", "MFLAGS")))

            def dry_run():
                return subprocess.run(
                    ["make", "-C", temp, "-n", "dist"], env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, universal_newlines=True).stdout

            self.assertIn('missing \\"VERSION\\"', dry_run())
            with open(os.path.join(temp, "VERSION"), "w") as stream:
                stream.write("9.8.7\n")
            self.assertIn("build/ace-markdown-live-9.8.7.tar.gz", dry_run())

    @unittest.skipUnless(os.path.isfile(os.path.join(ROOT, "VERSION")),
                         "no VERSION file yet (component helper-app)")
    def test_package_version_is_the_version_file(self):
        from ace_markdown_live import __version__
        with open(os.path.join(ROOT, "VERSION")) as stream:
            self.assertEqual(__version__, stream.read().strip())

    def test_dev_install_and_uninstall_in_a_temporary_folder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            packages = os.path.join(temp, "Sublime Text", "Packages")
            os.makedirs(packages)
            link = os.path.join(packages, "AceMarkdownLive")
            setting = "ST_PACKAGES=" + packages
            for _ in range(2):
                result = self.make("dev-install", setting)
                self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(os.path.realpath(link), os.path.realpath(support.PLUGIN))
            # Discovery follows this link to the build folder of the checkout (D-31).
            self.assertEqual(discovery.development_app(packages), (os.path.join(
                os.path.realpath(ROOT), "build", discovery.APP_NAME), None))
            self.assertEqual(self.make("dev-uninstall", setting).returncode, 0)
            self.assertFalse(os.path.lexists(link))
            os.mkdir(link)  # a real installation: never touch it
            for target in ("dev-install", "dev-uninstall"):
                self.assertNotEqual(self.make(target, setting).returncode, 0)
            self.assertTrue(os.path.isdir(link))


if __name__ == "__main__":
    unittest.main()
