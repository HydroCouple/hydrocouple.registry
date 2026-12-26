# Listing policy

**Status: draft.** Not yet adopted.

A listing says that a component exists and where to find it. It is not an endorsement.

## 1. What is accepted

A listing is accepted when all of these hold:

1. **Identity.** The id is a reverse-DNS name in a namespace the author controls. The
   `org.hydrocouple.*` namespace is reserved for the HydroCouple Foundation.
2. **Control.** The person who opens the pull request is shown to maintain the repository the
   entry points to.
3. **Manifest.** The latest release of that repository carries a valid
   `hydrocouple-component.json`, or `<id>.hydrocouple-component.json`, whose id is the
   entry's id.
4. **Licence.** The manifest states the licence, and it is the licence in the repository.
5. **Categories.** The function and domains come from `categories.toml`.
6. **No binaries here.** Every downloadable file is an asset of the author's own release,
   named with its SHA-256 checksum and size.

## 2. Grounds for refusing or removing a listing

Only these:

1. It does not meet section 1, or no longer does.
2. It impersonates another project or person, or uses a namespace its author does not control.
3. It contains malware, or is built to harm its users or their data.
4. Its manifest misstates what it contains or how it is licensed.
5. It cannot lawfully be distributed.
6. A maintainer of the listed repository asks for its removal.

A refusal names the ground. Competing with another listing, or with first-party software, is
not a ground.

## 3. Tiers

The registry sets the tier of every listing in `tiers.toml`. Authors cannot set it.

- **Built in** and **Bundled** are for first-party software.
- **Community** is the tier of every new third-party listing. The listing was reviewed under
  section 1. The code was not.
- **Verified** will belong to one checked version of a component. Its checks are not
  published yet, and no listing is Verified until they are.

## 4. Reviewers

A reviewer with a competing interest in a listing does not review it.

## 5. Not yet decided

- Whether a closed-source or commercial component may be listed, and at which tiers.
- The checks for the Verified tier, and who performs them.
- Contributor terms for entries beyond this repository's licence.
