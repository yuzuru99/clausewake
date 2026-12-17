#!/bin/sh
# Build deployable folders under dist/:
#   dist/hf-space/  the full app (live analysis + uploads) for a Hugging Face Docker Space
#   dist/vercel/    a static copy of the showcase whose live box calls the backend at $1
# Usage: sh deploy/build.sh [https://<user>-clausewake.hf.space]
set -eu
cd "$(dirname "$0")/.."
API="${1:-}"

rm -rf dist/hf-space dist/vercel
mkdir -p dist/hf-space/sources dist/vercel
python render_showcase.py --out showcase.html
cp Dockerfile requirements.txt requirements-service.txt clausewake.py service.py ingest.py \
   demo-replay.json clausewake-demo.html showcase.html dist/hf-space/
cp sources/addendum.pdf sources/tabulation.pdf dist/hf-space/sources/
cp deploy/huggingface/README.md dist/hf-space/README.md
echo "dist/hf-space ready: $(ls dist/hf-space | wc -l) entries"

if [ -n "$API" ]; then
  python render_showcase.py --api "$API" --out dist/vercel/index.html
  cp deploy/vercel/vercel.json dist/vercel/vercel.json
  echo "dist/vercel ready, live box calls $API"
else
  echo "Skipped dist/vercel: pass the backend URL to build it"
fi
