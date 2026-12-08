foundation_dconf_bus_responds() {
  "$1" 1s "$2" --bus="$3" --reply-timeout=250 --print-reply \
    --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.GetId >/dev/null 2>&1
}

foundation_use_dconf_bus() {
  if [[ -v DRY_RUN ]]; then
    return 0
  fi

  local inherited=${DBUS_SESSION_BUS_ADDRESS:-}
  if [[ -n $inherited ]] && foundation_dconf_bus_responds "$1" "$2" "$inherited"; then
    return 0
  fi

  # A stale inherited address also prevents Home Manager's private-bus fallback.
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
  if [[ $address != "$inherited" ]] && foundation_dconf_bus_responds "$1" "$2" "$address"; then
    export DBUS_SESSION_BUS_ADDRESS="$address"
  fi
}
