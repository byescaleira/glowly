#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

usage() {
  echo "usage: scripts/verify.sh --quick | --full" >&2
  exit 2
}

lab_images() {
  if git ls-files lab | grep -iE '\.(jpe?g|png|heic|heif|tiff?|webp|gif|bmp|avif|jxl|dng)$' >/dev/null; then
    echo "images are not allowed under lab/" >&2
    return 1
  fi
}

quick() {
  echo "== lab"; lab_images
  echo "== format"; uv run ruff format --check src tests
  echo "== lint"; uv run ruff check src tests
  echo "== types"; uv run pyright
  echo "== tests"; uv run pytest
  echo "== data"; uv run glowly data validate
}

full() {
  quick
  echo "== schema"; uv run glowly data schema --check
  echo "== docs"; uv run glowly data docs --check
  echo "== names"; uv run glowly guard scan
  echo "== build"; uv build --quiet --out-dir "$(mktemp -d)"
}

case "${1:-}" in
  --quick) quick ;;
  --full) full ;;
  *) usage ;;
esac

echo "verify ${1} passed"
