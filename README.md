# Signal Scout Web Flasher

Browser-based ESP32 USB WebSerial flasher and client-side NVS provisioner for [Signal-Scout-Watcher](https://github.com/WhatIsInCreedmoor/Signal-Scout-Watcher).

Hosted directly on GitHub Pages with no backend required. Official release binaries from `Signal-Scout-Watcher` are automatically mirrored into `firmware/<tag>/<target>/` and indexed in `firmware/versions.json` so WebSerial can flash same-origin without cross-origin restrictions.

## Scope & Limitations (Public Unencrypted Firmware Only)

- This web flasher **only supports public, basic, unencrypted builds** (standard unencrypted flash partitions and plaintext NVS configuration generated client-side by `nvs-builder.js`).
- **Encrypted firmware is not supported here.** If you need Flash Encryption, NVS Encryption, Secure Boot, or private/hardened device images, those binaries and keys must be generated, signed, and flashed from a **local ESP-IDF development environment** rather than the web flasher.

## Supported Targets

- `esp32` (ESP32 / ESP-WROOM-32)
- `esp32c3` (ESP32-C3)
- `esp32c5` (ESP32-C5)
- `esp32c6` (ESP32-C6)
- `esp32s3` (ESP32-S3)

## Features

- **Automatic Chip Detection & Flashing**: Uses `esptool-js` over WebSerial (`Chrome` / `Edge` / `Opera` desktop) to identify the connected ESP32 chip and flash its matching release binary at `0x0`.
- **Two Release Artifact Types per Target**:
  - `*-factory-default.bin` (`0x0`): Complete merged factory image (bootloader, partition table, `otadata`, and `ota_0` app) used for USB WebSerial flashing.
  - `*-ota.bin` (`0x20000` app offset): Standalone application partition image listed in the downloads table for OTA updates.
- **Client-Side NVS Configuration Provisioning**: Builds a valid ESP-IDF NVS partition image directly in the browser (`nvs-builder.js`) containing Wi-Fi credentials, API/heartbeat/definition endpoints, and API key, then embeds it into the flashed NVS partition (`0x12000`, `0x6000` bytes).
- **Preserve Existing Device NVS**: Unchecking NVS provisioning slices the factory image around the `nvs` partition range so existing Wi-Fi credentials and settings on the device are preserved across firmware updates unless **Full Chip Erase** is selected.
- **Config-Only Mode**: Flash updated Wi-Fi / API settings directly to the NVS partition without re-flashing the application firmware.

## Automated Release Sync

`.github/workflows/build-firmware.yml` (`Sync Signal Scout Watcher Releases`) keeps `firmware/` synchronized with upstream `WhatIsInCreedmoor/Signal-Scout-Watcher` GitHub Releases:

1. Fetches the latest release (or a specific tag via `workflow_dispatch` / `repository_dispatch`) from the GitHub Releases API without cloning or compiling ESP-IDF.
2. Downloads `*-<target>-factory-default.bin` and `*-<target>-ota.bin` assets into `firmware/<tag>/<target>/`.
3. Inspects each factory binary's embedded partition table to record the exact `nvs` and application offsets and SHA-256 checksums.
4. Updates `firmware/versions.json` and commits/pushes the changes back to the default branch.

### Workflow Triggers

- **Schedule**: Daily at `06:00 UTC`.
- **Repository Dispatch**: Event type `watcher-tag-updated` (optional payload `{"tag": "1.0.0", "force": false}`).
- **Manual Run (`workflow_dispatch`)**: Optional `tag` input and `force_rebuild` toggle.
- **Push**: Automatically runs when `.github/workflows/build-firmware.yml` is updated on `master`.

## Repository Layout

- `index.html`: Single-page WebSerial flasher and configuration UI.
- `nvs-builder.js`: Browser-side ESP-IDF v2 NVS partition image generator (CRC32 + multi-page Wi-Fi/endpoint serializer).
- `firmware/versions.json`: Release index consumed by `index.html`.
- `firmware/<tag>/<target>/`: Mirrored `.bin` release assets (`factory-default` and `ota`).
- `.github/workflows/build-firmware.yml`: GitHub Actions release sync workflow.

## Local Testing

WebSerial requires a secure context (`https://` or `http://localhost`):

```bash
python3 -m http.server 8080
```

Open `http://localhost:8080` in Chrome or Edge.
