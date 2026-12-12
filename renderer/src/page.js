// The page side of ADR-011: window.AceRenderer and the messages to the helper.
import { renderHtml } from './markdown.js';
import { sanitize } from './sanitize.js';
import { imageUrl, imageSrcset } from './urls.js';
import { buildPoints, lineToY, yToLine } from './scroll-math.js';

/* global ACE_VERSION */
const INPUT_MS = 500; // A scroll this soon after input is a user scroll.
const LEADER_MS = 300;
const DEAD_BAND = 0.05;

const content = document.getElementById('content');
const state = {
  latestRev: -Infinity,
  viewId: null,
  totalLines: 0,
  line: null, // The shared position: the last line from the editor or the user.
  lastSentLine: null,
  target: null, // {y, at} of the last programmatic scroll.
  lastInputAt: -Infinity,
  geometry: '', // The layout at the last scroll that we examined.
  userScrollAt: -Infinity,
  deferTimer: null,
  deferred: false, // An editor line waits for the end of the user scroll.
  points: null,
  pointsHeight: 0,
};

function post(message) {
  window.webkit?.messageHandlers?.ace?.postMessage(message);
}

// ---- Anchor table ------------------------------------------------------------

function measureCode(pre, rect) {
  const code = pre.querySelector('code');
  if (!code) return undefined;
  const text = code.textContent.replace(/\n$/, '');
  const lineCount = text ? text.split('\n').length : 0;
  if (!lineCount) return undefined;
  const style = getComputedStyle(pre);
  const padTop = parseFloat(style.paddingTop) || 0;
  const borderTop = parseFloat(style.borderTopWidth) || 0;
  const height = pre.clientHeight - padTop - (parseFloat(style.paddingBottom) || 0);
  return {
    firstLine: Number(pre.dataset.codeLine),
    lineCount,
    contentTop: rect.top + window.scrollY + borderTop + padTop,
    lineHeight: height / lineCount,
  };
}

function anchorTable() {
  const anchors = [];
  const byElement = new Map();
  for (const el of content.querySelectorAll('[data-source-line]')) {
    if (!el.getClientRects().length) continue; // Hidden, for example in a closed <details>.
    const rect = el.getBoundingClientRect();
    const anchor = {
      start: Number(el.dataset.sourceLine),
      end: Number(el.dataset.sourceLineEnd),
      top: rect.top + window.scrollY,
      bottom: rect.bottom + window.scrollY,
    };
    if (!Number.isFinite(anchor.start) || !Number.isFinite(anchor.end)) continue;
    if (el.tagName === 'PRE' && el.dataset.codeLine !== undefined) anchor.code = measureCode(el, rect);
    // An HTML block element can contain later Markdown blocks. Its own lines
    // then map only to the space above them.
    for (let p = el.parentElement; p && p !== content; p = p.parentElement) {
      const outer = byElement.get(p);
      if (outer && anchor.start >= outer.end) outer.bottom = Math.min(outer.bottom, anchor.top);
    }
    byElement.set(el, anchor);
    anchors.push(anchor);
  }
  return anchors;
}

function points() {
  const height = document.documentElement.scrollHeight;
  if (!state.points || state.pointsHeight !== height) {
    state.points = buildPoints(anchorTable());
    state.pointsHeight = height;
  }
  return state.points;
}

const bounds = () => ({
  maxScroll: Math.max(0, document.documentElement.scrollHeight - window.innerHeight),
  totalLines: state.totalLines,
});

// ---- Scroll synchronization --------------------------------------------------

const previewIsLeader = () => performance.now() - state.userScrollAt < LEADER_MS;

const geometry = () => `${document.documentElement.scrollHeight} ${window.innerWidth} ${window.innerHeight}`;

function applyLine() {
  state.deferred = false;
  if (state.line === null) return;
  const y = lineToY(points(), state.line, bounds());
  window.scrollTo(window.scrollX, y);
  // Read back: the browser rounds and limits the position.
  state.target = { y: window.scrollY, at: performance.now() };
  state.geometry = geometry();
}

function scrollToLine(line) {
  if (!Number.isFinite(line)) return;
  state.line = line;
  state.lastSentLine = line;
  clearTimeout(state.deferTimer);
  // While the user scrolls the preview, wait. A new user scroll cancels this.
  const wait = state.userScrollAt + LEADER_MS - performance.now();
  state.deferred = wait > 0;
  if (wait > 0) state.deferTimer = setTimeout(applyLine, wait);
  else applyLine();
}

