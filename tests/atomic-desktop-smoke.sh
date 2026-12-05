#!/usr/bin/env bash
set -euo pipefail

if (( EUID == 0 )); then
  echo "Run this inside the target desktop session as the workstation user." >&2
  exit 2
fi

fail() { echo "Desktop smoke check failed: $*" >&2; exit 1; }

[[ $(getenforce) == Enforcing ]] || fail "SELinux is not enforcing"
nix store info >/dev/null
profile="${XDG_STATE_HOME:-$HOME/.local/state}/nix/profiles/home-manager"
generation=$(realpath -e "$profile") || fail "no active Home Manager generation"
[[ $generation == /nix/store/* && -x $generation/activate ]] ||
  fail "the active generation is not executable from the host Nix store"
if [[ -n ${1:-} && $generation != "$1" ]]; then
  fail "expected generation $1, got $generation"
fi

flatpak_service=flatpak-managed-install.service
[[ $(systemctl --user show "$flatpak_service" --property Result --value) == success ]] ||
  fail "the managed Flatpak unit reported an installation error"
flatpak --user list --app
flatpak --system list --app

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

for interface in FileChooser ScreenCast; do
  busctl --user introspect org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop \
    "org.freedesktop.portal.$interface"
done
printf 'Active generation: %s\n' "$generation"
