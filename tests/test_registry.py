"""Tests for the registry tools.

    python -m unittest discover -s tests -v

Every file a test writes goes under tests/output/, where it can be read afterwards.
"""
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "tests" / "output"
sys.path.insert(0, str(ROOT / "tools"))

import build_index  # noqa: E402
import packages  # noqa: E402
import registry  # noqa: E402
import release  # noqa: E402
import sign_index  # noqa: E402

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

    def test_keyword_cannot_claim_a_tier(self):
        for keyword in ("verified", "epa-approved", "built-in"):
            self.refused(f"keyword_{keyword}", "claims a standing", {**GOOD_ENTRY, "keywords": [keyword]})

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

    def test_official_is_first_party_only(self):
        self.refused("tier_official_third_party", "entries only",
                     tiers='[tiers]\n"org.example.rain" = "official"\n')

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

    def test_artifact_names_its_toolchain(self):
        def with_toolchain(case, toolchain):
            part = {"kind": "adapter", "compatibility": {"engineApi": "openswmm-engine-compat/1:" + "a" * 64},
                    "artifacts": [{"platform": "linux", "arch": "x86_64", "url": "https://x.example/a.zip",
                                   "sha256": "0" * 64, "size": 10, "toolchain": toolchain}]}
            manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "parts": [part]}
            return self.first_party(case, manifest)[1]
        self.assertEqual(with_toolchain("manifest_toolchain", "linux-x86_64-libstdc++"), [])
        problems = with_toolchain("manifest_bad_toolchain", "GCC 13")
        self.assertTrue(any(".toolchain" in p for p in problems), problems)

    def test_artifact_not_https(self):
        part = {"kind": "adapter", "artifacts": [{"platform": "any", "url": "http://x.example/a.zip",
                                                  "sha256": "0" * 64, "size": 10}]}
        manifest = {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", "parts": [part]}
        _, problems = self.first_party("manifest_http", manifest)
        self.assertTrue(any(".url" in p for p in problems), problems)

    def problems_with(self, case, **changes):
        return self.first_party(case, {**GOOD_MANIFEST, "id": "org.hydrocouple.demo", **changes})[1]

    def test_web_app_names_where_it_opens(self):
        page = "https://example.org/viewer/"
        self.assertEqual(self.problems_with("web_app", parts=[{"kind": "web-app", "launch": page}]), [])
        problems = self.problems_with("web_app_no_launch", parts=[{"kind": "web-app"}])
        self.assertTrue(any("needs 'launch'" in p for p in problems), problems)
        problems = self.problems_with("web_app_http", parts=[{"kind": "web-app", "launch": "http://x.example/"}])
        self.assertTrue(any(".launch" in p for p in problems), problems)
        problems = self.problems_with("launch_elsewhere", parts=[{"kind": "content-pack", "launch": page}])
        self.assertTrue(any("only a web-app" in p for p in problems), problems)

    def test_benchmark_pack_links_its_results(self):
        result = {"url": "https://github.com/example/rain/blob/v1.2.0/RESULTS.md", "testedWith": "EPA SWMM 5.2.4"}
        pack = [{"kind": "content-pack", "artifacts": [{**GOOD_MANIFEST["parts"][0]["artifacts"][0],
                                                        "platform": "any"}]}]
        self.assertEqual(self.problems_with("results", parts=pack, testResults=[result]), [])
        for case, bad, expected in (
                ("results_no_program", {"url": result["url"]}, "missing 'testedWith'"),
                ("results_http", {**result, "url": "http://x.example/r"}, ".url"),
                ("results_verdict", {**result, "passed": True}, "'passed' is not allowed")):
            problems = self.problems_with(case, testResults=[bad])
            self.assertTrue(any(expected in p for p in problems), problems)

    def test_documentation_is_an_https_address(self):
        self.assertEqual(self.problems_with("documentation", documentation="https://example.org/manual/"), [])
        problems = self.problems_with("documentation_http", documentation="http://example.org/manual/")
        self.assertTrue(any(".documentation" in p for p in problems), problems)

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

    def test_browser_tool_with_results_reaches_the_index(self):
        manifest = {**GOOD_MANIFEST, "parts": [{"kind": "web-app", "launch": "https://example.org/viewer/"}],
                    "testResults": [{"url": "https://example.org/r/1.2.0", "testedWith": "EPA SWMM 5.2.4"}]}
        index, notes = self.build("harvest_web_app", lambda repository, ident: manifest)
        self.assertEqual(notes, [])
        self.assertEqual(index["components"][0]["manifest"], manifest)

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


REPOSITORY = "https://github.com/example/rain"


def library(requirement: str, method: str = "pip") -> dict:
    return {**GOOD_MANIFEST, "parts": [{"kind": "library", "install": {"method": method, "requirement": requirement}}]}


def pypi(builders, links=None, yanked=False):
    """Answers like PyPI's for rain 1.2.0, with one file for each builder (None: no record)."""
    def read(url):
        if url.endswith("/pypi/rain/1.2.0/json"):
            return {"info": {"project_urls": links}, "urls": [{"filename": f"rain-{i}.whl", "yanked": yanked}
                                                              for i in range(len(builders))]}
        for i, builder in enumerate(builders):
            if url.endswith(f"/rain-{i}.whl/provenance") and builder:
                return {"attestation_bundles": [{"publisher": {"kind": "GitHub", "repository": builder}}]}
        return None
    return read


def npm(source, builder=None, **release):
    def read(url):
        if "/attestations/" not in url:
            return {"repository": {"url": source}, **release} if url.endswith("/@example%2Frain/1.2.0") else None
        if not builder:
            return None
        statement = {"predicate": {"buildDefinition": {"externalParameters": {"workflow": {"repository": builder}}}}}
        payload = base64.b64encode(json.dumps(statement).encode()).decode()
        return {"attestations": [{"predicateType": "https://slsa.dev/provenance/v1",
                                  "bundle": {"dsseEnvelope": {"payload": payload}}}]}
    return read


class Packages(unittest.TestCase):
    def outcome(self, read, manifest=None):
        found, problems = packages.check_packages(manifest or library("rain==1.2.0"), REPOSITORY, read)
        return [f["source"] for f in found] or problems[0]

    def test_pypi(self):
        links = {"Source": REPOSITORY + "/"}
        self.assertEqual(self.outcome(pypi(["Example/Rain", "example/rain"])), ["confirmed"])
        self.assertEqual(self.outcome(pypi(["example/rain", None], links)), ["stated"])
        self.assertIn("not published from", self.outcome(pypi(["example/rain", "other/rain"], links)))
        self.assertIn("does not name", self.outcome(pypi([None], {"Source": REPOSITORY + "-fork"})))
        self.assertIn("does not name", self.outcome(pypi([None])))
        self.assertIn("yanked", self.outcome(pypi(["example/rain"], links, yanked=True)))
        self.assertIn("no such version", self.outcome(pypi(["example/rain"]), library("rain==9.9.9")))

    def test_npm(self):
        manifest = library("@example/rain@1.2.0", "npm")
        source = "git+https://github.com/Example/rain.git"
        self.assertEqual(self.outcome(npm(source, REPOSITORY), manifest), ["confirmed"])
        self.assertEqual(self.outcome(npm(source), manifest), ["stated"])
        self.assertIn("not published from", self.outcome(npm(source, "https://github.com/other/rain"), manifest))
        self.assertIn("does not name", self.outcome(npm("https://github.com/other/rain"), manifest))
        self.assertIn("deprecated", self.outcome(npm(source, deprecated="use another"), manifest))

    def test_a_library_names_one_exact_version(self):
        schema_ok = lambda m: registry.manifest_problems(ROOT, m, m["id"], "components")  # noqa: E731
        self.assertEqual(schema_ok(library("rain==1.2.0")), [])
        self.assertEqual(schema_ok(library("@example/rain@1.2.0", "npm")), [])
        for bad, method in (("rain", "pip"), ("rain>=1.2", "pip"), ("rain==1.*", "pip"),
                            ("@example/rain@latest", "npm"), ("../rain@1.2.0", "npm")):
            self.assertTrue(any("one exact version" in p for p in schema_ok(library(bad, method))), bad)
        self.assertTrue(any("needs 'install' or 'artifacts'" in p
                            for p in schema_ok({**GOOD_MANIFEST, "parts": [{"kind": "library"}]})))

    def build(self, case, read):
        root = make_registry(case, {"components/org.example.rain.toml": toml_text(GOOD_ENTRY)})
        index, notes = build_index.build_index(root, 3, "2026-12-27", lambda r, i: library("rain==1.2.0"), read)
        (root / "index.json").write_bytes(build_index.to_bytes(index))
        return index["components"], notes

    def test_index_carries_the_result(self):
        listed, notes = self.build("package_confirmed", pypi(["example/rain"]))
        self.assertEqual((listed[0]["packages"][0]["source"], notes), ("confirmed", []))

    def test_package_of_another_project_is_left_out(self):
        listed, notes = self.build("package_other", pypi(["other/rain"]))
        self.assertEqual(listed, [])
        self.assertIn("not published from", notes[0])

    def test_unreachable_server_keeps_the_listing_without_a_result(self):
        def read(url):
            raise OSError("timed out")
        listed, notes = self.build("package_unreachable", read)
        self.assertNotIn("packages", listed[0])
        self.assertIn("could not be checked", notes[0])


def revocation(**changes) -> str:
    """The text of a revocations.toml with one entry, changed as asked; None drops a key."""
    entry = {"id": "org.example.rain", "version": "1.2.0", "date": "2026-12-26",
             "reason": "The release file was replaced after it was listed. Remove it."}
    entry.update(changes)
    return "[[revoked]]\n" + toml_text({k: v for k, v in entry.items() if v is not None})


class Revocations(unittest.TestCase):
    def registry_with(self, case: str, text: str | None, manifest: dict | None = None):
        files = {"components/org.example.rain.toml": toml_text(GOOD_ENTRY)}
        if text is not None:
            files["revocations.toml"] = text
        root = make_registry(case, files)
        fetch = (lambda repository, ident: manifest) if manifest else None
        return root, fetch

    def test_this_registry_revokes_nothing_yet(self):
        self.assertEqual(registry.read_revocations(ROOT), ([], []))
        index, _ = build_index.build_index(ROOT, 7, "2026-12-26")
        self.assertEqual(index["revoked"], [])

    def test_a_registry_without_the_file_revokes_nothing(self):
        root, _ = self.registry_with("revoked_no_file", None)
        self.assertEqual(registry.read_revocations(root), ([], []))
        self.assertEqual(build_index.build_index(root, 3, "2026-12-26")[0]["revoked"], [])

    def test_revoked_versions_are_in_the_index_in_order(self):
        text = (revocation(id="org.example.zebra", version="2.0.0")
                + revocation(version="1.2.0") + revocation(version="1.1.0"))
        root, fetch = self.registry_with("revoked_listed", text,
                                         {**GOOD_MANIFEST, "version": "1.3.0"})
        self.assertEqual(registry.check(root)[1], [])
        index, notes = build_index.build_index(root, 3, "2026-12-26", fetch)
        (root / "index.json").write_bytes(build_index.to_bytes(index))
        self.assertEqual(notes, [])
        self.assertEqual([(r["id"], r["version"]) for r in index["revoked"]],
                         [("org.example.rain", "1.1.0"), ("org.example.rain", "1.2.0"),
                          ("org.example.zebra", "2.0.0")])
        self.assertEqual(sorted(index["revoked"][0]), ["date", "id", "reason", "version"])
        # The component is still listed: its latest release is not a revoked one.
        self.assertEqual([c["manifest"]["version"] for c in index["components"]], ["1.3.0"])
        self.assertEqual(registry.schema_problems(index, ROOT / "schema" / registry.INDEX_SCHEMA), [])

    def test_a_version_stays_revoked_after_its_component_is_removed(self):
        root, _ = self.registry_with("revoked_unregistered", revocation(id="org.example.gone"))
        (root / "components" / "org.example.rain.toml").unlink()
        self.assertEqual(registry.check(root)[1], [])
        self.assertEqual(build_index.build_index(root, 3, "2026-12-26")[0]["revoked"][0]["id"],
                         "org.example.gone")

    def test_a_component_whose_latest_release_is_revoked_is_left_out(self):
        root, fetch = self.registry_with("revoked_latest", revocation(), GOOD_MANIFEST)
        index, notes = build_index.build_index(root, 3, "2026-12-26", fetch)
        self.assertEqual(index["components"], [])
        self.assertIn("1.2.0 is revoked", notes[0])
        self.assertEqual(len(index["revoked"]), 1)

    def test_a_revoked_version_kept_in_the_registry_is_a_problem(self):
        entry = {**GOOD_ENTRY, "id": "org.hydrocouple.rain",
                 "repository": "https://github.com/HydroCouple/rain"}
        root = make_registry("revoked_kept_manifest", {
            "components/org.hydrocouple.rain.toml": toml_text(entry),
            "components/org.hydrocouple.rain.manifest.json": json.dumps(
                {**GOOD_MANIFEST, "id": "org.hydrocouple.rain", "parts": [{"kind": "engine-io"}]}),
            "revocations.toml": revocation(id="org.hydrocouple.rain"),
        })
        problems = registry.check(root)[1]
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("version 1.2.0 is revoked", problems[0])

    def test_each_field_is_checked(self):
        cases = {
            "id": [dict(id="9bad"), dict(id="has space"), dict(id="a" * 129), dict(id=7)],
            "version": [dict(version="v1.2.0"), dict(version="1.2 0"), dict(version="1" * 65),
                        dict(version=1.2)],
            "date": [dict(date="26-12-2026"), dict(date="2026-13-01"), dict(date="2026-02-30"),
                     dict(date="2026-12-26T00:00:00"), dict(date=20261226)],
            "reason": [dict(reason="Bad."), dict(reason="x" * 301), dict(reason=" padded reason "),
                       dict(reason="two\nlines of reason")],
            "needs exactly": [dict(reason=None), dict(date=None), dict(severity="high")],
        }
        number = 0
        for word, changes in cases.items():
            for change in changes:
                number += 1
                with self.subTest(change=change):
                    root, _ = self.registry_with(f"revoked_bad_{number:02d}", revocation(**change))
                    revoked, problems = registry.read_revocations(root)
                    self.assertEqual(revoked, [])
                    self.assertEqual(len(problems), 1, problems)
                    self.assertIn(word, problems[0])
                    self.assertTrue(problems[0].startswith("revocations.toml: entry 1: "))
                    # The validator reports it, and no index is built from such a registry.
                    self.assertIn(problems[0], registry.check(root)[1])
                    with self.assertRaises(SystemExit):
                        build_index.build_index(root, 3, "2026-12-26")

    def test_a_version_listed_twice_is_a_problem(self):
        root, _ = self.registry_with("revoked_twice",
                                     revocation() + revocation(id="ORG.example.rain"))
        revoked, problems = registry.read_revocations(root)
        self.assertEqual(len(revoked), 1)
        self.assertIn("listed twice", problems[0])

    def test_a_file_of_another_shape_is_a_problem(self):
        for number, text in enumerate(['revoked = "org.example.rain 1.2.0"\n',
                                       '[revoked]\nid = "org.example.rain"\n',
                                       'revoked = ["org.example.rain"]\n',
                                       "[[revoked]\n"]):
            with self.subTest(text=text):
                root, _ = self.registry_with(f"revoked_shape_{number}", text)
                revoked, problems = registry.read_revocations(root)
                self.assertEqual(revoked, [])
                self.assertEqual(len(problems), 1, problems)
                self.assertTrue(problems[0].startswith("revocations.toml"))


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


# RFC 8032, section 7.1, tests 1 and 2: private keys that are published in that document,
# so they protect nothing. Each is (private seed, public key), in hexadecimal.
RFC_KEYS = {
    "first": ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
              "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"),
    "second": ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
               "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"),
}


