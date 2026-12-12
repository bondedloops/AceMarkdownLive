import { test } from 'node:test';
import assert from 'node:assert/strict';
import { imageUrl, imageSrcset } from '../src/urls.js';

const base = '/Users/a b/docs';

test('relative paths become ace-file URLs, encoded one time', () => {
  assert.equal(imageUrl('img%20dir/a.png', base), 'ace-file:///Users/a%20b/docs/img%20dir/a.png');
  assert.equal(imageUrl('img dir/a.png', base), 'ace-file:///Users/a%20b/docs/img%20dir/a.png');
  assert.equal(imageUrl('./x/../%C3%BC.png?raw=true', base), 'ace-file:///Users/a%20b/docs/%C3%BC.png');
  assert.equal(imageUrl('../a%23b.png', base), 'ace-file:///Users/a%20b/a%23b.png');
  assert.equal(imageUrl('100%.png', base), 'ace-file:///Users/a%20b/docs/100%25.png');
});

test('absolute paths, remote and data URLs', () => {
  assert.equal(imageUrl('/tmp/a.png', null), 'ace-file:///tmp/a.png');
  assert.equal(imageUrl('http://x/a.png', base), 'http://x/a.png');
  assert.equal(imageUrl('//x/a.png', base), 'https://x/a.png');
  assert.equal(imageUrl('data:image/png;base64,AA==', base), 'data:image/png;base64,AA==');
});

test('an unsaved buffer shows no relative images', () => {
  assert.equal(imageUrl('a.png', null), null);
});

test('a path that starts with "/" uses the repository root', () => {
  assert.equal(imageUrl('/docs/a.png', '/repo/sub', '/repo'), 'ace-file:///repo/docs/a.png');
  assert.equal(imageUrl('/docs/a.png', null, '/repo'), 'ace-file:///repo/docs/a.png');
  assert.equal(imageSrcset('/a.png 2x', '/repo/sub', '/repo'), 'ace-file:///repo/a.png 2x');
  assert.equal(imageUrl('a.png', '/repo/sub', '/repo'), 'ace-file:///repo/sub/a.png');
});

test('srcset', () => {
  assert.equal(imageSrcset('a.png 1x, https://x/b.png 2x', '/d'), 'ace-file:///d/a.png 1x, https://x/b.png 2x');
  assert.equal(imageSrcset('a.png 1x', null), '');
});
