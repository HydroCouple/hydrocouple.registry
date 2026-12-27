# Security

## Report privately

Do not open a public issue for any of these:

- a listing that points to malware or impersonates another project;
- a release file that no longer matches the checksum in the index;
- a fault in the tools in this repository that lets an invalid entry pass.

Open a private security advisory in the
[Security tab](https://github.com/HydroCouple/hydrocouple.registry/security/advisories/new)
of this repository. Say which listing or file is affected and how you found it.

## What a listing does and does not tell you

- A matching SHA-256 checksum shows that a file is the one the index names. It does not show
  that the code is safe.
- A **Community** listing was reviewed as a listing. Its code was not checked.
- Native code from any listing runs with your own rights on your computer.
- The index is published without a signature until its signing key exists
  ([keys/README.md](keys/README.md)). Until then, check a download against the checksum
  published in the author's own release as well.
