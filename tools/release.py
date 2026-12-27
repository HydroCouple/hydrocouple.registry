#!/usr/bin/env python3
"""Name a registry release and describe what changed. RELEASING.md says how it is used.

    python tools/release.py version --date YYYY-MM-DD      the next free version for that day
    python tools/release.py notes --to REF [--from REF]    release notes in Markdown

Reads this Git repository; Python standard library only.
"""
from __future__ import annotations

import argparse
import datetime
import subprocess
import tomllib
from pathlib import Path

import registry

ROOT = Path(__file__).resolve().parent.parent


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def next_version(day: str, tags: list[str]) -> str:
    """The day as YYYY.MM.DD, with .1, .2 and so on for further releases that day."""
    version = datetime.date.fromisoformat(day).strftime("%Y.%m.%d")
    taken = set(tags)
    if version not in taken:
        return version
    number = 1
    while f"{version}.{number}" in taken:
        number += 1
    return f"{version}.{number}"


def snapshot(ref: str | None, root: Path = ROOT) -> dict[str, str]:
    """Every file at `ref`: path to blob id. No ref gives an empty registry."""
    if not ref:
        return {}
    out = {}
    for line in git("ls-tree", "-r", ref, root=root).splitlines():
        details, path = line.split("\t", 1)
        out[path] = details.split()[2]
    return out


def table(files: dict[str, str], name: str, root: Path = ROOT) -> dict:
    """A TOML file of a snapshot, or nothing when the snapshot lacks it."""
    return tomllib.loads(git("cat-file", "blob", files[name], root=root)) if name in files else {}


def listings(files: dict[str, str]) -> dict[str, tuple]:
    """Each listing's id with the blobs of its files."""
    out = {}
    for folder in registry.ENTRY_DIRS:
        for path in files:
            if path.startswith(folder + "/") and path.endswith(".toml"):
                stem = path[:-len(".toml")]
                out[stem.split("/", 1)[1]] = (files[path], files.get(stem + ".manifest.json"))
    return out


def notes(before: str | None, after: str, root: Path = ROOT) -> str:
    old, new = snapshot(before, root), snapshot(after, root)
    was, now = listings(old), listings(new)
    old_tiers = table(old, "tiers.toml", root).get("tiers", {})
    new_tiers = table(new, "tiers.toml", root).get("tiers", {})

    def key(item: dict) -> tuple:
        return item["id"], item["version"]

    known = {key(r) for r in table(old, "revocations.toml", root).get("revoked", [])}
    revoked = [r for r in table(new, "revocations.toml", root).get("revoked", [])
               if key(r) not in known]
    tier = registry.DEFAULT_TIER
    sections = [
        ("Revoked versions", [f"`{r['id']}` {r['version']}: {r['reason']}" for r in revoked]),
        ("New listings", [f"`{i}`" for i in sorted(now.keys() - was.keys())]),
        ("Changed listings", [f"`{i}`" for i in sorted(now.keys() & was.keys())
                              if now[i] != was[i]]),
        ("Removed listings", [f"`{i}`" for i in sorted(was.keys() - now.keys())]),
        ("Changed tiers", [f"`{i}`: {old_tiers.get(i, tier)} to {new_tiers.get(i, tier)}"
                           for i in sorted(now.keys() & was.keys())
                           if old_tiers.get(i, tier) != new_tiers.get(i, tier)]),
    ]
    own = tuple(folder + "/" for folder in registry.ENTRY_DIRS)
    other = sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p)
                   and not p.startswith(own) and p not in ("tiers.toml", "revocations.toml"))
    if before:
        sections.append(("Rules, tools and guides", [f"`{p}`" for p in other]))
    text = "".join(f"## {title}\n\n" + "".join(f"- {line}\n" for line in lines) + "\n"
                   for title, lines in sections if lines)
    return (text or "No listing, rule or tool changed.\n\n") + (
        "New versions of listed components appear in the index every night and are not part of "
        "these notes.\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    version = commands.add_parser("version")
    version.add_argument("--date", required=True)
    changes = commands.add_parser("notes")
    changes.add_argument("--from", dest="before")
    changes.add_argument("--to", dest="after", required=True)
    args = parser.parse_args()
    if args.command == "version":
        print(next_version(args.date, git("tag", "--list").split()))
    else:
        print(notes(args.before or None, args.after), end="")


if __name__ == "__main__":
    main()
