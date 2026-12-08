#!/usr/bin/env bash
set -euo pipefail

if (( EUID == 0 )); then
  echo "Run this inside the target desktop session as the workstation user." >&2
  exit 2
fi

fail() { echo "Desktop smoke check failed: $*" >&2; exit 1; }

tests_dir="$(dirname -- "${BASH_SOURCE[0]}")"
host_options=()
if [[ ${1:-} == --strict ]]; then
  host_options+=(--strict)
  shift
fi
if [[ $# -gt 1 || ${1:-} == -* ]]; then
  echo 'Usage: atomic-desktop-smoke.sh [--strict] [GENERATION]' >&2
  exit 2
fi
bash "$tests_dir/desktop-host-probe.sh" "${host_options[@]}" || fail "desktop host prerequisites failed"
scripts_dir="$tests_dir/../scripts"
export PYTHONDONTWRITEBYTECODE=1
generation=$(python3 - "$scripts_dir" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
from home import previous_generation

generation = previous_generation()
if generation is None:
    sys.exit(1)
print(generation)
PY
) || fail "no executable Home Manager generation in the host Nix store"
if [[ -n ${1:-} && $generation != "$1" ]]; then
  fail "expected generation $1, got $generation"
fi

python3 "$scripts_dir/flatpak_activation.py" verify systemctl "$generation" flatpak ||
  fail "managed Flatpak verification failed"

manager_environment=$(systemctl --user show-environment)
data_dirs=$(sed -n 's/^XDG_DATA_DIRS=//p' <<<"$manager_environment")
IFS=: read -r -a paths <<<"$data_dirs"
declare -A seen=()
for path in "${paths[@]}"; do
  [[ -n $path && -z ${seen["$path"]:-} ]] || fail "repeated or empty XDG_DATA_DIRS entry"
  seen["$path"]=1
done
[[ -n ${seen["${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/exports/share"]:-} ]] ||
  fail "the user Flatpak export path is absent from the user manager"
[[ -n ${seen["/var/lib/flatpak/exports/share"]:-} ]] ||
  fail "the system Flatpak export path is absent from the user manager"

bash "$tests_dir/desktop-portal-smoke.sh"
printf 'Active generation: %s\n' "$generation"
