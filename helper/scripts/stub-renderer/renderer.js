// Test stub of the renderer bundle. It implements the ADR-011 page interface for
// helper/scripts/test_helper.py. It is NOT the product renderer (see renderer/).
//
// Model: each source line is one block element of exactly 40 px with data-source-line and
// data-source-line-end. Inline syntax: ![alt](src) images and [text](href) links only.
(function () {
  "use strict";
  var VERSION = "stub-1";
  var LINE_PX = 40;
  var lastRev = -1;
  var viewId = null;
  var lastLine = 0;
  var suppressY = -1;

  function post(o) {
    try { window.webkit.messageHandlers.ace.postMessage(o); } catch (e) { /* no native side */ }
  }

  function esc(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function hasScheme(s) { return /^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(s); }

  // ADR-011 "Local images": decode one time, then encode the full path one time.
  // A path that starts with "/" is relative to repoRoot (ADR-011, as links in ADR-009).
  function imageSrc(src, baseDir, repoRoot) {
    if (src.slice(0, 2) === "//") return "https:" + src;
    if (hasScheme(src)) return src;
    var rel;
    try { rel = decodeURI(src); } catch (e) { rel = src; }
    var full;
    if (src.charAt(0) === "/") {
      full = (repoRoot ? repoRoot.replace(/\/$/, "") : "") + rel;
    } else {
      if (!baseDir) return "";
      full = baseDir.replace(/\/$/, "") + "/" + rel;
    }
    return "ace-file://" + encodeURI(full).replace(/#/g, "%23").replace(/\?/g, "%3F");
  }

  function inline(line, baseDir, repoRoot) {
    var out = "";
    var re = /(!?)\[([^\]]*)\]\(([^)\s]+)\)/g;
    var last = 0, m;
    while ((m = re.exec(line)) !== null) {
      out += esc(line.slice(last, m.index));
      if (m[1] === "!") {
        out += '<img alt="' + esc(m[2]) + '" src="' + esc(imageSrc(m[3], baseDir, repoRoot)) + '" data-original-src="' + esc(m[3]) + '">';
      } else {
        out += '<a href="' + esc(m[3]) + '">' + esc(m[2]) + "</a>";
      }
      last = re.lastIndex;
    }
    return out + esc(line.slice(last));
  }

  function maxScroll() {
    return Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
  }

  function scrollToLine(line) {
    lastLine = line;
    var y = Math.min(Math.max(0, line * LINE_PX), maxScroll());
    window.scrollTo(0, y);
    suppressY = window.scrollY;  // ADR-004: a programmatic scroll sends no event.
  }

  async function render(p) {
    var t0 = performance.now();
    if (p.rev <= lastRev) return { rev: p.rev, discarded: true };
    lastRev = p.rev;
    viewId = p.viewId;
    window.__aceLastRender = { baseDir: p.baseDir, repoRoot: p.repoRoot };  // for the tests
    if (p.text === "__ace_test_render_error__") {
      // ADR-011: a render failure sends rendered with error: true (test of the pass-through).
      post({ type: "rendered", rev: p.rev, viewId: p.viewId, ms: 0, error: true });
      return { rev: p.rev, error: true };
    }
    await Promise.resolve();  // An asynchronous step, as the real renderer has (Mermaid).
    if (p.rev !== lastRev) return { rev: p.rev, discarded: true };  // ADR-003: a newer rev arrived.
    var lines = String(p.text || "").split("\n");
    var html = "";
    for (var i = 0; i < lines.length; i++) {
      html += '<p class="line" data-source-line="' + i + '" data-source-line-end="' + (i + 1) + '">'
        + inline(lines[i], p.baseDir, p.repoRoot) + "</p>";
    }
    document.getElementById("content").innerHTML = html;
    scrollToLine(p.line !== null && p.line !== undefined ? p.line : lastLine);
    var ms = Math.round(performance.now() - t0);
    post({ type: "rendered", rev: p.rev, viewId: p.viewId, ms: ms });
    return { rev: p.rev, lines: lines.length, ms: ms };
  }

  // A scroll event at the target of the last programmatic scroll is not a user scroll (ADR-004).
  // The test is by position, not only by time: when the window is occluded or the console is locked,
  // WebKit throttles rendering updates and delivers the scroll event much later than 200 ms.
  window.addEventListener("scroll", function () {
    var y = window.scrollY;
    if (suppressY >= 0 && Math.abs(y - suppressY) < 2) return;
    suppressY = -1;
    lastLine = y / LINE_PX;
    post({ type: "scroll", viewId: viewId, line: lastLine });
  });

  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("a") : null;
    if (!a) return;
    e.preventDefault();
    var href = a.getAttribute("href") || "";
    if (href.charAt(0) === "#") {
      var t = document.getElementById(decodeURIComponent(href.slice(1)));
      if (t) { window.scrollTo(0, t.offsetTop); }
      return;
    }
    post({ type: "link", viewId: viewId, href: href });
  });

  window.AceRenderer = { version: VERSION, render: render, scrollToLine: scrollToLine };

  document.addEventListener("DOMContentLoaded", function () {
    post({ type: "pageReady", version: VERSION });
  });
})();
