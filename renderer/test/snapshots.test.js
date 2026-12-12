import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { renderHtml } from '../src/markdown.js';
import { fixture, fixtureNames, fixturesDir } from './helpers.js';

for (const name of fixtureNames()) {
  test(`snapshot ${name}`, () => {
    const actual = renderHtml(fixture(name));
    const path = join(fixturesDir, 'expected', `${name}.html`);
    if (process.env.UPDATE_SNAPSHOTS) writeFileSync(path, actual);
    else assert.equal(actual, readFileSync(path, 'utf8'));
  });
}
