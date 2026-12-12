// Runs in the page (body of an async function). Arguments: fixtures, baseDir, blocked.
const results = [];
const check = (name, ok, detail = '') => results.push({ name, ok: !!ok, detail: String(detail) });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const native = (cmd, extra = {}) => window.webkit.messageHandlers.test.postMessage({ cmd, ...extra });
const messages = async (type) => (await native('messages')).filter((m) => m.type === type);
const content = document.getElementById('content');
const R = window.AceRenderer;
const $ = (s) => content.querySelector(s);
const $$ = (s) => [...content.querySelectorAll(s)];
const violations = [];
// Script violations of the whole run. This list is never cleared.
const scriptViolations = [];
document.addEventListener('securitypolicyviolation', (e) => {
  const entry = `${e.effectiveDirective} ${e.blockedURI}`;
  violations.push(entry);
  if (e.effectiveDirective.startsWith('script-src')) scriptViolations.push(entry);
});
// "eval" is expected: the probe below causes it.
const checkScripts = () => {
  const other = scriptViolations.filter((v) => !v.endsWith(' eval'));
  check('no script violation except the eval probe', other.length === 0, other.join('; '));
};

let rev = 0;
const render = (name, extra = {}) =>
  R.render({ rev: ++rev, viewId: 1, text: fixtures[name] ?? name, baseDir, line: null, ...extra });
const imagesDone = () =>
  Promise.all($$('img').map((img) => img.complete || new Promise((r) => {
    img.addEventListener('load', r);
    img.addEventListener('error', r);
    setTimeout(r, 4000);
  })));

check('page loads, API and pageReady', R && typeof R.render === 'function' && (await messages('pageReady')).length === 1, R?.version);
// Test probe: eval must be blocked. It causes a "script-src eval" violation on purpose.
let evalBlocked = false;
try { new Function('return 1')(); } catch (e) { evalBlocked = true; }
results.push({ name: 'info: page context (eval probe: one "script-src eval" violation is expected)', ok: true, detail: `visibility=${document.visibilityState} eval-from-native-blocked=${evalBlocked}` });

if (blocked) {
  await render('images');
  await imagesDone();
  await sleep(300);
  // Render two times: WebKit can report one blocked URL more than one time.
  await render('images', { viewId: 2 });
  await imagesDone();
  await sleep(300);
  const placeholders = $$('.ace-blocked-image').map((e) => e.textContent);
  check('REQ-73 remote images become placeholders with alt text', placeholders.join() === 'remote,remote http', placeholders.join());
  check('REQ-73 local images still load', $$('img').filter((i) => i.naturalWidth > 0).length >= 6);
  const blockedImages = [...new Set(violations.filter((v) => v.startsWith('img-src http')))].sort();
  check('REQ-73 the CSP blocked both remote images',
    blockedImages.join() === 'img-src http://example.com/b.png,img-src https://example.com/a.png', violations.join('; '));
  checkScripts();
  return results;
}

// ---- Images (REQ-15) ----
await render('images');
await imagesDone();
const local = $$('img').filter((i) => i.src.startsWith('ace-file:'));
const good = local.filter((i) => i.alt !== 'a missing image');
check('REQ-15 local images load through ace-file', good.length === 7 && good.every((i) => i.naturalWidth > 0),
  good.map((i) => `${i.alt}:${i.naturalWidth}`).join(' '));
check('REQ-15 a space is encoded one time', local.some((i) => i.src.includes('with%20space.png')) && !local.some((i) => i.src.includes('%2520')));
await render('images', { viewId: 2, baseDir: null });
check('unsaved buffer: no relative images', $$('img[src^="ace-"]').length === 0 && !$$('img').some((i) => i.getAttribute('src')?.endsWith('.png') && !/^https?:/.test(i.getAttribute('src'))));

// ---- Sanitization (REQ-20) ----
violations.length = 0;
await render('unsafe');
await imagesDone();
await sleep(200);
check('REQ-20 no script ran', window.__pwned === undefined);
const banned = $$('script,style,iframe,form,button,textarea,object,embed,meta,base,link,svg');
check('REQ-20 unsafe elements are removed', banned.length === 0, banned.map((e) => e.tagName).join());
const attrs = $$('*').flatMap((e) => [...e.attributes].map((a) => [e.tagName, a.name, a.value]));
check('REQ-20 no event handlers, style attributes or javascript: URLs',
  !attrs.some(([, n, v]) => n.startsWith('on') || n === 'style' || (n === 'href' && /^\s*javascript:/i.test(v))),
  attrs.filter(([, n]) => n.startsWith('on') || n === 'style').join(' '));
