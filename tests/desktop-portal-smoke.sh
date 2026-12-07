#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

fail() { printf 'Desktop portal smoke check failed: %s\n' "$*" >&2; exit 1; }

bus=(busctl --user --no-pager --timeout=5s)
object=/org/freedesktop/portal/desktop
frontend=org.freedesktop.portal.Desktop

# busctl introspect can succeed with an empty result for a missing interface.
for interface in FileChooser ScreenCast; do
  "${bus[@]}" get-property "$frontend" "$object" "org.freedesktop.portal.$interface" version >/dev/null ||
    fail "$frontend does not expose $interface."
done

# A GNOME backend can own its bus name while exporting only Settings. Inspect
# its live interfaces when the service is registered or activatable.
desktop=${XDG_CURRENT_DESKTOP:-}
if [[ :${desktop,,}: == *:gnome:* ]]; then
  backend=org.freedesktop.impl.portal.desktop.gnome
  names=$("${bus[@]}" --no-legend list) || fail "could not list desktop bus names."
  if awk -v name="$backend" '$1 == name { found = 1 } END { exit !found }' <<<"$names"; then
    check_backend_method() {
      local iface=$1 method=$2 rows
      rows=$("${bus[@]}" --no-legend introspect "$backend" "$object" "org.freedesktop.impl.portal.$iface") ||
        fail "could not inspect $backend."
      awk -v name=".$method" '$1 == name && $2 == "method" { found = 1 } END { exit !found }' <<<"$rows" ||
        fail "$backend does not expose $iface.$method."
    }

    check_backend_method FileChooser SaveFile
    check_backend_method ScreenCast CreateSession
  fi
fi
