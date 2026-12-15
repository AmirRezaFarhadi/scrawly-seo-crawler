# Troubleshooting

**SmartScreen warns about the installer.** The installer is not code signed. Verify the SHA256 against `SHA256SUMS.txt`, check the repository URL, then choose More info and Run only if you trust the source.

**Antivirus flags the app.** PyInstaller one-folder bundles are sometimes flagged falsely. Verify the hash and submit the file to your vendor as a false positive if you trust the Release.

**PDF export fails.** The crawler browser may be missing. Scrawly downloads the matching Chromium on first use. You can also run `python -m playwright install chromium`.

**The interface looks offline.** The local engine starts with the app. If a banner says the engine is offline, restart Scrawly and check that no firewall blocks the loopback port.

**AI says the key is invalid.** Check the base URL and type the exact model name your account supports. Presets do not fill model names.