check('REQ-20 text inputs are removed', $$('input').every((i) => i.type === 'checkbox' && i.disabled), $$('input').length);
check('REQ-20 ids and names are prefixed (no clobbering)',
  document.getElementById('content') === content && window.AceRenderer === R && typeof document.getElementById === 'function' &&
  $$('[id],[name]').every((e) => (e.id || e.getAttribute('name')).startsWith('user-content-')));
check('REQ-20 the rest of the document is visible', content.textContent.includes('after all of this is visible'));
check('REQ-20 no CSP violation is necessary for the sanitized page', violations.length === 0, violations.join('; '));

// ---- Markdown features in the DOM ----
await render('gfm');
check('REQ-11 table alignment is kept', getComputedStyle($('td[align="right"]')).textAlign.endsWith('right') && getComputedStyle($('th[align="center"]')).textAlign.endsWith('center'));
check('REQ-11 task list checkboxes', $$('input[type=checkbox]:disabled').length === 4);
await render('alerts');
const note = $('.markdown-alert-note');
check('REQ-12 alert has the GitHub CSS and icon', getComputedStyle(note).borderLeftStyle === 'solid' && note.querySelector('svg.octicon path') && note.querySelector('svg').getBoundingClientRect().width === 16);
await render('code');
check('REQ-10 GitHub CSS is applied', getComputedStyle(content).fontSize === '16px' && getComputedStyle($('pre')).backgroundColor === 'rgb(246, 248, 250)', getComputedStyle($('pre')).backgroundColor);
check('REQ-16 highlight theme is applied', getComputedStyle($('.hljs-keyword')).color === 'rgb(215, 58, 73)', getComputedStyle($('.hljs-keyword')).color);
await native('snapshot', { name: 'code' });

// ---- Mermaid under the CSP (REQ-17, R-02) ----
violations.length = 0;
await render('mermaid');
await sleep(300);
const svgs = $$('.mermaid-block > svg');
check('REQ-17 three diagrams render', svgs.length === 3 && svgs.every((s) => s.getBoundingClientRect().height > 50),
  svgs.map((s) => Math.round(s.getBoundingClientRect().height)).join());
check('REQ-17 a syntax error shows a message and the source', $$('.mermaid-error').length === 1 && $('.mermaid-error + pre').textContent.includes('not a diagram'));
check('R-02 no CSP violation from Mermaid', violations.length === 0, violations.slice(0, 3).join('; '));
check('Mermaid leaves no temporary elements', [...document.body.children].every((e) => e === content || e.tagName === 'SCRIPT' || e.classList.contains('mermaidTooltip')),
  [...document.body.children].map((e) => e.tagName + '#' + e.id).join());
await native('snapshot', { name: 'mermaid' });
let t = performance.now();
await render('mermaid');
const cached = performance.now() - t;
const ids = $$('.mermaid-block > svg').map((s) => s.id);
check('Mermaid cache: a second render is fast and IDs are unique', cached < 200 && new Set(ids).size === 3, `${Math.round(cached)} ms`);
await render('```mermaid\nflowchart LR\n A-->B\n```\n\n```mermaid\nflowchart LR\n A-->B\n```');
check('two equal diagrams get different IDs', new Set($$('.mermaid-block > svg').map((s) => s.id)).size === 2);
const evil = '```mermaid\nflowchart LR\n A["<img src=x onerror=window.__pwned=1>"]-->B\n click A href "javascript:window.__pwned=2"\n```';
await render(evil);
await sleep(200);
$$('.mermaid-block a').forEach((a) => a.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })));
check('REQ-20 a hostile diagram runs no code', window.__pwned === undefined && !$('.mermaid-block [onerror]'));

// ---- Stale renders (ADR-003) ----
const before = (await messages('rendered')).length;
const slow = render('```mermaid\nsequenceDiagram\n X->>Y: slow\n```');
const fast = render('# newest');
await Promise.all([slow, fast]);
const after = (await messages('rendered')).slice(before);
check('a stale render is discarded', content.textContent.trim() === 'newest' && after.length === 1 && after[0].rev === rev, JSON.stringify(after));
await R.render({ rev: 1, viewId: 1, text: '# old', baseDir, line: null });
check('an old rev is ignored', content.textContent.trim() === 'newest');

