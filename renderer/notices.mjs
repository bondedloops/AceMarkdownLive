// Third-party notices (D-36): which packages are in the bundle, and their license texts.
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

// Licenses with a choice ("A OR B"): the license that this project uses.
export const CHOICES = { dompurify: 'Apache-2.0', elkjs: 'EPL-2.0' };
// License files of the alternative that we did not choose.
const NOT_CHOSEN = { dompurify: /^license-mpl/i };
// Packages with a license file but no "license" field in package.json.
const MISSING_FIELD = { khroma: 'MIT' };
const SOURCE_OFFERS = { elkjs: 'Source code: https://github.com/kieler/elkjs' };

export const LICENSE_FILE = /^(licen[sc]e|copying|notice)([-.].*)?$/i;
const NOT_TEXT = /\.(c|m)?[jt]s$/i;

export const vendorName = (name, version) => `${name.replace('/', '+')}@${version}`;

const json = (path) => JSON.parse(readFileSync(path, 'utf8'));
const textFiles = (dir) =>
  readdirSync(dir).filter((f) => LICENSE_FILE.test(f) && !NOT_TEXT.test(f)).sort();

// Prebuilt files that contain other packages. No source map shows these packages.
// The key has the version: after an upgrade, examine the file again.
export const EMBEDDED = {
  'roughjs@4.6.6': [
    'hachure-fill@0.5.2',
    'path-data-parser@0.1.0',
    'points-on-curve@0.2.0',
    'points-on-path@0.2.1',
  ],
  '@upsetjs/venn.js@2.0.0': ['fmin@0.0.4'],
};

export function withEmbedded(packages) {
  const added = [];
  for (const host of Object.keys(EMBEDDED)) {
    const name = host.slice(0, host.lastIndexOf('@'));
    const found = packages.filter((p) => p.name === name);
    if (found.some((p) => `${p.name}@${p.version}` !== host)) {
      throw new Error(`${name} changed: examine its prebuilt file and update EMBEDDED in notices.mjs`);
    }
    if (!found.length) continue;
    for (const spec of EMBEDDED[host]) {
      const at = spec.lastIndexOf('@');
      added.push({ name: spec.slice(0, at), version: spec.slice(at + 1) });
    }
  }
  return [...packages, ...added];
}

/** `.pnpm/@scope+name@1.2.3_peer@4` -> { name: '@scope/name', version: '1.2.3' } */
export function parsePnpmDir(dir) {
  const match = /^(@?[^@]+)@([^_]+)/.exec(dir);
  if (!match) throw new Error(`cannot read the package from "${dir}"`);
  return { name: match[1].replace('+', '/'), version: match[2] };
}

/**
 * The packages in a prebuilt Mermaid file, from its source map. `installed(name)`
 * returns the version of Mermaid's own workspace packages.
 */
