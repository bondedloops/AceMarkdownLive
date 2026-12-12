// Markdown to HTML. No DOM dependency (ADR-011 "Testable core").
import MarkdownIt from 'markdown-it';
import footnote from 'markdown-it-footnote';
import taskLists from 'markdown-it-task-lists';
import { bare as emoji } from 'markdown-it-emoji';
import { nameToEmoji } from 'gemoji';
import GithubSlugger from 'github-slugger';
import hljs from 'highlight.js';
import { parse as parseYaml } from 'yaml';

const escapeHtml = (s) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const lineAttrs = (map) => (map ? ` data-source-line="${map[0]}" data-source-line-end="${map[1]}"` : '');

// ---- Front matter (REQ-14) --------------------------------------------------

function frontMatterRule(state, startLine, endLine, silent) {
  if (startLine !== 0 || state.blkIndent !== 0 || state.level !== 0) return false;
  const line = (n) => state.src.slice(state.bMarks[n] + state.tShift[n], state.eMarks[n]).trimEnd();
  if (state.tShift[0] !== 0 || line(0) !== '---') return false;
  let close = 1;
  while (close < endLine && !(state.tShift[close] === 0 && (line(close) === '---' || line(close) === '...'))) close++;
  if (close >= endLine) return false;
  if (silent) return true;
  const token = state.push('front_matter', '', 0);
  token.content = state.src.slice(state.bMarks[1], state.bMarks[close]);
  token.map = [0, close + 1];
  state.line = close + 1;
  return true;
}

const MAX_YAML_DEPTH = 8;

function yamlTable(entries, attrs, depth) {
  const head = entries.map(([k]) => `<th>${escapeHtml(String(k))}</th>`).join('');
  const body = entries.map(([, v]) => `<td><div>${yamlValue(v, depth)}</div></td>`).join('');
  return `<table${attrs}>\n<thead>\n<tr>${head}</tr>\n</thead>\n<tbody>\n<tr>${body}</tr>\n</tbody>\n</table>\n`;
}

function yamlValue(value, depth) {
  if (value === null || value === undefined) return '';
  if (typeof value !== 'object') return escapeHtml(String(value));
  if (depth >= MAX_YAML_DEPTH) return '…';
  if (value instanceof Date) return escapeHtml(value.toISOString());
  if (Array.isArray(value)) {
    if (value.length === 0) return '';
    const cells = value.map((v) => `<td><div>${yamlValue(v, depth + 1)}</div></td>`).join('');
    return `<table>\n<tbody>\n<tr>${cells}</tr>\n</tbody>\n</table>`;
  }
  const entries = Object.entries(value);
  return entries.length ? yamlTable(entries, '', depth + 1) : '';
}

function renderFrontMatter(token) {
  const attrs = lineAttrs(token.map);
  let data;
  try {
    data = parseYaml(token.content);
  } catch {
    data = undefined;
  }
  if (data && typeof data === 'object' && !Array.isArray(data) && Object.keys(data).length) {
    return yamlTable(Object.entries(data), attrs, 0);
  }
  if (!token.content.trim()) return '';
  // Invalid YAML, or not a mapping: show the source.
  return codeBlock(token.content, 'yaml', attrs, token.map[0] + 1);
}

// ---- Code blocks (REQ-16, REQ-17) -------------------------------------------

function codeBlock(content, lang, attrs, firstCodeLine) {
  let body;
  let cls = '';
  if (lang && hljs.getLanguage(lang)) {
    body = hljs.highlight(content, { language: lang, ignoreIllegals: true }).value;
    cls = ` class="hljs language-${escapeHtml(lang)}"`;
  } else {
    body = escapeHtml(content);
    if (lang) cls = ` class="language-${escapeHtml(lang)}"`;
  }
  return `<pre${attrs} data-code-line="${firstCodeLine}"><code${cls}>${body}</code></pre>\n`;
}

