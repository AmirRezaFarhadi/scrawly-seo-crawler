#!/usr/bin/env node
// Inject release signing into the Capacitor-generated Android project.
// Keystore secrets are provided by CI at build time and never committed.
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const gradlePath = join(root, 'android', 'app', 'build.gradle');
if (!existsSync(gradlePath)) {
  console.error('No Android project at mobile/android; run `npx cap add android` first.');
  process.exit(1);
}
let gradle = readFileSync(gradlePath, 'utf8');
if (gradle.includes('signingConfigs')) {
  console.log('Signing config already present.');
  process.exit(0);
}
const signing = `
    signingConfigs {
        release {
            storeFile file('scrawly-release.jks')
            storePassword System.getenv('SCRAWLY_KEYSTORE_PASSWORD') ?: ''
            keyAlias System.getenv('SCRAWLY_KEY_ALIAS') ?: ''
            keyPassword System.getenv('SCRAWLY_KEY_PASSWORD') ?: ''
        }
    }
`;
gradle = gradle.replace('android {', `android {\n${signing}`);
gradle = gradle.replace(
  'buildTypes {',
  'buildTypes {\n        release { signingConfig signingConfigs.release }',
);
writeFileSync(gradlePath, gradle);
console.log('Added release signing configuration.');
