#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

fail() { printf 'Desktop portal smoke check failed: %s\n' "$*" >&2; exit 1; }

require_gnome=false
case ${1-} in
  --require-gnome) require_gnome=true; shift ;;
  --help) printf 'Usage: %s [--require-gnome]\n' "${0##*/}"; exit 0 ;;
esac
(( $# == 0 )) || fail "usage: ${0##*/} [--require-gnome]"

bus=(busctl --user --no-pager --timeout=5s)
object=/org/freedesktop/portal/desktop
frontend=org.freedesktop.portal.Desktop

# busctl introspect can succeed with an empty result for a missing interface.
for interface in FileChooser ScreenCast; do
  "${bus[@]}" get-property "$frontend" "$object" "org.freedesktop.portal.$interface" version >/dev/null ||
    fail "$frontend does not expose $interface."
done

# The host can route FileChooser through GTK. ScreenCast on GNOME needs the
# compositor's backend, which can own a bus name while exposing only Settings.
desktop=${XDG_CURRENT_DESKTOP:-}
if [[ $require_gnome == true || :${desktop,,}: == *:gnome:* ]]; then
  backend=org.freedesktop.impl.portal.desktop.gnome
  names=$("${bus[@]}" --no-legend list) || fail "could not list desktop bus names."
  if awk -v name="$backend" '$1 == name { found = 1 } END { exit !found }' <<<"$names"; then
    rows=$("${bus[@]}" --no-legend introspect "$backend" "$object" org.freedesktop.impl.portal.ScreenCast) ||
      fail "could not inspect $backend."
    awk '$1 == ".CreateSession" && $2 == "method" { found = 1 } END { exit !found }' <<<"$rows" ||
      fail "$backend does not expose ScreenCast.CreateSession."
  elif [[ $require_gnome == true ]]; then
    fail "$backend is unavailable."
  fi
fi

if [[ $require_gnome == true ]]; then
  appearance=$("${bus[@]}" call "$frontend" "$object" org.freedesktop.portal.Settings ReadOne \
    ss org.freedesktop.appearance color-scheme) || fail "could not read the portal color scheme."
  [[ $appearance =~ ^v[[:space:]]u[[:space:]][0-9]+$ ]] || fail "the portal color scheme is not an unsigned integer."
fi
