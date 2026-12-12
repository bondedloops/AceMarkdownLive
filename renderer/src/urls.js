// Image URL rewriting (ADR-010, ADR-011). Pure functions.

const SCHEME = /^[a-zA-Z][a-zA-Z0-9+.-]*:/;

function decodeSegment(segment) {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment; // A literal "%" in raw HTML.
  }
}

/**
 * The URL that the page must use for an image source.
 * Returns null when the image cannot be shown (relative path, no base folder).
 * A path that starts with "/" is relative to `repoRoot`, as for links (ADR-009).
 * Without a repository, it is an absolute file system path.
 */
export function imageUrl(src, baseDir, repoRoot) {
  const value = src.trim();
  if (!value) return null;
  if (value.startsWith('//')) return `https:${value}`;
  if (SCHEME.test(value)) return value;
  const path = value.split(/[?#]/)[0];
  if (!path) return null;
  if (!path.startsWith('/') && !baseDir) return null;
  // Decode one time, then encode one time. This prevents "%2520".
  const root = path.startsWith('/') ? repoRoot || '' : `${baseDir}/`;
  const full = root + path.split('/').map(decodeSegment).join('/');
  const parts = [];
  for (const part of full.split('/')) {
    if (part === '' || part === '.') continue;
    if (part === '..') parts.pop();
    else parts.push(part);
  }
  return `ace-file:///${parts.map(encodeURIComponent).join('/')}`;
}

/** The same for a `srcset` value. Candidates that cannot be shown are removed. */
export function imageSrcset(srcset, baseDir, repoRoot) {
  if (/^\s*data:/i.test(srcset)) return srcset;
  return srcset
    .split(',')
    .map((candidate) => {
      const [url, ...descriptor] = candidate.trim().split(/\s+/);
      const rewritten = url ? imageUrl(url, baseDir, repoRoot) : null;
      return rewritten ? [rewritten, ...descriptor].join(' ') : null;
    })
    .filter(Boolean)
    .join(', ');
}
