"""Checks shared by the HydroCouple Registry tools.

Python 3.11 or later, standard library only.
"""
from __future__ import annotations

import datetime
import json
import re
import tomllib
from pathlib import Path

import packages

ENTRY_DIRS = ("components", "skills")
ENTRY_KEYS = ("id", "repository", "maintainers", "function", "domains", "keywords")
RESERVED_PREFIX = "org.hydrocouple."
FOUNDATION_REPOSITORIES = "https://github.com/HydroCouple/"
FIRST_PARTY_TIERS = ("built-in", "bundled", "official")
DEFAULT_TIER = "community"
MANIFEST_SCHEMA = "component-1.schema.json"
INDEX_SCHEMA = "index-1.schema.json"

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")
REPOSITORY_RE = re.compile(r"^https://github\.com/[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9][A-Za-z0-9-]*(/[A-Za-z0-9._-]+)?$")
KEYWORD_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
VERSION_RE = re.compile(r"^[0-9][A-Za-z0-9.+-]*$")
# Words a keyword may not contain: they claim a check or a standing that only the registry gives.
CLAIM_WORDS = {"approved", "bundled", "certified", "endorsed", "official", "recommended", "trusted",
               "verified"}
REVOCATION_KEYS = ("id", "version", "date", "reason")

# ---------------------------------------------------------------------------
# A small JSON Schema checker. It supports only the keywords below, and refuses
# a schema that uses any other, so a schema can never ask for a check that is
# silently skipped.
# ---------------------------------------------------------------------------
_KEYWORDS = {
    "$schema", "$defs", "$ref", "title", "description",
    "type", "const", "enum", "pattern", "minLength", "maxLength", "minimum",
    "required", "properties", "additionalProperties",
    "items", "minItems", "maxItems", "uniqueItems",
}
_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
          "boolean": bool, "null": type(None)}


def _is_type(value, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, _TYPES[name])


def schema_problems(value, schema_file: Path, where: str = "$") -> list[str]:
    """Problems found in `value` when checked against the schema in `schema_file`."""
    root = json.loads(schema_file.read_text(encoding="utf-8"))
    return _check(value, root, root, schema_file.parent, where)


