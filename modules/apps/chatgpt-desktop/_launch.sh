arguments=()
explicit_platform=false
while (($#)); do
  case $1 in
    --)
      arguments+=("$@")
      break
      ;;
    --ozone-platform=*|-ozone-platform=*)
      explicit_platform=true
      ;;
    --ozone-platform|-ozone-platform)
      explicit_platform=true
      # Chromium expects an equals sign between a switch and its value.
      case ${2-} in
        auto|headless|wayland|x11)
          arguments+=("$1=$2")
          shift 2
          continue
          ;;
      esac
      ;;
  esac
  arguments+=("$1")
  shift
done

if ! "$explicit_platform" && [[ ${NIXOS_OZONE_WL-1} == 1 && ${XDG_SESSION_TYPE:-} != x11 ]] &&
  foundation_wayland_available; then
  arguments=(--ozone-platform=wayland "${arguments[@]}")
fi

exec "$chatgpt" "${arguments[@]}"
