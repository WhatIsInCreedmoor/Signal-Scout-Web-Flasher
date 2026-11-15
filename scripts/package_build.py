#!/usr/bin/env python3
"""Package an ESP-IDF build directory using build/flasher_args.json."""

import argparse
import json
import os
import shutil
import sys

CHIP_FAMILIES = {
    "esp32": "ESP32",
    "esp32c2": "ESP32-C2",
    "esp32c3": "ESP32-C3",
    "esp32c5": "ESP32-C5",
    "esp32c6": "ESP32-C6",
    "esp32h2": "ESP32-H2",
    "esp32s2": "ESP32-S2",
    "esp32s3": "ESP32-S3",
}


def main():
    parser = argparse.ArgumentParser(description="Package ESP-IDF build artifacts for WebSerial flashing.")
    parser.add_argument("--build-dir", required=True, help="Path to ESP-IDF build/ directory")
    parser.add_argument("--out-dir", required=True, help="Destination directory for packaged binaries")
    parser.add_argument("--target", required=True, help="IDF target (e.g. esp32c3, esp32c5, esp32c6, esp32s3)")
    parser.add_argument("--tag", required=True, help="Source release tag")
    parser.add_argument("--commit", required=True, help="Source commit SHA")
    args = parser.parse_args()

    flasher_args_path = os.path.join(args.build_dir, "flasher_args.json")
    if not os.path.exists(flasher_args_path):
        print(f"Error: {flasher_args_path} not found", file=sys.stderr)
        sys.exit(1)

    with open(flasher_args_path, "r", encoding="utf-8") as f:
        flasher_args = json.load(f)

    flash_files = flasher_args.get("flash_files", {})
    if not flash_files:
        print("Error: No flash_files found in flasher_args.json", file=sys.stderr)
        sys.exit(1)

    os.makedirs(args.out_dir, exist_ok=True)

    app_info = flasher_args.get("app", {})
    app_rel_file = app_info.get("file", "")
    app_basename = os.path.basename(app_rel_file) if app_rel_file else ""
    app_size = 0

    parts = []
    # Sort parts by numeric flash offset
    sorted_entries = sorted(flash_files.items(), key=lambda kv: int(kv[0], 16))
    for offset_hex, rel_path in sorted_entries:
        src_path = os.path.join(args.build_dir, rel_path)
        if not os.path.exists(src_path):
            print(f"Error: Expected binary {src_path} missing", file=sys.stderr)
            sys.exit(1)

        basename = os.path.basename(rel_path)
        dst_path = os.path.join(args.out_dir, basename)
        shutil.copy2(src_path, dst_path)

        size_bytes = os.path.getsize(dst_path)
        offset_int = int(offset_hex, 16)
        if basename == app_basename:
            app_size = size_bytes

        parts.append({
            "path": f"{args.target}/{basename}",
            "file": basename,
            "offset": offset_int,
            "offset_hex": hex(offset_int),
            "size": size_bytes,
        })

    chip_family = CHIP_FAMILIES.get(args.target, args.target.upper())
    meta = {
        "target": args.target,
        "chipFamily": chip_family,
        "tag": args.tag,
        "commit": args.commit,
        "flash_settings": flasher_args.get("flash_settings", {}),
        "app_file": app_basename,
        "app_size": app_size,
        "parts": parts,
    }

    meta_path = os.path.join(args.out_dir, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    print(f"Packaged {args.target} ({chip_family}) -> {args.out_dir} ({len(parts)} binaries, app={app_size} bytes)")


if __name__ == "__main__":
    main()
