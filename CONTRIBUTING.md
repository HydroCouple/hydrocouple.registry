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

**Every pull request goes into the `dev` branch**, never `main`. `main` is what the registry
publishes, and `dev` is merged into it once a week.

### 1. Choose an id

Use a reverse-DNS name you control, such as `org.example.rainfall-ensemble`. The
`org.hydrocouple.*` names are reserved for the HydroCouple Foundation.

### 2. Publish a release with a manifest

Save this as `hydrocouple-component.json` and replace every value with your own:

<!-- tests/test_registry.py checks this example. -->
```json
{
  "schema": "hydrocouple.component/1",
  "id": "org.example.rainfall-ensemble",
  "caption": "Rainfall Ensemble",
  "description": "One sentence or two on what it does and who it is for.",
  "version": "1.2.0",
  "vendor": "Example Lab",
  "license": "Apache-2.0",
  "url": "https://github.com/example/rainfall-ensemble",
  "documentation": "https://example.github.io/rainfall-ensemble/",
  "parts": [
    {
      "kind": "content-pack",
      "artifacts": [
        {
          "platform": "any",
          "url": "https://github.com/example/rainfall-ensemble/releases/download/v1.2.0/rainfall-ensemble.zip",
          "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
          "size": 1024
        }
      ]
    }
  ]
}
```

- `url` and `documentation` are optional. `url` is the project's page; `documentation` is where a
  user learns how to use the component, such as a manual or a README. The website links to both.
- `kind` says how a part attaches. [categories.toml](categories.toml) lists the choices under
  `[kinds]`.
- `sha256` and `size` (in bytes) describe the exact file you attach. To get them, run
  `shasum -a 256 FILE` and `wc -c FILE` on macOS or Linux, or `Get-FileHash FILE` and
  `(Get-Item FILE).Length` in PowerShell on Windows. Write the checksum in lower case.
- For a file that is specific to one system, use `"platform": "linux"`, `"macos"` or
  `"windows"`, and add `"arch": "x86_64"` or `"arm64"`.

Check it, from a copy of this repository:

```
python tools/validate.py --manifest path/to/hydrocouple-component.json
```

Then attach the manifest and the files it names to a GitHub release of your repository. It
must be the release GitHub marks **Latest**, so a pre-release does not count.

### 3. Add your entry

Fork this repository and start a branch from `dev`:

```
git clone https://github.com/YOUR-NAME/hydrocouple.registry.git
cd hydrocouple.registry
git switch -c add-rainfall-ensemble origin/dev
```

When you fork on GitHub, clear **Copy the `main` branch only**, or your fork has no `dev`.

Add one file, `components/<id>.toml`, or `skills/<id>.toml` for a skill or a skill pack. The
file name must be the id:

```toml
id          = "org.example.rainfall-ensemble"
repository  = "https://github.com/example/rainfall-ensemble"
maintainers = ["@your-handle"]
function    = "uncertainty"                # exactly one, from categories.toml
domains     = ["hydrology", "forcing"]     # zero or more, from categories.toml
keywords    = ["ensemble", "radar"]        # up to 10 short words of your own
```

Do not add your manifest here. The registry reads it from your release.

### 4. Check and open the pull request

Run `python tools/validate.py`, commit the file and push your branch. Then open a pull request
and **set its base branch to `dev`**: GitHub suggests `main`. If you opened it against `main`,
select **Edit** beside the title and change the base. The same checks run on the pull request.

### 5. After that

1. A maintainer reviews the entry against [LISTING_POLICY.md](LISTING_POLICY.md).
2. It is merged into `dev`.
3. It goes live with the next weekly release, prepared on Mondays. [RELEASING.md](RELEASING.md)
   describes the release.

**Your own new versions need no pull request and do not wait for the weekly release.** The
registry reads the manifest on your latest release every night.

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

Open a pull request into `dev` that edits or deletes your file. A maintainer of the listed repository
may ask for its removal at any time.

## Proposing a new function or domain

Open a pull request into `dev` that adds the term to [categories.toml](categories.toml) and says which
components need it.

## Licence of your entry

Entries are published under this repository's licence, Apache-2.0.
