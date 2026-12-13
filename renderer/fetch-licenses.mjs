// Download the license files of bundled versions that are not installed
// into renderer/third-party/. Run after a dependency update.
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundledPackages } from './bundle.mjs';
import { LICENSE_FILE, vendorName } from './notices.mjs';

const root = dirname(fileURLToPath(import.meta.url));
const store = join(root, 'third-party');
const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'));
const installed = new Set(
  Object.entries(lock.packages).map(([path, p]) => `${path.split('node_modules/').pop().replace('/', '+')}@${p.version}`),
);
const { packages } = await bundledPackages();

rmSync(store, { recursive: true, force: true });
for (const { name, version } of packages) {
  const key = vendorName(name, version);
  if (installed.has(key)) continue;
  const work = mkdtempSync(join(tmpdir(), 'ace-license-'));
  const tarball = execFileSync('npm', ['pack', `${name}@${version}`, '--silent'], { cwd: work, encoding: 'utf8' }).trim();
  execFileSync('tar', ['-xzf', tarball], { cwd: work });
  const source = join(work, readdirSync(work, { withFileTypes: true }).find((d) => d.isDirectory()).name);
  const target = join(store, key);
  mkdirSync(target, { recursive: true });
  const files = readdirSync(source).filter((f) => LICENSE_FILE.test(f) && !/\.(c|m)?[jt]s$/i.test(f));
  for (const file of files) copyFileSync(join(source, file), join(target, file));
  // Some packages (fastdom) have the license text only in the README.
  if (!files.length) {
    const readme = readFileSync(join(source, 'README.md'), 'utf8');
    const section = /^#+ *License\s*$([\s\S]*?)(?=^#+ |$(?![\s\S]))/m.exec(readme)?.[1].trim();
    if (section) {
      files.push('LICENSE.from-README.md');
      writeFileSync(join(target, files[0]), `${section}\n`);
    }
  }
  const { license } = JSON.parse(readFileSync(join(source, 'package.json'), 'utf8'));
  writeFileSync(join(target, 'meta.json'), `${JSON.stringify({ license })}\n`);
  rmSync(work, { recursive: true, force: true });
  console.log(`${key}: ${files.join(', ') || 'NO LICENSE FILE'}`);
}
