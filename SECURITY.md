# Security

## Report privately

Do not open a public issue for any of these:

- a listing that points to malware or impersonates another project;
- a release file that no longer matches the checksum in the index;
- a fault in the tools in this repository that lets an invalid entry pass.

Open a private security advisory in the
[Security tab](https://github.com/HydroCouple/hydrocouple.registry/security/advisories/new)
of this repository. Say which listing or file is affected and how you found it.

## Revoked versions

When a listed version must not be used, for example because its release file was replaced or
it was found to harm its users, a registry maintainer adds it to
[`revocations.toml`](revocations.toml) with the date and a one-line reason. The next index
carries the list under `revoked`. A revocation does not wait for the weekly release
([RELEASING.md](RELEASING.md)).

- A program that reads the index stops using a revoked version it has installed and shows the
  reason. It does not install one.
- A component whose latest release is revoked is left out of the index until its author
  publishes another release.
- A version stays on the list after its component is removed from the registry.
- A revocation reaches a computer only when that computer next reads the index. The index's
  sequence number stops an older index, one without the revocation, from being put back.

## What a listing does and does not tell you

- A matching SHA-256 checksum shows that a file is the one the index names. It does not show
  that the code is safe.
- A **Community** listing was reviewed as a listing. Its code was not checked.
- Native code from any listing runs with your own rights on your computer.
- The index is signed ([keys/README.md](keys/README.md)). The signature shows that this registry
  published it. It does not show that a listed component is safe.