// ---- Links (REQ-52, ADR-009) ----
await render('headings', { viewId: 3 });
check('REQ-18 heading ids in the DOM', ['user-content-images', 'user-content-content', 'user-content-title', 'user-content-duplicate-1'].every((i) => document.getElementById(i)));
await native('resize', { width: 800, height: 200 });
await sleep(300);
let scrolls = (await messages('scroll')).length;
const click = (href) => content.querySelector(`a[href="${href}"]`).click();
window.scrollTo(0, document.documentElement.scrollHeight);
await sleep(500);
click('#title');
await sleep(400);
const titleTop = document.getElementById('user-content-title').getBoundingClientRect().top;
check('REQ-52 a fragment link scrolls to the heading', Math.abs(titleTop) < 2, titleTop);
click(encodeURI('#größe-und-überblick'));
await sleep(400);
const unicodeTop = document.getElementById('user-content-größe-und-überblick').getBoundingClientRect().top;
check('REQ-52 a Unicode fragment link', Math.abs(unicodeTop) < 2, unicodeTop);
check('a fragment click sends scroll', (await messages('scroll')).length > scrolls);
await render('links', { viewId: 4 });
const sentBefore = (await messages('link')).length;
for (const a of $$('a')) a.click();
await sleep(200);
const sent = (await messages('link')).slice(sentBefore).map((m) => `${m.viewId}:${m.href}`);
check('ADR-009 other links send "link" with the raw href',
  sent.join(' ') === '4:docs/other.md 4:other.md#some-heading 4:https://example.com/ 4:mailto:user@example.com 4:images/blue.png', sent.join(' '));
check('the page did not navigate', location.href === 'ace-app:///index.html', location.href);

// ---- Scroll synchronization (ADR-004) ----
await native('resize', { width: 800, height: 400 });
const para = (i) => `Paragraph ${i} with some text.\n\n`;
const code = '```\n' + Array.from({ length: 30 }, (_, i) => `code ${i}`).join('\n') + '\n```\n\n';
const doc = '# Top\n\n' + Array.from({ length: 20 }, (_, i) => para(i)).join('') + code +
  '```mermaid\nflowchart TD\n A-->B-->C\n```\n\n' + Array.from({ length: 30 }, (_, i) => para(i + 20)).join('');
const lines = doc.split('\n');
const codeStart = lines.indexOf('```'); // line of the fence
await render(doc, { viewId: 5, line: 0 });
await sleep(500);
const pre = $('pre[data-code-line]');
const lh = (pre.clientHeight - 32) / 30;
scrolls = (await messages('scroll')).length;
R.scrollToLine(codeStart + 1 + 10);
const codeY = pre.getBoundingClientRect().top + 16 + 10 * lh;
check('editor to preview: a code line is at the top', Math.abs(codeY) < 1.5, codeY);
R.scrollToLine(2);
const p0 = $$('p')[0].getBoundingClientRect().top;
check('editor to preview: a paragraph is at the top', Math.abs(p0) < 1.5, p0);
R.scrollToLine(lines.length);
check('editor at the bottom gives the preview bottom', Math.abs(window.scrollY + innerHeight - document.documentElement.scrollHeight) <= 1);
R.scrollToLine(0);
check('line 0 gives the top', window.scrollY === 0);
for (let l = 0; l < 80; l += 3) R.scrollToLine(l);
await sleep(500);
check('programmatic scrolls send no scroll event', (await messages('scroll')).length === scrolls, (await messages('scroll')).length - scrolls);

window.scrollTo(0, window.scrollY + pre.getBoundingClientRect().top + 16 + 5 * lh); // as the user
await sleep(400);
let last = (await messages('scroll')).at(-1);
check('preview to editor: user scroll sends the line', last && last.viewId === 5 && Math.abs(last.line - (codeStart + 6)) < 0.1, `${last?.line} want ${codeStart + 6}`);

const count = (await messages('scroll')).length;
await render(doc.replace('# Top', '# Top\n\nNew paragraph above.'), { viewId: 5 });
await sleep(500);
// Two lines were added above: the same line number is now code line 3.
const moved = $('pre[data-code-line]').getBoundingClientRect().top + 16 + 3 * lh;
check('after an edit the preview keeps its editor line', Math.abs(moved) < 2 && (await messages('scroll')).length === count, moved);

// Leader rule: an editor position that arrives during a user scroll is applied later.
window.scrollTo(0, 300);
await sleep(50);
R.scrollToLine(0);
const during = window.scrollY;
await sleep(500);
check('leader rule: applied after 300 ms, not at once', during === 300 && window.scrollY === 0, `${during} -> ${window.scrollY}`);

R.scrollToLine(codeStart + 2 + 11); // The edited document: two more lines.
await sleep(100);
await native('resize', { width: 500, height: 400 });
await sleep(600);
const pre2 = $('pre[data-code-line]');
const resized = pre2.getBoundingClientRect().top + 16 + 10 * ((pre2.clientHeight - 32) / 30);
check('after a window resize the line stays at the top', Math.abs(resized) < 2, resized);

