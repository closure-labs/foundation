# Electron preserves source modes when it stages its bundled marketplace, then
# rewrites plugin manifests. Give it a writable copy keyed to this store build.
foundation_plugin_resources() (
  umask 077
  local programs=${mkdir_bin%/*}
  local package=${chatgpt%/lib/chatgpt/*}
  local resources=${chatgpt%/*}/resources
  local cache=${XDG_CACHE_HOME:-${HOME:?}/.cache}/foundation/chatgpt-bundled-plugins
  local destination=$cache/${package##*/} staging

  # Browser setup resolves its Node runtime and CLI relative to the same root.
  # Keep everything except the mutable marketplace backed by the installed package.
  link_runtime_resources() {
    local source target
    shopt -s dotglob
    for source in "$resources"/*; do
      [[ ${source##*/} != plugins ]] || continue
      target="$1/${source##*/}"
      if [[ ! "$target" -ef "$source" ]]; then
        # Another launcher can install this exact link during migration.
        "$programs/ln" -sT -- "$source" "$target" || [[ "$target" -ef "$source" ]] || return 1
      fi
    done
  }

  if [[ ! -d "$destination" ]]; then
    "$mkdir_bin" -p -- "$cache" || return 1
    staging=$("$programs/mktemp" -d -- "$cache/.staging.XXXXXXXX") || return 1
    trap 'if [[ -d "$staging" ]]; then
      "$programs/chmod" -R u+rwX -- "$staging"
      "$programs/rm" -rf -- "$staging"
    fi' EXIT
    "$mkdir_bin" -- "$staging/plugins" || return 1
    "$programs/cp" -R --reflink=auto -- \
      "$resources/plugins/openai-bundled" "$staging/plugins/" || return 1
    "$programs/chmod" -R u+rwX -- "$staging/plugins" || return 1
    link_runtime_resources "$staging" || return 1
    # Concurrent launches may finish in either order. Publish a complete tree once.
    "$programs/mv" -nT -- "$staging" "$destination" || [[ -d "$destination" ]] || return 1
  else
    # Older per-build caches can have the plugins but lack the runtime links.
    link_runtime_resources "$destination" || return 1
  fi
  printf '%s\n' "$destination"
)

if [[ ! -v CODEX_ELECTRON_BUNDLED_PLUGINS_RESOURCES_PATH &&
  -d "${chatgpt%/*}/resources/plugins/openai-bundled" ]]; then
  if plugin_resources=$(foundation_plugin_resources); then
    export CODEX_ELECTRON_BUNDLED_PLUGINS_RESOURCES_PATH="$plugin_resources"
  else
    printf '%s\n' 'ChatGPT could not prepare its bundled plugins in the user cache.' >&2
  fi
fi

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
