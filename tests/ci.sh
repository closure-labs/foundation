#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "${BASH_SOURCE[0]}")/.."

actionlint .github/workflows/*.yml
bash tests/check.sh
release_args=(--check)
if [[ ${FOUNDATION_CI_BRANCH:-} == release-* ]]; then
  release_args+=(--branch "$FOUNDATION_CI_BRANCH")
fi
python3 scripts/release.py "${release_args[@]}"
