#!/usr/bin/env node
// Prepare the Capacitor web assets and sync the Android platform (WS11).
// The engine never runs on the device; this is only the remote client UI.
//
// The Persian font (Estedad) is copied into the bundle as well, so the app
// renders Persian correctly offline on the phone.
import { cpSync, mkdirSync, existsSync, readdirSync } from 'node:fs';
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

// Bundle the Estedad weights used by the Persian UI. Only the Arabic subset
// is needed, and only the weights the design actually uses. woff2 alone is
// enough: every Android version that runs this app supports it.
const fontDir = join(root, 'node_modules', '@fontsource', 'estedad', 'files');
const fontOut = join(www, 'fonts');
if (existsSync(fontDir)) {
  mkdirSync(fontOut, { recursive: true });
  for (const weight of ['400', '500', '600', '700']) {
    const file = `estedad-arabic-${weight}-normal.woff2`;
    const src = join(fontDir, file);
    if (existsSync(src)) cpSync(src, join(fontOut, file));
  }
  console.log(`Copied Estedad fonts: ${readdirSync(fontOut).length} file(s)`);
} else {
  console.warn('Estedad font package not found; Persian will use the system fallback.');
}
console.log(`Prepared ${www}`);
if (process.argv.includes('--sync') && existsSync(join(root, 'android'))) {
  execFileSync('npx', ['cap', 'sync', 'android'], { cwd: root, stdio: 'inherit' });
}
