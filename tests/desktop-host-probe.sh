#!/usr/bin/env bash
set -euo pipefail

foundation_desktop_scope() {
  local cgroup_root=$1 membership=$2
  local group quota period memory swap
  group=$(sed -n 's/^0:://p' "$membership") || return 1
  if [[ $group != /* || $group == / || $group/ == */../* ]]; then
    echo 'Could not locate the transient scope in the unified cgroup hierarchy.' >&2
    return 1
  fi
  if ! { read -r quota period <"$cgroup_root$group/cpu.max" &&
    read -r memory <"$cgroup_root$group/memory.max" &&
    read -r swap <"$cgroup_root$group/memory.swap.max"; }; then
    echo 'The transient scope does not expose delegated CPU, memory and swap limits.' >&2
    return 1
  fi
  if [[ ! $quota =~ ^[1-9][0-9]*$ || $quota != "$period" || $memory != 67108864 || $swap != 0 ]]; then
    echo 'The transient scope did not receive the requested CPU, memory and swap limits.' >&2
    return 1
  fi
  printf 'User scope limits: CPU %s/%s, memory %s bytes, swap %s bytes\n' "$quota" "$period" "$memory" "$swap"
}

foundation_desktop_host_probe() (
  local strict=$1 enforce=$2 store=$3 cgroup_root=$4
  local script session selinux kernel_mode manager nix store_identity status=0
  script=$(realpath -e -- "${BASH_SOURCE[0]}")
  unavailable() { printf '%s\n' "$*" >&2; status=1; }
  strict_unavailable() { printf '%s\n' "$*" >&2; if [[ $strict == true ]]; then status=1; fi; }

  sed -n -E '/^(ID|VERSION_ID|VARIANT_ID|IMAGE_ID|IMAGE_VERSION)=/p' /etc/os-release
  selinux=$(timeout 5s getenforce 2>/dev/null) || selinux=unavailable
  printf 'SELinux: %s\n' "$selinux"
  [[ $selinux == Enforcing ]] || unavailable 'SELinux enforcing is required for this qualification.'
  if [[ $strict == true ]]; then
    kernel_mode=$(cat -- "$enforce" 2>/dev/null) || kernel_mode=unavailable
    [[ $kernel_mode == 1 ]] || unavailable 'The kernel SELinux mode does not confirm enforcement.'
  fi

  # shellcheck source=modules/home/desktop-session/_detect.sh
  source "${script%/*}/../modules/home/desktop-session/_detect.sh"
  session=$(foundation_session_type /tmp/.X11-unix)
  case $session in
    wayland|x11) printf 'Graphical session: %s\n' "$session" ;;
    *) unavailable 'Graphical session type could not be established.' ;;
  esac
  if [[ $strict == true && ( $session != wayland ||
    $(XDG_SESSION_TYPE= foundation_session_type /tmp/.X11-unix) != wayland ) ]]; then
    unavailable 'Strict qualification requires a Wayland desktop session and its local socket.'
  fi

  if [[ -d $store ]] && timeout 10s nix store info --json; then
    timeout 5s findmnt --target "$store" --noheadings --output TARGET,FSTYPE || true
  else
    unavailable 'The desktop user needs a visible /nix/store and a working Nix connection.'
  fi

  manager=$(timeout 5s systemctl --user is-system-running 2>/dev/null) || true
  printf 'User systemd manager: %s\n' "${manager:-unavailable}"
  case $manager in
    running|degraded)
      # The staged Foundation build uses the same controllers on a user scope.
      if ! timeout --kill-after=2s 15s systemd-run --user --scope --quiet --collect \
        -p CPUQuota=100% -p MemoryMax=64M -p MemorySwapMax=0 \
        "$BASH" -c 'source "$1"; shift; foundation_desktop_scope "$@"' foundation-desktop-scope \
        "$script" "$cgroup_root" /proc/self/cgroup; then
        strict_unavailable 'Could not verify the staged build user scope controls.'
      fi
      # A scope preserves the caller's mount namespace. Start a separate
      # service from the manager to check the store seen by native user units.
      nix=$(type -P nix) || nix=
      store_identity=$(timeout 5s stat -Lc '%d:%i' -- "$store") || store_identity=
      if [[ $nix != /* || -z $store_identity ]] || ! timeout --kill-after=2s 15s systemd-run --user --quiet --wait --pipe --collect \
        --service-type=exec -p RuntimeMaxSec=10s -p TimeoutStopSec=2s \
        "$BASH" -c '
          if [[ ! -d $1 || $(stat -Lc "%d:%i" -- "$1") != "$3" ]]; then
            echo "The desktop and user service need to see the same /nix/store directory." >&2
            exit 1
          fi
          exec "$2" store info --store daemon --json
        ' foundation-desktop-store "$store" "$nix" "$store_identity"; then
        strict_unavailable 'Could not verify the host Nix store and local daemon from a systemd user service.'
      fi
      ;;
    *) unavailable 'The graphical session needs a running systemd user manager.' ;;
  esac
  return "$status"
)

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  case $#:${1:-} in
    0:) strict=false ;;
    1:--strict) strict=true ;;
    *) echo 'Usage: desktop-host-probe.sh [--strict]' >&2; exit 2 ;;
  esac
  if (( EUID == 0 )); then
    echo 'Run this probe as the workstation user in the graphical session.' >&2
    exit 2
  fi
  foundation_desktop_host_probe "$strict" /sys/fs/selinux/enforce /nix/store /sys/fs/cgroup
fi