let sendPending = false;

function sendScroll() {
  if (!sendPending) return;
  sendPending = false;
  if (state.viewId === null) return;
  const line = yToLine(points(), window.scrollY, bounds());
  // Do not overwrite a newer editor line that waits.
  if (!state.deferred) state.line = line;
  if (state.lastSentLine !== null && Math.abs(line - state.lastSentLine) < DEAD_BAND) return;
  state.lastSentLine = line;
  post({ type: 'scroll', viewId: state.viewId, line });
}

function onInput() {
  state.lastInputAt = performance.now();
}

function onScroll() {
  const now = performance.now();
  const t = state.target;
  // Our own scroll: at the programmatic target, and no input since then. There
  // is no time limit, because a hidden window delivers events late.
  if (t && state.lastInputAt <= t.at && Math.abs(window.scrollY - t.y) < 2) return;
  const current = geometry();
  const layoutChanged = current !== state.geometry;
  state.geometry = current;
  // The browser also scrolls (it limits the position when the layout changes).
  // Without recent input, such a scroll is not from the user. A scroll with an
  // unchanged layout is from the user: a scroll bar drag gives no input event.
  if (layoutChanged && now - state.lastInputAt > INPUT_MS) {
    if (!previewIsLeader()) applyLine();
    return;
  }
  state.target = null;
  state.userScrollAt = now;
  clearTimeout(state.deferTimer);
  state.deferred = false;
  if (sendPending) return;
  sendPending = true;
  // Not more than one message for each frame. The timer covers a window that
  // does not produce frames.
  requestAnimationFrame(sendScroll);
  setTimeout(sendScroll, 100);
}

function onLayoutChange() {
  state.points = null;
  if (previewIsLeader()) state.geometry = geometry();
  else applyLine();
}

// ---- Images ------------------------------------------------------------------

const blockedUrls = new Set();

function rewriteImages(root, baseDir, repoRoot) {
  for (const el of root.querySelectorAll('img[src], source[src], video[src], audio[src], video[poster]')) {
    for (const name of ['src', 'poster']) {
      if (!el.hasAttribute(name)) continue;
      const original = el.getAttribute(name);
      const url = imageUrl(original, baseDir, repoRoot);
      if (url === original) continue;
      el.setAttribute(`data-original-${name}`, original);
      if (url) el.setAttribute(name, url);
      else el.removeAttribute(name);
    }
  }
  for (const el of root.querySelectorAll('img[srcset], source[srcset]')) {
    const value = imageSrcset(el.getAttribute('srcset'), baseDir, repoRoot);
    if (value) el.setAttribute('srcset', value);
    else el.removeAttribute('srcset');
  }
}

// ADR-010: the CSP blocks remote images. The page shows the alt text instead.
function onViolation(event) {
  if (event.effectiveDirective !== 'img-src' || !/^https?:/i.test(event.blockedURI)) return;
  blockedUrls.add(event.blockedURI);
  for (const img of content.querySelectorAll('img')) {
    const url = img.currentSrc || img.src;
    if (!blockedUrls.has(url)) continue;
    const span = document.createElement('span');
    span.className = 'ace-blocked-image';
    span.textContent = img.getAttribute('alt') || 'Image blocked';
    span.title = url;
    img.replaceWith(span);
  }
}

// ---- Mermaid -----------------------------------------------------------------

const mermaid = window.mermaid;
let mermaidCache = new Map(); // source -> {id, svg} or {error}
let mermaidCounter = 0;

async function renderMermaid(source, cache) {
  let entry = cache.get(source) || mermaidCache.get(source);
  if (!entry) {
    const id = `acemmd${++mermaidCounter}z`;
    try {
      const { svg } = await mermaid.render(id, source);
      entry = { id, svg };
    } catch (error) {
      entry = { error: String(error?.message || error) };
    }
  }
  cache.set(source, entry);
  if (entry.error !== undefined) return entry;
  // Each copy needs its own IDs.
  return { svg: entry.svg.replaceAll(entry.id, `acemmd${++mermaidCounter}z`) };
}

