"""Tests for the registry tools.

    python -m unittest discover -s tests -v

Every file a test writes goes under tests/output/, where it can be read afterwards.
"""
import json
import shutil
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "tests" / "output"
sys.path.insert(0, str(ROOT / "tools"))

import build_index  # noqa: E402
import registry  # noqa: E402

GOOD_ENTRY = {
    "id": "org.example.rain",
    "repository": "https://github.com/example/rain",
    "maintainers": ["@example"],
    "function": "uncertainty",
    "domains": ["hydrology", "forcing"],
    "keywords": ["ensemble", "radar"],
}
GOOD_MANIFEST = {
    "schema": "hydrocouple.component/1",
    "id": "org.example.rain",
    "caption": "Rainfall Ensemble",
    "description": "Ensemble rainfall forcing.",
    "version": "1.2.0",
    "vendor": "Example Lab",
    "license": "Apache-2.0",
    "parts": [{
        "kind": "model-component",
        "artifacts": [{"platform": "linux", "arch": "x86_64",
                       "url": "https://github.com/example/rain/releases/download/v1.2.0/rain.zip",
                       "sha256": "0" * 64, "size": 1024}],
    }],
}


def toml_text(entry: dict) -> str:
    return "".join(f"{key} = {json.dumps(value)}\n" for key, value in entry.items())


def make_registry(case: str, files: dict[str, str], tiers: str = "[tiers]\n") -> Path:
    """A small registry under tests/output/<case> holding only `files`."""
    root = OUTPUT / case
    shutil.rmtree(root, ignore_errors=True)
    for folder in registry.ENTRY_DIRS:
        (root / folder).mkdir(parents=True)
    shutil.copytree(ROOT / "schema", root / "schema")
    shutil.copy(ROOT / "categories.toml", root / "categories.toml")
    (root / "tiers.toml").write_text(tiers, encoding="utf-8")
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


class TheRegistryItself(unittest.TestCase):
    def test_every_entry_is_valid(self):
        entries, problems = registry.check(ROOT)
        self.assertEqual(problems, [])
        self.assertGreater(len(entries), 0)

    def test_index_matches_its_schema_and_is_reproducible(self):
        first, _ = build_index.build_index(ROOT, 7, "2026-12-25")
        second, _ = build_index.build_index(ROOT, 7, "2026-12-25")
        OUTPUT.mkdir(parents=True, exist_ok=True)
        (OUTPUT / "index.json").write_bytes(build_index.to_bytes(first))
        self.assertEqual(build_index.to_bytes(first), build_index.to_bytes(second))
        self.assertEqual(registry.schema_problems(first, ROOT / "schema" / registry.INDEX_SCHEMA), [])
        entries, _ = registry.check(ROOT)
        listed = [c["id"] for c in first["components"]]
        kept_here = [e["entry"]["id"] for e in entries if e["manifest"] is not None]
        self.assertEqual(sorted(listed), sorted(kept_here))
        self.assertTrue(all("tier" not in c["manifest"] for c in first["components"]))


