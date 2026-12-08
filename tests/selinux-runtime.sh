#!/usr/bin/env bash
set -euo pipefail

verifier=$1
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
tools="$fixture/tools"
host_home="$fixture/var/home/alice"
enforce="$fixture/selinux/enforce"
config_dir='config [work] {set} *?\'
mkdir -p "$tools" "$(dirname "$enforce")" "$host_home/$config_dir/systemd/user" \
  "$host_home/.local/share/applications" "$fixture/outside"
ln -s "$fixture/var/home" "$fixture/home"
ln -s "$fixture/outside" "$host_home/redirected"
home="$fixture/home/alice"
export TOOL_LOG="$fixture/tool.log"

run_verifier() {
  rm -f "$TOOL_LOG"
  PATH=$tools "$verifier" "$enforce" "$home" \
    "$home/$config_dir" "$home/.local/share" \
    "$home/$config_dir/systemd/user" "$home/.local/share/applications" \
    "$home/missing" "$home/redirected" "$fixture/outside" >"$fixture/output" 2>&1
}

assert_quiet() {
  test ! -s "$fixture/output"
  test ! -e "$TOOL_LOG"
}

run_verifier
assert_quiet

fixture_bash=$(command -v bash)
{
  printf '#!%s\n' "$fixture_bash"
  cat <<'SH'
printf '%s\n' "$@" >"$TOOL_LOG"
printf '%s\n' 'Would relabel the activation directory'
exit "${RESTORECON_STATUS:-0}"
SH
} >"$tools/restorecon"
{
  printf '#!%s\n' "$fixture_bash"
  cat <<'SH'
printf '%s\n' "$HOST_MODE"
exit "${GETENFORCE_STATUS:-0}"
SH
} >"$tools/getenforce"
chmod +x "$tools/restorecon" "$tools/getenforce"

export HOST_MODE=Disabled
run_verifier
assert_quiet

printf 1 >"$enforce"
run_verifier
grep -Fx 'Foundation SELinux: Enforcing' "$fixture/output"
grep -Fx 'Would relabel the activation directory' "$fixture/output"
config_glob='config \[work] \{set} \*\?\\'
printf '%s\n' -n -v -- "$host_home" "$host_home/$config_glob" "$host_home/.local/share" \
  "$host_home/$config_glob/systemd/user" "$host_home/.local/share/applications" >"$fixture/expected"
diff -u "$fixture/expected" "$TOOL_LOG"

printf 0 >"$enforce"
run_verifier
grep -Fx 'Foundation SELinux: Permissive' "$fixture/output"
diff -u "$fixture/expected" "$TOOL_LOG"

rm "$enforce"
export HOST_MODE=Enforcing
run_verifier
grep -Fx 'Foundation SELinux: Enforcing' "$fixture/output"
diff -u "$fixture/expected" "$TOOL_LOG"

export GETENFORCE_STATUS=1
run_verifier
grep -Fx 'Foundation SELinux: could not determine the live mode' "$fixture/output"
test ! -e "$TOOL_LOG"
unset GETENFORCE_STATUS

rm "$tools/getenforce"
printf '?\n' >"$enforce"
run_verifier
grep -Fx 'Foundation SELinux: could not determine the live mode' "$fixture/output"
test ! -e "$TOOL_LOG"

printf 1 >"$enforce"
{
  printf '#!%s\n' "$fixture_bash"
  cat <<'SH'
[[ $1 == -c && $2 == %C && $3 == -- ]] || exit 1
shift 3
for directory in "$@"; do
  [[ -d $directory && $directory == "$HOST_HOME"* ]] || exit 1
  case $directory in
    "$HOST_HOME") printf '%s\n' "$HOST_CONTEXT" ;;
    "$HOST_HOME/.local/share/applications") printf '%s\n' "$APPLICATION_CONTEXT" ;;
    *) printf '%s\n' 'unconfined_u:object_r:user_home_t:s0' ;;
  esac
done
SH
} >"$tools/stat"
chmod +x "$tools/stat"
export HOST_HOME="$host_home"
export HOST_CONTEXT=unconfined_u:object_r:default_t:s0
export APPLICATION_CONTEXT=unconfined_u:object_r:unlabeled_t:s0
run_verifier
grep -Fx "Foundation SELinux: fallback context on $host_home ($HOST_CONTEXT)" "$fixture/output"
grep -Fx "Foundation SELinux: fallback context on $host_home/.local/share/applications ($APPLICATION_CONTEXT)" "$fixture/output"
test "$(grep -cF 'Foundation SELinux: fallback context on' "$fixture/output")" = 2

export HOST_CONTEXT=unconfined_u:object_r:user_home_dir_t:s0
export APPLICATION_CONTEXT=unconfined_u:object_r:user_home_t:s0
export RESTORECON_STATUS=1
run_verifier
grep -Fx 'Foundation SELinux: host restorecon could not complete the label check' "$fixture/output"
! grep -F 'fallback context on' "$fixture/output"

rm "$tools/restorecon"
run_verifier
grep -Fx 'Foundation SELinux: host restorecon is unavailable; skipping the policy comparison' "$fixture/output"
test ! -e "$TOOL_LOG"