function showDiagram(block, result, source) {
  if (result.error === undefined) {
    block.innerHTML = result.svg; // Mermaid sanitizes its output in "strict" mode.
    return;
  }
  const message = document.createElement('p');
  message.className = 'mermaid-error';
  message.textContent = `Unable to render the diagram: ${result.error}`;
  const pre = document.createElement('pre');
  pre.textContent = source;
  block.replaceChildren(message, pre);
}

// ---- Render ------------------------------------------------------------------

async function render({ rev, viewId, text, baseDir, repoRoot, line }) {
  if (rev <= state.latestRev) return;
  state.latestRev = rev;
  const started = performance.now();
  try {
    const body = sanitize(renderHtml(text));
    rewriteImages(body, baseDir, repoRoot);

    const cache = new Map();
    for (const block of body.querySelectorAll('div.mermaid-block')) {
      const source = block.textContent;
      const result = await renderMermaid(source, cache);
      if (rev < state.latestRev) return; // A newer render arrived (ADR-003).
      showDiagram(block, result, source);
    }
    mermaidCache = cache;

    const sameView = viewId === state.viewId;
    const open = sameView ? [...content.querySelectorAll('details')].map((d) => d.open) : [];
    state.viewId = viewId;
    state.totalLines = String(text).split('\n').length;
    content.replaceChildren(...[...body.childNodes].map((node) => document.adoptNode(node)));
    content.querySelectorAll('details').forEach((d, i) => {
      if (open[i] !== undefined) d.open = open[i];
    });
    state.points = null;

    if (!sameView) {
      // A new document: forget the position of the previous one.
      state.userScrollAt = -Infinity;
      state.lastSentLine = null;
      state.line = Number.isFinite(line) ? line : 0;
      state.lastSentLine = state.line;
    } else if (Number.isFinite(line)) {
      state.line = line;
      state.lastSentLine = line;
    }
    clearTimeout(state.deferTimer);
    applyLine();
    post({ type: 'rendered', rev, viewId, ms: Math.round(performance.now() - started) });
  } catch (error) {
    post({ type: 'error', message: `render ${rev}: ${error?.stack || error}` });
    // Release the "in flight" slot of the package (ADR-003). The page keeps
    // the previous content.
    if (rev === state.latestRev) {
      post({ type: 'rendered', rev, viewId, ms: Math.round(performance.now() - started), error: true });
    }
  }
}

// ---- Links (REQ-52, ADR-009) -------------------------------------------------

function scrollToFragment(fragment) {
  let name = fragment;
  try {
    name = decodeURIComponent(fragment);
  } catch {
    /* keep the raw value */
  }
  // A user scroll: the scroll event must send the position.
  onInput();
  state.target = null;
  if (!name) return window.scrollTo(window.scrollX, 0);
  const find = (id) => document.getElementById(id) || content.querySelector(`a[name="${CSS.escape(id)}"]`);
  const element =
    find(`user-content-${name}`) || find(name) || find(`user-content-${name.toLowerCase()}`);
  if (element && content.contains(element)) element.scrollIntoView();
}

function onClick(event) {
  const link = event.target.closest?.('a, area');
  if (!link) return;
  event.preventDefault();
  const href = link.getAttribute('href') ?? link.getAttribute('xlink:href');
  if (href === null) return;
  if (href.startsWith('#')) scrollToFragment(href.slice(1));
  else post({ type: 'link', viewId: state.viewId, href });
}

// ---- Setup -------------------------------------------------------------------

history.scrollRestoration = 'manual';
window.addEventListener('scroll', onScroll, { passive: true });
for (const type of ['wheel', 'keydown', 'pointerdown', 'touchstart']) {
  window.addEventListener(type, onInput, { capture: true, passive: true });
}
window.addEventListener('resize', onLayoutChange);
document.addEventListener('click', onClick);
document.addEventListener('auxclick', onClick);
document.addEventListener('securitypolicyviolation', onViolation);
content.addEventListener('load', onLayoutChange, true); // Images.
new ResizeObserver(onLayoutChange).observe(content);
window.addEventListener('error', (e) => post({ type: 'error', message: String(e.message) }));
window.addEventListener('unhandledrejection', (e) => post({ type: 'error', message: String(e.reason) }));

mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'default', suppressErrorRendering: true });

window.AceRenderer = Object.freeze({ render, scrollToLine, version: ACE_VERSION });
post({ type: 'pageReady', version: ACE_VERSION });
