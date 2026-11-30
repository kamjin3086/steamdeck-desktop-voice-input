#!/usr/bin/env bash
# One-install test bundle. No models, wheels, user configs or build dependencies are included.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
./scripts/build-decky.sh
root=$PWD
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
name=steamdeck-voice-input-xasr-test
stage="$work/$name"
mkdir -p "$stage"
tar --exclude='__pycache__' -cf - LICENSE README.md README.zh-CN.md CHANGELOG.md CHANGELOG.zh-CN.md THIRD_PARTY_NOTICES.md \
    THIRD_PARTY_NOTICES.zh-CN.md init.sh Init.desktop desktop.sh run.sh stop.sh requirements.txt \
    models.json packaging docs voice_input | tar -xf - -C "$stage"
cp -- .release/deck-voice-input.zip "$stage/"
out="$root/.release/$name.tar.gz"
tar -C "$work" -czf "$out" "$name"
(cd "$root/.release" && sha256sum "$name.tar.gz" > "$name.sha256")
printf '%s\n' "$out"
