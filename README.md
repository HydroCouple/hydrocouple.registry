# HydroCouple Registry

The catalogue of components, plugins and assistant skills for the HydroCouple and OpenSWMM
software. It is the one place to find what exists, who maintains it, how it is licensed and
where its releases are.

## How it works

1. **An author registers once.** One small file in this repository points to the author's own
   repository and says what the component is for.
2. **Each release describes itself.** The author's build writes a manifest,
   `hydrocouple-component.json`, and attaches it to the release. It names the version, the
   licence, the parts, and every downloadable file with its SHA-256 checksum. A repository
   that holds several components attaches one for each, named
   `<id>.hydrocouple-component.json`.
3. **The registry joins the two.** A job here reads the manifests and writes one file,
   `index.json`, for the HydroCouple website and SWMMVis to read. It is served at
   <https://registry.hydrocouple.org/index.json>.

**The registry never holds a binary.** Downloads come from the author's own releases. Source,
licence, releases and citation stay with the author.

## Registered is not endorsed

Every listing carries a tier. The registry sets it; an author cannot.

| Tier | Meaning |
|---|---|
| Built in | Part of the engine, SWMMVis or the OpenSWMM MCP server. Nothing to install. |
| Bundled | First-party, shipped with the installers. |
| Official | First-party, released by HydroCouple and downloaded on request. |
| Verified | Third-party, checked against a named release. |
| Community | Third-party, listed. The listing was reviewed; the code was not. Its author alone is responsible for its content, upkeep and support. |

## Status

This registry is new. As of December 2026:

- Listed: the six file-format plugins that are built into the OpenSWMM engine, and the
  assistant skills that ship with the OpenSWMM MCP server.
- The index is signed ([keys/README.md](keys/README.md)). Installing from it inside SWMMVis
  arrives with SWMMVis 6.0.0-alpha.4.
- No component is Verified. The checks for that tier are not published yet.
- First-party entries keep their manifest in this repository
  (`components/<id>.manifest.json`) until their builds write one. Third-party entries may not.

## Layout

```
components/<id>.toml        one file per component, added by pull request
skills/<id>.toml            one file per skill or skill pack; same rules
categories.toml             the lists an entry chooses from: kinds, functions, domains, tiers
tiers.toml                  the tier of each listing; changed by maintainers only
revocations.toml            versions that must not be used; changed by maintainers only
schema/                     JSON Schemas for the release manifest and the index
keys/                       how the index is signed, and the public key
tools/                      the validator, the index builder and the signing tool (Python
                            standard library only; signing also needs OpenSSL 3)
tests/                      tests for the tools
```

## List a component or a skill

[CONTRIBUTING.md](CONTRIBUTING.md) has the steps, with a complete example.
[LISTING_POLICY.md](LISTING_POLICY.md) says what is accepted. Pull requests go into the `dev`
branch.

## Branches and releases

| Branch | Holds |
|---|---|
| `dev` | Accepted changes waiting for the next release. Every pull request goes here |
| `main` | What is published |
| `index` | The published index. Written by a job; do not edit it |

`dev` is merged into `main` once a week, and the release is named by its date, such as
`2026.12.28`. [RELEASING.md](RELEASING.md) has the details.

## Run the checks

Python 3.11 or later; nothing to install.

```
python tools/validate.py
python -m unittest discover -s tests
python tools/build_index.py --offline --sequence 1 --generated 2026-01-01
```

## Licence

Apache-2.0. See [LICENSE](LICENSE). Each listed component has its own licence, stated in its
listing.
