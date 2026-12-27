#!/usr/bin/env python3
"""Check that the packages a manifest names are real and belong to its repository.

    python tools/packages.py MANIFEST.json https://github.com/OWNER/REPOSITORY

For each part installed with pip or npm, this asks pypi.org or registry.npmjs.org
whether that exact version exists, and who published it:

    confirmed   PyPI or npm recorded that every file was built and published by a
                GitHub workflow of the listed repository.
    stated      the package only says that it comes from the listed repository.

A package that does not exist, was withdrawn, or names another repository is a
problem. This proves where a package comes from. It does not check what it does,
so it does not make a component Verified.
"""
from __future__ import annotations

import base64
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

MAX_BYTES = 8 << 20
PINNED = {
    "pip": re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)==([0-9][A-Za-z0-9.+!-]*)$"),
    "npm": re.compile(r"^((?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*)@([0-9][A-Za-z0-9.+-]*)$"),
}


def split_requirement(method: str, requirement: str) -> tuple[str, str] | None:
    """The name and exact version, or None when the requirement does not name one version."""
    found = PINNED[method].match(requirement)
    return (found[1], found[2]) if found else None


def read_json(url: str):
    """The JSON at `url`, or None when the server says there is no such thing."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "hydrocouple-registry", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise
    if len(data) > MAX_BYTES:
        raise ValueError(f"{url} is larger than {MAX_BYTES} bytes")
    return json.loads(data)


def _repository(url) -> str:
    """owner/name of a GitHub address, in lower case, or an empty string."""
    found = re.match(r"^(?:git\+)?(?:https|git|ssh)://(?:git@)?github\.com/([^/\s]+/[^/\s#?]+)", str(url or ""))
    return re.sub(r"\.git$", "", found[1]).lower() if found else ""


def _pypi(name: str, version: str, read):
    """(stated repositories, builder of each file, page), or a problem as text."""
    release = read(f"https://pypi.org/pypi/{quote(name)}/{quote(version)}/json")
    if release is None:
        return "PyPI has no such version"
    files = release["urls"]
    if not files:
        return "this version has no files on PyPI"
    if any(f["yanked"] for f in files):
        return "this version was withdrawn (yanked) on PyPI"

    def builders(file) -> set[str]:
        found = read(f"https://pypi.org/integrity/{quote(name)}/{quote(version)}/{quote(file['filename'])}/provenance")
        publishers = [b["publisher"] for b in (found or {}).get("attestation_bundles", [])]
        return {p["repository"].lower() if p.get("kind") == "GitHub" else "" for p in publishers}

    with ThreadPoolExecutor(8) as pool:
        built = list(pool.map(builders, files))
    stated = {_repository(link) for link in (release["info"].get("project_urls") or {}).values()}
    return stated - {""}, built, f"https://pypi.org/project/{name}/{version}/"


def _npm(name: str, version: str, read):
    """The same for npm, where one version is one file."""
    release = read(f"https://registry.npmjs.org/{quote(name, safe='@')}/{quote(version)}")
    if release is None:
        return "npm has no such version"
    if release.get("deprecated"):
        return "this version was withdrawn (deprecated) on npm"
    found = read(f"https://registry.npmjs.org/-/npm/v1/attestations/{quote(name, safe='@')}@{quote(version)}")
    built = set()
    for item in (found or {}).get("attestations", []):
        if item["predicateType"].startswith("https://slsa.dev/provenance/"):
            statement = json.loads(base64.b64decode(item["bundle"]["dsseEnvelope"]["payload"]))
            source = statement["predicate"]["buildDefinition"]["externalParameters"]["workflow"]["repository"]
            built.add(_repository(source))
    source = release.get("repository")
    stated = {_repository(source.get("url") if isinstance(source, dict) else source)}
    return stated - {""}, [built], f"https://www.npmjs.com/package/{name}/v/{version}"


def check_packages(manifest: dict, repository: str, read=read_json) -> tuple[list[dict], list[str]]:
    """What was found for each package of a valid manifest, and the problems.

    Raises OSError or ValueError when the package server cannot be read.
    """
    wanted = _repository(repository)
    results: list[dict] = []
    problems: list[str] = []
    for part in manifest["parts"]:
        install = part.get("install")
        if not install:
            continue
        name, version = split_requirement(install["method"], install["requirement"])
        try:
            found = {"pip": _pypi, "npm": _npm}[install["method"]](name, version, read)
        except (KeyError, TypeError, AttributeError) as err:
            raise ValueError(f"unexpected answer about {install['requirement']} ({err!r})") from err
        if isinstance(found, str):
            problems.append(f"{install['requirement']}: {found}")
            continue
        stated, built, page = found
        others = set().union(*built) - {wanted}
        if others:
            problems.append(f"{install['requirement']}: was not published from {repository}")
        elif all(b == {wanted} for b in built):
            results.append({"requirement": install["requirement"], "page": page, "source": "confirmed"})
        elif wanted in stated:
            results.append({"requirement": install["requirement"], "page": page, "source": "stated"})
        else:
            problems.append(f"{install['requirement']}: does not name {repository} as its source")
    return results, problems


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print(__doc__)
        return 2
    import registry
    root = Path(__file__).resolve().parent.parent
    manifest = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    problems = registry.manifest_problems(root, manifest, manifest.get("id", ""), "components")
    results: list[dict] = []
    if not problems:
        results, problems = check_packages(manifest, arguments[1])
    for item in results:
        print(f"{item['source']:<10} {item['requirement']}  {item['page']}")
    for problem in problems:
        print(f"PROBLEM    {problem}")
    if not results and not problems:
        print("The manifest names no package on PyPI or npm.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
