#!/usr/bin/env bash
# Build the offline wheelhouse for msentinel (D-144, D-195, FR16.9, CON-5): the two MergeSentinel
# wheels plus every dependency as a binary wheel for one target platform. Run this WITH network,
# before the Ethernet Test; install from it with `pip install --no-index --find-links <dir>`.
#
# Usage: scripts/build_wheelhouse.sh <out-dir> [linux|windows]
#   linux   Ubuntu 24.04 x86-64 (glibc 2.39; D-140 requires glibc >= 2.34)
#   windows Windows 11 x86-64
# A Windows wheelhouse can be built here but must be installed and rehearsed on Windows.
set -euo pipefail

OUT=${1:?usage: build_wheelhouse.sh <out-dir> [linux|windows]}
TARGET=${2:-linux}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PYTHON=${PYTHON:-python3.14}

case "$TARGET" in
    linux) PLATFORMS=(manylinux_2_34_x86_64 manylinux_2_28_x86_64 manylinux_2_17_x86_64
                      manylinux2014_x86_64 linux_x86_64) ;;
    windows) PLATFORMS=(win_amd64) ;;
    *) echo "target must be linux or windows" >&2; exit 2 ;;
esac

mkdir -p "$OUT"
TOOLS=$(mktemp -d)
trap 'rm -rf "$TOOLS"' EXIT
"$PYTHON" -m venv "$TOOLS/venv"
PIP="$TOOLS/venv/bin/pip"

echo "1. Build the MergeSentinel wheels (pure Python)"
"$PIP" wheel --quiet --no-deps --wheel-dir "$OUT" "$ROOT/backend/ms-core" "$ROOT/backend/ms-cli"

echo "2. Download every dependency as a binary wheel for $TARGET, Python 3.14"
PLATFORM_ARGS=()
for p in "${PLATFORMS[@]}"; do PLATFORM_ARGS+=(--platform "$p"); done
"$PIP" download --quiet --only-binary=:all: --implementation cp --python-version 3.14 \
    "${PLATFORM_ARGS[@]}" --find-links "$OUT" --dest "$OUT" msentinel==0.1.0

echo "3. Contents"
ls -1 "$OUT" | tee "$OUT/MANIFEST.txt"
echo "$(ls -1 "$OUT"/*.whl | wc -l) wheels in $OUT"
