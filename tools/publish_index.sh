#!/bin/sh
# Replace the `index` branch of a repository with one commit holding index.json and,
# when the index was signed, index.json.sig.
#   sh tools/publish_index.sh <folder holding index.json> <repository to push to>
set -eu
# Use the object format (SHA-1 or SHA-256) of the repository this is run from.
format=$(git rev-parse --show-object-format)
cd "$1"
rm -rf .git
git init -q -b index --object-format="$format"
git add index.json
if [ -f index.json.sig ]; then git add index.json.sig; fi
git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit -q -m "Publish the index"
git push -q -f "$2" index
rm -rf .git
