# Download and install

Scrawly Personal runs locally. No account is needed.

## Windows
Download `Scrawly-Personal-Setup-1.0.0.exe` from the latest Release and run it. An unsigned installer may show a SmartScreen warning. Check the publisher, then choose More info and Run only if you trust the source. A false antivirus alert is possible with PyInstaller bundles; verify the SHA256 from `SHA256SUMS.txt` before running.

The portable archive `Scrawly-Personal-1.0.0-windows-portable.zip` needs no install. Extract it and run `Scrawly.exe`.

## Android
Install `Scrawly-Personal-1.0.0.apk`. The Android app is only a client. The Python engine cannot run on a phone, so the app must connect to a Scrawly server running in server mode. If the APK was built with the debug key, the Release notes will say so.

## Screenshots
Real interface screenshots are in `docs/screenshots/<language>/<theme>/`.

## Build status

Files are built by the `release` workflow on a v* tag. If a build or signing step did not run, the Release notes say so. The Android APK is a client only and needs a server running Scrawly in server mode.
