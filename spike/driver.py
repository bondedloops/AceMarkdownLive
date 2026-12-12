#!/usr/bin/env python3
"""AceSpike test driver. It acts like the Sublime Text package (ADR-007):
subprocess.Popen with pipes, JSON lines. It runs the checks for R-05, R-02 and
R-01 and prints PASS / FAIL / SKIP with evidence. No manual step (D-24).

Throwaway spike code. See spike/README.md.
"""
import http.server
import json
import plistlib
import re
import os
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
OUT = os.path.join(HERE, "out")
FIX = os.path.join(OUT, "fixtures")

RESULTS = []  # (check, status, evidence)


def result(check, status, evidence):
    RESULTS.append((check, status, evidence))
    print("[%s] %s: %s" % (status, check, evidence), flush=True)


# ---------------------------------------------------------------- fixtures

def png_bytes(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def make_fixtures():
    os.makedirs(os.path.join(FIX, "img dir"), exist_ok=True)
    os.makedirs(os.path.join(FIX, "www"), exist_ok=True)
    with open(os.path.join(FIX, "img dir", "local.png"), "wb") as f:
        f.write(png_bytes(40, 30, (46, 160, 67)))      # green 40x30
    with open(os.path.join(FIX, "www", "http.png"), "wb") as f:
        f.write(png_bytes(64, 48, (9, 105, 218)))      # blue 64x48
    with open(os.path.join(FIX, "notes.md"), "w") as f:
        f.write("# not an image\n")


# ---------------------------------------------------------------- http server

class Recorder(http.server.SimpleHTTPRequestHandler):
    requests = []

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=os.path.join(FIX, "www"), **kw)

    def do_GET(self):
        Recorder.requests.append({"path": self.path, "host": self.headers.get("Host"),
                                  "referer": self.headers.get("Referer"),
                                  "user_agent": (self.headers.get("User-Agent") or "")[:60]})
        super().do_GET()

    def log_message(self, *a):
        pass


def start_server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


# ---------------------------------------------------------------- helper process

