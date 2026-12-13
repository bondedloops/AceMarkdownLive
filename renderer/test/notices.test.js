import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { esbuildPackages, filesWithHomePaths, mermaidPackages, parsePnpmDir, withEmbedded } from '../notices.mjs';

const repo = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = (path) => readFileSync(join(repo, path), 'utf8');
const notices = read('THIRD_PARTY_NOTICES.md');
const licenses = read('helper/Resources/renderer/LICENSES.txt');
const row = (name, version) => notices.split('\n').find((l) => l.startsWith(`| ${name} | ${version} |`));

test('pnpm folder names', () => {
  assert.deepEqual(parsePnpmDir('@braintree+sanitize-url@7.1.2'), { name: '@braintree/sanitize-url', version: '7.1.2' });
  assert.deepEqual(parsePnpmDir('cytoscape-fcose@2.2.0_cytoscape@3.34.0'), { name: 'cytoscape-fcose', version: '2.2.0' });
});

test('Mermaid map: sources, nested path comments, unknown sources', () => {
  const installed = () => '1.0.0';
  const map = {
    sources: ['../src/a.ts', '../../parser/dist/c.mjs', '../../../node_modules/.pnpm/a@2.0.0/node_modules/a/x.js'],
    sourcesContent: ['', '// ../../node_modules/.pnpm/hidden@3.0.0/node_modules/hidden/y.js\n', ''],
  };
  assert.deepEqual(mermaidPackages(map, installed).map((p) => `${p.name}@${p.version}`).sort(),
    ['@mermaid-js/parser@1.0.0', 'a@2.0.0', 'hidden@3.0.0', 'mermaid@1.0.0']);
  assert.throws(() => mermaidPackages({ sources: ['../vendor/x.js'] }, installed), /unknown source/);
});

test('esbuild metafile: only inputs with bytes in the output', () => {
  const metafile = { outputs: { out: { inputs: {
    'node_modules/used/index.js': { bytesInOutput: 10 },
    'node_modules/@s/used/index.js': { bytesInOutput: 10 },
    'node_modules/shaken/index.js': { bytesInOutput: 0 },
    'src/page.js': { bytesInOutput: 10 },
  } } } };
  assert.deepEqual(esbuildPackages(metafile, (p) => p), ['node_modules/used', 'node_modules/@s/used']);
});

test('the list has the bundled versions and the license choices', () => {
  assert.match(row('dompurify', '3.4.17'), /\| Apache-2\.0 \|$/);
  assert.match(row('dompurify', '3.5.1'), /\| Apache-2\.0 \|$/);
  assert.match(row('elkjs', '0.12.0'), /\| EPL-2\.0 \|$/);
  for (const [name, version] of [['mermaid', '12.4.1'], ['langium', '4.4.0'], ['github-markdown-css', '5.9.0']]) {
    assert.ok(row(name, version), name);
  }
  assert.doesNotMatch(notices, /\| @types\//);
  assert.doesNotMatch(licenses, /Mozilla Public License Version 2\.0\n/);
});

test('packages inside prebuilt files', () => {
  const names = (list) => withEmbedded(list).map((p) => p.name);
  assert.ok(names([{ name: 'roughjs', version: '4.6.6' }]).includes('hachure-fill'));
  assert.throws(() => withEmbedded([{ name: 'roughjs', version: '4.7.0' }]), /examine/);
  assert.ok(row('fmin', '0.0.4'));
  assert.ok(row('points-on-path', '0.2.1'));
});

test('NOTICE files are included', () => {
  for (const text of [notices, licenses]) assert.match(text, /derived from Lodash/);
});

test('home folder paths are found', () => {
  const home = ['', 'Users', 'someone', 'x'].join('/');
  const linux = ['', 'home', 'runner', 'x'].join('/');
  assert.deepEqual(filesWithHomePaths({ a: `at ${home}`, b: linux, c: '~/x' }), ['a', 'b']);
});
