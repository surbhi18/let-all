#!/bin/sh
# Run after committing the reviewed build on main.
set -eu
cd "$(git rev-parse --show-toplevel)"

if [ "$(git branch --show-current)" != main ] || [ -n "$(git status --porcelain)" ]; then
    echo "Commit the reviewed changes on main before publishing." >&2
    exit 1
fi
python3 tools/check.py
git fetch origin main gh-pages
git merge-base --is-ancestor origin/main HEAD || {
    echo "Integrate the newer commits on origin/main before publishing." >&2
    exit 1
}

current=$(git rev-parse 'origin/gh-pages^{tree}')
site=$(git rev-parse HEAD:docs)
if [ "$current" = "$site" ]; then
    git push origin HEAD:refs/heads/main
    exit 0
fi
# Saving the custom domain in Pages creates a CNAME commit on gh-pages.
# Never overwrite it. Allow that one difference only after copying it to docs.
if git cat-file -e origin/gh-pages:CNAME 2>/dev/null; then
    if ! git diff --quiet "$current" "$site" -- CNAME; then
        echo "Keep the Pages domain in sync with docs/CNAME before publishing." >&2
        exit 1
    fi
elif git cat-file -e origin/main:docs/CNAME 2>/dev/null; then
    echo "The Pages domain was removed remotely. Review the settings before publishing." >&2
    exit 1
fi
if ! git diff --quiet origin/main:docs "$current" -- . ':(exclude)CNAME'; then
    echo "Review the difference between origin/main:docs and origin/gh-pages before replacing the live site." >&2
    exit 1
fi

# Keep Pages history and avoid checking out generated files over the sources.
release=$(git commit-tree "$site" -p origin/gh-pages -m "Publish website from $(git rev-parse --short HEAD)")
git push --atomic origin HEAD:refs/heads/main "$release:refs/heads/gh-pages"
