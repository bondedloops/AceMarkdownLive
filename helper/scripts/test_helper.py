#!/usr/bin/env python3
"""Self-verifying test driver for "AceMarkdownLive Preview.app" (D-24).

It acts like the Sublime Text package (ADR-007): it starts the bundle executable with
subprocess.Popen and pipes, and it exchanges JSON lines (ADR-003). It uses the test hooks of
the helper (--test-hooks) to read the window state, run JavaScript in the page, and take snapshots.

Each check prints one line: [PASS|FAIL|SKIP|INCONCLUSIVE|INFO] name: evidence.
The exit code is 1 if a check has the status FAIL, else 0.
Evidence: <out>/results.json, <out>/*.png, <out>/helper-*.log.

helper/scripts/test.sh runs this script. Run it directly only after a build.
"""
import argparse
import http.server
import json
import os
import plistlib
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER_DIR = os.path.dirname(HERE)
ROOT = os.path.dirname(HELPER_DIR)
STUB = os.path.join(HERE, "stub-renderer")
BUNDLE_ID = "dev.bondedloops.acemarkdownlive.preview"
EXE_NAME = "AceMarkdownLivePreview"
INSTALL_HELPER_CMD = ("curl -fsSL https://raw.githubusercontent.com/bondedloops/AceMarkdownLive/main/install-helper.sh"
                      " | bash")