def _check(value, schema: dict, root: dict, schema_dir: Path, where: str) -> list[str]:
    unknown = set(schema) - _KEYWORDS
    if unknown:
        raise ValueError(f"schema uses unsupported keyword(s): {sorted(unknown)}")
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref.startswith("#/$defs/"):
            return _check(value, root["$defs"][ref[8:]], root, schema_dir, where)
        other = json.loads((schema_dir / ref).read_text(encoding="utf-8"))
        return _check(value, other, other, schema_dir, where)

    out: list[str] = []
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(value, n) for n in names):
            return [f"{where}: expected {' or '.join(names)}"]
    if "const" in schema and value != schema["const"]:
        out.append(f"{where}: must be {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{where}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{where}: {value!r} does not match {schema['pattern']}")
        if len(value) < schema.get("minLength", 0):
            out.append(f"{where}: shorter than {schema['minLength']} characters")
        if len(value) > schema.get("maxLength", len(value)):
            out.append(f"{where}: longer than {schema['maxLength']} characters")
    if _is_type(value, "integer") and value < schema.get("minimum", value):
        out.append(f"{where}: less than {schema['minimum']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                out.append(f"{where}: missing '{key}'")
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in properties:
                out += _check(item, properties[key], root, schema_dir, f"{where}.{key}")
            elif extra is False:
                out.append(f"{where}: '{key}' is not allowed")
            elif isinstance(extra, dict):
                out += _check(item, extra, root, schema_dir, f"{where}.{key}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            out.append(f"{where}: fewer than {schema['minItems']} item(s)")
        if len(value) > schema.get("maxItems", len(value)):
            out.append(f"{where}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            out.append(f"{where}: items repeat")
        if "items" in schema:
            for i, item in enumerate(value):
                out += _check(item, schema["items"], root, schema_dir, f"{where}[{i}]")
    return out


# ---------------------------------------------------------------------------
# The registry itself
# ---------------------------------------------------------------------------
def manifest_problems(root: Path, manifest, entry_id: str, entry_dir: str) -> list[str]:
    """Problems in a release manifest, for the entry it belongs to."""
    out = schema_problems(manifest, root / "schema" / MANIFEST_SCHEMA)
    if out:
        return out
    if manifest["id"] != entry_id:
        out.append(f"manifest id {manifest['id']!r} is not the entry's id {entry_id!r}")
    if entry_dir == "skills" and any(p["kind"] != "agent-skill" for p in manifest["parts"]):
        out.append("an entry under skills/ may hold agent-skill parts only")
    for i, part in enumerate(manifest["parts"]):
        if part["kind"] == "web-app" and "launch" not in part:
            out.append(f"$.parts[{i}]: a web-app needs 'launch', the address it opens at")
        elif part["kind"] != "web-app" and "launch" in part:
            out.append(f"$.parts[{i}]: only a web-app has 'launch'")
        install = part.get("install")
        if install and not packages.split_requirement(install["method"], install["requirement"]):
            out.append(f"$.parts[{i}].install: name one exact version, such as name==1.2.0 for pip "
                       "or name@1.2.0 for npm")
        if part["kind"] == "library" and not install and not part.get("artifacts"):
            out.append(f"$.parts[{i}]: a library needs 'install' or 'artifacts'")
    return out


def _entry_problems(entry: dict, stem: str, categories: dict) -> list[str]:
    out: list[str] = []
    if "tier" in entry:
        out.append("'tier' is set by the registry in tiers.toml, never in an entry")
    for key in sorted(set(entry) - set(ENTRY_KEYS) - {"tier"}):
        out.append(f"unknown key '{key}'")
    for key in ENTRY_KEYS:
        if key not in entry:
            out.append(f"missing '{key}'")
    if out:
        return out

    ident, repository = entry["id"], entry["repository"]
    if not isinstance(ident, str) or not ID_RE.match(ident) or "." not in ident:
        out.append(f"id {ident!r} is not a reverse-DNS name matching {ID_RE.pattern}")
    elif ident != stem:
        out.append(f"id {ident!r} must equal the file name {stem!r}")
    if not isinstance(repository, str) or not REPOSITORY_RE.match(repository):
        out.append(f"repository {repository!r} must be https://github.com/<owner>/<name>")
    elif (isinstance(ident, str) and ident.lower().startswith(RESERVED_PREFIX)
          and not repository.startswith(FOUNDATION_REPOSITORIES)):
        out.append(f"the {RESERVED_PREFIX}* namespace is reserved for HydroCouple repositories")

    maintainers = entry["maintainers"]
    if (not isinstance(maintainers, list) or not maintainers
            or not all(isinstance(m, str) and HANDLE_RE.match(m) for m in maintainers)):
        out.append("maintainers must be a non-empty list of GitHub handles such as \"@name\"")
    if entry["function"] not in categories["functions"]:
        out.append(f"function {entry['function']!r} is not in categories.toml")
    domains = entry["domains"]
    if not isinstance(domains, list):
        out.append("domains must be a list")
    else:
        for domain in domains:
            if domain not in categories["domains"]:
                out.append(f"domain {domain!r} is not in categories.toml")
    keywords = entry["keywords"]
    if (not isinstance(keywords, list) or len(keywords) > 10
            or not all(isinstance(k, str) and KEYWORD_RE.match(k) for k in keywords)):
        out.append("keywords must be at most 10 short lower-case words (a-z, 0-9, hyphen)")
    else:
        for keyword in keywords:
            if keyword == "built-in" or CLAIM_WORDS & set(keyword.split("-")):
                out.append(f"keyword {keyword!r} claims a standing; only the registry sets that")
    return out


def read_revocations(root: Path) -> tuple[list[dict], list[str]]:
    """The versions revocations.toml lists, in index order, and the problems in that file.

    An id need not be registered: a version stays revoked after its component is removed.
    """
    name = "revocations.toml"
    path = root / name
    if not path.exists():
        return [], []
    try:
        listed = tomllib.loads(path.read_text(encoding="utf-8")).get("revoked", [])
    except tomllib.TOMLDecodeError as err:
        return [], [f"{name}: not valid TOML ({err})"]
    if not isinstance(listed, list):
        return [], [f"{name}: write each revoked version as a [[revoked]] table"]
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    revoked: list[dict] = []
    for number, item in enumerate(listed, start=1):
        where = f"{name}: entry {number}"
        if not isinstance(item, dict) or sorted(item) != sorted(REVOCATION_KEYS):
            problems.append(f"{where}: needs exactly {', '.join(REVOCATION_KEYS)}")
            continue
        ident, version, date, reason = (item[key] for key in REVOCATION_KEYS)
        found = []
        if not (isinstance(ident, str) and ID_RE.match(ident) and len(ident) <= 128):
            found.append("id is not a valid identifier")
        if not (isinstance(version, str) and VERSION_RE.match(version) and len(version) <= 64):
            found.append("version is not a valid version")
        try:
            if not isinstance(date, str) or datetime.date.fromisoformat(date).isoformat() != date:
                raise ValueError
        except ValueError:
            found.append("date must be a day written YYYY-MM-DD")
        if not (isinstance(reason, str) and 10 <= len(reason) <= 300
                and reason == reason.strip() and "\n" not in reason):
            found.append("reason must be one line of 10 to 300 characters")
        if not found:
            key = (ident.lower(), version)
            if key in seen:
                found.append(f"{ident} {version} is listed twice")
            seen.add(key)
        if found:
            problems += [f"{where}: {p}" for p in found]
        else:
            revoked.append({key: item[key] for key in REVOCATION_KEYS})
    return sorted(revoked, key=lambda r: (r["id"].lower(), r["version"])), problems


def check(root: Path) -> tuple[list[dict], list[str]]:
    """Read the registry at `root`.

    Returns the entries that passed and a list of problems. Each entry is a
    dict with `dir`, `entry`, `tier` and `manifest` (the manifest kept in the
    registry, or None when it is to be read from the author's release).
    """
    problems: list[str] = []
    categories = tomllib.loads((root / "categories.toml").read_text(encoding="utf-8"))
    tiers = tomllib.loads((root / "tiers.toml").read_text(encoding="utf-8")).get("tiers", {})

    schema = json.loads((root / "schema" / MANIFEST_SCHEMA).read_text(encoding="utf-8"))
    schema_kinds = schema["$defs"]["part"]["properties"]["kind"]["enum"]
    if sorted(schema_kinds) != sorted(categories["kinds"]):
        problems.append(f"schema/{MANIFEST_SCHEMA}: kinds differ from categories.toml")

    entries: list[dict] = []
    seen: dict[str, str] = {}
    for entry_dir in ENTRY_DIRS:
        folder = root / entry_dir
        for path in sorted(folder.glob("*.toml")):
            name = f"{entry_dir}/{path.name}"
            try:
                entry = tomllib.loads(path.read_text(encoding="utf-8"))
            except tomllib.TOMLDecodeError as err:
                problems.append(f"{name}: not valid TOML ({err})")
                continue
            found = _entry_problems(entry, path.stem, categories)
            ident = entry.get("id")
            if isinstance(ident, str):
                if ident.lower() in seen:
                    found.append(f"id is already registered in {seen[ident.lower()]}")
                seen.setdefault(ident.lower(), name)

            manifest = None
            manifest_path = path.with_name(path.stem + ".manifest.json")
            if manifest_path.exists() and not found:
                manifest_name = f"{entry_dir}/{manifest_path.name}"
                if not ident.lower().startswith(RESERVED_PREFIX):
                    found.append(f"{manifest_name}: only {RESERVED_PREFIX}* entries may keep "
                                 "their manifest in the registry; publish it with your release")
                else:
                    try:
                        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    except json.JSONDecodeError as err:
                        found.append(f"{manifest_name}: not valid JSON ({err})")
                    else:
                        found += [f"{manifest_name}: {p}" for p in
                                  manifest_problems(root, manifest, ident, entry_dir)]
            if found:
                problems += [p if p.startswith(entry_dir + "/") else f"{name}: {p}" for p in found]
            else:
                entries.append({"dir": entry_dir, "entry": entry, "manifest": manifest,
                                "tier": tiers.get(ident, DEFAULT_TIER)})
        for path in sorted(folder.glob("*.manifest.json")):
            if not path.with_name(path.name[:-len(".manifest.json")] + ".toml").exists():
                problems.append(f"{entry_dir}/{path.name}: no entry with this id")

    for ident, tier in sorted(tiers.items()):
        if ident.lower() not in seen:
            problems.append(f"tiers.toml: {ident!r} is not a registered id")
        elif tier not in FIRST_PARTY_TIERS:
            problems.append(f"tiers.toml: {ident!r} has tier {tier!r}; only "
                            f"{', '.join(FIRST_PARTY_TIERS)} can be set here for now")
        elif not ident.lower().startswith(RESERVED_PREFIX):
            problems.append(f"tiers.toml: {tier!r} is for {RESERVED_PREFIX}* entries only")

    revoked, found = read_revocations(root)
    problems += found
    withdrawn = {(r["id"].lower(), r["version"]) for r in revoked}
    for item in entries:
        manifest = item["manifest"]
        if manifest and (item["entry"]["id"].lower(), manifest.get("version")) in withdrawn:
            problems.append(f"{item['dir']}/{item['entry']['id']}.manifest.json: version "
                            f"{manifest['version']} is revoked; list another version or "
                            "remove the entry")
    return entries, problems
