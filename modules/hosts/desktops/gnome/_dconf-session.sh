foundation_use_dconf_bus() {
  if [[ -v DRY_RUN || -n ${DBUS_SESSION_BUS_ADDRESS:-} ]]; then
    return 0
  fi

  # Keep Home Manager's private-session fallback when the user bus is absent.
  unset DBUS_SESSION_BUS_ADDRESS
  local runtime_dir=${XDG_RUNTIME_DIR:-/run/user/$UID}
  local socket="$runtime_dir/bus"
  if [[ $runtime_dir != /* || ! -d $runtime_dir || ! -O $runtime_dir || ! -S $socket || ! -O $socket ]]; then
    return 0
  fi

  # D-Bus addresses escape bytes outside the portable address characters.
  local LC_ALL=C address='' index character escaped
  for ((index=0; index<${#socket}; index++)); do
    character=${socket:index:1}
    case $character in
      [a-zA-Z0-9_./-]) address+=$character ;;
      *) printf -v escaped '%%%02X' "'$character"; address+=$escaped ;;
    esac
  done
  address="unix:path=$address"

  # An owned socket can be stale or inaccessible to this activation.
  if "$1" 1s "$2" --bus="$address" --reply-timeout=250 --print-reply \
      --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.GetId >/dev/null 2>&1; then
    export DBUS_SESSION_BUS_ADDRESS="$address"
  fi
}