export function mermaidPackages(map, installed) {
  const found = [{ name: 'mermaid', version: installed('mermaid') }];
  const dirs = new Set();
  map.sources.forEach((source, i) => {
    if (source.includes('node_modules/')) {
      const dir = /\.pnpm\/([^/]+)\//.exec(source);
      if (!dir) throw new Error(`unknown source in the Mermaid map: ${source}`);
      dirs.add(dir[1]);
    } else if (source.startsWith('../../parser/')) {
      found.push({ name: '@mermaid-js/parser', version: installed('@mermaid-js/parser') });
    } else if (!source.startsWith('../src/')) {
      throw new Error(`unknown source in the Mermaid map: ${source}`);
    }
    // Prebuilt chunks name the files that they contain in comments.
    for (const match of (map.sourcesContent?.[i] ?? '').matchAll(/^\/\/ \S*node_modules\/\.pnpm\/([^/\s]+)\//gm)) {
      dirs.add(match[1]);
    }
  });
  return [...found, ...[...dirs].map(parsePnpmDir)];
}

/** The packages that put bytes into the esbuild output. */
export function esbuildPackages(metafile, installedAt) {
  const found = [];
  for (const output of Object.values(metafile.outputs)) {
    for (const [input, { bytesInOutput }] of Object.entries(output.inputs)) {
      const match = /^(.*node_modules\/(@[^/]+\/[^/]+|[^/]+))\//.exec(input);
      if (match && bytesInOutput > 0) found.push(installedAt(match[1]));
    }
  }
  return found;
}

/** The folder that has the license files of one version of a package. */
function licenseDir(root, lock, name, version) {
  const installed = Object.keys(lock.packages).find(
    (path) =>
      path.endsWith(`node_modules/${name}`) &&
      lock.packages[path].version === version &&
      existsSync(join(root, path)),
  );
  return installed
    ? { dir: join(root, installed), manifest: 'package.json' }
    : { dir: join(root, 'third-party', vendorName(name, version)), manifest: 'meta.json' };
}

/** Sorted, unique entries with license id and texts. Throws if something is missing. */
export function describe(root, lock, packages) {
  const unique = new Map(packages.map((p) => [vendorName(p.name, p.version), p]));
  const problems = [];
  const entries = [...unique.keys()].sort().map((key) => {
    const { name, version } = unique.get(key);
    const { dir, manifest } = licenseDir(root, lock, name, version);
    if (!existsSync(join(dir, manifest))) {
      problems.push(`${key}: no license files (run "npm run licenses:fetch")`);
      return null;
    }
    const license = json(join(dir, manifest)).license || MISSING_FIELD[name];
    const files = textFiles(dir).filter((f) => !NOT_CHOSEN[name]?.test(f));
    if (!license) problems.push(`${key}: no license name`);
    if (!files.some((f) => !/^notice/i.test(f))) problems.push(`${key}: no license file`);
    if (/\bOR\b/.test(license) && !license.includes(CHOICES[name])) problems.push(`${key}: no choice for "${license}"`);
    const text = files
      .map((f) => readFileSync(join(dir, f), 'utf8').replace(/\r\n/g, '\n').trim())
      .join('\n\n');
    return { name, version, license, chosen: CHOICES[name], source: SOURCE_OFFERS[name], text };
  });
  if (problems.length) throw new Error(`third-party notices:\n  ${problems.join('\n  ')}`);
  return entries;
}

const heading = (e) => `${e.name} ${e.version}`;
const licenseLine = (e) => (e.chosen ? `${e.license}; this project uses ${e.chosen}` : e.license);

export function licensesText(entries) {
  return entries
    .map((e) => `${heading(e)} (${licenseLine(e)})\n${e.source ? `${e.source}\n` : ''}\n${e.text}\n`)
    .join(`\n${'-'.repeat(72)}\n\n`);
}

export function noticesMarkdown(entries) {
  const rows = entries.map((e) => `| ${e.name} | ${e.version} | ${e.license} | ${e.chosen ?? ''} |`);
  const texts = entries.map((e) => {
    // A fence that is longer than each fence in the text.
    const fence = '`'.repeat(Math.max(3, ...[...e.text.matchAll(/`+/g)].map((m) => m[0].length + 1)));
    const source = e.source ? `${e.source}\n\n` : '';
    return `### ${heading(e)}\n\nLicense: ${licenseLine(e)}\n\n${source}${fence}text\n${e.text}\n${fence}\n`;
  });
  return [
    '# Third-party notices',
    '',
    'The preview renderer of AceMarkdownLive contains the packages below. Each package keeps its own license.',
    'The renderer build writes this file (`npm --prefix renderer run build`). Do not edit it.',
    '',
    '| Package | Version | License | Chosen license (dual license) |',
    '|---|---|---|---|',
    ...rows,
    '',
    '## License and notice texts',
    '',
    texts.join('\n'),
  ].join('\n');
}

/** Names of the files that contain a home folder path of a build computer. */
export function filesWithHomePaths(files) {
  return Object.entries(files)
    .filter(([, data]) => /\/(Users|home)\//.test(data))
    .map(([name]) => name);
}
