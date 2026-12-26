#!/bin/sh
# Replace the `index` branch of a repository with one commit holding index.json.
#   sh tools/publish_index.sh <folder holding index.json> <repository to push to>
set -eu
cd "$1"
rm -rf .git
git init -q -b index
git add index.json
git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit -q -m "Publish the index"
git push -q -f "$2" index
rm -rf .git
