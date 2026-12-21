#!/usr/bin/env bash
# Deploy the committed app to a Hugging Face Docker Space.
#
#   hf auth login                                   # once, with a *write* token
#   scripts/deploy_hf_space.sh <hf-user>/fundlens   # deploy HEAD
#   scripts/deploy_hf_space.sh <hf-user>/fundlens --dry-run   # stage + list files, no upload
#
# Only files committed at HEAD are shipped (git archive), so .venv, data/raw, PDFs and local edits
# can never reach the Space. The Space gets its own README with the YAML front matter Hugging Face
# needs (sdk: docker, app_port: 8501); the GitHub README is left untouched.
set -euo pipefail

SPACE="${1:?usage: scripts/deploy_hf_space.sh <hf-user>/<space-name> [--dry-run]}"
DRY_RUN="${2:-}"
ROOT="$(git rev-parse --show-toplevel)"
SHA="$(git -C "$ROOT" rev-parse --short HEAD)"

if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
  echo "note: uncommitted changes are NOT deployed; shipping commit $SHA" >&2
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

# Only what the Docker build and app need.
git -C "$ROOT" archive HEAD \
  Dockerfile .dockerignore pyproject.toml uv.lock .python-version \
  .streamlit streamlit_app.py app fundlens data/processed \
  | tar -x -C "$STAGE"

cat > "$STAGE/README.md" <<EOF
---
title: FundLens
emoji: 🔍
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8501
pinned: false
short_description: Indian mutual fund overlap and cost analyzer
---

# FundLens

See how much your Indian mutual funds really overlap, and what they cost you every year.
Open with \`?sample=1\` to load the fictional sample portfolio.

Source, docs and tests: https://github.com/INFINITY1506/fundlens (deployed commit \`$SHA\`).

Informational only, not investment advice.
EOF

if [ "$DRY_RUN" = "--dry-run" ]; then
  (cd "$STAGE" && find . -type f | sort)
  echo "dry run: staged $(find "$STAGE" -type f | wc -l | tr -d ' ') files for $SPACE at $SHA; nothing uploaded"
  exit 0
fi

hf repo create "$SPACE" --repo-type space --space_sdk docker --exist-ok
hf upload "$SPACE" "$STAGE" . --repo-type space --delete "*" \
  --commit-message "Deploy $SHA from GitHub INFINITY1506/fundlens"
echo "deployed $SHA -> https://huggingface.co/spaces/$SPACE"
