#!/usr/bin/env bash
# One command for typecheck, lint, tests, and build.
set -euo pipefail
cd "$(dirname "$0")/.."

uv sync --frozen
uv run ruff check pipelines
uv run pytest

(
  cd site
  npm ci
  npm run typecheck
  npm test
  npm run build
)
