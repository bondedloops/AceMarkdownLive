// Build helper/Resources/renderer/ (ADR-006, ADR-011). The output is deterministic.
// `--check` compares a fresh build with the committed files.
import { build } from 'esbuild';
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const outDir = join(root, '..', 'helper', 'Resources', 'renderer');
const read = (path) => readFileSync(join(root, path), 'utf8');
const json = (path) => JSON.parse(read(path));
const { version } = json('package.json');

async function bundleScript() {
  const result = await build({
    absWorkingDir: root,
    entryPoints: ['src/page.js'],
    bundle: true,
    format: 'iife',
    target: 'safari18',
    minify: true,
    legalComments: 'eof',
    charset: 'utf8',
    define: { ACE_VERSION: JSON.stringify(version) },
    write: false,
  });
  // The prebuilt Mermaid file is the one that was verified under the CSP (R-02).
  return `${read('node_modules/mermaid/dist/mermaid.min.js')}\n;\n${result.outputFiles[0].text}`;
}

function styles() {
  return [
    'node_modules/github-markdown-css/github-markdown-light.css',
    'node_modules/highlight.js/styles/github.css',
    'src/page.css',
  ]
    .map(read)
    .join('\n');
}

// The license texts of all production packages in the lockfile.
function licenses() {
  const lock = json('package-lock.json');
  const parts = [];
  for (const path of Object.keys(lock.packages).sort()) {
    const entry = lock.packages[path];
    if (!path || entry.dev || !existsSync(join(root, path))) continue;
    const manifest = json(join(path, 'package.json'));
    const file = readdirSync(join(root, path)).sort().find((f) => /^(licen[sc]e|copying)/i.test(f));
    const text = file ? read(join(path, file)).trim() : '(no license file in the package)';
    parts.push(`${manifest.name} ${manifest.version} (${manifest.license || 'see text'})\n\n${text}\n`);
  }
  return parts.join(`\n${'-'.repeat(72)}\n\n`);
}

const files = {
  'index.html': read('src/index.html'),
  'renderer.js': await bundleScript(),
  'renderer.css': styles(),
  'LICENSES.txt': licenses(),
  VERSION: `${version}\n`,
};

if (process.argv.includes('--check')) {
  const present = existsSync(outDir) ? readdirSync(outDir).sort() : [];
  const problems = present.filter((f) => !(f in files)).map((f) => `unexpected file: ${f}`);
  for (const [name, data] of Object.entries(files)) {
    if (!present.includes(name)) problems.push(`missing: ${name}`);
    else if (!readFileSync(join(outDir, name)).equals(Buffer.from(data))) problems.push(`differs: ${name}`);
  }
  if (problems.length) {
    console.error(`The committed bundle is not up to date (run "npm run build"):\n  ${problems.join('\n  ')}`);
    process.exit(1);
  }
  console.log(`bundle is up to date (${Object.keys(files).length} files)`);
} else {
  mkdirSync(outDir, { recursive: true });
  for (const [name, data] of Object.entries(files)) {
    writeFileSync(join(outDir, name), data);
    console.log(`${name.padEnd(14)} ${Buffer.byteLength(data).toLocaleString('en-US').padStart(11)} bytes`);
  }
}