def openssl_signs_ed25519() -> bool:
    try:
        return b"ED25519" in subprocess.run(["openssl", "list", "-signature-algorithms"],
                                            capture_output=True, check=False).stdout.upper()
    except FileNotFoundError:
        return False


@unittest.skipUnless(openssl_signs_ed25519(), "needs an openssl program that signs Ed25519")
class TheGuide(unittest.TestCase):
    """The example in CONTRIBUTING.md is one an author can copy."""

    def test_the_example_entry_and_manifest_pass_together(self):
        text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        manifest = json.loads(re.search(r"```json\n(\{\n  \"schema\".*?)```", text, re.S)[1])
        entry = re.search(r"```toml\n(.*?)```", text, re.S)[1]
        root = make_registry("guide", {f"components/{manifest['id']}.toml": entry})
        entries, problems = registry.check(root)
        self.assertEqual(problems, [])
        self.assertEqual(len(entries), 1)
        self.assertEqual(registry.manifest_problems(root, manifest, manifest["id"], "components"), [])

    def test_an_author_can_check_a_manifest(self):
        folder = OUTPUT / "manifest_check"
        folder.mkdir(parents=True, exist_ok=True)
        for name, manifest, code in (("good", GOOD_MANIFEST, 0),
                                     ("bad", {**GOOD_MANIFEST, "version": "v1"}, 1),
                                     ("list", [], 1)):
            path = folder / f"{name}.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            run = subprocess.run([sys.executable, str(ROOT / "tools/validate.py"), "--manifest",
                                  str(path)], capture_output=True, text=True)
            self.assertEqual(run.returncode, code, run.stdout + run.stderr)


