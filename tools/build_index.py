#!/usr/bin/env python3
"""Build the registry index: every entry joined with its release manifest and tier.

    python tools/build_index.py --sequence N --generated YYYY-MM-DD [--offline] [--output FILE]

An entry whose manifest is kept in the registry is listed from that file. Any
other entry is listed from the manifest on the latest release of its repository:
`<id>.hydrocouple-component.json` if the release has it, else
`hydrocouple-component.json`. With --offline those entries are left out. The
same inputs always give the same bytes.
"""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

import packages
import registry

MANIFEST_ASSET = "hydrocouple-component.json"
MAX_MANIFEST_BYTES = 1 << 20


def read_url(url: str) -> bytes:
    """Up to one byte more than a manifest may hold, so that a larger file is noticed."""
    request = urllib.request.Request(url, headers={"User-Agent": "hydrocouple-registry"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(MAX_MANIFEST_BYTES + 1)


def fetch_release_manifest(repository: str, ident: str, read=read_url):
    """The manifest for `ident` attached to the latest release of a GitHub repository.

    A repository that holds several components attaches one file for each, named
    `<id>.hydrocouple-component.json`. That name is tried first; only when the
    release has no such file is the plain name read.
    """
    base = f"{repository}/releases/latest/download/"
    name = f"{ident}.{MANIFEST_ASSET}"
    try:
        data = read(base + name)
    except urllib.error.HTTPError as err:
        if err.code != 404:
            raise
        name = MANIFEST_ASSET
        data = read(base + name)
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError(f"{name} is larger than {MAX_MANIFEST_BYTES} bytes")
    return json.loads(data)


def build_index(root: Path, sequence: int, generated: str, fetch=None, read_package=None):
    """Return (index, notes).

    `fetch` reads a release manifest and `read_package` a page of PyPI or npm; None means
    offline. A listing whose package is missing or belongs to another repository is left out.
    """
    entries, problems = registry.check(root)
    if problems:
        raise SystemExit("the registry has problems; run tools/validate.py")
    revoked, _ = registry.read_revocations(root)
    withdrawn = {(r["id"].lower(), r["version"]) for r in revoked}
    notes: list[str] = []
    components = []
    for item in entries:
        entry, manifest = item["entry"], item["manifest"]
        if manifest is None:
            if fetch is None:
                notes.append(f"{entry['id']}: left out (offline, manifest is in its release)")
                continue
            try:
                manifest = fetch(entry["repository"], entry["id"])
            except (OSError, ValueError) as err:
                notes.append(f"{entry['id']}: left out, no release manifest could be read ({err})")
                continue
            found = registry.manifest_problems(root, manifest, entry["id"], item["dir"])
            if found:
                notes.append(f"{entry['id']}: left out, release manifest is not valid: "
                             + "; ".join(found))
                continue
            if (entry["id"].lower(), manifest["version"]) in withdrawn:
                notes.append(f"{entry['id']}: left out, its latest release "
                             f"{manifest['version']} is revoked")
                continue
        component = {**{key: entry[key] for key in registry.ENTRY_KEYS},
                     "tier": item["tier"], "manifest": manifest}
        if read_package and any("install" in part for part in manifest["parts"]):
            try:
                found, wrong = packages.check_packages(manifest, entry["repository"], read_package)
            except (OSError, ValueError) as err:
                notes.append(f"{entry['id']}: its packages could not be checked ({err})")
            else:
                if wrong:
                    notes.append(f"{entry['id']}: left out, " + "; ".join(wrong))
                    continue
                component["packages"] = found
        components.append(component)
    index = {
        "schema": "hydrocouple.registry-index/1",
        "sequence": sequence,
        "generated": generated,
        "categories": tomllib.loads((root / "categories.toml").read_text(encoding="utf-8")),
        "components": sorted(components, key=lambda c: c["id"].lower()),
        "revoked": revoked,
    }
    found = registry.schema_problems(index, root / "schema" / registry.INDEX_SCHEMA)
    if found:
        raise SystemExit("the index does not match its schema:\n  " + "\n  ".join(found))
    return index, notes


def to_bytes(index: dict) -> bytes:
    return (json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sequence", type=int, required=True,
                        help="a number that never goes down between published indexes")
    parser.add_argument("--generated", required=True, help="date of this build, YYYY-MM-DD")
    parser.add_argument("--offline", action="store_true", help="make no network request")
    parser.add_argument("--output", type=Path, default=Path("build/index.json"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()

    index, notes = build_index(args.root, args.sequence, args.generated,
                               None if args.offline else fetch_release_manifest,
                               None if args.offline else packages.read_json)
    for note in notes:
        print(f"NOTE  {note}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(to_bytes(index))
    print(f"{len(index['components'])} component(s) written to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
