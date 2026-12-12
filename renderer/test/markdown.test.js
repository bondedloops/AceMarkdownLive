// Behaviour checks. They do not depend on the snapshots.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderHtml } from '../src/markdown.js';
import { fixture } from './helpers.js';

const render = (name) => renderHtml(fixture(name));
const count = (html, re) => (html.match(re) || []).length;
const ids = (html) => [...html.matchAll(/<h[1-6] id="([^"]*)"/g)].map((m) => m[1]);

test('heading IDs are the GitHub IDs', () => {
  assert.deepEqual(ids(render('headings')), [
    'title', 'duplicate', 'duplicate-1', 'duplicate-2', 'duplicate-1-1',
    'größe-und-überblick', '日本語の見出し', 'code-in-heading-with-a-link',
    'punctuation-whats-this-v20', 'rocket-getting-started', '-unicode-emoji',
    'images', 'content', 'setext-heading',
  ]);
});

test('each render starts new duplicate counters', () => {
  assert.deepEqual(ids(renderHtml('# a\n# a')), ['a', 'a-1']);
  assert.deepEqual(ids(renderHtml('# a')), ['a']);
});

test('GFM tables, task lists, strikethrough and autolinks', () => {
  const html = render('gfm');
  assert.match(html, /<th align="center">Center<\/th>/);
  assert.match(html, /<td align="right">c<\/td>/);
  assert.doesNotMatch(html, /style=/);
  assert.equal(count(html, /type="checkbox"/g), 4);
  assert.equal(count(html, /checked="" disabled=""/g), 2);
  assert.match(html, /<del>Two tildes<\/del> and <del>one tilde<\/del>/);
  assert.match(html, /~~~Three~~~/);
  assert.match(html, /href="http:\/\/www\.example\.com"/);
  assert.match(html, /href="mailto:user@example\.com"/);
  assert.doesNotMatch(html, /href="http:\/\/example\.com"/);
});

test('alerts', () => {
  const html = render('alerts');
  const types = [...html.matchAll(/<div class="markdown-alert markdown-alert-(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual(types, ['note', 'tip', 'important', 'warning', 'caution', 'note']);
  assert.equal(count(html, /<blockquote/g), 4);
  assert.match(html, /\[!NOTE\] Text on the marker line/);
});

test('footnotes', () => {
  const html = render('footnotes');
  assert.equal(count(html, /class="footnote-item"[^>]*data-source-line=/g), 3);
  assert.match(html, /<a href="#fn1" id="fnref1">1<\/a>/);
  assert.match(html, /<section class="footnotes">/);
});

test('front matter is a table; invalid YAML is code', () => {
  const html = render('front-matter');
  assert.match(html, /^<table data-source-line="0" data-source-line-end="12">/);
  assert.match(html, /<th>title<\/th><th>version<\/th><th>draft<\/th>/);
  assert.match(html, /&lt;b&gt;not bold/);
  assert.match(html, /<h1 id="body" data-source-line="13"/);
  assert.match(html, /<hr data-source-line="17"/);
  assert.match(render('front-matter-invalid'), /^<pre data-source-line="0"[^>]*><code class="hljs language-yaml">/);
});

test('front matter only at the start; recursive YAML ends', () => {
  assert.doesNotMatch(renderHtml('text\n\n---\na: 1\n---\n'), /<table/);
  assert.ok(renderHtml('---\na: &x [*x]\n---\n').length < 5000);
});

test('highlighting and code line numbers', () => {
  const html = render('code');
  assert.match(html, /class="hljs language-js"><span class="hljs-keyword">function/);
  assert.match(html, /language-dockerfile"><span class="hljs-keyword">FROM/);
  assert.match(html, /class="language-unknown-language">&lt;not&gt; highlighted &amp; escaped/);
  // Fence: the code starts one line after the fence. Indented code: on the first line.
  assert.match(html, /<pre data-source-line="2" data-source-line-end="7" data-code-line="3">/);
  assert.match(html, /<pre data-source-line="(\d+)" data-source-line-end="\d+" data-code-line="\1"><code>indented/);
});

test('mermaid containers', () => {
  const html = render('mermaid');
  assert.equal(count(html, /<div class="mermaid-block" data-source-line="\d+" data-source-line-end="\d+"><pre class="mermaid-source">/g), 4);
  assert.match(html, /A\[Start\] --&gt; B\{Choice\}/);
});

test('emoji', () => {
  const html = render('emoji');
  assert.match(html, /🎉 🚀 👍 ⚠️ ✅ :not_an_emoji:/);
  assert.match(html, /<code>:tada:<\/code>/);
  assert.match(html, /:\) :-D/);
});

test('raw HTML: tag filter, line attributes on the first element, no forged lines', () => {
  const unsafe = render('unsafe');
  assert.doesNotMatch(unsafe, /<(script|iframe|style)[\s>]/i);
  assert.doesNotMatch(unsafe, /href="javascript:(?!window)/);
  const html = render('html');
  assert.match(html, /<p data-source-line="2" data-source-line-end="5" align="center">|<p data-source-line="2" data-source-line-end="5"/);
  assert.match(html, /<div data-source-line="\d+" data-source-line-end="\d+">Block after a comment/);
  assert.doesNotMatch(html, /data-source-line="999"/);
  assert.match(renderHtml('<textarea>\n\n# still here'), /&lt;textarea/);
});

test('source lines of nested blocks', () => {
  const html = render('nested-lists');
  assert.match(html, /<li data-source-line="2" /);
  assert.match(html, /<li data-source-line="4" /);
  assert.match(html, /<pre data-source-line="8" data-source-line-end="11"/);
  assert.match(html, /<blockquote data-source-line="18"/);
});

test('empty and odd input', () => {
  assert.equal(renderHtml(''), '');
  assert.equal(renderHtml('---\n'), '<hr data-source-line="0" data-source-line-end="1">\n');
  assert.equal(renderHtml('---\n---\n'), '');
});
