{ writeShellApplication }:
writeShellApplication {
  name = "foundation-session";
  text = builtins.readFile ./_detect.sh + ''
    case "''${1:-}" in
      -h|--help) printf '%s\n' 'Usage: foundation-session' 'Print the current session type (wayland, x11, tty, or unknown).'; exit 0 ;;
      "") foundation_session_type /tmp/.X11-unix ;;
      *) printf '%s\n' 'Usage: foundation-session' >&2; exit 2 ;;
    esac
  '';
}
