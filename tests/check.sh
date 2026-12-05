#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "${BASH_SOURCE[0]}")/.."

find . -path ./.git -prune -o -path ./.jj -prune -o -name '*.nix' -type f -print0 |
  xargs -0 -r nix-instantiate --parse >/dev/null

for file in modules/home/commands/_assets/finite-* modules/home/commands/_assets/foundation-* modules/hosts/models/dell-xps-9350/_assets/dell-xps-9350-panel-policy tests/*.sh; do
  bash -n "$file"
done

python3 - <<'PY'
import json
from pathlib import Path

lock = json.loads(Path('flake.lock').read_text())
assert all(node.get('locked', {}).get('type') != 'path' for node in lock['nodes'].values()), 'Local path pin in flake.lock'
for file in ('profile.json', 'finite-template.json', 'modules/providers/homebrew/_assets/brew-packages.json'):
    json.loads(Path(file).read_text())
PY

python3 tests/check-tack-pins.py flake.lock .tack/pins.toml .tack/pins.lock.json
bash tests/brew-providers.sh
bash tests/dell-panel-policy.sh
for aspect in tests/aspects-*.sh; do bash "$aspect"; done
python3 -m unittest discover -s tests -p 'test_*.py'
printf 'Foundation checks passed\n'
