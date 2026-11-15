#!/usr/bin/env python3
"""Detect new or updated tags in the upstream Signal-Scout-Watcher repository."""

import argparse
import json
import os
import re
import subprocess
import sys

DEFAULT_UPSTREAM = "https://github.com/WhatIsInCreedmoor/Signal-Scout-Watcher.git"


def semver_sort_key(tag: str):
    clean = tag.lstrip("vV")
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(.*)$", clean)
    if m:
        major, minor, patch, rest = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        is_final = 1 if rest == "" else 0
        return (1, major, minor, patch, is_final, rest, tag)
    return (0, 0, 0, 0, 0, "", tag)


def fetch_upstream_tags(repo_url: str) -> dict:
    proc = subprocess.run(
        ["git", "ls-remote", "--tags", repo_url],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    tags = {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        sha, ref = line.split("\t", 1)
        if not ref.startswith("refs/tags/"):
            continue
        raw_name = ref[len("refs/tags/"):]
        if raw_name.endswith("^{}"):
            # Dereferenced annotated tag always wins over tag object SHA
            tag_name = raw_name[:-3]
            tags[tag_name] = sha
        else:
            tags.setdefault(raw_name, sha)
    return tags


def load_built_versions(versions_path: str) -> dict:
    if not os.path.exists(versions_path):
        return {}
    with open(versions_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        entry["tag"]: entry.get("commit", "")
        for entry in data.get("versions", [])
        if "tag" in entry
    }


def write_github_outputs(outputs: dict):
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            for k, v in outputs.items():
                f.write(f"{k}={v}\n")


def main():
    parser = argparse.ArgumentParser(description="Check upstream tags against firmware/versions.json.")
    parser.add_argument("--upstream", default=DEFAULT_UPSTREAM, help="Upstream git repository URL")
    parser.add_argument("--versions-file", default="firmware/versions.json", help="Path to versions.json")
    parser.add_argument("--requested-tag", default="", help="Explicit tag to build")
    parser.add_argument("--force", action="store_true", help="Force build even if tag+commit already built")
    args = parser.parse_args()

    upstream_tags = fetch_upstream_tags(args.upstream)
    built = load_built_versions(args.versions_file)

    if not upstream_tags:
        print("No tags found in upstream repository.")
        outputs = {"should_build": "false", "tag": "", "commit": ""}
        write_github_outputs(outputs)
        return

    chosen_tag = None
    chosen_commit = None

    requested = args.requested_tag.strip()
    if requested:
        if requested not in upstream_tags:
            print(f"Error: Requested tag '{requested}' not found in {args.upstream}. Available: {sorted(upstream_tags)}", file=sys.stderr)
            sys.exit(1)
        commit = upstream_tags[requested]
        if args.force or built.get(requested) != commit:
            chosen_tag = requested
            chosen_commit = commit
        else:
            print(f"Tag '{requested}' at commit {commit} is already built. Pass force=true to rebuild.")
    else:
        sorted_tags = sorted(upstream_tags.keys(), key=semver_sort_key, reverse=True)
        for tag in sorted_tags:
            commit = upstream_tags[tag]
            if args.force or built.get(tag) != commit:
                chosen_tag = tag
                chosen_commit = commit
                break
        if chosen_tag is None:
            print(f"All upstream tags ({len(sorted_tags)}) are up to date in {args.versions_file}.")

    if chosen_tag:
        print(f"Selected tag '{chosen_tag}' (commit {chosen_commit}) for build.")
        outputs = {"should_build": "true", "tag": chosen_tag, "commit": chosen_commit}
    else:
        outputs = {"should_build": "false", "tag": "", "commit": ""}

    write_github_outputs(outputs)
    print(json.dumps(outputs, indent=2))


if __name__ == "__main__":
    main()
