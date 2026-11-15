# Signal Scout Web Flasher

Browser-based WebSerial firmware flasher and automated CI build repository for [Signal-Scout-Watcher](https://github.com/WhatIsInCreedmoor/Signal-Scout-Watcher).

Supports **`esp32c3`**, **`esp32c5`**, **`esp32c6`**, and **`esp32s3`** using [`esptool-js`](https://github.com/espressif/esptool-js) over WebSerial, while also publishing [ESP Web Tools](https://esphome.github.io/esp-web-tools/) manifests.

## How It Works

1. **Tag Detection & Parallel Matrix Build (`.github/workflows/build-firmware.yml`):**
   * Polls `https://github.com/WhatIsInCreedmoor/Signal-Scout-Watcher` once daily (06:00 UTC) for new or updated tags (and also accepts instant `repository_dispatch` events and manual `workflow_dispatch` runs).
   * Launches 4 parallel matrix jobs (`esp32c3`, `esp32c5`, `esp32c6`, `esp32s3`) using the official `espressif/idf:release-v5.5` container.
   * Extracts the exact binaries, chip-specific flash offsets from `build/flasher_args.json` (e.g., `0x2000` bootloader offset on `esp32c5` vs `0x0` on `esp32c3`/`esp32c6`/`esp32s3`), and the `nvs` partition offset/size from `partition-table.bin`.
   * Publishes the compiled binaries, unified multi-chip `manifest.json`, per-chip `manifest-<target>.json`, and `firmware/versions.json` directly into `firmware/<tag>/`.
2. **WebSerial Flashing & USB NVS Provisioning (`index.html`, `nvs-builder.js`):**
   * Hosted via GitHub Pages directly from this repository.
   * Automatically detects the connected ESP32 chip family over USB WebSerial (or lets you lock to a specific chip) and flashes all required partitions from `firmware/<tag>/`.
   * Generates a valid unencrypted ESP-IDF NVS (V2) partition binary client-side from your Server URLs, Watcher Auth Key, and Wi-Fi network credentials (`auth/api_key`, `config/wifi_creds`, `config/wifi_verified`, `config/api_url`, `config/hb_url`, `config/defs_url`), allowing you to flash firmware + config together, update NVS config alone without reflashing firmware, or download the `.bin` image.

## Setup

### 1. Push and Enable GitHub Pages
1. Push this repository to `https://github.com/WhatIsInCreedmoor/Signal-Scout-Web-Flasher`.
2. In GitHub: **Settings -> Pages -> Build and deployment**:
   * **Source:** Deploy from a branch
   * **Branch:** `master` (or your default branch) / `/ (root)`
3. Enable workflow write permissions under **Settings -> Actions -> General -> Workflow permissions**:
   * Select **Read and write permissions**.
4. Your flasher will be live at `https://whatisincreedmoor.github.io/Signal-Scout-Web-Flasher/`.

### 2. Triggering Builds
* **Automatic (Scheduled):** Any new or re-pointed tag in `WhatIsInCreedmoor/Signal-Scout-Watcher` is picked up automatically during the daily check (06:00 UTC).
* **Manual:** Go to **Actions -> Build Signal Scout Watcher Firmware -> Run workflow** (leave `tag` blank to build the newest unbuilt tag, or specify a tag name).
* **Optional Instant Trigger from `Signal-Scout-Watcher`:** If you want builds to start immediately on `git push --tags` instead of waiting for the daily check, add a workflow in `Signal-Scout-Watcher` triggered on `push: tags: ['*']` that sends a `repository_dispatch` (`event_type: watcher-tag-updated`) to `WhatIsInCreedmoor/Signal-Scout-Web-Flasher` using a PAT with `repo` scope.

## Repository Structure

```text
├── .github/workflows/
│   └── build-firmware.yml         # Tag check + 4-target matrix build + publish workflow
├── firmware/
│   ├── versions.json              # Release index consumed by index.html
│   └── <tag>/                     # Hosted binaries & manifests per release tag
│       ├── manifest.json          # Multi-chip ESP Web Tools manifest
│       ├── manifest-<target>.json # Single-chip ESP Web Tools manifests
│       └── <target>/              # bootloader.bin, partition-table.bin, ota_data_initial.bin, signal-scout-watcher.bin
├── scripts/
│   ├── detect_upstream_tag.py     # Checks upstream Signal-Scout-Watcher tags vs versions.json
│   ├── package_build.py           # Reads build/flasher_args.json + partition-table.bin offsets
│   └── generate_manifests.py      # Builds ESP Web Tools manifests and updates versions.json
├── .nojekyll                      # Ensures GitHub Pages serves all paths verbatim
├── nvs-builder.js                 # Browser-side ESP-IDF NVS V2 partition binary builder
└── index.html                     # WebSerial flasher & USB NVS provisioning UI
```
