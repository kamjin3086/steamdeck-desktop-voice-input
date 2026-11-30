#!/usr/bin/env bash
# Reuse registry download, repair, and checksum verification.
# Usage: scripts/fetch_model.sh [xasr|sensevoice|qwen3|omnilingual ...]
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec ./run.sh models install "$@"
