import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildPoints, lineToY, yToLine } from '../src/scroll-math.js';

const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-6, `${actual} != ${expected}`);
const bounds = { maxScroll: 2000, totalLines: 100 };

// heading, paragraph, code fence (lines 6-12), Mermaid of 40 lines in 300 px.
const anchors = [
  { start: 0, end: 1, top: 32, bottom: 80 },
  { start: 2, end: 4, top: 96, bottom: 196 },
  { start: 6, end: 12, top: 220, bottom: 340, code: { firstLine: 7, lineCount: 4, contentTop: 236, lineHeight: 20 } },
  { start: 14, end: 54, top: 360, bottom: 660 },
  { start: 60, end: 90, top: 700, bottom: 2400 },
];
const points = buildPoints(anchors);

test('block: linear interpolation', () => {
  near(lineToY(points, 2, bounds), 96);
  near(lineToY(points, 3, bounds), 146);
  near(lineToY(points, 34, bounds), 510);
});

test('code block: one line has one code line height', () => {
  near(lineToY(points, 6, bounds), 220);
  near(lineToY(points, 7, bounds), 236);
  near(lineToY(points, 9, bounds), 276);
  near(lineToY(points, 9.5, bounds), 286);
  near(lineToY(points, 11, bounds), 316);
  near(lineToY(points, 12, bounds), 340);
});

test('between anchors: from the bottom of one to the top of the next', () => {
  near(lineToY(points, 5, bounds), 208); // Between 196 (line 4) and 220 (line 6).
});

test('start and end of the document', () => {
  near(lineToY(points, 0, bounds), 0);
  near(yToLine(points, 0, bounds), 0);
  near(lineToY(points, 100, bounds), 2000); // Editor at its bottom.
  near(lineToY(points, 95, bounds), 2000); // After the last anchor.
  near(yToLine(points, 2000, bounds), 100);
});

test('positions never exceed the scroll range', () => {
  for (let line = 0; line <= 100; line += 0.5) {
    const y = lineToY(points, line, bounds);
    assert.ok(y >= 0 && y <= 2000, `line ${line} -> ${y}`);
  }
});

test('the two directions are inverse and monotonic', () => {
  let previous = -1;
  for (let line = 0.25; line < 80; line += 0.25) {
    const y = lineToY(points, line, bounds);
    assert.ok(y >= previous, `not monotonic at line ${line}`);
    previous = y;
    if (y > 0.5 && y < 1999.5) near(yToLine(points, y, bounds), line);
  }
  for (let y = 40; y < 1999; y += 7) near(lineToY(points, yToLine(points, y, bounds), bounds), y);
});

test('line before the first anchor gives the top', () => {
  const p = buildPoints([{ start: 5, end: 6, top: 32, bottom: 60 }]);
  near(lineToY(p, 3, bounds), 0);
});

test('nested anchors: the innermost anchor wins', () => {
  // A list (lines 0-9) with two items of different heights.
  const p = buildPoints([
    { start: 0, end: 9, top: 0, bottom: 500 },
    { start: 0, end: 2, top: 0, bottom: 40 },
    { start: 2, end: 9, top: 40, bottom: 500 },
  ]);
  near(lineToY(p, 1, bounds), 20);
  near(lineToY(p, 2, bounds), 40);
});

test('adjacent blocks with a margin between them', () => {
  const p = buildPoints([
    { start: 0, end: 2, top: 10, bottom: 50 },
    { start: 2, end: 4, top: 80, bottom: 120 },
  ]);
  near(lineToY(p, 2, bounds), 80);
  near(yToLine(p, 60, bounds), 2); // Inside the margin.
});

test('a block out of source order is ignored (footnote)', () => {
  const p = buildPoints([
    { start: 0, end: 2, top: 0, bottom: 40 },
    { start: 6, end: 8, top: 60, bottom: 100 },
    { start: 3, end: 4, top: 200, bottom: 220 }, // Defined at line 3, rendered at the end.
  ]);
  near(lineToY(p, 7, bounds), 80);
  near(yToLine(p, 80, bounds), 7);
});

test('a document that fits in the window, and an empty document', () => {
  near(lineToY(points, 50, { maxScroll: 0, totalLines: 100 }), 0);
  near(lineToY([], 5, bounds), 0);
  near(yToLine([], 500, bounds), 0);
});
