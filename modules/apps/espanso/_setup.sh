case "${1:-}" in
  --help|-h)
    printf '%s\n' 'Usage: espanso-setup [--check]' \
      'Set up and start Espanso from a Wayland terminal.' \
      'Pass --check to check for Wayland and an existing default config.'
    exit 0
    ;;
  --check|"") ;;
  *)
    printf '%s\n' 'Usage: espanso-setup [--check]' >&2
    exit 2
    ;;
esac

if [[ -z ${WAYLAND_DISPLAY:-} || ${XDG_SESSION_TYPE:-} == x11 ]]; then
  printf '%s\n' 'Espanso needs a Wayland session with WAYLAND_DISPLAY set.' >&2
  exit 1
fi

# Follow Espanso's Linux config lookup for a system-installed binary.
if [[ -n ${ESPANSO_CONFIG_DIR:-} ]]; then
  config_dir=$ESPANSO_CONFIG_DIR
elif [[ -d $HOME/.espanso ]]; then
  config_dir="$HOME/.espanso"
elif [[ -d $HOME/.config/espanso ]]; then
  config_dir="$HOME/.config/espanso"
elif [[ ${XDG_CONFIG_HOME:-} == /* ]]; then
  config_dir="$XDG_CONFIG_HOME/espanso"
else
  config_dir="$HOME/.config/espanso"
fi

default_config_exists() {
  [[ -f $config_dir/config/default.yml || -f $config_dir/config/default.yaml ]]
}

if [[ ${1:-} == --check ]]; then
  if ! default_config_exists; then
    printf '%s\n' 'Run espanso-setup in a Wayland terminal to create the initial config.' >&2
    exit 1
  fi
  exit 0
fi

if ! default_config_exists; then
  umask 077
  mkdir -p "$config_dir/config" "$config_dir/match"
  if [[ ! -e $config_dir/match/base.yml && ! -e $config_dir/match/base.yaml &&
        ! -L $config_dir/match/base.yml && ! -L $config_dir/match/base.yaml ]]; then
    (set -o noclobber; printf '%s\n' 'matches:' '  - trigger: ":espanso"' '    replace: "Hi there!"' > "$config_dir/match/base.yml")
  fi
  (set -o noclobber; printf '{}\n' > "$config_dir/config/default.yml")
fi

espanso path config >/dev/null
systemctl --user start espanso.service
if ! systemctl --user is-active --quiet espanso.service; then
  printf '%s\n' 'Espanso did not start. Check systemctl --user status espanso.service.' >&2
  exit 1
fi

printf '%s\n' 'Espanso service started. Use espanso status to check the expansion worker.'
