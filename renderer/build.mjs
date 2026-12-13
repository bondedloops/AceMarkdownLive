// Build helper/Resources/renderer/ (ADR-006, ADR-011). The output is deterministic.
// `--check` compares a fresh build with the committed files.
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { STYLE_SHEETS, bundledPackages, json, read } from './bundle.mjs';
import { describe, filesWithHomePaths, licensesText, noticesMarkdown } from './notices.mjs';

const root = dirname(fileURLToPath(import.meta.url));
const outDir = join(root, '..', 'helper', 'Resources', 'renderer');
const noticesFile = join(root, '..', 'THIRD_PARTY_NOTICES.md');
const { version } = json('package.json');
const lock = json('package-lock.json');

const { script, packages } = await bundledPackages();
const entries = describe(root, lock, packages);
const styles = [...STYLE_SHEETS, 'src/page.css'].map(read).join('\n');

const files = {
  'index.html': read('src/index.html'),
  'renderer.js': script,
  'renderer.css': styles,
  'LICENSES.txt': licensesText(entries),
  VERSION: `${version}\n`,
};
const notices = noticesMarkdown(entries);

const leaks = filesWithHomePaths({
  'renderer.js': files['renderer.js'],
  'LICENSES.txt': files['LICENSES.txt'],
  'THIRD_PARTY_NOTICES.md': notices,
});
if (leaks.length) {
  console.error(`A home folder path of a build computer is in: ${leaks.join(', ')}`);
  process.exit(1);
}

if (process.argv.includes('--check')) {
  const present = existsSync(outDir) ? readdirSync(outDir).sort() : [];
  const problems = present.filter((f) => !(f in files)).map((f) => `unexpected file: ${f}`);
  for (const [name, data] of Object.entries(files)) {
    if (!present.includes(name)) problems.push(`missing: ${name}`);
    else if (!readFileSync(join(outDir, name)).equals(Buffer.from(data))) problems.push(`differs: ${name}`);
  }
  if (!existsSync(noticesFile) || readFileSync(noticesFile, 'utf8') !== notices) {
    problems.push('differs: THIRD_PARTY_NOTICES.md');
  }
  // The committed files can be different from the build. Check them too.
  const committed = Object.fromEntries(
    [...present.map((f) => join(outDir, f)), noticesFile]
      .filter((path) => existsSync(path))
      .map((path) => [path.split('/').pop(), readFileSync(path, 'utf8')]),
  );
  problems.push(...filesWithHomePaths(committed).map((f) => `home folder path in: ${f}`));
  if (problems.length) {
    console.error(`The committed bundle is not up to date (run "npm run build"):\n  ${problems.join('\n  ')}`);
    process.exit(1);
  }
  console.log(`bundle is up to date (${Object.keys(files).length} files, notices for ${entries.length} packages)`);
} else {
  mkdirSync(outDir, { recursive: true });
  for (const [name, data] of Object.entries(files)) {
    writeFileSync(join(outDir, name), data);
    console.log(`${name.padEnd(14)} ${Buffer.byteLength(data).toLocaleString('en-US').padStart(11)} bytes`);
  }
  writeFileSync(noticesFile, notices);
  console.log(`THIRD_PARTY_NOTICES.md: ${entries.length} packages`);
}
