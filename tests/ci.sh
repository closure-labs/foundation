#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "${BASH_SOURCE[0]}")/.."

actionlint .github/workflows/*.yml
bash tests/check.sh
python3 scripts/release.py --check
