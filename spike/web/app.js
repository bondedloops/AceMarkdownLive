// AceSpike renderer stub. Loaded before mermaid, so the CSP listener sees all events.
(function () {
  "use strict";
  var violations = [];
  window.__aceViolations = violations;
  window.__acePhase = "load";
  function post(obj) {
    try { window.webkit.messageHandlers.ace.postMessage(JSON.stringify(obj)); } catch (e) { /* no native */ }
  }
  window.__acePost = post;
  document.addEventListener("securitypolicyviolation", function (e) {
    var v = { phase: window.__acePhase, directive: e.violatedDirective, effective: e.effectiveDirective,
              blocked: e.blockedURI, sample: e.sample || "", source: e.sourceFile || "", line: e.lineNumber || 0 };
    violations.push(v);
    post({ event: "csp_violation", violation: v });
  });

  function waitImage(img, ms) {
    return new Promise(function (resolve) {
      if (img.complete && (img.naturalWidth > 0 || img.getAttribute("data-done"))) return resolve();
      var done = false;
      function fin() { if (!done) { done = true; resolve(); } }
      img.addEventListener("load", fin); img.addEventListener("error", fin);
      setTimeout(fin, ms);
      if (img.complete) fin();
    });
  }

  function isRelative(src) { return !/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(src) && src.charAt(0) !== "/"; }

  // Main entry. The helper calls it with callAsyncJavaScript.
  window.aceRender = async function (payload) {
    var t0 = performance.now();
    window.__acePhase = "render-" + payload.rev;
    var vStart = violations.length;
    var root = document.getElementById("content");
    root.innerHTML = payload.html || "";

    // Relative image paths go to ace-file:, relative to base_dir (ADR-010).
    var imgs = Array.prototype.slice.call(root.querySelectorAll("img"));
    imgs.forEach(function (img) {
      var src = img.getAttribute("src") || "";
      if (payload.base_dir && isRelative(src)) {
        img.setAttribute("data-original-src", src);
        // markdown-it gives an already-encoded URL: decode first, then encode the full path once.
        var rel; try { rel = decodeURI(src); } catch (e) { rel = src; }
        img.src = "ace-file://" + encodeURI(payload.base_dir.replace(/\/$/, "") + "/" + rel);
      }
    });

    // Mermaid.
    var mermaidErrors = [];
    var blocks = Array.prototype.slice.call(root.querySelectorAll("pre.mermaid-src"));
    for (var i = 0; i < blocks.length; i++) {
      var pre = blocks[i];
      var box = document.createElement("div");
      box.className = "mermaid-box";
      try {
        var r = await window.mermaid.render("m" + payload.rev + "_" + i, pre.textContent);
        box.innerHTML = r.svg;
      } catch (e) {
        mermaidErrors.push(String(e && e.message || e));
        box.textContent = "Mermaid error: " + e;
      }
      pre.replaceWith(box);
    }

    await Promise.all(imgs.map(function (img) { return waitImage(img, 6000); }));
    // Let late CSP events arrive.
    await new Promise(function (r) { setTimeout(r, 150); });

    var svgs = Array.prototype.slice.call(root.querySelectorAll(".mermaid-box > svg")).map(function (s) {
      return { id: s.id, aria: s.getAttribute("aria-roledescription"),
               nodes: s.querySelectorAll("g.node, g.actor, rect.actor, .messageText, .actor").length,
               texts: s.querySelectorAll("text, foreignObject").length,
               width: Math.round(s.getBoundingClientRect().width), height: Math.round(s.getBoundingClientRect().height) };
    });
    var images = imgs.map(function (img) {
      return { id: img.id, src: img.currentSrc || img.src, original: img.getAttribute("data-original-src"),
               complete: img.complete, naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight };
    });
    document.getElementById("status").textContent =
      "rev " + payload.rev + " rendered; svgs=" + svgs.length + " imgs=" + images.length +
      " csp_violations=" + (violations.length - vStart);
    window.__acePhase = "idle";
    var result = { rev: payload.rev, ms: Math.round(performance.now() - t0), svgs: svgs, images: images,
                   mermaidErrors: mermaidErrors, violations: violations.slice(vStart),
                   scrollHeight: document.documentElement.scrollHeight };
    post({ event: "rendered_js", rev: payload.rev });
    return JSON.stringify(result);
  };
})();
