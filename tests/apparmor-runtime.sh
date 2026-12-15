#!/usr/bin/env bash
set -euo pipefail

verifier=$1
image=$2
hook=$3
kargs=$image/usr/lib/bootc/kargs.d/20-foundation-apparmor.toml
dropin=$image/usr/lib/systemd/system/apparmor.service.d/10-snap-confine.conf
[[ $(cat "$kargs") == 'kargs = ["security=apparmor"]' ]]
grep -Fx 'RequiresMountsFor=/var/lib/snapd/apparmor/snap-confine' "$dropin"
grep -Fx 'ExecStartPre=/usr/bin/systemd-tmpfiles --create --prefix=/var/lib/snapd/apparmor/snap-confine /usr/lib/tmpfiles.d/snapd.conf' "$dropin"
[[ $(find "$image" -type f | wc -l) == 2 ]]

# The verifier for this check is built with a relative sysroot. Do not read
# the builder's policy or call its service manager.
root=./fixture
params=$root/sys/module/apparmor/parameters
security=$root/sys/kernel/security
cmdline=$root/proc/cmdline
loaded=$security/apparmor/profiles
mkdir -p "$params" "$security/apparmor" "$root/proc" "$root/usr/bin"
{
  printf '#!%s\n' "$BASH"
  cat <<'SH'
set -eu
printf '%s\n' "$*" >> queries
[[ $# == 4 && $1 == --system && $3 == --quiet && $4 == apparmor.service ]]
[[ $2 == is-enabled || $2 == is-active ]]
[[ $2 != "${UNAVAILABLE:-}" ]]
SH
} >"$root/usr/bin/systemctl"
chmod +x "$root/usr/bin/systemctl"

check() {
  local expected=$1 action=$2 match=$3 result=0
  : > queries
  "$verifier" "$action" >message 2>&1 || result=$?
  if [[ $expected != "$result" ]] || ! grep -Fq -- "$match" message; then
    cat message >&2
    echo "Unexpected result $result for $action, expected $expected and '$match'" >&2
    exit 1
  fi
  if grep -Fq 'private-argument' message; then exit 1; fi
}

# Stock Dakota can enable the service on disk and leave the module inactive.
echo N >"$params/enabled"
echo lockdown,capability,selinux,bpf >"$security/lsm"
echo 'ro private-argument' >"$cmdline"
"$verifier" --activation >message 2>&1
[[ ! -s message && ! -e queries ]]
check 1 --verify 'active kernel module'
echo 'ro private-argument security=apparmor' >"$cmdline"
check 1 --activation 'active kernel module'
[[ ! -s queries ]]
echo Y >"$params/enabled"
echo lockdown,apparmor_extra >"$security/lsm"
check 1 --verify 'active kernel module'
echo lockdown,apparmor,bpf >"$security/lsm"

# Ordinary users can read module status but lack access to mode and profiles.
check 0 --activation 'Profile enforcement was not checked'
[[ $(cat queries) == $'--system is-enabled --quiet apparmor.service\n--system is-active --quiet apparmor.service' ]]
# Home Manager skips dry runs and turns an unavailable loader into a warning.
warnEcho() { printf '%s\n' "$*" >warning; }
: > queries
# shellcheck disable=SC1090
( export DRY_RUN=1; source "$hook" )
[[ ! -s queries && ! -e warning ]]
# shellcheck disable=SC1090
( unset DRY_RUN; export UNAVAILABLE=is-active; source "$hook" ) >message 2>&1
grep -Fq 'could not confirm Dakota AppArmor status' warning
grep -Fq 'is-active' queries

for query in is-active is-enabled; do
  UNAVAILABLE=$query check 1 --activation "$query"
  UNAVAILABLE=$query check 1 --verify "$query"
done
check 1 --verify 'Cannot read the kernel policy mode'
echo complain >"$params/mode"
check 1 --verify 'not in enforce mode'
echo enforce >"$params/mode"
check 1 --verify 'Cannot read the loaded policy'
echo 'ping (enforce)' >"$loaded"
check 1 --verify 'Missing enforcing Dakota profile /usr/lib/snapd/snap-confine'
printf '%s\n' 'other-ping (enforce)' 'ping (complain)' '/usr/lib/snapd/snap-confine (enforce)' >"$loaded"
check 1 --verify 'Missing enforcing Dakota profile ping'
printf '%s\n' 'ping (enforce)' 'another (complain)' '/usr/lib/snapd/snap-confine (enforce)' >"$loaded"
check 0 --verify 'required enforcing Dakota profiles'
for args in 'ro' 'security=apparmor security=apparmor' 'security=apparmor lsm=selinux' \
  'apparmor=0 security=apparmor' 'security=apparmor apparmor.mode=complain' '-- security=apparmor' \
  'security=apparmor audit=0' 'security=apparmor selinux=0' 'security=apparmor enforcing=0' \
  'security=apparmor systemd.mask=apparmor.service' 'arg="x security=apparmor x"'; do
  echo "$args" >"$cmdline"
  check 1 --verify 'Missing or conflicting UKI'
done
