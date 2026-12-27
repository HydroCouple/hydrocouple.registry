# Listing policy

**Status: interim.** In effect from December 26, 2026, until counsel has reviewed it.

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
4. **Licence.** The manifest states the licence, and it is the licence in the repository. A
   component does not have to be open source. The listing shows its licence either way.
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
- **Verified** belongs to one checked version of a component, named by the SHA-256 checksums
  of its release files. A later version is Community until it is checked.

A browser tool's hosted page can change without a release, so it has no checksum and cannot
be Verified. Files in a release can be.

Test results that a manifest links to are the author's own. They do not change the tier.

### 3.1 The Verified tier

- **Who decides.** The Executive Director of the HydroCouple Foundation decides whether a
  version is Verified, against the verification standard that the Foundation's Chief Scientist
  publishes.
- **Closed source.** A closed-source component can be Verified. Its checks then rest on what
  it does, because its source cannot be read, and the listing says so.
- **Python.** A Python extension can be Verified only when its own package and every
  dependency are pinned by checksum.
- **Not yet.** The verification standard is not published, and no listing is Verified until
  it is.

## 4. Reviewers

A reviewer with a competing interest in a listing does not review it.

## 5. Terms for an entry

An entry is published under this repository's licence, Apache-2.0. Nothing else is asked of
the person who adds it. The component itself stays under its author's licence.

## 6. Not yet decided

- The verification standard for the Verified tier.
