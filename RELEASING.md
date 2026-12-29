# Releasing the registry

For registry maintainers. Contributors need only [CONTRIBUTING.md](CONTRIBUTING.md).

## What reaches the index, and when

| Change | How it gets there | When |
|---|---|---|
| A new, changed or removed listing; a rule, tier or tool | Pull request into `dev`, then the weekly release | Weekly |
| A new version of a listed component | Read from its author's latest release | Every night |
| A revocation or another urgent fix | Pull request into `main` from an `urgent/` branch | As soon as it is merged |

The index is built and signed only from `main`.

## Versions

A release is named by its UTC date: `2026.12.28`. A second release that day is `2026.12.28.1`.
A date is used because the registry is a catalogue: there is no compatibility for a version
number to promise.

These numbers are separate and do not follow the release:

| Number | Where | Changes when |
|---|---|---|
| Manifest and index format, such as `hydrocouple.component/1` | `schema/` | A change would break programs that read them |
| Index sequence | `index.json` | Every time the index is built |
| A component's version | Its author's manifest | Its author releases |

## The weekly release

1. On Monday at 13:23 UTC, the **Release** workflow checks `dev` and opens a pull request from
   `dev` into `main`, titled `Registry release` and the date. It lists what would change. If
   `dev` has nothing new, there is no release that week.
2. A maintainer reads the list, approves the pull request and merges it with **Create a merge
   commit**. Squash or rebase would make `dev` and `main` drift apart. Do not delete `dev`.
3. The push to `main` builds, signs and publishes the index, then updates the website's Registry
   page. It also tags the release and publishes its notes.

A pull request merged into `dev` while the release is open joins that release. Run the
**Release** workflow again to refresh the list. To release on another day, run it from the
Actions tab.

## Urgent changes

Use this only for a revocation, a listing that must come down, or a fault that stops the index
from being published.

1. Branch from `main` as `urgent/<what>`, in this repository and not in a fork.
2. Open a pull request into `main` and merge it. It is published and gets its own version.
3. Merge `main` back into `dev`, so that `dev` is checked with the fix in it.

## Undoing a release

Revert the merge on an `urgent/` branch and follow the steps above. The index's sequence number
only goes up, so readers take the corrected index. Leave the old tag in place. To bring the
undone changes back later, revert that revert on `dev`.

## Repository settings this relies on

- **Settings, Actions, General: Allow GitHub Actions to create and approve pull requests** is on.
  Without it the Monday job cannot open the release pull request, and a maintainer opens it by
  hand.
- **`main`** requires a pull request, a code owner's review and the `validate` check.
  Do not require `target-branch`: GitHub does not start checks for a pull request that a workflow
  opens. The release still has its `validate` result, from the push to `dev`.
- **`dev`** requires a pull request and the `validate` check, and cannot be deleted.
- **`main` stays the default branch.** GitHub runs scheduled jobs only from the default branch.
- **The secret `WEBSITE_UPDATE_TOKEN`** lets the publishing job start the website's update. It is a
  fine-grained personal access token of a maintainer, with `HydroCouple` as resource owner, access
  to the repository `hydrocouple.github.io` only, and the single permission **Actions: Read and
  write**. Set it with `gh secret set WEBSITE_UPDATE_TOKEN --repo HydroCouple/hydrocouple.registry`,
  which asks for the token. Replace it before it expires. Without it the website still updates on
  its own schedule, only later.