class EntriesThatMustBeRefused(unittest.TestCase):
    def refused(self, case: str, expected: str, entry=None, name=None, extra=None, tiers="[tiers]\n"):
        entry = GOOD_ENTRY if entry is None else entry
        files = {name or f"components/{entry.get('id', 'x')}.toml": toml_text(entry)}
        files.update(extra or {})
        _, problems = registry.check(make_registry(case, files, tiers))
        self.assertTrue(any(expected in p for p in problems), f"{expected!r} not in {problems}")

    def test_a_good_third_party_entry_passes(self):
        root = make_registry("good", {"components/org.example.rain.toml": toml_text(GOOD_ENTRY)})
        entries, problems = registry.check(root)
        self.assertEqual(problems, [])
        self.assertEqual(entries[0]["tier"], "community")

    def test_id_pattern(self):
        self.refused("bad_id", "reverse-DNS", {**GOOD_ENTRY, "id": "9rain"}, "components/9rain.toml")

    def test_id_without_a_namespace(self):
        self.refused("bare_id", "reverse-DNS", {**GOOD_ENTRY, "id": "rain"}, "components/rain.toml")

    def test_file_name_differs_from_id(self):
        self.refused("wrong_file", "must equal the file name", name="components/org.example.other.toml")

    def test_unknown_function(self):
        self.refused("bad_function", "function 'magic'", {**GOOD_ENTRY, "function": "magic"})

    def test_unknown_domain(self):
        self.refused("bad_domain", "domain 'space'", {**GOOD_ENTRY, "domains": ["space"]})

    def test_author_sets_a_tier(self):
        self.refused("author_tier", "never in an entry", {**GOOD_ENTRY, "tier": "verified"})

    def test_unknown_key(self):
        self.refused("unknown_key", "unknown key 'homepage'", {**GOOD_ENTRY, "homepage": "x"})

    def test_missing_key(self):
        entry = {k: v for k, v in GOOD_ENTRY.items() if k != "maintainers"}
        self.refused("missing_key", "missing 'maintainers'", entry)

    def test_reserved_namespace(self):
        entry = {**GOOD_ENTRY, "id": "org.hydrocouple.fake"}
        self.refused("reserved", "reserved for HydroCouple", entry)

    def test_repository_not_https_github(self):
        self.refused("bad_repository", "must be https://github.com",
                     {**GOOD_ENTRY, "repository": "http://example.org/rain"})

    def test_repository_with_credentials_or_query(self):
        self.refused("repository_query", "must be https://github.com",
                     {**GOOD_ENTRY, "repository": "https://github.com/example/rain?token=1"})

    def test_no_maintainers(self):
        self.refused("no_maintainers", "non-empty list", {**GOOD_ENTRY, "maintainers": []})

    def test_bad_keyword(self):
        self.refused("bad_keyword", "keywords must be", {**GOOD_ENTRY, "keywords": ["Two Words"]})

    def test_same_id_in_both_folders(self):
        self.refused("duplicate", "already registered",
                     extra={"skills/org.example.rain.toml": toml_text(GOOD_ENTRY)})

    def test_third_party_manifest_kept_in_the_registry(self):
        self.refused("inline_third_party", "publish it with your release",
                     extra={"components/org.example.rain.manifest.json": json.dumps(GOOD_MANIFEST)})

    def test_manifest_without_an_entry(self):
        root = make_registry("stray_manifest",
                             {"components/org.example.rain.manifest.json": json.dumps(GOOD_MANIFEST)})
        self.assertTrue(any("no entry with this id" in p for p in registry.check(root)[1]))

    def test_tier_for_an_unregistered_id(self):
        self.refused("tier_unknown_id", "is not a registered id",
                     tiers='[tiers]\n"org.example.ghost" = "bundled"\n')

    def test_first_party_tier_for_a_third_party(self):
        self.refused("tier_third_party", "entries only",
                     tiers='[tiers]\n"org.example.rain" = "bundled"\n')

    def test_verified_cannot_be_set_yet(self):
        self.refused("tier_verified", "can be set here for now",
                     tiers='[tiers]\n"org.example.rain" = "verified"\n')


