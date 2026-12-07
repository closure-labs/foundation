#!/usr/bin/env bash
set -euo pipefail

if (( EUID == 0 )); then
  echo "Run this probe as the workstation user in the graphical session." >&2
  exit 2
fi

status=0
unavailable() { printf '%s\n' "$*" >&2; status=1; }

sed -n -E '/^(ID|VERSION_ID|VARIANT_ID|IMAGE_ID|IMAGE_VERSION)=/p' /etc/os-release
selinux=$(timeout 5s getenforce 2>/dev/null) || selinux=unavailable
printf 'SELinux: %s\n' "$selinux"
[[ $selinux == Enforcing ]] || unavailable "SELinux enforcing is required for this qualification."

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=modules/home/desktop-session/_detect.sh
source "$repo_dir/modules/home/desktop-session/_detect.sh"
session=$(foundation_session_type /tmp/.X11-unix)
case $session in
  wayland|x11) printf 'Graphical session: %s\n' "$session" ;;
  *) unavailable "Graphical session type could not be established." ;;
esac

if [[ -d /nix/store ]] && timeout 10s nix store info --json; then
  timeout 5s findmnt --target /nix/store --noheadings --output TARGET,FSTYPE || true
else
  unavailable "The desktop user needs a visible /nix/store and a working Nix connection."
fi

manager=$(timeout 5s systemctl --user is-system-running 2>/dev/null) || true
printf 'User systemd manager: %s\n' "${manager:-unavailable}"
case $manager in
  running|degraded) ;;
  *) unavailable "The graphical session needs a running systemd user manager." ;;
esac

if [[ -r /sys/fs/cgroup/cgroup.controllers ]]; then
  group=$(timeout 5s systemctl show "user@$EUID.service" --property=ControlGroup --value 2>/dev/null) || group=
  if [[ $group == /* && $group != *..* && -r /sys/fs/cgroup$group/cgroup.controllers ]]; then
    IFS= read -r controllers <"/sys/fs/cgroup$group/cgroup.controllers" || true
    printf 'Cgroup v2 controllers available below the user manager: %s\n' "${controllers:-none}"
  else
    echo 'Cgroup v2 detected. User manager controllers could not be read.'
  fi
else
  echo 'Unified cgroup v2 is unavailable. Foundation user-scope resource limits cannot be assumed.'
fi

exit "$status"