function renderFence(tokens, idx) {
  const token = tokens[idx];
  const lang = token.info.trim().split(/[\s{,]+/)[0] || '';
  if (lang.toLowerCase() === 'mermaid') {
    return `<div class="mermaid-block"${lineAttrs(token.map)}><pre class="mermaid-source">${escapeHtml(token.content)}</pre></div>\n`;
  }
  return codeBlock(token.content, lang, lineAttrs(token.map), token.map ? token.map[0] + 1 : 0);
}

function renderIndentedCode(tokens, idx) {
  const token = tokens[idx];
  return codeBlock(token.content, '', lineAttrs(token.map), token.map ? token.map[0] : 0);
}

// ---- Raw HTML ----------------------------------------------------------------

// GFM "disallowed raw HTML" extension. It also stops an unclosed tag from
// swallowing the rest of the document.
const TAGFILTER = /<(?=\/?(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)(?:[\s/>]|$))/gi;

// The document cannot set the attributes that scroll sync reads.
const filterRawHtml = (html) =>
  html.replace(TAGFILTER, '&lt;').replace(/\bdata-(source-line|source-line-end|code-line)(?=[\s=/>])/gi, 'data-user-$1');

function renderHtmlBlock(tokens, idx) {
  const token = tokens[idx];
  // Put the line attributes on the first element of the block. A wrapper would
  // break HTML that spans several blocks (for example <details>).
  return filterRawHtml(token.content).replace(
    /^((?:\s*<!--[\s\S]*?-->)*\s*<[a-zA-Z][a-zA-Z0-9-]*)(?=[\s/>])/,
    (m) => m + lineAttrs(token.map),
  );
}

// ---- Core rules --------------------------------------------------------------

// Titles and icons of GitHub alerts. The paths are from Octicons (MIT, GitHub).
const ALERTS = {
  note: ['Note', 'octicon-info', '<path d="M0 8a8 8 0 1 1 16 0A8 8 0 0 1 0 8Zm8-6.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM6.5 7.75A.75.75 0 0 1 7.25 7h1a.75.75 0 0 1 .75.75v2.75h.25a.75.75 0 0 1 0 1.5h-2a.75.75 0 0 1 0-1.5h.25v-2h-.25a.75.75 0 0 1-.75-.75ZM8 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"></path>'],
  tip: ['Tip', 'octicon-light-bulb', '<path d="M8 1.5c-2.363 0-4 1.69-4 3.75 0 .984.424 1.625.984 2.304l.214.253c.223.264.47.556.673.848.284.411.537.896.621 1.49a.75.75 0 0 1-1.484.211c-.04-.282-.163-.547-.37-.847a8.456 8.456 0 0 0-.542-.68c-.084-.1-.173-.205-.268-.32C3.201 7.75 2.5 6.766 2.5 5.25 2.5 2.31 4.863 0 8 0s5.5 2.31 5.5 5.25c0 1.516-.701 2.5-1.328 3.259-.095.115-.184.22-.268.319-.207.245-.383.453-.541.681-.208.3-.33.565-.37.847a.751.751 0 0 1-1.485-.212c.084-.593.337-1.078.621-1.489.203-.292.45-.584.673-.848.075-.088.147-.173.213-.253.561-.679.985-1.32.985-2.304 0-2.06-1.637-3.75-4-3.75ZM5.75 12h4.5a.75.75 0 0 1 0 1.5h-4.5a.75.75 0 0 1 0-1.5ZM6 15.25a.75.75 0 0 1 .75-.75h2.5a.75.75 0 0 1 0 1.5h-2.5a.75.75 0 0 1-.75-.75Z"></path>'],
  important: ['Important', 'octicon-report', '<path d="M0 1.75C0 .784.784 0 1.75 0h12.5C15.216 0 16 .784 16 1.75v9.5A1.75 1.75 0 0 1 14.25 13H8.06l-2.573 2.573A1.458 1.458 0 0 1 3 14.543V13H1.75A1.75 1.75 0 0 1 0 11.25Zm1.75-.25a.25.25 0 0 0-.25.25v9.5c0 .138.112.25.25.25h2a.75.75 0 0 1 .75.75v2.19l2.72-2.72a.749.749 0 0 1 .53-.22h6.5a.25.25 0 0 0 .25-.25v-9.5a.25.25 0 0 0-.25-.25Zm7 2.25v2.5a.75.75 0 0 1-1.5 0v-2.5a.75.75 0 0 1 1.5 0ZM9 9a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"></path>'],
  warning: ['Warning', 'octicon-alert', '<path d="M6.457 1.047c.659-1.234 2.427-1.234 3.086 0l6.082 11.378A1.75 1.75 0 0 1 14.082 15H1.918a1.75 1.75 0 0 1-1.543-2.575Zm1.763.707a.25.25 0 0 0-.44 0L1.698 13.132a.25.25 0 0 0 .22.368h12.164a.25.25 0 0 0 .22-.368Zm.53 3.996v2.5a.75.75 0 0 1-1.5 0v-2.5a.75.75 0 0 1 1.5 0ZM9 11a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"></path>'],
  caution: ['Caution', 'octicon-stop', '<path d="M4.47.22A.749.749 0 0 1 5 0h6c.199 0 .389.079.53.22l4.25 4.25c.141.14.22.331.22.53v6a.749.749 0 0 1-.22.53l-4.25 4.25A.749.749 0 0 1 11 16H5a.749.749 0 0 1-.53-.22L.22 11.53A.749.749 0 0 1 0 11V5c0-.199.079-.389.22-.53Zm.84 1.28L1.5 5.31v5.38l3.81 3.81h5.38l3.81-3.81V5.31L10.69 1.5ZM8 4a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0v-3.5A.75.75 0 0 1 8 4Zm0 8a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"></path>'],
};

// GitHub alerts (REQ-12): a top-level blockquote with `[!TYPE]` alone on the
// first line, followed by content.
function alertRule(state) {
  const tokens = state.tokens;
  for (let i = 0; i < tokens.length; i++) {
    const open = tokens[i];
    if (open.type !== 'blockquote_open' || open.level !== 0) continue;
    const para = tokens[i + 1];
    const inline = tokens[i + 2];
    if (!inline || para.type !== 'paragraph_open' || inline.type !== 'inline') continue;
    const match = inline.content.match(/^\[!(note|tip|important|warning|caution)\][ \t]*(?:\n|$)/i);
    if (!match) continue;
    let end = i + 1;
    while (!(tokens[end].type === 'blockquote_close' && tokens[end].level === 0)) end++;
    const rest = inline.content.slice(match[0].length);
    if (!rest.trim() && end === i + 4) continue; // Marker only: a normal quote.
    open.type = 'alert_open';
    open.tag = 'div';
    open.meta = { type: match[1].toLowerCase() };
    tokens[end].type = 'alert_close';
    tokens[end].tag = 'div';
    if (rest.trim()) {
      inline.content = rest;
      if (para.map) para.map = [para.map[0] + 1, para.map[1]];
    } else {
      tokens.splice(i + 1, 3);
    }
  }
}

/** The icon of an alert type, or ''. The page adds it after sanitization. */
export function alertIcon(type) {
  if (!Object.hasOwn(ALERTS, type)) return '';
  const [, icon, path] = ALERTS[type];
  return `<svg class="octicon ${icon} mr-2" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">${path}</svg>`;
}

function renderAlertOpen(tokens, idx) {
  const token = tokens[idx];
  const { type } = token.meta;
  const [title] = ALERTS[type];
  return `<div class="markdown-alert markdown-alert-${type}"${lineAttrs(token.map)}>\n<p class="markdown-alert-title" data-alert="${type}">${title}</p>\n`;
}

// REQ-18: the same IDs as GitHub, with suffixes for duplicates.
function headingIdRule(state) {
  const slugger = new GithubSlugger();
  const tokens = state.tokens;
  for (let i = 0; i < tokens.length - 1; i++) {
    if (tokens[i].type !== 'heading_open') continue;
    const text = (tokens[i + 1].children || [])
      .map((t) => {
        // GitHub makes the ID before it replaces emoji shortcodes: ":tada:" gives "tada".
        if (t.type === 'emoji') return t.markup;
        if (t.type === 'text' || t.type === 'code_inline') return t.content;
        if (t.type === 'softbreak' || t.type === 'hardbreak') return ' ';
        return '';
      })
      .join('');
    tokens[i].attrSet('id', slugger.slug(text.trim()));
  }
}

function lineAttributeRule(state) {
  for (const token of state.tokens) {
    if (!token.map || token.nesting < 0 || token.type === 'inline') continue;
    token.attrSet('data-source-line', String(token.map[0]));
    token.attrSet('data-source-line-end', String(token.map[1]));
  }
}

// Table alignment: the sanitizer removes `style`, so use `align` as GitHub does.
function tableAlignRule(state) {
  for (const token of state.tokens) {
    if (token.type !== 'th_open' && token.type !== 'td_open') continue;
    const style = token.attrGet('style');
    const m = style && style.match(/text-align:\s*(left|center|right)/);
    if (!m) continue;
    token.attrs = token.attrs.filter(([name]) => name !== 'style');
    token.attrSet('align', m[1]);
  }
}

// A footnote list item has no source map. Take it from its content.
function footnoteLinesRule(state) {
  let open = null;
  for (const token of state.tokens) {
    if (token.type === 'footnote_open') {
      open = token;
      open.map = null;
    } else if (token.type === 'footnote_close') {
      open = null;
    } else if (open && token.map) {
      open.map = open.map
        ? [Math.min(open.map[0], token.map[0]), Math.max(open.map[1], token.map[1])]
        : [...token.map];
    }
  }
}

// ---- Strikethrough with one or two tildes (GFM) ------------------------------

const SINGLE_TILDE = -126; // A separate marker: only equal lengths pair.

function tildeTokenize(state, silent) {
  if (silent || state.src.charCodeAt(state.pos) !== 126) return false;
  const scanned = state.scanDelims(state.pos, true);
  const token = state.push('text', '', 0);
  token.content = '~'.repeat(scanned.length);
  if (scanned.length <= 2) {
    state.delimiters.push({
      marker: scanned.length === 2 ? 126 : SINGLE_TILDE,
      length: 0,
      token: state.tokens.length - 1,
      end: -1,
      open: scanned.can_open,
      close: scanned.can_close,
    });
  }
  state.pos += scanned.length;
  return true;
}

function tildePostProcess(state) {
  const apply = (delimiters) => {
    for (const start of delimiters) {
      if ((start.marker !== 126 && start.marker !== SINGLE_TILDE) || start.end === -1) continue;
      for (const [delim, type, nesting] of [[start, 's_open', 1], [delimiters[start.end], 's_close', -1]]) {
        const token = state.tokens[delim.token];
        token.type = type;
        token.tag = 'del';
        token.nesting = nesting;
        token.markup = token.content;
        token.content = '';
      }
    }
  };
  apply(state.delimiters);
  for (const meta of state.tokens_meta) if (meta && meta.delimiters) apply(meta.delimiters);
}

// ---- Setup -------------------------------------------------------------------

function createMarkdownIt() {
  const md = new MarkdownIt({ html: true, linkify: true, breaks: false, typographer: false });

  // GFM autolinks: scheme URLs, `www.` and email. Not bare domains.
  md.linkify.set({ fuzzyLink: false, fuzzyEmail: true });
  md.linkify.add('www.', {
    validate(text, pos) {
      const m = text.slice(pos).match(/^(?:[a-zA-Z0-9_-]+\.)+[a-zA-Z0-9-]+(?:[/?#:][^\s<]*)?/);
      if (!m) return 0;
      let link = m[0].replace(/[?!.,:*_~'"]+$/, '');
      while (link.endsWith(')') && link.split(')').length > link.split('(').length) link = link.slice(0, -1);
      return link.length;
    },
    normalize(match) {
      match.url = `http://${match.url}`;
    },
  });

  md.inline.ruler.at('strikethrough', tildeTokenize);
  md.inline.ruler2.at('strikethrough', tildePostProcess);
  md.block.ruler.before('table', 'front_matter', frontMatterRule);

  md.use(footnote);
  md.use(taskLists, { enabled: false });
  md.use(emoji, { defs: nameToEmoji, shortcuts: {} });

  md.core.ruler.after('block', 'ace_alerts', alertRule);
  md.core.ruler.push('ace_heading_ids', headingIdRule);
  md.core.ruler.push('ace_table_align', tableAlignRule);
  md.core.ruler.push('ace_footnote_lines', footnoteLinesRule);
  md.core.ruler.push('ace_source_lines', lineAttributeRule);

  const rules = md.renderer.rules;
  rules.front_matter = (tokens, idx) => renderFrontMatter(tokens[idx]);
  rules.fence = renderFence;
  rules.code_block = renderIndentedCode;
  rules.html_block = renderHtmlBlock;
  rules.html_inline = (tokens, idx) => filterRawHtml(tokens[idx].content);
  rules.alert_open = renderAlertOpen;
  rules.alert_close = () => '</div>\n';
  // GitHub footnotes: a section without a separator line.
  rules.footnote_block_open = () => '<section class="footnotes">\n<ol class="footnotes-list">\n';
  rules.footnote_open = (tokens, idx, options, env, self) => {
    const id = self.rules.footnote_anchor_name(tokens, idx, options, env, self);
    return `<li id="fn${id}" class="footnote-item"${lineAttrs(tokens[idx].map)}>`;
  };
  // GitHub shows footnote references as plain numbers.
  rules.footnote_caption = (tokens, idx) => {
    const n = Number(tokens[idx].meta.id + 1);
    return tokens[idx].meta.subId > 0 ? `${n}:${tokens[idx].meta.subId}` : `${n}`;
  };
  return md;
}

let instance;

/** Markdown text to HTML, before sanitization, Mermaid and image URL changes. */
export function renderHtml(text, options = {}) {
  instance ||= createMarkdownIt();
  return instance.render(String(text), { ...options.env });
}
