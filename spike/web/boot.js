// Runs after mermaid loads.
(function () {
  "use strict";
  var info = { event: "page_ready", mermaid: typeof window.mermaid, mermaidVersion: null, error: null };
  try {
    window.mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "default" });
    info.mermaidVersion = (window.mermaid.version && window.mermaid.version()) || "unknown";
  } catch (e) { info.error = String(e); }
  info.loadViolations = window.__aceViolations.slice();
  window.__acePhase = "idle";
  window.__acePost(info);
})();