class Manifests(unittest.TestCase):
    def first_party(self, case: str, manifest: dict, folder: str = "components"):
        entry = {**GOOD_ENTRY, "id": "org.hydrocouple.demo",
                 "repository": "https://github.com/HydroCouple/demo"}
        manifest = {**manifest, "id": manifest.get("id", "org.hydrocouple.demo")}
        return registry.check(make_registry(case, {
            f"{folder}/org.hydrocouple.demo.toml": toml_text(entry),
            f"{folder}/org.hydrocouple.demo.manifest.json": json.dumps(manifest)}))

    def test_good_manifest(self):
        entries, problems = self.first_party("manifest_good", {**GOOD_MANIFEST, "id": "org.hydrocouple.demo"})
        self.assertEqual(problems, [])
        self.assertIsNotNone(entries[0]["manifest"])

    def test_missing_license(self):
        manifest = {k: v for k, v in GOOD_MANIFEST.items() if k not in ("license", "id")}
        _, problems = self.first_party("manifest_no_license", manifest)
        self.assertTrue(any("missing 'license'" in p for p in problems), problems)

    def test_manifest_states_a_tier(self):
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "tier": "verified"}
        _, problems = self.first_party("manifest_tier", manifest)
        self.assertTrue(any("'tier' is not allowed" in p for p in problems), problems)

    def test_manifest_for_another_id(self):
        _, problems = self.first_party("manifest_other_id", {**GOOD_MANIFEST, "id": "org.hydrocouple.other"})
        self.assertTrue(any("is not the entry's id" in p for p in problems), problems)

    def test_bad_checksum(self):
        part = {"kind": "adapter", "artifacts": [{"platform": "any", "url": "https://x.example/a.zip",
                                                  "sha256": "abc", "size": 10}]}
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "parts": [part]}
        _, problems = self.first_party("manifest_bad_sha", manifest)
        self.assertTrue(any("sha256" in p for p in problems), problems)

    def test_artifact_not_https(self):
        part = {"kind": "adapter", "artifacts": [{"platform": "any", "url": "http://x.example/a.zip",
                                                  "sha256": "0" * 64, "size": 10}]}
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "parts": [part]}
        _, problems = self.first_party("manifest_http", manifest)
        self.assertTrue(any(".url" in p for p in problems), problems)

    def test_unknown_kind(self):
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "parts": [{"kind": "driver"}]}
        _, problems = self.first_party("manifest_bad_kind", manifest)
        self.assertTrue(any("'driver' is not one of" in p for p in problems), problems)

    def test_skills_folder_takes_skills_only(self):
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo"}
        _, problems = self.first_party("skills_non_skill", manifest, folder="skills")
        self.assertTrue(any("agent-skill parts only" in p for p in problems), problems)

    def test_schema_kinds_equal_the_category_list(self):
        _, problems = registry.check(ROOT)
        self.assertFalse(any("kinds differ" in p for p in problems))

    def test_unsupported_schema_keyword_is_an_error(self):
        schema = OUTPUT / "unsupported.schema.json"
        OUTPUT.mkdir(parents=True, exist_ok=True)
        schema.write_text(json.dumps({"oneOf": [{"type": "string"}]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            registry.schema_problems("x", schema)


class Harvest(unittest.TestCase):
    def build(self, case: str, fetch):
        root = make_registry(case, {"components/org.example.rain.toml": toml_text(GOOD_ENTRY)})
        index, notes = build_index.build_index(root, 3, "2026-12-25", fetch)
        (root / "index.json").write_bytes(build_index.to_bytes(index))
        return index, notes

    def test_release_manifest_is_listed_as_community(self):
        index, notes = self.build("harvest_good", lambda repository, ident: GOOD_MANIFEST)
        self.assertEqual(notes, [])
        self.assertEqual([(c["id"], c["tier"]) for c in index["components"]],
                         [("org.example.rain", "community")])

    def test_release_manifest_for_another_id_is_left_out(self):
        index, notes = self.build("harvest_other_id",
                                  lambda repository, ident: {**GOOD_MANIFEST,
                                                             "id": "org.example.other"})
        self.assertEqual(index["components"], [])
        self.assertIn("not valid", notes[0])

    def test_invalid_release_manifest_is_left_out(self):
        index, notes = self.build("harvest_invalid",
                                  lambda repository, ident: {"id": "org.example.rain"})
        self.assertEqual(index["components"], [])
        self.assertIn("not valid", notes[0])

    def test_unreachable_release_is_left_out(self):
        def fetch(repository, ident):
            raise OSError("HTTP Error 404: Not Found")
        index, notes = self.build("harvest_unreachable", fetch)
        self.assertEqual(index["components"], [])
        self.assertIn("no release manifest could be read", notes[0])

    def test_offline_makes_no_request(self):
        index, notes = self.build("harvest_offline", None)
        self.assertEqual(index["components"], [])
        self.assertIn("offline", notes[0])


class ReleaseAssets(unittest.TestCase):
    """Which file of a release is read. `read` stands in for the network."""
    BASE = "https://github.com/example/rain/releases/latest/download/"
    OWN = BASE + "org.example.rain.hydrocouple-component.json"
    PLAIN = BASE + "hydrocouple-component.json"

    def fetch(self, assets: dict, ident: str = "org.example.rain"):
        """Fetch from a release holding `assets` (url -> bytes, or an HTTP status to fail with)."""
        asked = []

        def read(url):
            asked.append(url)
            found = assets.get(url, 404)
            if isinstance(found, int):
                raise urllib.error.HTTPError(url, found, "refused", None, None)
            return found
        try:
            return build_index.fetch_release_manifest(GOOD_ENTRY["repository"], ident, read), asked
        except (OSError, ValueError) as err:
            return err, asked

    def test_the_file_named_for_the_id_is_read_first(self):
        manifest, asked = self.fetch({self.OWN: json.dumps(GOOD_MANIFEST).encode(),
                                      self.PLAIN: b"not read"})
        self.assertEqual(manifest, GOOD_MANIFEST)
        self.assertEqual(asked, [self.OWN])

    def test_the_plain_name_is_read_when_no_file_is_named_for_the_id(self):
        manifest, asked = self.fetch({self.PLAIN: json.dumps(GOOD_MANIFEST).encode()})
        self.assertEqual(manifest, GOOD_MANIFEST)
        self.assertEqual(asked, [self.OWN, self.PLAIN])

    def test_a_release_with_neither_file_is_an_error(self):
        err, asked = self.fetch({})
        self.assertIsInstance(err, urllib.error.HTTPError)
        self.assertEqual(err.code, 404)
        self.assertEqual(asked, [self.OWN, self.PLAIN])

    def test_a_failure_other_than_not_found_is_not_hidden_by_the_plain_name(self):
        err, asked = self.fetch({self.OWN: 503, self.PLAIN: json.dumps(GOOD_MANIFEST).encode()})
        self.assertIsInstance(err, urllib.error.HTTPError)
        self.assertEqual(err.code, 503)
        self.assertEqual(asked, [self.OWN])

    def test_a_file_over_the_size_limit_is_refused(self):
        err, _ = self.fetch({self.OWN: b" " * (build_index.MAX_MANIFEST_BYTES + 1)})
        self.assertIsInstance(err, ValueError)
        self.assertIn("org.example.rain.hydrocouple-component.json is larger", str(err))

    def test_two_components_of_one_repository_are_each_listed_from_their_own_file(self):
        snow = {**GOOD_ENTRY, "id": "org.example.snow"}
        snow_manifest = {**GOOD_MANIFEST, "id": "org.example.snow", "caption": "Snowmelt"}
        assets = {self.OWN: json.dumps(GOOD_MANIFEST).encode(),
                  self.BASE + "org.example.snow.hydrocouple-component.json":
                      json.dumps(snow_manifest).encode()}
        root = make_registry("harvest_two_in_one_repository", {
            "components/org.example.rain.toml": toml_text(GOOD_ENTRY),
            "components/org.example.snow.toml": toml_text(snow)})
        index, notes = build_index.build_index(
            root, 3, "2026-12-25",
            lambda repository, ident: build_index.fetch_release_manifest(
                repository, ident, lambda url: assets[url]))
        (root / "index.json").write_bytes(build_index.to_bytes(index))
        self.assertEqual(notes, [])
        self.assertEqual([(c["id"], c["manifest"]["caption"]) for c in index["components"]],
                         [("org.example.rain", "Rainfall Ensemble"),
                          ("org.example.snow", "Snowmelt")])

    def test_a_plain_file_for_another_component_of_the_repository_is_left_out(self):
        root = make_registry("harvest_plain_file_is_anothers", {
            "components/org.example.snow.toml":
                toml_text({**GOOD_ENTRY, "id": "org.example.snow"})})
        asked = []

        def read(url):
            asked.append(url)
            if url != self.PLAIN:
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
            return json.dumps(GOOD_MANIFEST).encode()
        index, notes = build_index.build_index(
            root, 3, "2026-12-25",
            lambda repository, ident: build_index.fetch_release_manifest(repository, ident, read))
        self.assertEqual(index["components"], [])
        self.assertIn("not valid", notes[0])
        self.assertEqual(asked[-1], self.PLAIN)


if __name__ == "__main__":
    unittest.main()
