#!/usr/bin/env bash
set -euo pipefail
cli="${1:?foundation executable required}"
storage="${2:?foundation-storage executable required}"
"$cli" --help
"$cli" home --help
for action in check apply update init profile configure migrate software status camera; do
  "$cli" home "$action" --help >/dev/null
done
for operation in list source install remove; do
  "$cli" home software "$operation" --help >/dev/null
done
for args in '' 'home' 'unknown' 'home unknown' 'update'; do
  read -r -a words <<< "$args"
  set +e
  "$cli" "${words[@]}" >invalid-command.log 2>&1
  status=$?
  set -e
  [[ "$status" == 2 ]] || { cat invalid-command.log; exit 1; }
done
export FINITE_SKIP_FOUNDATION_CHECK=true
export FINITE_HOME_FLAKE_PATH="$PWD/untouched-consumer"
"$cli" home profile --foundation bluefin --roles productivity --format json > cli-profile.json
jq -e '.schema == 4 and .roles == ["productivity"]' cli-profile.json
if PATH=/nonexistent "$cli" home storage > disabled-storage.log 2>&1; then exit 1; fi
grep -F 'Select Storage diagnostics' disabled-storage.log
PATH="${storage%/*}:$PATH" "$cli" home storage --help >/dev/null
PATH="${storage%/*}:$PATH" "$cli" home storage --json > cli-storage.json
jq -e '.schema == 1 and (.home | type == "object") and .store.path == "/nix/store"' cli-storage.json
PATH="${storage%/*}:$PATH" "$cli" home storage --redact --json > cli-storage-redacted.json
jq -e '.schema == 1 and .redacted and .home.path == null and .store.path == null' cli-storage-redacted.json
[[ ! -e "$FINITE_HOME_FLAKE_PATH" ]]
# Invalid input to check must fail before any consumer can be created or activated.
if "$cli" home check --unknown-option; then exit 1; fi
[[ ! -e "$FINITE_HOME_FLAKE_PATH" ]]
