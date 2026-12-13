// The script bundle and the list of packages that are in the bundle.
import { build } from 'esbuild';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { esbuildPackages, mermaidPackages, withEmbedded } from './notices.mjs';

const root = dirname(fileURLToPath(import.meta.url));
export const read = (path) => readFileSync(join(root, path), 'utf8');
export const json = (path) => JSON.parse(read(path));

// Packages with a style sheet in renderer.css.
export const STYLE_SHEETS = [
  'node_modules/github-markdown-css/github-markdown-light.css',
  'node_modules/highlight.js/styles/github.css',
];

async function buildPage() {
  return build({
    absWorkingDir: root,
    entryPoints: ['src/page.js'],
    bundle: true,
    format: 'iife',
    target: 'safari18',
    minify: true,
    legalComments: 'eof',
    charset: 'utf8',
    define: { ACE_VERSION: JSON.stringify(json('package.json').version) },
    metafile: true,
    write: false,
  });
}

export async function bundledPackages() {
  const result = await buildPage();
  const installedAt = (path) => {
    const { name, version } = json(`${path}/package.json`);
    return { name, version };
  };
  const packages = [
    ...esbuildPackages(result.metafile, installedAt),
    ...STYLE_SHEETS.map((path) => installedAt(path.split('/').slice(0, 2).join('/'))),
    ...mermaidPackages(json('node_modules/mermaid/dist/mermaid.min.js.map'), (name) =>
      installedAt(`node_modules/${name}`).version,
    ),
  ];
  // The prebuilt Mermaid file is the one that was verified under the CSP (R-02).
  const script = `${read('node_modules/mermaid/dist/mermaid.min.js')}\n;\n${result.outputFiles[0].text}`;
  return { script, packages: withEmbedded(packages) };
}
