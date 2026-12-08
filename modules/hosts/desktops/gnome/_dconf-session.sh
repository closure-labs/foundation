foundation_use_dconf_bus() {
  if [[ -v DRY_RUN ]]; then
    return 0
  fi

  local inherited=${DBUS_SESSION_BUS_ADDRESS:-}
  local runtime_dir=${XDG_RUNTIME_DIR:-/run/user/$UID}
  local socket="$runtime_dir/bus"
  local LC_ALL=C escaped_path='' fallback='' candidate index character escaped

  if [[ $runtime_dir == /* && -d $runtime_dir && -O $runtime_dir && -S $socket && -O $socket ]]; then
    # D-Bus addresses escape bytes outside the portable address characters.
    for ((index=0; index<${#socket}; index++)); do
      character=${socket:index:1}
      case $character in
        [a-zA-Z0-9_./-]) escaped_path+=$character ;;
        *) printf -v escaped '%%%02X' "'$character"; escaped_path+=$escaped ;;
      esac
    done
    fallback="unix:path=$escaped_path"
    if [[ $fallback == "$inherited" ]]; then fallback=''; fi
  fi

  for candidate in "$inherited" "$fallback"; do
    [[ -n $candidate ]] || continue
    if "$1" 1s "$2" --bus="$candidate" --reply-timeout=250 --print-reply \
        --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.GetId >/dev/null 2>&1; then
      export DBUS_SESSION_BUS_ADDRESS="$candidate"
      return 0
    fi
  done

  # Keep Home Manager's private-bus fallback when neither address responds.
  unset DBUS_SESSION_BUS_ADDRESS
}
