// Pure mapping between editor lines and preview pixel positions (ADR-004).
//
// An anchor is {start, end, top, bottom, code?}. `end` is exclusive.
// `code` is {firstLine, lineCount, contentTop, lineHeight}.
// The anchors become one polyline of {line, y} points. Both coordinates never
// decrease. Thus, the two directions are inverse and cannot oscillate.

/** Anchors in document order to the list of points. */
export function buildPoints(anchors) {
  // Drop blocks that render out of source order (for example a footnote that is
  // defined in the middle of the file and rendered at the end).
  const flow = [];
  let lastStart = -1;
  for (const a of anchors) {
    if (a.start < lastStart) continue;
    lastStart = a.start;
    flow.push(a);
  }

  const points = [];
  for (let i = 0; i < flow.length; i++) {
    const a = flow[i];
    // Innermost rule: a point inside the range of an inner anchor is not used.
    // In document order, inner anchors follow their container directly.
    const inner = [];
    for (let j = i + 1; j < flow.length && flow[j].start < a.end && flow[j].bottom <= a.bottom + 0.5; j++) {
      if (flow[j].end <= a.end) inner.push(flow[j]);
    }
    const covered = (line) => inner.some((d) => d.start <= line && line <= d.end);
    if (!covered(a.start)) points.push({ line: a.start, y: a.top });
    if (a.code && a.code.lineCount > 0) {
      const { firstLine, lineCount, contentTop, lineHeight } = a.code;
      points.push({ line: firstLine, y: contentTop });
      points.push({ line: firstLine + lineCount, y: contentTop + lineCount * lineHeight });
    }
    if (!covered(a.end)) points.push({ line: a.end, y: a.bottom });
  }

  points.sort((p, q) => p.line - q.line || p.y - q.y);
  let maxY = 0;
  for (const p of points) {
    maxY = Math.max(maxY, p.y);
    p.y = maxY;
  }
  return points;
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Last index with points[i][key] <= value, or -1.
function lastAtOrBefore(points, key, value) {
  let lo = 0;
  let hi = points.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (points[mid][key] <= value) lo = mid + 1;
    else hi = mid;
  }
  return lo - 1;
}

/** Editor line to scroll position. `bounds` is {maxScroll, totalLines}. */
export function lineToY(points, line, { maxScroll, totalLines }) {
  if (!points.length || line <= 0 || line < points[0].line) return 0;
  const last = points[points.length - 1];
  if (line >= totalLines || line >= last.line) return maxScroll;
  const i = lastAtOrBefore(points, 'line', line);
  const a = points[i];
  const b = points[i + 1];
  return clamp(a.y + ((line - a.line) / (b.line - a.line)) * (b.y - a.y), 0, maxScroll);
}

/** Scroll position to editor line. */
export function yToLine(points, y, { maxScroll, totalLines }) {
  if (!points.length || y <= 0.5) return 0;
  if (y >= maxScroll - 0.5) return totalLines;
  const i = lastAtOrBefore(points, 'y', y);
  if (i < 0) return (y / points[0].y) * points[0].line;
  const a = points[i];
  const b = points[i + 1];
  if (!b) return a.line;
  return clamp(a.line + ((y - a.y) / (b.y - a.y)) * (b.line - a.line), 0, totalLines);
}
