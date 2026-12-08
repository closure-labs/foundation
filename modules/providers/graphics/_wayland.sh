foundation_x11_requested() {
  case ${GDK_BACKEND-} in x11|x11,*) return 0 ;; esac
  case ${QT_QPA_PLATFORM-} in xcb|xcb:*|xcb\;*) return 0 ;; esac
  [[ ${ELECTRON_OZONE_PLATFORM_HINT-} == x11 ]] && return 0
  while (($#)); do
    case $1 in
      --) break ;;
      --ozone-platform=x11|-ozone-platform=x11|--ozone-platform-hint=x11|\
      -platform=xcb|-platform=xcb:*|-platform=xcb\;*|--platform=xcb|--platform=xcb:*|--platform=xcb\;*)
        return 0
        ;;
      --ozone-platform|-ozone-platform|--ozone-platform-hint)
        [[ ${2-} == x11 ]] && return 0
        ;;
      -platform|--platform)
        case ${2-} in xcb|xcb:*|xcb\;*) return 0 ;; esac
        ;;
    esac
    shift
  done
  return 1
}

foundation_prefer_wayland() {
  if [[ ${XDG_SESSION_TYPE:-} == x11 ]] || ! foundation_wayland_available ||
    foundation_x11_requested "$@"; then
    return 0
  fi
  export XDG_SESSION_TYPE="${XDG_SESSION_TYPE-wayland}"
  export GDK_BACKEND="${GDK_BACKEND-wayland,x11}"
  export QT_QPA_PLATFORM="${QT_QPA_PLATFORM-wayland;xcb}"
  # Current Electron reads the session type. Older builds read this hint.
  if [[ ${NIXOS_OZONE_WL-1} == 1 ]]; then
    export ELECTRON_OZONE_PLATFORM_HINT="${ELECTRON_OZONE_PLATFORM_HINT-auto}"
  fi
}
