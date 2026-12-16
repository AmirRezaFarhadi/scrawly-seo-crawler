#!/usr/bin/env node
// Prepare the Capacitor web assets and sync the Android platform (WS11).
// The engine never runs on the device; this is only the remote client UI.
import { cpSync, mkdirSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const www = join(root, 'www');
mkdirSync(www, { recursive: true });
cpSync(join(root, 'index.html'), join(www, 'index.html'));
for (const name of ['main.js', 'i18n.js', 'styles.css']) {
  cpSync(join(root, 'src', name), join(www, name));
}
console.log(`Prepared ${www}`);
if (process.argv.includes('--sync') && existsSync(join(root, 'android'))) {
  execFileSync('npx', ['cap', 'sync', 'android'], { cwd: root, stdio: 'inherit' });
}
