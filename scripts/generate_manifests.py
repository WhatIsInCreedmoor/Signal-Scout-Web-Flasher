#!/usr/bin/env python3
"""Generate ESP Web Tools manifests and update firmware/versions.json."""

import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys

TARGET_ORDER = ["esp32c3", "esp32c5", "esp32c6", "esp32s3"]


def semver_sort_key(tag: str):
    """Sort tags like v2.0.10 > v2.0.2 > v1.9.0; pre-releases sort below finals."""
    clean = tag.lstrip("vV")
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(.*)$", clean)
    if m:
        major, minor, patch, rest = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        is_final = 1 if rest == "" else 0
        return (1, major, minor, patch, is_final, rest, tag)
    return (0, 0, 0, 0, 0, "", tag)


def main():
    parser = argparse.ArgumentParser(description="Generate WebSerial manifests for a tagged firmware build.")
    parser.add_argument("--firmware-dir", required=True, help="Root firmware/ directory")
    parser.add_argument("--tag", required=True, help="Release tag name")
    parser.add_argument("--commit", required=True, help="Source commit SHA")
    args = parser.parse_args()

    tag_dir = os.path.join(args.firmware_dir, args.tag)
    if not os.path.isdir(tag_dir):
        print(f"Error: {tag_dir} not found", file=sys.stderr)
        sys.exit(1)

    builds = []
    targets_summary = {}
    clean_version = args.tag.lstrip("vV")

    # Collect target metadata in canonical order, plus any extra targets if present
    present_targets = [
        d for d in os.listdir(tag_dir)
        if os.path.isdir(os.path.join(tag_dir, d)) and os.path.exists(os.path.join(tag_dir, d, "meta.json"))
    ]
    ordered_targets = [t for t in TARGET_ORDER if t in present_targets] + sorted(
        t for t in present_targets if t not in TARGET_ORDER
    )

    if not ordered_targets:
        print(f"Error: No target metadata found in {tag_dir}", file=sys.stderr)
        sys.exit(1)

    for target in ordered_targets:
        meta_path = os.path.join(tag_dir, target, "meta.json")
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        manifest_parts = [
            {"path": p["path"], "offset": p["offset"]}
            for p in meta["parts"]
        ]
        build_entry = {
            "chipFamily": meta["chipFamily"],
            "parts": manifest_parts,
        }
        builds.append(build_entry)

        per_target_manifest = {
            "name": f"Signal Scout Watcher ({meta['chipFamily']})",
            "version": clean_version,
            "new_install_prompt_erase": True,
            "builds": [build_entry],
        }
        per_target_path = os.path.join(tag_dir, f"manifest-{target}.json")
        with open(per_target_path, "w", encoding="utf-8") as f:
            json.dump(per_target_manifest, f, indent=2)
            f.write("\n")

        targets_summary[target] = {
            "chipFamily": meta["chipFamily"],
            "manifest": f"firmware/{args.tag}/manifest-{target}.json",
            "app_file": meta.get("app_file", ""),
            "app_size": meta.get("app_size", 0),
            "flash_settings": meta.get("flash_settings", {}),
            "nvs": meta.get("nvs"),
            "parts": meta["parts"],
        }

    unified_manifest = {
        "name": "Signal Scout Watcher",
        "version": clean_version,
        "new_install_prompt_erase": True,
        "builds": builds,
    }
    unified_path = os.path.join(tag_dir, "manifest.json")
    with open(unified_path, "w", encoding="utf-8") as f:
        json.dump(unified_manifest, f, indent=2)
        f.write("\n")

    versions_path = os.path.join(args.firmware_dir, "versions.json")
    if os.path.exists(versions_path):
        with open(versions_path, "r", encoding="utf-8") as f:
            versions_data = json.load(f)
    else:
        versions_data = {"latest": None, "versions": []}

    existing = [v for v in versions_data.get("versions", []) if v.get("tag") != args.tag]
    new_entry = {
        "tag": args.tag,
        "version": clean_version,
        "commit": args.commit,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest": f"firmware/{args.tag}/manifest.json",
        "targets": targets_summary,
    }
    existing.append(new_entry)
    existing.sort(key=lambda v: (semver_sort_key(v["tag"]), v.get("built_at", "")), reverse=True)

    versions_data = {
        "latest": existing[0]["tag"] if existing else None,
        "versions": existing,
    }
    with open(versions_path, "w", encoding="utf-8") as f:
        json.dump(versions_data, f, indent=2)
        f.write("\n")

    print(f"Generated manifests for {args.tag} ({len(builds)} targets). Latest={versions_data['latest']}")


if __name__ == "__main__":
    main()
