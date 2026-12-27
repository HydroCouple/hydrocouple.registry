#!/usr/bin/env python3
"""Check every entry in the registry. Exit status 1 if any problem is found.

    python tools/validate.py [registry folder]
    python tools/validate.py --manifest FILE     check a release manifest before you publish it
"""
import json
import sys
from pathlib import Path

import registry


def check_manifest(path: Path) -> int:
    """Check one release manifest by itself, for its author."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        print(f"PROBLEM  {path.name}: could not be read as JSON ({err})")
        return 1
    root = Path(__file__).resolve().parent.parent
    # Its own id stands in for the entry's; validating the registry compares the two.
    ident = manifest.get("id") if isinstance(manifest, dict) else None
    problems = registry.manifest_problems(root, manifest, ident, "components")
    for problem in problems:
        print(f"PROBLEM  {problem}")
    print(f"{path.name}: {len(problems)} problem(s)")
    return 1 if problems else 0


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--manifest":
        return check_manifest(Path(sys.argv[2]))
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    entries, problems = registry.check(root)
    for problem in problems:
        print(f"PROBLEM  {problem}")
    print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'} valid, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