CSP_ALLOW = ("default-src 'none'; script-src ace-app:; style-src ace-app: 'unsafe-inline'; "
             "img-src ace-app: ace-file: data: https: http:; font-src ace-app: data:; connect-src 'none'; "
             "frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
CSP_BLOCK = CSP_ALLOW.replace("img-src ace-app: ace-file: data: https: http:", "img-src ace-app: ace-file: data:")

RESULTS = []


def invisible_mode():
    """Invisible test mode (architecture section 6.1). ACE_TEST_INVISIBLE=1/0 selects it; else it is
    on when the environment variable CI is not set (a local run never shows a window or takes the focus)."""
    v = os.environ.get("ACE_TEST_INVISIBLE", "")
    if v in ("0", "1"):
        return v == "1"
    return not os.environ.get("CI")


INVISIBLE = invisible_mode()
NEEDS_VISIBLE = "needs a visible window on a screen; runs only in CI (invisible test mode, architecture section 6.1)"


def result(check, status, evidence):
    RESULTS.append({"check": check, "status": status, "evidence": evidence})
    print("[%s] %s: %s" % (status, check, evidence), flush=True)


def check(name):
    """Decorator: run a check function; an exception is a FAIL with the exception text."""
    def deco(fn):
        def run(*a, **kw):
            try:
                return fn(*a, **kw)
            except Exception as e:  # noqa: BLE001
                result(name, "FAIL", "exception: %s: %s" % (type(e).__name__, e))
                return None
        run.__name__ = fn.__name__
        return run
    return deco


# ---------------------------------------------------------------- fixtures

def png_bytes(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def png_rgba(path):
    """Decode an 8-bit RGBA, non-interlaced PNG (the iconutil output). Returns (w, h, rows of bytes)."""
    w, h, bpp, rows = png_decode(path)
    assert bpp == 4, "not 8-bit RGBA"
    return w, h, rows


def png_decode(path):
    """Decode an 8-bit RGB or RGBA, non-interlaced PNG. Returns (w, h, bytes per pixel, rows of bytes)."""
    with open(path, "rb") as f:
        d = f.read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos, idat, w = 8, b"", 0
    while pos < len(d):
        n, t = struct.unpack(">I4s", d[pos:pos + 8])
        body = d[pos + 8:pos + 8 + n]
        if t == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and ctype in (2, 6) and interlace == 0, \
                "not 8-bit RGB or RGBA: %d/%d/%d" % (depth, ctype, interlace)
            bpp = 4 if ctype == 6 else 3
        elif t == b"IDAT":
            idat += body
        pos += 12 + n
    raw, stride, rows, prev = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp)
    for y in range(h):
        ft, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ft == 1:
                line[i] = (line[i] + a) & 255
            elif ft == 2:
                line[i] = (line[i] + b) & 255
            elif ft == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif ft == 4:
                p_ = a + b - c
                pa, pb, pc = abs(p_ - a), abs(p_ - b), abs(p_ - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return w, h, bpp, rows


def make_fixtures(fix):
    os.makedirs(os.path.join(fix, "img dir"), exist_ok=True)
    os.makedirs(os.path.join(fix, "www"), exist_ok=True)
    with open(os.path.join(fix, "img dir", "local.png"), "wb") as f:
        f.write(png_bytes(40, 30, (46, 160, 67)))
    with open(os.path.join(fix, "www", "http.png"), "wb") as f:
        f.write(png_bytes(64, 48, (9, 105, 218)))
    with open(os.path.join(fix, "notes.md"), "w") as f:
        f.write("# not an image\n")
    with open(os.path.join(fix, "other doc.md"), "w") as f:
        f.write("# Some Heading\n")
    run_cmd = os.path.join(fix, "run.command")
    with open(run_cmd, "w") as f:
        f.write("#!/bin/sh\necho must-not-run\n")
    os.chmod(run_cmd, 0o755)
    # Link targets for the "safe to open" allowlist (ADR-009).
    with open(os.path.join(fix, "report.html"), "w") as f:
        f.write("<script>document.title = 'must-not-run'</script>\n")
    with open(os.path.join(fix, "img dir", "pic.svg"), "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><script>1</script></svg>\n')
    with open(os.path.join(fix, "paper.pdf"), "wb") as f:
        f.write(b"%PDF-1.4\n%%EOF\n")
    # ace-file: symbolic links and sizes (ADR-010). fix/.git makes fix the repository root (ADR-009 "/" rule).
    os.makedirs(os.path.join(fix, ".git"), exist_ok=True)
    os.makedirs(os.path.join(fix, "assets"), exist_ok=True)
    with open(os.path.join(fix, "assets", "root.png"), "wb") as f:
        f.write(png_bytes(24, 12, (130, 80, 223)))
    with open(os.path.join(fix, "secret.txt"), "w") as f:
        f.write("SECRET-TEXT-NOT-AN-IMAGE\n")
    for name, size in (("big.png", 65 * 1024 * 1024), ("huge.bin", 65 * 1024 * 1024)):
        with open(os.path.join(fix, name), "wb") as f:
            f.truncate(size)  # sparse: no disk space
    for link, target in (("linked.png", "secret.txt"), ("big-link.png", "big.png"), ("huge-link.png", "huge.bin"),
                         ("loop1.png", "loop2.png"), ("loop2.png", "loop1.png"),
                         ("alias.png", os.path.join("img dir", "local.png"))):
        p = os.path.join(fix, link)
        if os.path.lexists(p):
            os.remove(p)
        os.symlink(target, p)


class Recorder(http.server.SimpleHTTPRequestHandler):
    requests = []
    root = "."

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=Recorder.root, **kw)

    def do_GET(self):
        Recorder.requests.append({"path": self.path, "host": self.headers.get("Host"),
                                  "referer": self.headers.get("Referer")})
        super().do_GET()

    def log_message(self, *a):
        pass


def start_server(root):
    Recorder.root = root
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def dns_loopback(host):
    try:
        return socket.gethostbyname(host) == "127.0.0.1"
    except OSError:
        return False


def console_locked():
    """IOConsoleLocked from the IORegistry root (no permission needed). None if unknown."""
    try:
        raw = subprocess.run(["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, timeout=5).stdout
        return bool(plistlib.loads(raw).get("IOConsoleLocked", False))
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- helper process

class Helper:
    """One helper process with pipes, as the package starts it (ADR-007)."""

    def __init__(self, exe, out, name, renderer_dir=STUB, extra=None, test_hooks=True):
        args = [exe, "--stdio"]
        if test_hooks:
            args.append("--test-hooks")
        if renderer_dir:
            args += ["--renderer-dir", renderer_dir]
        args += extra or []
        if INVISIBLE and "--test-invisible" not in args:
            args.append("--test-invisible")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.name = name
        self.out = out
        self.t_start = time.time()
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  close_fds=True, cwd=os.path.expanduser("~"), env=env)
        self.events = []
        self.stderr = []
        self.cv = threading.Condition()
        self.eof = False
        threading.Thread(target=self._read_out, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read_out(self):
        for line in self.p.stdout:
            try:
                msg = json.loads(line.decode("utf-8"))
                if not isinstance(msg, dict):
                    raise ValueError("not an object")
            except ValueError:
                msg = {"type": "_bad_line", "line": line[:200].decode("utf-8", "replace")}
            msg["_t"] = round(time.time() - self.t_start, 4)
            with self.cv:
                self.events.append(msg)
                self.cv.notify_all()
        with self.cv:
            self.eof = True
            self.cv.notify_all()

    def _read_err(self):
        for line in self.p.stderr:
            self.stderr.append(line.decode("utf-8", "replace").rstrip())

    def mark(self):
        with self.cv:
            return len(self.events)

    def send(self, obj):
        self.send_raw((json.dumps(obj) + "\n").encode("utf-8"))

    def send_raw(self, data):
        self.p.stdin.write(data)
        self.p.stdin.flush()

    def wait(self, pred, timeout=10.0, since=0):
        end = time.time() + timeout
        with self.cv:
            i = since
            while True:
                while i < len(self.events):
                    if pred(self.events[i]):
                        return self.events[i]
                    i += 1
                left = end - time.time()
                if left <= 0 or self.eof:
                    return None
                self.cv.wait(left)

    def wait_type(self, t, timeout=10.0, since=0, **match):
        return self.wait(lambda m: m.get("type") == t and all(m.get(k) == v for k, v in match.items()),
                         timeout, since)

    def find(self, t, since=0, **match):
        with self.cv:
            return [m for m in self.events[since:] if m.get("type") == t
                    and all(m.get(k) == v for k, v in match.items())]

    _seq = 0

    def _id(self):
        Helper._seq += 1
        return "%s-%d" % (self.name, Helper._seq)

    def state(self):
        i = self._id()
        m = self.mark()
        self.send({"type": "test_state", "id": i})
        return self.wait_type("test_state", 5, since=m, id=i)

    def eval(self, js, timeout=15):
        i = self._id()
        m = self.mark()
        self.send({"type": "test_eval", "id": i, "js": js})
        r = self.wait_type("test_eval_result", timeout, since=m, id=i)
        if r is None:
            raise RuntimeError("no test_eval_result in %s s" % timeout)
        if "js_error" in r:
            raise RuntimeError("JS error: %s" % r["js_error"])
        return r.get("result")

    def snapshot(self, name):
        path = os.path.join(self.out, name)
        m = self.mark()
        self.send({"type": "test_snapshot", "path": path})
        return self.wait_type("test_snapshot", 10, since=m, path=path)

    def hello(self, protocol=1, timeout=5):
        m = self.mark()
        t0 = time.time()
        self.send({"type": "hello", "protocol": protocol, "package_version": "test"})
        r = self.wait_type("ready", timeout, since=m)
        return r, (time.time() - t0) * 1000

    def config(self, position="free", block=False, wait_page=True):
        m = self.mark()
        self.send({"type": "config", "preview_position": position, "block_remote_images": block})
        if wait_page:
            return self.wait_type("test_page_ready", 15, since=m)
        return None

    def start(self, position="free", block=False):
        ready, _ = self.hello()
        if not ready:
            raise RuntimeError("no ready; stderr=%s" % self.stderr[-5:])
        page = self.config(position, block)
        if not page:
            raise RuntimeError("no test_page_ready; stderr=%s" % self.stderr[-5:])
        return ready

    def render(self, rev, text, view_id=7, base_dir=None, path=None, line=None, timeout=15, wait=True):
        m = self.mark()
        self.send({"type": "render", "rev": rev, "view_id": view_id, "path": path, "base_dir": base_dir,
                   "title": "test", "text": text, "line": line})
        if not wait:
            return None
        return self.wait_type("rendered", timeout, since=m, rev=rev)

    def focus_events(self, since=0):
        return self.find("test_focus_event", since)

    def bad_lines(self):
        return self.find("_bad_line")

    def close(self, timeout=3):
        try:
            self.p.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            return self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return None

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.wait()

    def dump(self):
        with open(os.path.join(self.out, "helper-%s.log" % self.name), "w") as f:
            json.dump({"events": self.events, "stderr": self.stderr}, f, indent=1)


# ---------------------------------------------------------------- independent placement model (ADR-008)

MIN_W, MIN_H = 320, 200


def expected_attach(target, side, width, screens):
    """Independent Python model of Placement.attachedFrame (CG coordinates, y down)."""
    def area(a, b):
        x0, y0 = max(a[0], b[0]), max(a[1], b[1])
        x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
        return max(0, x1 - x0) * max(0, y1 - y0)
    scr = max(screens, key=lambda s: area(s, target)) if screens else target
    w = min(max(width, MIN_W), max(scr[2], MIN_W))
    top, bottom = max(target[1], scr[1]), min(target[1] + target[3], scr[1] + scr[3])
    if bottom - top < MIN_H:
        bottom = min(top + MIN_H, scr[1] + scr[3])
        top = max(min(top, bottom - MIN_H), scr[1])
    if side == "right":
        x = target[0] + target[2]
        if x + w > scr[0] + scr[2]:
            x = scr[0] + scr[2] - w
        x = max(x, scr[0])
    else:
        x = target[0] - w
        x = max(x, scr[0])
        if x + w > scr[0] + scr[2]:
            x = scr[0] + scr[2] - w
    return [round(x), round(top), round(w), round(bottom - top)]


def frame_list(st, key="frame_cg"):
    f = st[key]
    return [round(f["x"]), round(f["y"]), round(f["w"]), round(f["h"])]


# ---------------------------------------------------------------- checks

class Ctx:
    pass


@check("core logic self-checks")
def t_core(ctx):
    r = subprocess.run([ctx.checks_bin], capture_output=True, text=True, timeout=60)
    lines = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    for l in lines:
        result("core: " + l["check"], l["status"], l["detail"])
    if r.returncode != 0 or not lines:
        result("core logic self-checks", "FAIL", "exit code %s, %d checks" % (r.returncode, len(lines)))


@check("bundle: Info.plist, signature, architecture")
def t_bundle(ctx):
    with open(os.path.join(ctx.app, "Contents", "Info.plist"), "rb") as f:
        pl = plistlib.load(f)
    ctx.version = pl.get("CFBundleShortVersionString")
    ats = pl.get("NSAppTransportSecurity", {}).get("NSAllowsArbitraryLoadsInWebContent")
    ok = (pl.get("CFBundleExecutable") == EXE_NAME and pl.get("CFBundleIdentifier") == BUNDLE_ID
          and pl.get("LSUIElement") is True and ats is True and pl.get("LSMinimumSystemVersion") == "26.0")
    result("bundle: Info.plist keys", "PASS" if ok else "FAIL",
           "executable=%s id=%s version=%s LSUIElement=%s NSAllowsArbitraryLoadsInWebContent=%s minimum=%s"
           % (pl.get("CFBundleExecutable"), pl.get("CFBundleIdentifier"), ctx.version, pl.get("LSUIElement"), ats,
              pl.get("LSMinimumSystemVersion")))
    v = subprocess.run(["codesign", "--verify", "--strict", ctx.app], capture_output=True, text=True)
    d = subprocess.run(["codesign", "-dv", ctx.app], capture_output=True, text=True).stderr
    sig = re.search(r"Signature=(\S+)", d)
    result("bundle: ad-hoc signature verifies (R-03)", "PASS" if v.returncode == 0 and sig and sig.group(1) == "adhoc"
           else "FAIL", "codesign --verify --strict exit=%d; Signature=%s" % (v.returncode, sig and sig.group(1)))
    archs = subprocess.run(["lipo", "-archs", ctx.exe], capture_output=True, text=True).stdout.strip()
    vt = subprocess.run(["vtool", "-show-build", ctx.exe], capture_output=True, text=True).stdout
    minos = re.search(r"minos\s+(\S+)", vt)
    # D-35: the executable has no absolute build path (build.sh: -file-prefix-map and strip -S).
    with open(ctx.exe, "rb") as f:
        data = f.read()
    leaks = [p for p in (ROOT, HELPER_DIR, os.path.expanduser("~")) if p.encode() in data]
    result("bundle: no absolute build path in the executable (D-35)", "FAIL" if leaks else "PASS",
           "%d bytes; build paths found: %d" % (len(data), len(leaks)))
    result("bundle: arm64, deployment target macOS 26", "PASS" if archs == "arm64" and minos
           and minos.group(1) == "26.0" else "FAIL", "archs=%s minos=%s" % (archs, minos and minos.group(1)))


@check("bundle: application icon")
def t_icon(ctx):
    """D-34: build.sh renders helper/Resources/AppIcon.svg into Contents/Resources/AppIcon.icns."""
    name = "bundle: application icon (D-34)"
    with open(os.path.join(ctx.app, "Contents", "Info.plist"), "rb") as f:
        icon_key = plistlib.load(f).get("CFBundleIconFile")
    icns = os.path.join(ctx.app, "Contents", "Resources", "AppIcon.icns")
    if icon_key != "AppIcon" or not os.path.isfile(icns):
        result(name, "FAIL", "CFBundleIconFile=%r; AppIcon.icns exists=%s" % (icon_key, os.path.isfile(icns)))
        return
    with open(os.path.join(HELPER_DIR, "Resources", "AppIcon.svg"), "rb") as a, \
            open(os.path.join(ROOT, "docs", "assets", "icon.svg"), "rb") as b:
        same_source = a.read() == b.read()
    out = os.path.join(ctx.out, "icon.iconset")
    subprocess.run(["rm", "-rf", out], check=True)
    r = subprocess.run(["iconutil", "-c", "iconset", "-o", out, icns], capture_output=True, text=True)
    want = {}
    for pt in (16, 32, 128, 256, 512):
        want["icon_%dx%d.png" % (pt, pt)] = pt
        want["icon_%dx%d@2x.png" % (pt, pt)] = pt * 2
    got = {}
    for fn in sorted(os.listdir(out)) if r.returncode == 0 else []:
        with open(os.path.join(out, fn), "rb") as f:
            got[fn] = struct.unpack(">II", f.read(24)[16:24])
    sizes_ok = set(got) == set(want) and all(got[k] == (v, v) for k, v in want.items())
    # Pixels of the 1024 image prove a real render: transparent corner, dark editor half, light preview half,
    # blue sync circle (docs/assets/icon.svg).
    px, pixels_ok = {}, False
    if sizes_ok:
        _, _, rows = png_rgba(os.path.join(out, "icon_512x512@2x.png"))

        def at(x, y):
            return tuple(rows[y][x * 4:x * 4 + 4])
        px = {"corner": at(20, 20), "editor": at(300, 880), "preview": at(800, 880), "sync": at(470, 512)}

        def near(p, rgb, tol=24):
            return p[3] >= 250 and all(abs(p[i] - rgb[i]) <= tol for i in range(3))
        pixels_ok = (px["corner"][3] == 0 and near(px["editor"], (0x1F, 0x24, 0x30))
                     and near(px["preview"], (0xF6, 0xF8, 0xFA)) and near(px["sync"], (0x25, 0x63, 0xEB), 40))
    ok = same_source and sizes_ok and pixels_ok
    result(name, "PASS" if ok else "FAIL",
           "CFBundleIconFile=%s; AppIcon.svg = docs/assets/icon.svg: %s; iconutil exit=%d; images=%s; pixels=%s"
           % (icon_key, same_source, r.returncode,
              ",".join("%s=%dx%d" % (k.replace("icon_", "").replace(".png", ""), *v) for k, v in sorted(got.items())),
              px))


@check("--version prints one JSON line")
def t_version(ctx):
    r = subprocess.run([ctx.exe, "--version"], capture_output=True, text=True, timeout=10)
    lines = r.stdout.splitlines()
    obj = json.loads(lines[0]) if lines else {}
    ok = r.returncode == 0 and len(lines) == 1 and obj == {"version": ctx.version, "protocol": 1}
    result("--version prints one JSON line", "PASS" if ok else "FAIL",
           "exit=%d stdout=%r" % (r.returncode, r.stdout.strip()))


@check("version: one source of truth")
def t_version_source(ctx):
    """The root VERSION file is the only place to change the version (review of PR #4, ADR-005)."""
    vfile = os.path.join(ROOT, "VERSION")
    if not os.path.exists(vfile):
        result("version: VERSION file is the source of Info.plist and --version", "FAIL", "%s is missing" % vfile)
        return
    with open(vfile) as f:
        want = f.read().strip()
    r = subprocess.run([ctx.exe, "--version"], capture_output=True, text=True, timeout=10)
    got = json.loads(r.stdout.splitlines()[0]).get("version") if r.stdout else None
    ok = bool(re.fullmatch(r"\d+\.\d+\.\d+", want)) and ctx.version == want and got == want
    result("version: VERSION file is the source of Info.plist and --version", "PASS" if ok else "FAIL",
           "VERSION=%r Info.plist=%r --version=%r" % (want, ctx.version, got))
    # Other components (not owned by helper-app): compare only if they exist.
    others = []
    init = os.path.join(ROOT, "plugin", "ace_markdown_live", "__init__.py")
    if os.path.exists(init):
        with open(init) as f:
            mv = re.search(r"""__version__\s*=\s*["']([^"']+)["']""", f.read())
        others.append(("plugin __version__", mv and mv.group(1)))
    pkg = os.path.join(ROOT, "renderer", "package.json")
    if os.path.exists(pkg):
        with open(pkg) as f:
            others.append(("renderer package.json", json.load(f).get("version")))
    if not others:
        result("version: other components agree with VERSION", "SKIP", "plugin/ and renderer/ are not in this tree")
    else:
        bad = [(n, v) for n, v in others if v != want]
        result("version: other components agree with VERSION", "FAIL" if bad else "PASS",
               "VERSION=%s; %s" % (want, others))


def watchdog_case(ctx, broken, name, timeout, min_dt, check_name):
    """Start the helper with the broken page and wait for the page_not_ready error."""
    h = Helper(ctx.exe, ctx.out, name, renderer_dir=broken, extra=["--page-ready-timeout", str(timeout)])
    try:
        ready, _ = h.hello()
        m = h.mark()
        t0 = time.time()
        h.send({"type": "config", "preview_position": "free", "block_remote_images": False})
        h.send({"type": "render", "rev": 1, "view_id": 7, "path": None, "base_dir": None, "title": "t",
                "text": "x", "line": None})
        err = h.wait_type("error", 6, since=m, code="page_not_ready")
        dt = time.time() - t0
        time.sleep(0.3)
        alive = h.p.poll() is None
        count = len([e for e in h.find("error") if e.get("code") == "page_not_ready"])
        ok = (ready and err and err.get("fatal") is False and "boom" in err.get("message", "")
              and min_dt < dt < 4 and alive and count == 1)
        result(check_name, "PASS" if ok else "FAIL",
               "timer %s s; after %.2f s: %s; page_not_ready count=%d; helper still running=%s"
               % (timeout, dt, err and {k: err[k] for k in ("code", "fatal", "message")}, count, alive))
    finally:
        h.close()
        h.kill()
        h.dump()


@check("page watchdog")
def t_watchdog(ctx):
    """A page that never sends pageReady gives a non-fatal error (ADR-003, ADR-011)."""
    broken = os.path.join(ctx.out, "broken-renderer")
    os.makedirs(broken, exist_ok=True)
    with open(os.path.join(broken, "index.html"), "w") as f:
        f.write('<!doctype html><html><head><meta charset="utf-8"><script src="renderer.js"></script></head>'
                '<body><main id="content"></main></body></html>\n')
    with open(os.path.join(broken, "renderer.js"), "w") as f:
        f.write("throw new Error('boom: renderer init failed');\n")
    with open(os.path.join(broken, "VERSION"), "w") as f:
        f.write("broken-1\n")
    # Normal case: the page loads and fails long before the timer ends.
    watchdog_case(ctx, broken, "watchdog", 1.5, 1.2,
                  "page watchdog: no pageReady -> non-fatal error page_not_ready with the page error")
    # Slow page load (root cause of the CI failure in run 49070985746): the timer ends before the page
    # has run its scripts. The helper must wait for the end of the page load, then report the page error.
    # A 0.001 s timer ends before WebKit has run the page script: the script runs in another process.
    watchdog_case(ctx, broken, "watchdog-slow-load", 0.001, 0.0,
                  "page watchdog: timer ends before the page loads -> the error still has the page error")
    g = Helper(ctx.exe, ctx.out, "watchdog-ok", extra=["--page-ready-timeout", "1.5"])
    try:
        g.start()
        time.sleep(2.0)
        errs = g.find("error")
        result("page watchdog: a page that sends pageReady gives no error", "PASS" if not errs else "FAIL",
               "errors=%s" % errs)
    finally:
        g.close()
        g.kill()
        g.dump()


@check("start without --stdio shows the start message")
def t_finder(ctx):
    r = subprocess.run([ctx.exe, "--no-alert"], capture_output=True, text=True, timeout=10)
    msg = "AceMarkdownLive Preview starts from Sublime Text. Open a Markdown file in Sublime Text and push " \
          "\u2318K, then M, or select \"Markdown Preview: Open in AceMarkdownLive\" in the Command Palette."
    ok = r.returncode == 2 and msg in r.stderr and r.stdout == ""
    result("start without --stdio shows the start message", "PASS" if ok else "FAIL",
           "exit=%d stderr=%r stdout=%r" % (r.returncode, r.stderr.strip()[:140], r.stdout[:40]))


@check("renderer missing is a fatal error")
def t_renderer_missing(ctx):
    h = Helper(ctx.exe, ctx.out, "missing", renderer_dir=os.path.join(ctx.out, "no-such-dir"))
    try:
        ready, _ = h.hello()
        err = h.wait_type("error", 5)
        code = h.p.wait(timeout=5)
        ok = (ready and ready.get("renderer_version") == "" and err and err.get("code") == "renderer_missing"
              and err.get("fatal") is True and code == 3)
        result("renderer missing is a fatal error", "PASS" if ok else "FAIL",
               "ready=%s; error=%s; exit=%s" % (ready and {k: ready[k] for k in ("protocol", "renderer_version")},
                                                 err and {k: err[k] for k in ("code", "fatal")}, code))
        # ADR-013: the message gives the install-helper.sh command, not Homebrew.
        msg = (err or {}).get("message", "")
        ok = INSTALL_HELPER_CMD in msg and "brew" not in msg
        result("renderer missing: the message gives the install-helper.sh command (ADR-013)",
               "PASS" if ok else "FAIL", "message=%r" % msg[-160:])
    finally:
        h.kill()
        h.dump()


@check("protocol: handshake")
def t_handshake(ctx, h):
    ready, ms = h.hello()
    ok = (ready and ready.get("protocol") == 1 and ready.get("version") == ctx.version
          and ready.get("renderer_version") == "stub-1" and ms < 5000)
    result("protocol: handshake", "PASS" if ok else "FAIL",
           "ready in %.0f ms: %s" % (ms, ready and {k: ready.get(k) for k in ("protocol", "version", "renderer_version")}))
    page = h.config("free", False)
    st = h.state()
    ok = (page and page.get("csp") == CSP_ALLOW and st and st["activation_policy"] == "accessory"
          and st["bundle_id"] == BUNDLE_ID and st["bundle_path"] == ctx.app)
    result("start: page loads, Bundle.main, activation policy accessory (R-05)", "PASS" if ok else "FAIL",
           "pageReady=%s; Bundle.main=%s; id=%s; policy=%s; url=%s" % (
               bool(page), st and st["bundle_path"], st and st["bundle_id"], st and st["activation_policy"],
               st and st["url"]))


@check("protocol: mismatch")
def t_mismatch(ctx):
    h = Helper(ctx.exe, ctx.out, "mismatch")
    try:
        ready, ms = h.hello(protocol=99)
        warn = h.wait(lambda m: m.get("type") == "log" and "protocol mismatch" in m.get("message", ""), 3)
        ok = ready and ready.get("protocol") == 1 and warn
        result("protocol: mismatch still sends ready", "PASS" if ok else "FAIL",
               "hello protocol=99 -> ready protocol=%s in %.0f ms; log=%r"
               % (ready and ready.get("protocol"), ms, warn and warn.get("message")))
        t0 = time.time()
        h.send({"type": "quit"})
        code = h.p.wait(timeout=3)
        dt = (time.time() - t0) * 1000
        result("protocol: quit stops the helper", "PASS" if code == 0 and dt < 1000 else "FAIL",
               "exit=%s after %.0f ms" % (code, dt))
    finally:
        h.kill()
        h.dump()


@check("protocol: bad input is ignored")
def t_bad_input(ctx, h):
    m = h.mark()
    h.send_raw(b"this is not json\n[1, 2]\n{\"no_type\": 1}\n{\"type\": \"no_such_type\", \"x\": 1}\n\n")
    st = h.state()
    logs = [e["message"] for e in h.find("log", since=m)]
    ok = st is not None and len(logs) == 4 and h.p.poll() is None
    result("protocol: bad lines and unknown types are logged and ignored", "PASS" if ok else "FAIL",
           "%d log messages %s; still running=%s" % (len(logs), logs, h.p.poll() is None))


@check("protocol: fd 1 guard")
def t_fd1(ctx, h):
    m = h.mark()
    h.send({"type": "test_stray_output", "id": "stray"})
    done = h.wait_type("test_stray_done", 5, since=m)
    time.sleep(0.2)
    stray_err = [l for l in h.stderr if l.startswith("STRAY")]
    ok = done and not h.bad_lines() and len(stray_err) == 2
    result("protocol: fd 1 guard (stray stdout goes to stderr)", "PASS" if ok else "FAIL",
           "bad protocol lines=%d; stray lines on stderr=%s" % (len(h.bad_lines()), stray_err))


@check("CSP header is enforced")
def t_csp(ctx, h):
    r = h.eval("var r = {}; try { eval('6*7'); r.eval = 'allowed'; } catch (e) { r.eval = e.name; } "
               "try { new Function('return 1')(); r.fn = 'allowed'; } catch (e) { r.fn = e.name; } "
               "var s = document.createElement('script'); s.textContent = 'window.__inline = 1'; "
               "document.body.appendChild(s); r.inline = window.__inline === 1 ? 'ran' : 'blocked'; "
               "return JSON.stringify(r);")
    ok = r == {"eval": "EvalError", "fn": "EvalError", "inline": "blocked"}
    result("CSP header is enforced (no eval, no inline script)", "PASS" if ok else "FAIL", "%s" % r)


@check("render round trip")
def t_render(ctx, h):
    text = "\n".join("line %d" % i for i in range(20))
    t0 = time.time()
    r = h.render(1, text)
    rt = (time.time() - t0) * 1000
    n = h.eval("return document.querySelectorAll('#content .line').length")
    ok = r and r.get("view_id") == 7 and isinstance(r.get("ms"), int) and n == 20
    result("render round trip", "PASS" if ok else "FAIL",
           "rendered=%s; round trip %.0f ms; page lines=%s" % (r and {k: r[k] for k in ("rev", "view_id", "ms")}, rt, n))


@check("stale rev is dropped")
def t_stale(ctx, h):
    r5 = h.render(5, "five")
    m = h.mark()
    h.render(3, "three", wait=False)
    h.render(5, "five again", wait=False)
    time.sleep(1.0)
    stale = h.find("rendered", since=m)
    first = h.eval("return document.querySelector('#content .line').textContent")
    dbg = [e["message"] for e in h.find("log", since=m) if "stale" in e.get("message", "")]
    r6 = h.render(6, "six")
    ok = r5 and not stale and first == "five" and len(dbg) == 2 and r6
    result("stale rev is dropped (rev 3 and repeated rev 5 after rev 5)", "PASS" if ok else "FAIL",
           "rendered after stale sends=%s; page shows %r; logs=%s; rev 6 rendered=%s"
           % ([e["rev"] for e in stale], first, dbg, bool(r6)))


# The behavior group below (scroll, links, images) runs two times: with the stub page and, when the
# bundle exists, with the real renderer (ADR-011). The checks measure the page (data-source-line
# elements, link texts, image alt texts). They do not use the geometry of the stub.

SCROLL_TEXT = "\n\n".join("row %d" % i for i in range(300))


def geo_js(min_line):
    """The first visible anchor with data-source-line >= min_line: its line and its document top."""
    return ("var els = Array.prototype.slice.call(document.querySelectorAll('#content [data-source-line]'));"
            "var e = els.filter(function (x) { return +x.dataset.sourceLine >= %d && x.getClientRects().length; })[0];"
            "return JSON.stringify({ line: +e.dataset.sourceLine, top: e.getBoundingClientRect().top + window.scrollY,"
            " max: document.documentElement.scrollHeight - window.innerHeight });" % min_line)


@check("render payload")
def t_payload(ctx, h):
    """ADR-011: repoRoot in the render payload, and rendered.error is passed to the package."""
    sub = os.path.join(ctx.fix, "img dir")
    h.render(30, "x", base_dir=sub, path=os.path.join(sub, "a.md"))
    p1 = h.eval("return JSON.stringify(window.__aceLastRender)")
    h.render(31, "x", base_dir=None, path=None)
    p2 = h.eval("return JSON.stringify(window.__aceLastRender)")
    ok = p1 == {"baseDir": sub, "repoRoot": ctx.fix} and p2 == {"baseDir": None, "repoRoot": None}
    result("render payload: repoRoot is the folder with .git, null without base_dir", "PASS" if ok else "FAIL",
           "in a repository: %s; unsaved buffer: %s" % (p1, p2))
    r = h.render(32, "__ace_test_render_error__")
    r2 = h.render(33, "ok")
    ok = r and r.get("error") is True and r2 and "error" not in r2
    result("rendered: error true from the page is passed to the package", "PASS" if ok else "FAIL",
           "failed render -> %s; good render -> %s" % (r and {k: r.get(k) for k in ("rev", "error")},
                                                      r2 and {k: r2.get(k) for k in ("rev", "error")}))


@check("scroll: package to preview")
def t_scroll_in(ctx, h, pre="", rev=7):
    h.render(rev, SCROLL_TEXT, line=0)
    time.sleep(0.3)
    g = h.eval(geo_js(120))
    m = h.mark()
    h.send({"type": "scroll", "view_id": 7, "line": g["line"]})
    time.sleep(0.5)
    y = h.eval("return window.scrollY")
    h.send({"type": "scroll", "view_id": 99, "line": 500})
    time.sleep(0.4)
    y2 = h.eval("return window.scrollY")
    echoed = h.find("scroll", since=m)
    want = min(g["top"], g["max"])
    ok = abs(y - want) <= 2 and y2 == y and not echoed
    result(pre + "scroll: package to preview (programmatic, no echo)", "PASS" if ok else "FAIL",
           "line %s -> scrollY=%s (anchor top %.1f); scroll for other view_id -> scrollY=%s; scroll events back=%d"
           % (g["line"], y, want, y2, len(echoed)))


@check("scroll: preview to package")
def t_scroll_out(ctx, h, pre=""):
    g = h.eval(geo_js(200))
    m = h.mark()
    # WebKit dispatches scroll events at rendering updates. It suspends them while the page is occluded
    # (for example, a locked console). The synthetic event makes the check independent of this; the path
    # under test (page listener -> postMessage -> helper -> package) is the same.
    h.eval("window.scrollTo(0, %f); window.dispatchEvent(new Event('scroll')); return window.scrollY" % g["top"])
    ev = h.wait_type("scroll", 5, since=m)
    ok = ev and ev.get("view_id") == 7 and abs(ev.get("line", -1) - g["line"]) < 0.5
    result(pre + "scroll: preview to package", "PASS" if ok else "FAIL",
           "user scroll to the top of line %s (y=%.1f) -> %s"
           % (g["line"], g["top"], ev and {k: ev[k] for k in ("type", "view_id", "line")}))


def click_js(text):
    return ("var a = Array.prototype.slice.call(document.querySelectorAll('#content a')).filter(function (x) {"
            " return x.textContent === %s; })[0]; if (!a) return 0; a.click(); return 1;" % json.dumps(text))


@check("links")
def t_links(ctx, h, pre="", rev=8):
    fix = ctx.fix
    text = "\n\n".join([
        "[doc](other%20doc.md#Some%20Heading)",
        "[web](http://127.0.0.1:%d/page.html)" % ctx.port,
        "[js](javascript:alert(1))",
        "[png](img%20dir/local.png)",
        "[cmd](run.command)",
        "[missing](nope.pdf)",
        "[html](report.html)",
        "[svg](img%20dir/pic.svg)",
        "[pdf](paper.pdf)",
        "[proto](//127.0.0.1:%d/proto.html)" % ctx.port,
    ])
    h.render(rev, text, base_dir=fix, path=os.path.join(fix, "index.md"))
    n_req = len(Recorder.requests)

    def click(label):
        m = h.mark()
        found = h.eval(click_js(label))
        time.sleep(0.4)
        return m, found

    def ext_of(m):
        return [(e["action"], e["target"]) for e in h.find("test_external", since=m)]

    m, _ = click("doc")
    op = h.wait_type("open", 2, since=m)
    want = os.path.join(fix, "other doc.md")
    result(pre + "link: relative .md -> open message", "PASS" if op and op.get("path") == want
           and op.get("fragment") == "Some Heading" and op.get("view_id") == 7 else "FAIL",
           "%s" % (op and {k: op[k] for k in ("path", "fragment", "view_id")}))

    m, _ = click("web")
    ext = ext_of(m)
    st = h.state()
    reqs = [r for r in Recorder.requests[n_req:] if r["path"].startswith("/page.html")]
    ok = (len(ext) == 1 and ext[0][0] == "open_url" and ext[0][1].endswith("/page.html")
          and st["url"] == "ace-app:///index.html" and not reqs)
    result(pre + "link: http -> default browser, no navigation in the web view", "PASS" if ok else "FAIL",
           "external=%s; web view url=%s; requests to server=%d" % (ext, st["url"], len(reqs)))

    m, found = click("js")
    nothing = not h.find("test_external", since=m) and not h.find("open", since=m)
    result(pre + "link: javascript: is ignored", "PASS" if nothing and h.state()["url"] == "ace-app:///index.html"
           else "FAIL", "no action=%s (the page has an anchor for it: %s)" % (nothing, bool(found)))

    m, _ = click("png")
    ext = ext_of(m)
    result(pre + "link: other local file opens with the default application", "PASS"
           if ext == [("open_file", os.path.join(fix, "img dir", "local.png"))] else "FAIL", "%s" % ext)

    m, _ = click("pdf")
    ext = ext_of(m)
    result(pre + "link: .pdf is on the allowlist -> open", "PASS"
           if ext == [("open_file", os.path.join(fix, "paper.pdf"))] else "FAIL", "%s" % ext)

    m, _ = click("cmd")
    ext = ext_of(m)
    result(pre + "link: executable local file is only shown in Finder", "PASS" if len(ext) == 1
           and ext[0][0] == "reveal_file" else "FAIL", "%s" % ext)

    for label, name in (("html", "report.html"), ("svg", os.path.join("img dir", "pic.svg"))):
        m, _ = click(label)
        ext = ext_of(m)
        result(pre + "link: .%s is not on the allowlist -> only shown in Finder (ADR-009)" % label, "PASS"
               if ext == [("reveal_file", os.path.join(fix, name))] else "FAIL", "%s" % ext)

    m, _ = click("proto")
    ext = ext_of(m)
    result(pre + "link: protocol-relative //host/path -> https in the browser", "PASS"
           if ext == [("open_url", "https://127.0.0.1:%d/proto.html" % ctx.port)] else "FAIL",
           "external=%s; open=%s" % (ext, [e.get("path") for e in h.find("open", since=m)]))

    m, _ = click("missing")
    ext = ext_of(m)
    logs = [e["message"] for e in h.find("log", since=m)]
    result(pre + "link: missing local file -> log only", "PASS" if not ext and any("not found" in l for l in logs)
           else "FAIL", "external=%d logs=%s" % (len(ext), logs))


@check("navigation guard")
def t_nav_guard(ctx, h):
    n_req = len(Recorder.requests)
    m = h.mark()
    h.eval("location.href = 'http://127.0.0.1:%d/nav.html'; return 1" % ctx.port)
    blocked = h.wait_type("test_navigation_blocked", 3, since=m)
    time.sleep(0.5)
    w = h.eval("return String(window.open('http://127.0.0.1:%d/popup.html'))" % ctx.port)
    # An anchor whose click the page listener does not see (stopPropagation): WebKit tries to navigate.
    h.eval("var a = document.createElement('a'); a.href = 'http://127.0.0.1:%d/bypass.html'; a.textContent = 'x'; "
           "a.addEventListener('click', function (e) { e.stopPropagation(); }); document.body.appendChild(a); "
           "a.click(); return 1" % ctx.port)
    time.sleep(0.8)
    st = h.state()
    reqs = [r["path"] for r in Recorder.requests[n_req:]]
    bypass = [e for e in h.find("test_navigation_blocked", since=m) if "bypass" in e["url"]]
    ext = h.find("test_external", since=m)
    ok = blocked and w in ("null", None) and st["url"] == "ace-app:///index.html" and not reqs and bypass
    result("navigation guard: the web view never leaves the page", "PASS" if ok else "FAIL",
           "location.href blocked=%s; window.open=%s; anchor bypass blocked=%s (link_activated=%s); url=%s; "
           "server requests=%s; external actions=%s"
           % (bool(blocked), w, bool(bypass), bypass and bypass[0]["link_activated"], st["url"], reqs,
              [(e["action"], e["target"].rsplit("/", 1)[-1]) for e in ext]))


IMG_JS = """
var imgs = Array.prototype.slice.call(document.querySelectorAll('#content img'));
await Promise.all(imgs.map(function (img) { return new Promise(function (res) {
  if (img.complete) return res();
  img.addEventListener('load', res); img.addEventListener('error', res); setTimeout(res, 6000); }); }));
await new Promise(function (r) { setTimeout(r, 200); });
return JSON.stringify({ images: imgs.map(function (i) { return { alt: i.alt, src: i.currentSrc || i.src,
  w: i.naturalWidth }; }), violations: window.__aceTest.violations.slice() });
"""

# Loads each URL in a detached Image element. Result: naturalWidth, 0 on error, -1 on timeout.
PROBE_JS = """
var cases = %s; var out = {};
await Promise.all(Object.keys(cases).map(function (k) { return new Promise(function (res) {
  var i = new Image();
  i.onload = function () { out[k] = i.naturalWidth; res(); };
  i.onerror = function () { out[k] = 0; res(); };
  setTimeout(function () { if (!(k in out)) out[k] = -1; res(); }, 6000);
  i.src = cases[k]; }); }));
return JSON.stringify(out);
"""


def images_text(ctx):
    lines = ["![rel](img%20dir/local.png)", "![md](notes.md)", "![missing](nope.png)",
             "![loopback](http://127.0.0.1:%d/http.png?case=loopback)" % ctx.port,
             "![data](data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==)",
             "![link-txt](linked.png)", "![link-big](big-link.png)", "![link-huge](huge-link.png)",
             "![big](big.png)", "![loop](loop1.png)", "![alias](alias.png)", "![root](/assets/root.png)"]
    if ctx.qualified:
        lines.append("![qualified](http://ace-test.localtest.me:%d/http.png?case=qualified)" % ctx.port)
    return "\n\n".join(lines)


def by_alt(res, alt):
    for i in res["images"]:
        if i["alt"] == alt:
            return i
    return {}


@check("images")
def t_images(ctx, h, pre="", rev=20):
    h.eval("window.__aceTest.violations.length = 0; return 1")
    n_req = len(Recorder.requests)
    m = h.mark()
    h.render(rev, images_text(ctx), base_dir=ctx.fix, path=os.path.join(ctx.fix, "index.md"))
    res = h.eval(IMG_JS, timeout=20)
    if not pre:
        h.snapshot("images-default.png")
    reqs = Recorder.requests[n_req:]
    refused = {os.path.basename(e["path"]): e["reason"] for e in h.find("test_file_refused", since=m)}
    w = {i["alt"]: i["w"] for i in res["images"]}
    rel, md, missing = by_alt(res, "rel"), by_alt(res, "md"), by_alt(res, "missing")
    result(pre + "ace-file: serves a relative local image (path with a space)", "PASS" if rel.get("w") == 40
           and "img%20dir/local.png" in rel.get("src", "") else "FAIL", "src=%s naturalWidth=%s"
           % (rel.get("src"), rel.get("w")))
    result(pre + "ace-file: refuses a file that is not an image", "PASS" if md.get("w") == 0
           and refused.get("notes.md") == "not an image file" else "FAIL",
           "notes.md naturalWidth=%s; refused=%s" % (md.get("w"), refused.get("notes.md")))
    result(pre + "ace-file: missing image fails", "PASS" if missing.get("w") == 0
           and refused.get("nope.png") == "file not found" else "FAIL",
           "naturalWidth=%s; refused=%s" % (missing.get("w"), refused.get("nope.png")))
    # Symbolic links (review of PR #4, MAJOR): the checks apply to the final target.
    for alt, name, reason, what in (
            ("link-txt", "linked.png", "not an image file", "symbolic link to a text file"),
            ("link-huge", "huge-link.png", "not an image file", "symbolic link to a 65 MB non-image file"),
            ("link-big", "big-link.png", "file is too large", "symbolic link to a 65 MB .png file"),
            ("big", "big.png", "file is too large", "65 MB .png file"),
            ("loop", "loop1.png", "symbolic link loop", "symbolic link loop")):
        result(pre + "ace-file: refuses a %s" % what, "PASS" if w.get(alt) == 0 and refused.get(name) == reason
               else "FAIL", "%s naturalWidth=%s; refused=%r (want %r)" % (name, w.get(alt), refused.get(name), reason))
    result(pre + "ace-file: serves a symbolic link to an image", "PASS" if w.get("alias") == 40 else "FAIL",
           "alias.png -> img dir/local.png naturalWidth=%s; refused=%s" % (w.get("alias"), refused.get("alias.png")))
    result(pre + "ace-file: /path is relative to the repository root, as links (ADR-009)", "PASS"
           if w.get("root") == 24 else "FAIL", "![](/assets/root.png) in %s (has .git) naturalWidth=%s; src=%s"
           % (ctx.fix, w.get("root"), by_alt(res, "root").get("src")))
    lo = by_alt(res, "loopback")
    result(pre + "remote image: http 127.0.0.1 loads (default policy)", "PASS" if lo.get("w") == 64 else "FAIL",
           "naturalWidth=%s" % lo.get("w"))
    if ctx.qualified:
        q = by_alt(res, "qualified")
        result(pre + "remote image: http qualified host loads (ATS key, R-01)", "PASS" if q.get("w") == 64
               and q.get("src", "").startswith("http:") else "FAIL",
               "ace-test.localtest.me naturalWidth=%s currentSrc=%s" % (q.get("w"), q.get("src")))
    else:
        result(pre + "remote image: http qualified host loads (ATS key, R-01)", "SKIP", "no DNS for localtest.me")
    result(pre + "remote image: no Referer header", "PASS" if reqs and all(not r["referer"] for r in reqs)
           else "FAIL", "requests=%d referers=%s" % (len(reqs), [r["referer"] for r in reqs]))
    result(pre + "images: no CSP violation with the default policy", "PASS" if not res["violations"] else "FAIL",
           "violations=%s" % res["violations"])

    # Raw ace-file: URLs with "..", encoded separators and encoded characters (not made by a renderer).
    base = "ace-file://" + quote(ctx.fix)
    cases = {
        "dots_ok": base + "/img%20dir/..%2Fimg%20dir%2Flocal.png",
        "dots_txt": base + "/img%20dir/..%2Fsecret.txt",
        "dots_link": base + "/img%20dir/..%2Flinked.png",
        "enc_dot_txt": base + "/secret%2Etxt",
        "enc_png_suffix": base + "/secret.txt%23.png",
        "nul": base + "/assets/root%00.png",
        "double": base + "/img%2520dir/local.png",
    }
    m = h.mark()
    probe = h.eval(PROBE_JS % json.dumps(cases), timeout=20)
    time.sleep(0.2)
    refusals = [(e["path"], e["reason"]) for e in h.find("test_file_refused", since=m)]
    want = {"dots_ok": 40, "dots_txt": 0, "dots_link": 0, "enc_dot_txt": 0, "enc_png_suffix": 0, "nul": 0,
            "double": 0}
    reasons = sorted({r for _, r in refusals})
    ok = probe == want and len(refusals) == 6
    result(pre + "ace-file: '..', %2F, %2E, %00 and double encoding are safe", "PASS" if ok else "FAIL",
           "naturalWidth=%s; %d refusals, reasons=%s" % (probe, len(refusals), reasons))
    ctx.n_remote = 2 if ctx.qualified else 1


@check("block_remote_images")
def t_block(ctx, h):
    n_req = len(Recorder.requests)
    m = h.mark()
    page = h.config("free", True)
    res = h.eval(IMG_JS, timeout=20)
    h.snapshot("images-blocked.png")
    reqs = Recorder.requests[n_req:]
    remote = [by_alt(res, a) for a in ("loopback", "qualified") if by_alt(res, a)]
    v_img = [v for v in res["violations"] if v["directive"] == "img-src"]
    rel = by_alt(res, "rel")
    again = h.find("rendered", since=m)
    ok = (page and page.get("csp") == CSP_BLOCK and remote and all(r["w"] == 0 for r in remote) and not reqs
          and rel.get("w") == 40 and len(v_img) >= len(remote) and not again)
    result("block_remote_images: reload with new CSP, remote blocked, local loads", "PASS" if ok else "FAIL",
           "new CSP=%s; last render applied again (page shows %d images); remote naturalWidth=%s; server "
           "requests=%d; local naturalWidth=%s; img-src violations=%d; duplicate rendered events=%d"
           % (page and page.get("csp") == CSP_BLOCK, len(res["images"]), [r["w"] for r in remote], len(reqs),
              rel.get("w"), len(v_img), len(again)))
    n_req = len(Recorder.requests)
    page = h.config("free", False)
    res = h.eval(IMG_JS, timeout=20)
    lo = by_alt(res, "loopback")
    result("block_remote_images: back to false loads remote images again", "PASS" if page
           and page.get("csp") == CSP_ALLOW and lo.get("w") == 64 else "FAIL",
           "CSP=%s; loopback naturalWidth=%s; new server requests=%d (0 is possible: WebKit memory cache)"
           % (page and page.get("csp") == CSP_ALLOW, lo.get("w"), len(Recorder.requests) - n_req))


@check("window: show, hide, close")
def t_window(ctx, h):
    st0 = h.state()
    h.send({"type": "show"})
    time.sleep(0.5)
    st1 = h.state()
    h.send({"type": "hide"})
    time.sleep(0.3)
    st2 = h.state()
    h.send({"type": "show"})
    time.sleep(0.3)
    m = h.mark()
    h.send({"type": "test_close_window"})
    closed = h.wait_type("closed", 3, since=m)
    st3 = h.state()
    # In the invisible mode the window is not on a screen: the on-screen part is for CI only.
    on_screen_ok = INVISIBLE or (not st0["on_screen_windows"] and st1["on_screen_windows"])
    ok = (not st0["window_visible"] and st1["window_visible"] and on_screen_ok
          and not st2["window_visible"] and closed and not st3["window_visible"]
          and h.p.poll() is None)
    if INVISIBLE:
        result("window: show and hide on a screen", "SKIP", NEEDS_VISIBLE)
    result("window: show, hide, close (closed event, process continues)", "PASS" if ok else "FAIL",
           "before show visible=%s on-screen=%d; show visible=%s on-screen=%d %s; hide visible=%s; close -> "
           "closed=%s visible=%s running=%s"
           % (st0["window_visible"], len(st0["on_screen_windows"]), st1["window_visible"],
              len(st1["on_screen_windows"]), [w["bounds"] for w in st1["on_screen_windows"]],
              st2["window_visible"], bool(closed), st3["window_visible"], h.p.poll() is None))
    h.send({"type": "show"})
    time.sleep(0.3)


@check("focus")
def t_focus(ctx, h):
    """REQ-35 with a positive control (D-25). Only PASS if the control proves the detector works."""
    m0 = 0  # all events of this helper session
    states = []
    for i in range(5):
        h.render(600 + i, "update %d\n%s" % (i, time.strftime("%H:%M:%S")))
        h.send({"type": "show"})
        time.sleep(0.15)
        states.append(h.state())
    h.snapshot("focus-window.png")
    fv = h.focus_events(m0)
    bad = [s for s in states if s["is_active"] or s["is_key_window"] or s["is_main_window"] or s["frontmost_is_self"]]
    no_focus = not fv and not bad
    locked = console_locked()
    fronts = sorted({str(s["frontmost_bundle_id"]) for s in states})
    evidence = ("%d states: isActive=%s isKeyWindow=%s frontmost_is_self=%s; focus events in the whole session=%s; "
                "frontmost=%s; console locked=%s"
                % (len(states), sorted({s["is_active"] for s in states}), sorted({s["is_key_window"] for s in states}),
                   sorted({s["frontmost_is_self"] for s in states}), [e["what"] for e in fv], fronts, locked))
    if not no_focus:
        result("focus: no focus on show and update (REQ-35, R-05)", "FAIL", evidence)
        return
    if INVISIBLE:
        result("focus: positive control", "SKIP", "activates the helper; " + NEEDS_VISIBLE)
        result("focus: no focus on show and update (REQ-35, R-05)", "SKIP",
               evidence + "; no positive control, thus no proof; " + NEEDS_VISIBLE)
        return
    if ctx.skip_focus_control:
        result("focus: positive control", "INCONCLUSIVE", "skipped (--skip-focus-control)")
        result("focus: no focus on show and update (REQ-35, R-05)", "INCONCLUSIVE",
               evidence + "; no positive control, thus no proof")
        return
    if locked:
        result("focus: positive control", "INCONCLUSIVE", "console is locked; an activation is not possible")
        result("focus: no focus on show and update (REQ-35, R-05)", "INCONCLUSIVE",
               evidence + "; the detector is not proven (locked console). Run again with an unlocked session.")
        return
    m = h.mark()
    i = h._id()
    h.send({"type": "test_activate_control", "id": i})
    sc = h.wait_type("test_state", 6, since=m, id=i)
    time.sleep(0.4)
    seen = [e["what"] for e in h.focus_events(m)]
    control = bool(sc and sc["is_active"] and sc["is_key_window"] and "app_became_active" in seen
                   and "window_became_key" in seen)
    result("focus: positive control (explicit activation is detected)", "PASS" if control else "INCONCLUSIVE",
           "after NSApp.activate: isActive=%s isKeyWindow=%s events=%s previous frontmost=%s"
           % (sc and sc["is_active"], sc and sc["is_key_window"], seen, sc and sc.get("previous_frontmost")))
    result("focus: no focus on show and update (REQ-35, R-05)", "PASS" if control else "INCONCLUSIVE",
           evidence + ("; detector proven by the positive control" if control
                       else "; the positive control failed, thus no proof"))


def off_screens(rect, screens):
    """True if the rectangle [x, y, w, h] does not intersect a screen (all in CG coordinates)."""
    x, y, w, h = rect
    return all(x + w <= s["x"] or s["x"] + s["w"] <= x or y + h <= s["y"] or s["y"] + s["h"] <= y
               for s in screens)


@check("invisible mode")
def t_invisible(ctx):
    """The invisible test mode (architecture section 6.1). Runs in both modes, also on CI."""
    v = Helper(ctx.exe, ctx.out, "invisible", extra=["--test-invisible"])
    try:
        v.start()
        r = v.render(1, "# Invisible\n\n" + "Dark text line for the snapshot check.\n\n" * 30)
        states = []
        for _ in range(3):
            v.send({"type": "show"})
            time.sleep(0.2)
            states.append(v.state())
        m = v.mark()
        i = v._id()
        v.send({"type": "test_activate_control", "id": i})
        refused = v.wait_type("test_state", 5, since=m, id=i)
        time.sleep(0.4)
        states.append(v.state())
        snap = v.snapshot("invisible-window.png")
        dark = 0
        if snap and snap.get("ok"):
            _, _, bpp, rows = png_decode(snap["path"])
            dark = sum(1 for row in rows for k in range(0, len(row), bpp)
                       if row[k] < 90 and row[k + 1] < 90 and row[k + 2] < 90)
        fv = v.focus_events(0)
        st = states[-1]
        server = [[b["bounds"]["X"], b["bounds"]["Y"], b["bounds"]["Width"], b["bounds"]["Height"]]
                  for b in st["on_screen_windows"]]
        frame = frame_list(st)
        no_focus = not fv and not any(s["is_active"] or s["is_key_window"] or s["is_main_window"]
                                      or s["frontmost_is_self"] for s in states)
        hidden = (all(s["invisible_mode"] and s["alpha"] == 0 and s["ignores_mouse_events"] for s in states)
                  and off_screens(frame, st["screens_cg"]) and all(off_screens(b, st["screens_cg"]) for b in server))
        result("invisible mode: the helper never becomes active, key or main", "PASS" if no_focus else "FAIL",
               "%d states: isActive=%s isKeyWindow=%s isMainWindow=%s frontmost_is_self=%s; focus events=%s; "
               "test_activate_control refused=%s"
               % (len(states), sorted({s["is_active"] for s in states}), sorted({s["is_key_window"] for s in states}),
                  sorted({s["is_main_window"] for s in states}), sorted({s["frontmost_is_self"] for s in states}),
                  [e["what"] for e in fv], refused and refused.get("refused")))
        result("invisible mode: window alpha 0, mouse ignored, off all screens", "PASS" if hidden else "FAIL",
               "alpha=%s ignores_mouse=%s visible=%s frame_cg=%s window server bounds=%s screens=%s"
               % (sorted({s["alpha"] for s in states}), sorted({s["ignores_mouse_events"] for s in states}),
                  st["window_visible"], frame, server,
                  [[round(s["x"]), round(s["y"]), round(s["w"]), round(s["h"])] for s in st["screens_cg"]]))
        renders = bool(r and snap and snap.get("ok") and dark > 200)
        result("invisible mode: WebKit renders (round trip and snapshot)", "PASS" if renders else "FAIL",
               "rendered=%s; snapshot=%s; dark pixels=%d"
               % (r and {k: r[k] for k in ("rev", "ms")}, snap and {k: snap.get(k) for k in ("ok", "width", "height")},
                  dark))
    finally:
        v.close()
        v.kill()
        v.dump()


@check("window frame is kept (REQ-61)")
def t_autosave(ctx):
    if INVISIBLE:
        result("window: free frame is kept after a restart (REQ-61)", "SKIP", NEEDS_VISIBLE)
        return
    subprocess.run(["defaults", "delete", BUNDLE_ID, "FreeFrame.test"],
                   capture_output=True)
    a = Helper(ctx.exe, ctx.out, "autosave1")
    try:
        a.start()
        a.send({"type": "show"})
        m = a.mark()
        a.send({"type": "test_set_frame", "id": "sf", "x": 123, "y": 145, "w": 640, "h": 480})
        s1 = a.wait_type("test_state", 5, since=m, id="sf")
        a.send({"type": "quit"})
        a.p.wait(timeout=3)
    finally:
        a.kill()
        a.dump()
    b = Helper(ctx.exe, ctx.out, "autosave2")
    try:
        b.start()
        b.send({"type": "show"})
        time.sleep(0.3)
        s2 = b.state()
        b.close()
    finally:
        b.kill()
        b.dump()
    f1, f2 = frame_list(s1, "frame"), frame_list(s2, "frame")
    result("window: free frame is kept after a restart (REQ-61)", "PASS" if f1 == f2 == [123, 145, 640, 480]
           else "FAIL", "set %s -> after restart %s" % (f1, f2))


@check("window attach")
def t_attach(ctx):
    if INVISIBLE:
        result("window attach: placement and the target window (REQ-63, REQ-64)", "SKIP", NEEDS_VISIBLE)
        return
    target = Helper(ctx.exe, ctx.out, "attach-target", extra=["--frame-name", "test-target"])
    a = Helper(ctx.exe, ctx.out, "attach")
    try:
        target.start()
        target.send({"type": "show"})
        a.start()
        a.send({"type": "show"})
        time.sleep(0.3)
        free_before = frame_list(a.state(), "frame")
        st = target.state()
        screens = [[round(s["x"]), round(s["y"]), round(s["w"]), round(s["h"])] for s in st["screens_cg"]]
        scr = screens[0]
        # Target in CG coordinates, inside the primary screen with room on both sides.
        tw, th = min(500, scr[2] // 3), min(400, scr[3] - 40)
        tx, ty = scr[0] + (scr[2] - tw) // 2, scr[1] + 20
        prim_h = st["primary_height"]

        def set_target_cg(x, y, w, h):
            """Moves the target. Returns its bounds from the window server (CGWindowListCopyWindowInfo).
            These bounds are the input of the helper. With a locked console, they can differ from the
            AppKit frame (a display scale of about 0.98 was seen), so the test uses the server bounds."""
            m = target.mark()
            target.send({"type": "test_set_frame", "id": "t", "x": x, "y": prim_h - y - h, "w": w, "h": h})
            target.wait_type("test_state", 5, since=m, id="t")
            time.sleep(0.15)
            b = target.state()["on_screen_windows"][0]["bounds"]
            return [round(b["X"]), round(b["Y"]), round(b["Width"]), round(b["Height"])]

        tf = set_target_cg(tx, ty, tw, th)
        a.send({"type": "test_attach_target", "pid": st["pid"]})
        a.config("attach_right", False, wait_page=False)
        time.sleep(0.5)
        got = frame_list(a.state())
        want = expected_attach(tf, "right", 600, screens)
        result("attach_right: preview is next to the target window", "PASS" if got == want else "FAIL",
               "target=%s screens=%s -> preview=%s want=%s" % (tf, screens, got, want))

        tf2 = set_target_cg(tx - 60, ty + 30, tw, th - 50)
        t0 = time.time()
        got2 = None
        want2 = expected_attach(tf2, "right", 600, screens)
        while time.time() - t0 < 2:
            got2 = frame_list(a.state())
            if got2 == want2:
                break
            time.sleep(0.05)
        dt = (time.time() - t0) * 1000
        result("attach_right: preview follows when the target moves (REQ-63)", "PASS" if got2 == want2 else "FAIL",
               "target moved to %s -> preview=%s want=%s after %.0f ms" % (tf2, got2, want2, dt))

        a.config("attach_left", False, wait_page=False)
        time.sleep(0.5)
        got3 = frame_list(a.state())
        want3 = expected_attach(tf2, "left", 600, screens)
        result("attach_left: preview is left of the target window", "PASS" if got3 == want3 else "FAIL",
               "target=%s -> preview=%s want=%s" % (tf2, got3, want3))
        b = target.state()["on_screen_windows"][0]["bounds"]
        tf_after = [round(b["X"]), round(b["Y"]), round(b["Width"]), round(b["Height"])]
        result("attach: the target window is never moved or resized (REQ-64)", "PASS" if tf_after == tf2 else "FAIL",
               "target before=%s after=%s" % (tf2, tf_after))

        a.config("free", False, wait_page=False)
        time.sleep(0.4)
        got4 = frame_list(a.state(), "frame")
        result("attach -> free: the saved free frame comes back", "PASS" if got4 == free_before else "FAIL",
               "free before=%s after=%s" % (free_before, got4))
    finally:
        for h in (a, target):
            h.close()
            h.kill()
            h.dump()
        subprocess.run(["defaults", "delete", BUNDLE_ID, "FreeFrame.test-target"],
                       capture_output=True)


@check("large buffer")
def t_large(ctx, h):
    line = "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt.\n"
    text = line * (2 * 1024 * 1024 // len(line))
    t0 = time.time()
    r = h.render(500, text, timeout=30)
    rt = (time.time() - t0) * 1000
    result("render: 2 MB buffer round trip", "PASS" if r else "FAIL",
           "%d bytes; page render %s ms; round trip %.0f ms" % (len(text), r and r.get("ms"), rt))


@check("real renderer bundle")
def t_real_renderer(ctx):
    rdir = ctx.real_renderer or os.path.join(ctx.app, "Contents", "Resources", "renderer")
    bundled = os.path.join(rdir, "index.html")
    if not os.path.exists(bundled):
        result("real renderer: Mermaid renders under the CSP (R-02)", "SKIP",
               "helper/Resources/renderer/ is not built yet (renderer-bundle component)")
        return
    with open(os.path.join(os.path.dirname(bundled), "VERSION")) as f:
        want_v = f.read().strip()
    h = Helper(ctx.exe, ctx.out, "real", renderer_dir=ctx.real_renderer)
    try:
        ready = h.start()
        result("real renderer: ready has renderer_version from VERSION", "PASS"
               if ready.get("renderer_version") == want_v else "FAIL",
               "renderer_version=%r VERSION=%r (from %s)" % (ready.get("renderer_version"), want_v, rdir))
        h.send({"type": "show"})
        md = ("# Title\n\nText with a [link](other%20doc.md).\n\n![rel](img%20dir/local.png)\n\n"
              "```mermaid\nflowchart LR\n  A[Package] -->|JSON| B(Helper)\n  B --> C{Render}\n```\n\n"
              "```mermaid\nsequenceDiagram\n  P->>H: hello\n  H-->>P: ready\n```\n\n"
              "```python\nprint('hi')\n```\n")
        h.eval("window.__aceTest.violations.length = 0; return 1")
        r = h.render(1, md, base_dir=ctx.fix, path=os.path.join(ctx.fix, "index.md"), timeout=60)
        res = h.eval("""
            for (var i = 0; i < 100; i++) {
              if (document.querySelectorAll('svg[aria-roledescription]').length >= 2) break;
              await new Promise(function (r) { setTimeout(r, 100); }); }
            var img = document.querySelector('img');
            return JSON.stringify({ svgs: Array.prototype.map.call(document.querySelectorAll('svg[aria-roledescription]'),
                function (s) { return s.getAttribute('aria-roledescription'); }),
              anchors: document.querySelectorAll('[data-source-line]').length,
              img: img && img.naturalWidth, violations: window.__aceTest.violations.slice() });""", timeout=30)
        h.snapshot("real-renderer.png")
        ok = r and len(res["svgs"]) >= 2 and not res["violations"] and res["anchors"] > 0
        result("real renderer: Mermaid renders under the CSP (R-02)", "PASS" if ok else "FAIL",
               "rendered=%s; svgs=%s; anchors=%s; local image naturalWidth=%s; CSP violations=%s"
               % (bool(r), res["svgs"], res["anchors"], res["img"], res["violations"]))
        # ADR-011 behavior of the shipped renderer inside the real helper (review of PR #4).
        pre = "real renderer: "
        t_scroll_in(ctx, h, pre, rev=2)
        t_scroll_out(ctx, h, pre)
        t_links(ctx, h, pre, rev=3)
        t_images(ctx, h, pre, rev=4)
    finally:
        h.close()
        h.kill()
        h.dump()


@check("stdin EOF stops the helper")
def t_eof(ctx, h):
    t0 = time.time()
    h.p.stdin.close()
    try:
        code = h.p.wait(timeout=3)
        dt = (time.time() - t0) * 1000
        result("lifecycle: stdin EOF stops the helper", "PASS" if code == 0 and dt < 1000 else "FAIL",
               "exit=%s after %.0f ms" % (code, dt))
    except subprocess.TimeoutExpired:
        result("lifecycle: stdin EOF stops the helper", "FAIL", "still running after 3 s")


PARENT_CODE = r"""
import subprocess, sys, time
exe, stub, fd = sys.argv[1], sys.argv[2], int(sys.argv[3])
p = subprocess.Popen([exe, "--stdio", "--test-hooks", "--renderer-dir", stub], stdin=fd,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(fd,))
print(p.pid, flush=True)
time.sleep(60)
"""


@check("parent death stops the helper")
def t_parent(ctx):
    r, w = os.pipe()
    mid = subprocess.Popen([sys.executable, "-I", "-c", PARENT_CODE, ctx.exe, STUB, str(r)], pass_fds=(r,),
                           stdout=subprocess.PIPE, text=True)
    os.close(r)
    try:
        pid = int(mid.stdout.readline())
        time.sleep(1.0)
        alive_before = pid_alive(pid)
        t0 = time.time()
        mid.send_signal(signal.SIGKILL)
        mid.wait()
        gone = None
        while time.time() - t0 < 5:
            if not pid_alive(pid):
                gone = (time.time() - t0) * 1000
                break
            time.sleep(0.05)
        ok = alive_before and gone is not None and gone < 3000
        result("lifecycle: parent death stops the helper (stdin still open)", "PASS" if ok else "FAIL",
               "helper pid %d alive before=%s; parent killed; helper gone after %s ms (check interval 2 s)"
               % (pid, alive_before, "%.0f" % gone if gone is not None else ">5000"))
        if gone is None:
            os.kill(pid, signal.SIGKILL)
    finally:
        os.close(w)
        if mid.poll() is None:
            mid.kill()


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie is not alive for this test: launchd reaps orphans quickly, but check ps to be sure.
    st = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(st) and not st.startswith("Z")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--app", default=os.path.join(ROOT, "build", "AceMarkdownLive Preview.app"))
    ap.add_argument("--checks-bin", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "helper-test"))
    ap.add_argument("--skip-focus-control", action="store_true",
                    help="do not activate the helper for the positive control (focus result is INCONCLUSIVE)")
    ap.add_argument("--renderer-dir", help="run the real-renderer checks with this renderer folder, not the bundled one")
    args = ap.parse_args()

    ctx = Ctx()
    ctx.app = os.path.abspath(args.app)
    ctx.exe = os.path.join(ctx.app, "Contents", "MacOS", EXE_NAME)
    ctx.checks_bin = args.checks_bin
    ctx.out = os.path.abspath(args.out)
    ctx.skip_focus_control = args.skip_focus_control
    ctx.real_renderer = os.path.abspath(args.renderer_dir) if args.renderer_dir else None
    os.makedirs(ctx.out, exist_ok=True)
    for f in os.listdir(ctx.out):
        if f.endswith((".png", ".json", ".log")):
            os.remove(os.path.join(ctx.out, f))
    ctx.fix = os.path.join(ctx.out, "fixtures")
    make_fixtures(ctx.fix)
    srv, ctx.port = start_server(os.path.join(ctx.fix, "www"))
    ctx.qualified = dns_loopback("ace-test.localtest.me")
    ctx.version = None
    sw = subprocess.run(["sw_vers"], capture_output=True, text=True).stdout.split()
    print("environment: %s; python %s; http server 127.0.0.1:%d; localtest.me DNS: %s; console locked: %s; "
          "test mode: %s" % (" ".join(sw), sys.version.split()[0], ctx.port, ctx.qualified, console_locked(),
                             "invisible" if INVISIBLE else "visible"), flush=True)
    t_start = time.time()

    t_core(ctx)
    t_bundle(ctx)
    t_icon(ctx)
    t_version(ctx)
    t_version_source(ctx)
    t_finder(ctx)
    t_renderer_missing(ctx)
    t_watchdog(ctx)
    t_mismatch(ctx)

    h = Helper(ctx.exe, ctx.out, "main")
    try:
        t_handshake(ctx, h)
        t_bad_input(ctx, h)
        t_fd1(ctx, h)
        t_csp(ctx, h)
        t_render(ctx, h)
        t_stale(ctx, h)
        t_window(ctx, h)  # leaves the window visible
        t_scroll_in(ctx, h)
        t_scroll_out(ctx, h)
        t_links(ctx, h)
        t_nav_guard(ctx, h)
        t_images(ctx, h)
        t_block(ctx, h)
        t_payload(ctx, h)
        t_large(ctx, h)
        t_focus(ctx, h)  # last: the positive control activates the helper
        t_eof(ctx, h)
    finally:
        h.kill()
        h.dump()

    t_invisible(ctx)
    t_autosave(ctx)
    t_attach(ctx)
    t_real_renderer(ctx)
    t_parent(ctx)
    srv.shutdown()
    # Remove the symbolic link loop: file tools (for example the CI artifact upload) cannot walk it.
    for name in ("loop1.png", "loop2.png"):
        if os.path.lexists(os.path.join(ctx.fix, name)):
            os.remove(os.path.join(ctx.fix, name))
    # Remove the test keys from the user defaults of the bundle (the user's own keys stay).
    for key in ("FreeFrame.test", "FreeFrame.test-target", "AttachedWidth.test"):
        subprocess.run(["defaults", "delete", BUNDLE_ID, key], capture_output=True)

    counts = {}
    for r in RESULTS:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    summary = {"checks": len(RESULTS), "counts": counts, "seconds": round(time.time() - t_start, 1)}
    with open(os.path.join(ctx.out, "results.json"), "w") as f:
        json.dump({"summary": summary, "results": RESULTS}, f, indent=1)
    print("\nSUMMARY: %d checks: %s in %.1f s. Evidence: %s"
          % (len(RESULTS), ", ".join("%s %d" % kv for kv in sorted(counts.items())), summary["seconds"], ctx.out))
    fails = [r["check"] for r in RESULTS if r["status"] == "FAIL"]
    for c in fails:
        print("  FAIL:", c)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
