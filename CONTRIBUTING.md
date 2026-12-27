# Listing a component or a skill

A listing is one file that points to your repository. Your code, your releases and your
licence stay with you.

## Before you start

- Your component works with the OpenSWMM engine, SWMMVis, HydroCouple or SWMM files.
  [LISTING_POLICY.md](LISTING_POLICY.md), section 1, says what counts.
- Your project is in a public GitHub repository. Other hosts are not supported yet.
- Its latest release has a file named `hydrocouple-component.json` attached. The format is in
  [schema/component-1.schema.json](schema/component-1.schema.json). Every downloadable file
  it names is an asset of your own release, given with its SHA-256 checksum and size.
- If one repository holds several listed components, attach one file for each instead, named
  `<id>.hydrocouple-component.json`. The registry reads that name first and the plain name
  only when the release has no such file.
- You have the right to share everything the listing points to, including any models and data.

## Steps

1. **Choose an id.** Use a reverse-DNS name you control, such as
   `org.example.rainfall-ensemble`. The `org.hydrocouple.*` names are reserved for the
   HydroCouple Foundation.
2. **Add one file**, `components/<id>.toml` (or `skills/<id>.toml` for a skill or a skill
   pack):

   ```toml
   id          = "org.example.rainfall-ensemble"
   repository  = "https://github.com/example/rainfall-ensemble"
   maintainers = ["@your-handle"]
   function    = "uncertainty"                # exactly one, from categories.toml
   domains     = ["hydrology", "forcing"]     # zero or more, from categories.toml
   keywords    = ["ensemble", "radar"]        # up to 10 short words of your own
   ```

3. **Run the checks**: `python tools/validate.py`.
4. **Open a pull request.** The same checks run there.

A new release needs no pull request. The registry reads the manifest on your latest release.

## Libraries and packages

A package that other programs build on, such as Python or WebAssembly bindings, is a part of kind
`library`. Point to it where it is published, with its exact version:

```json
{ "kind": "library", "install": { "method": "pip", "requirement": "rainfall-ensemble==1.2.0" } }
{ "kind": "library", "install": { "method": "npm", "requirement": "@example/rainfall@1.2.0" } }
```

For wheels that are not on PyPI, attach them to your release and name them under `artifacts`.

Each time the index is built, the registry asks PyPI or npm about the package:

| Result | Meaning |
|---|---|
| Confirmed | PyPI or npm recorded that your listed repository built and published every file |
| Stated | The package only says that it comes from your listed repository |
| Left out | The version does not exist, was withdrawn, or belongs to another repository |

To get Confirmed, publish from a GitHub workflow with trusted publishing on PyPI or
`npm publish --provenance` on npm. Check your manifest before you release:

```
python tools/packages.py hydrocouple-component.json https://github.com/example/rainfall-ensemble
```

This shows where a package comes from, not what it does. It does not make a listing Verified.

## Browser tools

A tool that runs the OpenSWMM engine in a web browser, or works with SWMM files there, is a part
of kind `web-app`. Other websites are not listed. Give the address it opens at as `launch`:

```json
{ "kind": "web-app", "launch": "https://example.org/swmm-results-viewer/" }
```

The part needs no downloadable file. If your release also carries the built site, name it under
`artifacts` with `"platform": "any"`.

## Test results

A manifest may link to your test results for the version it describes. Say which program and
version they came from:

```json
"testResults": [
  { "url": "https://github.com/example/swmm-benchmarks/blob/v1.0.0/RESULTS.md",
    "testedWith": "EPA SWMM 5.2.4" }
]
```

Link to a page that stays as it was for that version, such as one at a release tag. The registry
does not check the results, and they do not change your tier.

## Tags

The website shows these as tags that visitors can filter by:

| Tag | Set by | Where |
|---|---|---|
| Tier, such as Verified | The registry | `tiers.toml` |
| Type, such as Content pack | You | `kind` of each part in your manifest |
| Function | You, from the list | `function` in your entry |
| Domain | You, from the list | `domains` in your entry |
| Keyword | You, in your own words | `keywords` in your entry |

A keyword may not claim a standing, such as `verified`, `official` or `approved`.

## What you cannot set

The tier. A new third-party listing is Community. Do not put `tier` in your entry or your
manifest; the checks refuse it.

## What becomes public

Your entry is public: the id, the repository address and the GitHub handles you give as
maintainers. They are published in the index.

## Changing or removing a listing

Open a pull request that edits or deletes your file. A maintainer of the listed repository
may ask for its removal at any time.

## Proposing a new function or domain

Open a pull request that adds the term to [categories.toml](categories.toml) and says which
components need it.

## Licence of your entry

Entries are published under this repository's licence, Apache-2.0.
