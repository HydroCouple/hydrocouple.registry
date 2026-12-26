#!/usr/bin/env python3
"""Check every entry in the registry. Exit status 1 if any problem is found.

    python tools/validate.py [registry folder]
"""
import sys
from pathlib import Path

import registry


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    entries, problems = registry.check(root)
    for problem in problems:
        print(f"PROBLEM  {problem}")
    print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'} valid, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
