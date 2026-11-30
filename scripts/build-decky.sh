#!/usr/bin/env bash
# Package the Decky frontend/backend without models or Python dependencies.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root=$PWD
pnpm --dir decky install --frozen-lockfile
pnpm --dir decky typecheck
pnpm --dir decky build
out="$root/.release/deck-voice-input.zip"
mkdir -p -- "${out%/*}"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
stage="$work/deck-voice-input"
mkdir -p -- "$stage/dist"
cp -- LICENSE decky/plugin.json decky/package.json decky/main.py "$stage/"
cp -- decky/node_modules/@decky/api/LICENSE "$stage/DECKY-API-LICENSE.txt"
cp -- decky/dist/index.js "$stage/dist/"
(cd "$work" && zip -q -r bundle.zip deck-voice-input)
mv -- "$work/bundle.zip" "$out"
printf '%s\n' "$out"
