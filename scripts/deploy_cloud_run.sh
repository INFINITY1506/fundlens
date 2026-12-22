#!/usr/bin/env bash
# Deploy the committed app to Google Cloud Run (built remotely by Cloud Build, linux/amd64).
#
#   scripts/deploy_cloud_run.sh                 # deploy HEAD with the defaults below
#   GCP_PROJECT=my-proj scripts/deploy_cloud_run.sh
#
# Needs: gcloud logged in; Cloud Run, Cloud Build and Artifact Registry APIs enabled on a project
# with billing. Only files committed at HEAD are uploaded (git archive), so .venv, data/raw, PDFs
# and local edits never leave the machine.
#
# Cost guardrails: scales to zero when idle, at most one instance. Streamlit needs websockets, so
# requests may stay open up to 60 min and session affinity keeps a browser on one instance.
set -euo pipefail

PROJECT="${GCP_PROJECT:-project-9ef87aa0-80d4-4a73-830}"
REGION="${GCP_REGION:-asia-south1}"
SERVICE="${CLOUD_RUN_SERVICE:-fundlens}"
ROOT="$(git rev-parse --show-toplevel)"
SHA="$(git -C "$ROOT" rev-parse --short HEAD)"

if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
  echo "note: uncommitted changes are NOT deployed; shipping commit $SHA" >&2
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
git -C "$ROOT" archive HEAD \
  Dockerfile .dockerignore pyproject.toml uv.lock .python-version \
  .streamlit streamlit_app.py app fundlens data/processed \
  | tar -x -C "$STAGE"

gcloud run deploy "$SERVICE" \
  --source "$STAGE" \
  --project "$PROJECT" \
  --region "$REGION" \
  --port 8501 \
  --cpu 1 \
  --memory 1Gi \
  --min-instances 0 \
  --max-instances 1 \
  --concurrency 40 \
  --timeout 3600 \
  --session-affinity \
  --allow-unauthenticated \
  --labels "app=fundlens,commit=$SHA" \
  --quiet

URL="$(gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" \
  --format='value(status.url)')"
echo "deployed $SHA -> $URL  (demo: $URL/?sample=1)"