class Helper:
    def __init__(self, app):
        exe = os.path.join(BUILD, app, "Contents", "MacOS", "AceSpike")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.p = subprocess.Popen([exe, "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, close_fds=True,
                                  cwd=os.path.expanduser("~"), env=env)
        self.q = queue.Queue()
        self.events = []
        self.stderr = []
        threading.Thread(target=self._read_out, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read_out(self):
        for line in self.p.stdout:
            try:
                msg = json.loads(line.decode("utf-8"))
            except ValueError:
                msg = {"type": "_bad_line", "line": line[:200].decode("utf-8", "replace")}
            self.events.append(msg)
            self.q.put(msg)
        self.q.put({"type": "_eof"})

    def _read_err(self):
        for line in self.p.stderr:
            self.stderr.append(line.decode("utf-8", "replace").rstrip())

    def send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def wait(self, pred, timeout=10.0):
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                return None
            try:
                m = self.q.get(timeout=left)
            except queue.Empty:
                return None
            if pred(m):
                return m
            if m.get("type") == "_eof":
                return None

    def wait_type(self, t, timeout=10.0, **match):
        return self.wait(lambda m: m.get("type") == t and all(m.get(k) == v for k, v in match.items()), timeout)

    def state(self, tag):
        self.send({"type": "state", "id": tag})
        return self.wait_type("state", 5, id=tag)

    def render(self, rev, html, base_dir=None, timeout=30):
        self.send({"type": "render", "rev": rev, "view_id": 1, "path": None, "base_dir": base_dir,
                   "title": "spike", "text": "", "line": None, "html": html})
        return self.wait_type("rendered", timeout, rev=rev)

    def probe(self, pid, js, timeout=10):
        self.send({"type": "probe", "id": pid, "js": js})
        return self.wait_type("probe_result", timeout, id=pid)

    def snapshot(self, name):
        path = os.path.join(OUT, name)
        self.send({"type": "snapshot", "path": path})
        return self.wait_type("snapshot", 10, path=path)

    def load_page(self, block, strict_style=False):
        self.send({"type": "config", "preview_position": "free", "block_remote_images": block,
                   "spike_strict_style": strict_style})
        loaded = self.wait_type("page_loaded", 15)
        ready = self.wait(lambda m: m.get("type") == "js" and m.get("body", {}).get("event") == "page_ready", 15)
        return loaded, ready

    def focus_violations(self):
        return [e for e in self.events if e.get("type") == "focus_violation"]

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()


def frontmost_lsappinfo():
    """Frontmost app name from lsappinfo (driver side, no permission needed)."""
    try:
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=5).stdout.strip()
        out = subprocess.run(["lsappinfo", "info", "-only", "name", asn], capture_output=True, text=True,
                             timeout=5).stdout
        m = re.search(r'"([^"]*)"', out)
        return m.group(1) if m else out.strip().splitlines()[0][:60]
    except Exception as e:  # noqa: BLE001
        return "unknown (%s)" % e


def screen_locked():
    """IOConsoleLocked from the IORegistry root (no permission needed)."""
    try:
        raw = subprocess.run(["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, timeout=5).stdout
        root = plistlib.loads(raw)
        return bool(root.get("IOConsoleLocked", False))
    except Exception:  # noqa: BLE001
        return None


def dns_ok(host):
    try:
        return socket.gethostbyname(host) == "127.0.0.1"
    except OSError:
        return False


def net_ok():
    try:
        socket.create_connection(("httpbin.org", 443), timeout=3).close()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- content

MD_BASIC = """<h1>AceSpike R-05</h1>
<p>Rendered by WKWebView in a helper that the driver started directly with pipes (no LaunchServices).</p>
<ul><li>rev <b>%d</b></li><li>time %s</li></ul>"""

MERMAID_HTML = """<h1>AceSpike R-02: Mermaid under the CSP</h1>
<pre class="mermaid-src">flowchart LR
    A[Sublime Text] -->|JSON lines| B(Helper)
    B --> C{Render?}
    C -->|yes| D[WKWebView]
    C -->|no| E[Wait]
</pre>
<pre class="mermaid-src">sequenceDiagram
    participant P as Package
    participant H as Helper
    P->>H: hello
    H-->>P: ready
    P->>H: render
    H-->>P: rendered
</pre>"""


def images_html(port, with_qualified, with_net):
    figs = [
        ("img-relative", "img%20dir/local.png", "relative (ace-file:)"),
        ("img-http-loopback", "http://127.0.0.1:%d/http.png?case=loopback" % port, "http 127.0.0.1"),
        ("img-md-refused", "notes.md", "ace-file: .md (must fail)"),
        ("img-data", "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "data:"),
    ]
    if with_qualified:
        figs.append(("img-http-qualified", "http://spike.localtest.me:%d/http.png?case=qualified" % port,
                     "http qualified host"))
    if with_net:
        figs.append(("img-http-remote", "http://httpbin.org/image/png", "http remote"))
        figs.append(("img-https-remote", "https://httpbin.org/image/png", "https remote"))
    body = "".join('<figure><img id="%s" src="%s" alt="%s"><figcaption>%s</figcaption></figure>'
                   % (i, s, c, c) for i, s, c in figs)
    return '<h1>AceSpike R-01: images</h1><div class="imgrow">%s</div>' % body


def img_by_id(res, iid):
    for i in res.get("images", []):
        if i.get("id") == iid:
            return i
    return None


# ---------------------------------------------------------------- checks

def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".png") or f.endswith(".json"):
            os.remove(os.path.join(OUT, f))
    make_fixtures()
    srv, port = start_server()
    qualified = dns_ok("spike.localtest.me")
    net = net_ok()
    print("http server 127.0.0.1:%d; qualified DNS: %s; internet: %s" % (port, qualified, net), flush=True)

    locked = screen_locked()
    print("screen locked (IOConsoleLocked): %s" % locked, flush=True)
    try:
        mermaid_ver = open(os.path.join(BUILD, "vendor", "VERSION")).read().strip()
    except OSError:
        mermaid_ver = "unknown"
    front_before = frontmost_lsappinfo()
    h = Helper("AceSpike.app")
    try:
        # ---------------- R-05: start, window, render, no focus
        t0 = time.time()
        h.send({"type": "hello", "protocol": 1, "package_version": "spike"})
        ready = h.wait_type("ready", 5)
        if not ready:
            result("R-05 start", "FAIL", "no ready in 5 s; stderr=%s" % h.stderr[-5:])
            return finish(h, srv)
        result("R-05 start", "PASS" if ready.get("activation_policy") == "accessory" else "FAIL",
               "ready in %.0f ms; pid %s; bundle_id %s; Bundle.main=%s; policy=%s; parent=driver (Popen, pipes)"
               % ((time.time() - t0) * 1000, ready["pid"], ready["bundle_id"], ready["bundle_path"],
                  ready["activation_policy"]))

        loaded, page = h.load_page(False)
        st_pre = h.state("before-show")
        h.send({"type": "show"})
        h.wait_type("shown", 5)
        time.sleep(0.5)
        st_show = h.state("after-show")

        rev = 1
        r = h.render(rev, MD_BASIC % (rev, time.strftime("%H:%M:%S")))
        snap = h.snapshot("r05-render.png")
        # Round trip: native -> JS (callAsyncJavaScript) -> native (result) + JS -> native (postMessage).
        js_msgs = [e for e in h.events if e.get("type") == "js" and e["body"].get("event") == "rendered_js"]
        ok_render = bool(r and r.get("result", {}).get("rev") == rev and js_msgs)
        result("R-05 WKWebView renders + JS round trip", "PASS" if ok_render and snap and snap.get("ok") else "FAIL",
               "page_loaded=%s; rendered rev=%s in %s ms; postMessage rendered_js=%d; snapshot %s %sx%s"
               % (bool(loaded), r and r.get("rev"), r and r.get("ms"), len(js_msgs),
                  snap and os.path.basename(snap["path"]), snap and snap.get("width"), snap and snap.get("height")))

        visible = st_show and st_show["window_visible"] and len(st_show["on_screen_windows"]) >= 1
        result("R-05 window appears", "PASS" if visible else "FAIL",
               "before show: visible=%s on_screen=%d; after show: visible=%s occlusion_visible=%s on_screen=%s"
               % (st_pre and st_pre["window_visible"], st_pre and len(st_pre["on_screen_windows"]),
                  st_show and st_show["window_visible"], st_show and st_show["window_occlusion_visible"],
                  st_show and st_show["on_screen_windows"]))

        # Updates: several renders + show again, state after each.
        states = [st_show]
        for i in range(5):
            rev += 1
            h.render(rev, MD_BASIC % (rev, time.strftime("%H:%M:%S")))
            h.send({"type": "show"})
            h.wait_type("shown", 5)
            states.append(h.state("update-%d" % i))
        time.sleep(0.3)
        states.append(h.state("after-updates"))
        bad = [s for s in states if not s or s["is_active"] or s["is_key_window"] or s["is_main_window"]
               or s["frontmost_is_self"]]
        fv = h.focus_violations()
        fronts = sorted({"%s(%s)" % (s["frontmost_bundle_id"], s["frontmost_pid"]) for s in states if s})
        result("R-05 no focus on show/update", "PASS" if not bad and not fv else "FAIL",
               "%d states: isActive=%s isKeyWindow=%s isMainWindow=%s frontmost_is_self=%s; "
               "focus notifications=%d; NSWorkspace frontmost seen=%s; lsappinfo front before=%s"
               % (len(states), sorted({s["is_active"] for s in states if s}),
                  sorted({s["is_key_window"] for s in states if s}),
                  sorted({s["is_main_window"] for s in states if s}),
                  sorted({s["frontmost_is_self"] for s in states if s}), len(fv), fronts, front_before))

        # ---------------- CSP is active (header honored): eval must be blocked
        pr = h.probe("eval", "window.__acePhase='eval-probe'; var r; try { r = {eval: String(eval('6*7'))}; } "
                             "catch (e) { r = {eval: 'blocked', error: e.name + ': ' + e.message}; } "
                             "try { new Function('return 1')(); r.fn = 'allowed'; } catch (e) { r.fn = 'blocked'; } "
                             "await new Promise(function(x){setTimeout(x,100)}); "
                             "r.violations = window.__aceViolations.filter(function(v){return v.phase==='eval-probe'}); "
                             "window.__acePhase='idle'; return JSON.stringify(r);")
        res = pr and pr.get("result") or {}
        csp_on = res.get("eval") == "blocked" and res.get("fn") == "blocked"
        result("CSP header enforced (no unsafe-eval)", "PASS" if csp_on else "FAIL",
               "eval=%s (%s); new Function=%s; violation events=%s"
               % (res.get("eval"), res.get("error"), res.get("fn"),
                  [v.get("directive") or v.get("effective") for v in res.get("violations", [])]))

        # ---------------- R-02: mermaid
        load_v = page and page["body"].get("loadViolations")
        rev += 1
        r = h.render(rev, MERMAID_HTML, timeout=60)
        res = (r or {}).get("result") or {}
        snap = h.snapshot("r02-mermaid.png")
        svgs = res.get("svgs", [])
        kinds = [s.get("aria") for s in svgs]
        ok = (len(svgs) == 2 and not res.get("mermaidErrors") and not res.get("violations") and not load_v
              and all(s["texts"] > 0 and s["width"] > 50 for s in svgs))
        result("R-02 mermaid renders under CSP", "PASS" if ok else "FAIL",
               "mermaid %s; svgs=%d %s; sizes=%s; text elems=%s; mermaid errors=%s; CSP violations at load=%s, "
               "during render=%s; render %s ms; snapshot %s"
               % (mermaid_ver, len(svgs), kinds,
                  ["%sx%s" % (s["width"], s["height"]) for s in svgs], [s["texts"] for s in svgs],
                  res.get("mermaidErrors"), load_v, res.get("violations"), res.get("ms"),
                  snap and snap.get("ok") and os.path.basename(snap["path"])))

        # ---------------- R-01: images, default policy
        rev += 1
        n_req0 = len(Recorder.requests)
        r = h.render(rev, images_html(port, qualified, net), base_dir=FIX, timeout=30)
        res = (r or {}).get("result") or {}
        snap = h.snapshot("r01-images.png")
        reqs = Recorder.requests[n_req0:]
        loop = img_by_id(res, "img-http-loopback") or {}
        rel = img_by_id(res, "img-relative") or {}
        md = img_by_id(res, "img-md-refused") or {}
        refused = [e for e in h.events if e.get("type") == "file_refused"]
        result("R-01 http image (127.0.0.1)", "PASS" if loop.get("naturalWidth") == 64 else "FAIL",
               "naturalWidth=%s naturalHeight=%s; server requests=%s"
               % (loop.get("naturalWidth"), loop.get("naturalHeight"),
                  [(q["path"], q["host"], "referer=%s" % q["referer"]) for q in reqs]))
        if qualified:
            q = img_by_id(res, "img-http-qualified") or {}
            result("R-01 http image (qualified host, not ATS-exempt)",
                   "PASS" if q.get("naturalWidth") == 64 else "FAIL",
                   "spike.localtest.me -> 127.0.0.1; naturalWidth=%s currentSrc=%s"
                   % (q.get("naturalWidth"), q.get("src")))
        else:
            result("R-01 http image (qualified host, not ATS-exempt)", "SKIP", "DNS for localtest.me not available")
        if net:
            hr = img_by_id(res, "img-http-remote") or {}
            hs = img_by_id(res, "img-https-remote") or {}
            result("R-01 remote http/https images (optional)",
                   "PASS" if hr.get("naturalWidth", 0) > 0 and hs.get("naturalWidth", 0) > 0 else "FAIL",
                   "http httpbin naturalWidth=%s (currentSrc %s); https httpbin naturalWidth=%s"
                   % (hr.get("naturalWidth"), hr.get("src"), hs.get("naturalWidth")))
        else:
            result("R-01 remote http/https images (optional)", "SKIP", "no network")
        no_ref = all(not q["referer"] for q in reqs)
        result("R-01 no Referer on remote image requests", "PASS" if reqs and no_ref else "FAIL",
               "referers=%s" % [q["referer"] for q in reqs])
        result("Bonus: relative local image via ace-file:", "PASS" if rel.get("naturalWidth") == 40 else "FAIL",
               "src %s -> %s; naturalWidth=%s naturalHeight=%s"
               % (rel.get("original"), rel.get("src"), rel.get("naturalWidth"), rel.get("naturalHeight")))
        result("Bonus: ace-file: refuses non-image", "PASS" if md.get("naturalWidth") == 0 and refused else "FAIL",
               "notes.md naturalWidth=%s; helper file_refused events=%s"
               % (md.get("naturalWidth"), [e["path"] for e in refused]))
        result("R-01 no CSP violation with default policy", "PASS" if not res.get("violations") else "FAIL",
               "violations=%s" % res.get("violations"))
        with open(os.path.join(OUT, "r01-default.json"), "w") as f:
            json.dump(res, f, indent=1)

        # ---------------- R-01: block_remote_images = true
        loaded, page = h.load_page(True)
        rev += 1
        n_req0 = len(Recorder.requests)
        r = h.render(rev, images_html(port, qualified, net), base_dir=FIX, timeout=30)
        res = (r or {}).get("result") or {}
        snap = h.snapshot("r01-blocked.png")
        reqs = Recorder.requests[n_req0:]
        loop = img_by_id(res, "img-http-loopback") or {}
        rel = img_by_id(res, "img-relative") or {}
        remote_ids = [i for i in ("img-http-loopback", "img-http-qualified", "img-http-remote", "img-https-remote")
                      if img_by_id(res, i)]
        blocked = all((img_by_id(res, i) or {}).get("naturalWidth") == 0 for i in remote_ids)
        v_img = [v for v in res.get("violations", []) if (v.get("effective") or "").startswith("img-src")]
        ok = blocked and not reqs and rel.get("naturalWidth") == 40 and len(v_img) >= len(remote_ids)
        result("R-01 block_remote_images CSP blocks remote", "PASS" if ok else "FAIL",
               "page reloaded=%s; remote naturalWidth=%s; local naturalWidth=%s; server requests=%d; "
               "img-src violations=%s"
               % (bool(loaded), [(i, (img_by_id(res, i) or {}).get("naturalWidth")) for i in remote_ids],
                  rel.get("naturalWidth"), len(reqs), [v["blocked"] for v in v_img]))
        with open(os.path.join(OUT, "r01-blocked.json"), "w") as f:
            json.dump(res, f, indent=1)

        # ---------------- R-02 info: is style-src 'unsafe-inline' necessary for mermaid?
        loaded, page = h.load_page(False, strict_style=True)
        rev += 1
        r = h.render(rev, MERMAID_HTML, timeout=60)
        res = (r or {}).get("result") or {}
        h.snapshot("r02-mermaid-no-inline-style.png")
        sv = [v for v in res.get("violations", []) if (v.get("effective") or "").startswith("style-src")]
        result("R-02 info: mermaid with style-src without 'unsafe-inline'", "INFO",
               "csp=%s; svgs=%d; style-src violations=%d (examples: %s); mermaid errors=%s"
               % (loaded and loaded.get("csp", "").split("; ")[2], len(res.get("svgs", [])), len(sv),
                  [(v["effective"], v["sample"][:40]) for v in sv[:2]], res.get("mermaidErrors")))
        loaded, page = h.load_page(False)

        # ---------------- R-05: final focus check, then stdin close
        st_end = h.state("end")
        fv = h.focus_violations()
        result("R-05 no focus over the whole run", "PASS" if not fv and st_end and not st_end["is_active"]
               and not st_end["is_key_window"] else "FAIL",
               "focus notifications=%d; final isActive=%s isKeyWindow=%s; lsappinfo front before=%s after=%s"
               % (len(fv), st_end and st_end["is_active"], st_end and st_end["is_key_window"], front_before,
                  frontmost_lsappinfo()))

        # Positive control: prove that the focus detector sees a real activation.
        n_fv = len(h.focus_violations())
        h.send({"type": "activate_control", "id": "control"})
        sc = h.wait_type("state", 5, id="control")
        time.sleep(0.3)
        new_fv = [e["what"] for e in h.focus_violations()[n_fv:]]
        detector_ok = bool(sc and sc["is_active"] and sc["is_key_window"] and new_fv)
        result("R-05 focus detector positive control", "PASS" if detector_ok else "INCONCLUSIVE",
               "explicit NSApp.activate + makeKeyAndOrderFront -> isActive=%s isKeyWindow=%s "
               "frontmost_is_self=%s notifications=%s; screen locked=%s"
               % (sc and sc["is_active"], sc and sc["is_key_window"], sc and sc["frontmost_is_self"], new_fv, locked))
        if not detector_ok:
            result("R-05 no-focus evidence strength", "INCONCLUSIVE",
                   "the detector did not see an explicit activation (screen locked=%s). "
                   "The no-focus PASS above is weak. Run spike/run.sh again with an unlocked screen." % locked)

        t0 = time.time()
        h.p.stdin.close()
        try:
            code = h.p.wait(timeout=3)
            dt = (time.time() - t0) * 1000
            result("R-05 helper exits when stdin closes", "PASS" if dt < 1000 else "FAIL",
                   "exit code %s after %.0f ms" % (code, dt))
        except subprocess.TimeoutExpired:
            result("R-05 helper exits when stdin closes", "FAIL", "still running after 3 s")
    finally:
        h.kill()
        with open(os.path.join(OUT, "helper-events.json"), "w") as f:
            json.dump({"events": h.events, "stderr": h.stderr}, f, indent=1)

    # ---------------- control: bundle without the ATS key
    control(port, qualified, net)
    return finish(None, srv)


def control(port, qualified, net):
    h = Helper("AceSpikeNoATS.app")
    try:
        h.send({"type": "hello", "protocol": 1, "package_version": "spike"})
        ready = h.wait_type("ready", 5)
        h.load_page(False)
        h.send({"type": "show"})
        h.wait_type("shown", 5)
        r = h.render(1, images_html(port, qualified, net), base_dir=FIX, timeout=30)
        res = (r or {}).get("result") or {}
        h.snapshot("r01-control-no-ats.png")
        vals = [(i["id"], i["naturalWidth"]) for i in res.get("images", []) if "http" in i["id"]]
        result("R-01 control: bundle without ATS key (info)", "INFO",
               "ats_web_content=%s; http/https naturalWidth=%s" % (ready and ready.get("ats_web_content"), vals))
        with open(os.path.join(OUT, "r01-control-no-ats.json"), "w") as f:
            json.dump(res, f, indent=1)
    finally:
        try:
            h.p.stdin.close()
            h.p.wait(timeout=3)
        except Exception:  # noqa: BLE001
            pass
        h.kill()


def finish(h, srv):
    if h:
        h.kill()
    srv.shutdown()
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump([{"check": c, "status": s, "evidence": e} for c, s, e in RESULTS], f, indent=1)
    fails = [c for c, s, _ in RESULTS if s == "FAIL"]
    print("\nSUMMARY: %d checks, %d FAIL, %d SKIP, %d INCONCLUSIVE"
          % (len(RESULTS), len(fails), len([1 for _, s, _ in RESULTS if s == "SKIP"]),
             len([1 for _, s, _ in RESULTS if s == "INCONCLUSIVE"])))
    for c in fails:
        print("  FAIL:", c)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