await render('html', { viewId: 6 });
$('details').open = true;
await render('html', { viewId: 6 });
check('an open <details> stays open after an edit', $('details').open);
await render('front-matter', { viewId: 7 });
await native('snapshot', { name: 'front-matter' });
await render('alerts', { viewId: 8 });
await native('resize', { width: 800, height: 900 });
await sleep(300);
await native('snapshot', { name: 'alerts' });
const section = (i) => `## Section ${i}\n\nSome *text* with a [link](x.md) and \`code\`.\n\n- one\n- two\n\n\`\`\`js\nconst x = ${i};\n\`\`\`\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n`;
const big = Array.from({ length: 1400 }, (_, i) => section(i)).join('');
let started = performance.now();
await render(big, { viewId: 9, line: 0 });
const renderMs = Math.round(performance.now() - started);
started = performance.now();
R.scrollToLine(12000);
const tableMs = Math.round(performance.now() - started);
started = performance.now();
for (let l = 0; l < 20000; l += 200) R.scrollToLine(l);
const scrollMs = (performance.now() - started) / 100;
check('large document: render, first anchor table, scroll', renderMs < 5000 && tableMs < 1000 && scrollMs < 16,
  `${Math.round(big.length / 1024)} KB: render ${renderMs} ms, first scroll ${tableMs} ms, next scrolls ${scrollMs.toFixed(1)} ms each`);
// ---- Review findings on PR #2 ----
const settle = () => sleep(400);
const scrollCount = async () => (await messages('scroll')).length;
const layout = () => void document.documentElement.scrollHeight;
const paragraphs = Array.from({ length: 60 }, (_, i) => `Paragraph ${i}.`).join('\n\n');
const paragraphLines = paragraphs.split('\n').length;
const dropLast = () => $$('p').slice(-5).forEach((p) => p.remove());
await native('resize', { width: 800, height: 400 });
await settle();

// A scroll that the browser makes (no input, the layout changed) is not a user scroll.
await render(paragraphs, { viewId: 20, line: paragraphLines - 6 });
await settle();
let n = await scrollCount();
dropLast();
layout();
window.dispatchEvent(new Event('scroll'));
await settle();
check('a browser-made scroll sends no scroll (content shrinks)', (await scrollCount()) === n, (await scrollCount()) - n);

await render(paragraphs, { viewId: 21, line: paragraphLines - 6 });
await settle();
n = await scrollCount();
await native('resize', { width: 800, height: 600 });
await settle();
check('a window resize at the bottom sends no scroll and stays at the bottom',
  (await scrollCount()) === n && Math.abs(window.scrollY + innerHeight - document.documentElement.scrollHeight) <= 1,
  (await scrollCount()) - n);

// With recent input, a scroll during a layout change is a user scroll.
await render(paragraphs, { viewId: 22, line: 0 });
await settle();
n = await scrollCount();
window.dispatchEvent(new WheelEvent('wheel', { deltaY: 100 }));
dropLast();
window.scrollTo(0, 500);
await settle();
check('wheel input: the scroll is sent, also if the layout changed', (await scrollCount()) === n + 1, (await scrollCount()) - n);

// A late copy of a programmatic scroll event is ignored, without a time limit.
await sleep(400);
R.scrollToLine(40);
await sleep(700);
n = await scrollCount();
window.dispatchEvent(new Event('scroll'));
await settle();
check('a late echo of a programmatic scroll is ignored', (await scrollCount()) === n, (await scrollCount()) - n);

// A failed render releases the package's "in flight" slot.
const renderedBefore = (await messages('rendered')).length;
const errorsBefore = (await messages('error')).length;
const failedRev = ++rev;
await R.render({ rev: failedRev, viewId: 23, baseDir, line: null, text: { toString() { throw new Error('test failure'); } } });
const failed = (await messages('rendered')).slice(renderedBefore);
check('a failed render sends error and rendered with error: true',
  failed.length === 1 && failed[0].rev === failedRev && failed[0].viewId === 23 && failed[0].error === true &&
    (await messages('error')).length === errorsBefore + 1, JSON.stringify(failed));

// A document cannot keep an SVG with the class of the alert icons.
await render('<svg class="octicon"><image href="https://example.com/x.png"/><circle r="5"/></svg>\n\n> [!TIP]\n> text', { viewId: 24 });
check('REQ-20 a user <svg class="octicon"> is removed; the alert icon stays',
  $$('svg').length === 1 && $('.markdown-alert-title > svg.octicon path') && !$('svg image, svg circle'), $$('svg').length);

// A path that starts with "/" is relative to the repository root, as for links.
await render('![root](/images/blue.png)', { viewId: 25, baseDir: `${baseDir}/sub`, repoRoot: baseDir });
await imagesDone();
check('an absolute image path uses the repository root', $('img').naturalWidth === 120, $('img').src);

check('no unexpected renderer error messages', (await messages('error')).length === errorsBefore + 1,
  JSON.stringify(await messages('error')));
checkScripts();
return results;
