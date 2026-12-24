// VW-138 standalone ESM loader so Node.js 18+ can import web/vendor/three without registerHooks.
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const THREE_ENTRY = path.join(ROOT, 'web', 'vendor', 'three', 'build', 'three.module.min.js');
const THREE_URL = pathToFileURL(THREE_ENTRY).href;

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'three') {
    return { url: THREE_URL, format: 'module', shortCircuit: true };
  }
  return nextResolve(specifier, context);
}

export async function load(url, context, nextLoad) {
  if (url.endsWith('three.module.min.js') || url.endsWith('three.core.min.js')) {
    const source = await fs.readFile(new URL(url), 'utf8');
    return { format: 'module', source, shortCircuit: true };
  }
  return nextLoad(url, context);
}
