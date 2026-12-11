foundation_wayland_available() {
  local display=${WAYLAND_DISPLAY:-}
  local fd=${WAYLAND_SOCKET:-}
  if [[ -n $display && $display != /* && ${XDG_RUNTIME_DIR:-} == /* ]]; then
    display="$XDG_RUNTIME_DIR/$display"
  fi
  [[ $display == /* && -S $display ]] || [[ $fd =~ ^[0-9]+$ && -S /proc/self/fd/$fd ]]
}

foundation_session_type() {
  local x11_sockets=$1

  # A Wayland login can also export DISPLAY for XWayland clients. A declared
  # graphical login takes precedence over either socket hint.
  case ${XDG_SESSION_TYPE:-} in
    wayland) printf '%s\n' wayland; return ;;
    x11) printf '%s\n' x11; return ;;
  esac

  # A forwarded X11 display or a same-user desktop's runtime socket does not
  # establish the type of a remote shell. Only inspect this caller's endpoints.
  if [[ -z ${SSH_CONNECTION:-} && -z ${SSH_TTY:-} ]]; then
    if foundation_wayland_available; then
      printf '%s\n' wayland
      return
    fi
    if [[ ${XDG_SESSION_TYPE:-} != tty && ${DISPLAY:-} =~ ^(unix)?:([0-9]+)(\.[0-9]+)?$ &&
      -S $x11_sockets/X${BASH_REMATCH[2]} ]]; then
      printf '%s\n' x11
      return
    fi
  fi

  case ${XDG_SESSION_TYPE:-} in
    tty) printf '%s\n' tty ;;
    *) printf '%s\n' unknown ;;
  esac
}