class Releases(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(release.next_version("2026-12-28", []), "2026.12.28")
        self.assertEqual(release.next_version("2027-01-04", ["2026.12.28"]), "2027.01.04")
        self.assertEqual(release.next_version("2026-12-28", ["2026.12.28", "2026.12.28.1"]),
                         "2026.12.28.2")

    def test_notes(self):
        other = {**GOOD_ENTRY, "id": "org.example.other"}
        gone = {**GOOD_ENTRY, "id": "org.example.gone"}
        root = make_registry("release_notes", {
            "components/org.example.rain.toml": toml_text(GOOD_ENTRY),
            "components/org.example.gone.toml": toml_text(gone)})

        def commit():
            release.git("add", "-A", root=root)
            release.git("-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "-c", "commit.gpgsign=false", "commit", "-qm", "step", root=root)
            return release.git("rev-parse", "HEAD", root=root).strip()

        release.git("init", "-q", root=root)
        first = commit()
        (root / "components/org.example.gone.toml").unlink()
        (root / "components/org.example.rain.toml").write_text(
            toml_text({**GOOD_ENTRY, "keywords": []}), encoding="utf-8")
        (root / "components/org.example.other.toml").write_text(toml_text(other), encoding="utf-8")
        (root / "tiers.toml").write_text('[tiers]\n"org.example.rain" = "bundled"\n',
                                         encoding="utf-8")
        (root / "revocations.toml").write_text(
            '[[revoked]]\nid = "org.example.gone"\nversion = "1.0.0"\ndate = "2026-12-28"\n'
            'reason = "The file was replaced."\n', encoding="utf-8")
        second = commit()
        text = release.notes(first, second, root)
        for part in ("## Revoked versions\n\n- `org.example.gone` 1.0.0: The file was replaced.",
                     "## New listings\n\n- `org.example.other`\n",
                     "## Changed listings\n\n- `org.example.rain`\n",
                     "## Removed listings\n\n- `org.example.gone`\n",
                     "`org.example.rain`: community to bundled"):
            self.assertIn(part, text)
        self.assertIn("No listing, rule or tool changed.", release.notes(second, second, root))
        everything = release.notes(None, first, root)
        self.assertIn("## New listings\n\n- `org.example.gone`\n- `org.example.rain`\n", everything)


class SigningTheIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = OUTPUT / "signing"
        shutil.rmtree(cls.folder, ignore_errors=True)
        cls.folder.mkdir(parents=True)
        cls.keys = {}
        for name, (seed, _public) in RFC_KEYS.items():
            private = cls.folder / f"rfc8032_{name}.pem"
            der = bytes.fromhex("302e020100300506032b657004220420" + seed)
            private.write_text("-----BEGIN PRIVATE KEY-----\n" + base64.b64encode(der).decode()
                               + "\n-----END PRIVATE KEY-----\n")
            public = cls.folder / f"rfc8032_{name}.pub"
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)],
                           check=True, capture_output=True)
            cls.keys[name] = (private, public)
        index, _notes = build_index.build_index(ROOT, 12, "2026-12-26", None)
        cls.index = cls.folder / "index.json"
        cls.index.write_bytes(build_index.to_bytes(index))
        cls.signature = sign_index.sign(cls.index, cls.keys["first"][0])
        (cls.folder / "index.json.sig").write_bytes(cls.signature)

    def problems(self, signature=None, index=None, key="first"):
        return sign_index.problems(index or self.index, self.signature if signature is None else signature,
                                   self.keys[key][1], self.folder)

    def altered(self, **changes):
        document = json.loads(self.signature)
        document.update(changes)
        return json.dumps(document).encode()

    def test_the_key_files_are_the_published_keys(self):
        for name, (_seed, public) in RFC_KEYS.items():
            self.assertEqual(sign_index.public_key_of_private(self.keys[name][0]).hex(), public)
            self.assertEqual(sign_index.public_key_of_file(self.keys[name][1]).hex(), public)

    def test_the_signature_is_the_published_one(self):
        # RFC 8032's test 2 signs the single byte 0x72. An Ed25519 signature has one value.
        message = self.folder / "one_byte"
        message.write_bytes(bytes.fromhex("72"))
        signature = sign_index.openssl("pkeyutl", "-sign", "-inkey", str(self.keys["second"][0]),
                                       "-rawin", "-in", str(message))
        self.assertEqual(signature.hex(),
                         "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
                         "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")

    def test_a_signed_index_holds(self):
        self.assertEqual(self.problems(), [])

    def test_the_file_says_what_it_signs(self):
        document = json.loads(self.signature)
        self.assertEqual(sorted(document), ["algorithm", "keyId", "schema", "sequence", "sha256", "signature"])
        self.assertEqual(document["schema"], "hydrocouple.registry-signature/1")
        self.assertEqual(document["algorithm"], "ed25519")
        self.assertEqual(document["keyId"], hashlib.sha256(bytes.fromhex(RFC_KEYS["first"][1])).hexdigest())
        self.assertEqual(document["sequence"], 12)
        self.assertEqual(document["sha256"], hashlib.sha256(self.index.read_bytes()).hexdigest())
        self.assertEqual(len(base64.b64decode(document["signature"])), 64)

    def test_the_same_index_and_key_give_the_same_bytes(self):
        self.assertEqual(sign_index.sign(self.index, self.keys["first"][0]), self.signature)

    def test_a_changed_index_does_not_hold(self):
        changed = self.folder / "index_changed.json"
        changed.write_bytes(self.index.read_bytes().replace(b"HydroCouple", b"HydroCoup1e", 1))
        self.assertNotEqual(changed.read_bytes(), self.index.read_bytes())
        found = self.problems(index=changed)
        self.assertIn("the signature does not hold for this index and key", found)
        # Also when the file is edited to name the changed bytes.
        claim = self.altered(sha256=hashlib.sha256(changed.read_bytes()).hexdigest())
        self.assertEqual(self.problems(signature=claim, index=changed),
                         ["the signature does not hold for this index and key"])

    def test_another_keys_signature_does_not_hold(self):
        theirs = sign_index.sign(self.index, self.keys["second"][0])
        self.assertIn("keyId is not this public key's", self.problems(signature=theirs))
        # Also when the file is edited to name the expected key.
        claim = json.loads(theirs)
        claim["keyId"] = json.loads(self.signature)["keyId"]
        self.assertEqual(self.problems(signature=json.dumps(claim).encode()),
                         ["the signature does not hold for this index and key"])
        self.assertEqual(self.problems(signature=theirs, key="second"), [])

    def test_each_field_is_checked(self):
        self.assertEqual(self.problems(signature=self.altered(schema="hydrocouple.registry-signature/2")),
                         ["schema is not hydrocouple.registry-signature/1"])
        self.assertEqual(self.problems(signature=self.altered(algorithm="rsa")), ["algorithm is not ed25519"])
        self.assertEqual(self.problems(signature=self.altered(sequence=11)), ["sequence is not this index's"])
        self.assertEqual(self.problems(signature=self.altered(signature="AAAA")),
                         ["signature is not 64 bytes in base64"])
        self.assertEqual(self.problems(signature=self.altered(signature="not base64!")),
                         ["signature is not 64 bytes in base64"])
        self.assertEqual(self.problems(signature=b"[]"), ["the signature file is not an object"])
        self.assertEqual(self.problems(signature=b"signature"), ["the signature file is not JSON"])

    def test_what_is_not_an_index_is_not_signed(self):
        other = self.folder / "not_an_index.json"
        other.write_text("[]")
        with self.assertRaises(sign_index.SigningError):
            sign_index.sign(other, self.keys["first"][0])

    def test_a_key_of_another_kind_is_refused(self):
        rsa = self.folder / "rsa.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                        "-out", str(rsa)], check=True, capture_output=True)
        with self.assertRaises(sign_index.SigningError):
            sign_index.sign(self.index, rsa)

    def test_the_command_signs_and_checks(self):
        made = self.folder / "by_command.sig"
        tool = [sys.executable, str(ROOT / "tools" / "sign_index.py")]
        done = subprocess.run([*tool, "sign", "--index", str(self.index), "--key", str(self.keys["first"][0]),
                               "--output", str(made)], capture_output=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(made.read_bytes(), self.signature)
        check = [*tool, "verify", "--index", str(self.index), "--signature", str(made), "--public-key"]
        self.assertEqual(subprocess.run([*check, str(self.keys["first"][1])], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run([*check, str(self.keys["second"][1])], capture_output=True).returncode, 1)
        named = subprocess.run([*tool, "key-id", "--public-key", str(self.keys["first"][1])], capture_output=True)
        self.assertEqual(named.stdout.decode().strip(), json.loads(self.signature)["keyId"])


class TheHarvestJob(unittest.TestCase):
    """What the workflow file promises about signing, read as text."""

    def setUp(self):
        self.text = (ROOT / ".github" / "workflows" / "harvest.yml").read_text()

    def test_the_index_is_signed_before_anything_is_published(self):
        build = self.text.index("name: Build the index")
        sign = self.text.index("name: Sign the index")
        publish = self.text.index("name: Publish to the index branch")
        pages = self.text.index("actions/upload-pages-artifact")
        self.assertLess(build, sign)
        self.assertLess(sign, publish)
        self.assertLess(sign, pages)

    def test_a_signature_is_published_only_if_it_holds_for_the_public_key(self):
        step = self.text[self.text.index("name: Sign the index"):self.text.index("name: Publish to the index branch")]
        self.assertLess(step.index("sign_index.py sign"), step.index("sign_index.py verify"))
        self.assertIn("--public-key keys/index-signing.pub", step)
        self.assertIn("secrets.INDEX_SIGNING_KEY", step)

    def test_the_job_runs_on_no_pull_request(self):
        # A pull request must not reach the signing key.
        triggers = self.text[self.text.index("\non:"):self.text.index("\npermissions:")]
        self.assertNotIn("pull_request", triggers)

    def test_the_website_is_updated_after_the_index_is_published(self):
        job = self.text[self.text.index("\n  website:"):]
        self.assertIn("needs: publish", job)
        self.assertIn("permissions: {}", job)
        self.assertEqual(self.text.count("secrets.WEBSITE_UPDATE_TOKEN"), 1)
        # GitHub may serve the previous index for 300 seconds.
        self.assertGreater(int(job.split("sleep ")[1].split()[0]), 300)
        self.assertLess(job.index("sleep "), job.index("gh workflow run pages.yml"))

    def test_the_publish_script_carries_the_signature(self):
        script = (ROOT / "tools" / "publish_index.sh").read_text()
        self.assertIn("git add index.json.sig", script)


if __name__ == "__main__":
    unittest.main()
