#!/usr/bin/env bash
set -euo pipefail

aspect_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
module="modules/apps/espanso/_settings.nix"

grep -qF 'espanso = pkgs.espanso-wayland' "${module}"
if grep -qF 'espanso = pkgs.espanso;' "${module}"; then
	echo 'Wayland-only Finite profiles must not install X11 Espanso' >&2
	exit 1
fi
grep -qF 'ExecStart = "${lib.getExe espanso} daemon"' "${module}"

scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
export HOME="$scratch/home"
export XDG_CONFIG_HOME="$scratch/config with spaces"
export ESPANSO_TEST_LOG="$scratch/systemctl.log"
export PATH="$scratch/bin:$PATH"
unset ESPANSO_CONFIG_DIR WAYLAND_DISPLAY XDG_SESSION_TYPE
mkdir -p "$HOME" "$scratch/bin"

cat > "$scratch/bin/espanso" <<'EOF'
#!/usr/bin/env bash
test "$*" = "path config"
EOF
cat > "$scratch/bin/systemctl" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$ESPANSO_TEST_LOG"
EOF
chmod +x "$scratch/bin/"*
setup="$aspect_root/modules/apps/espanso/_setup.sh"

if bash -euo pipefail "$setup" >/dev/null 2>&1 ||
  WAYLAND_DISPLAY=wayland-0 XDG_SESSION_TYPE=x11 bash -euo pipefail "$setup" >/dev/null 2>&1; then
  echo 'Espanso setup must require Wayland' >&2
  exit 1
fi
test ! -e "$XDG_CONFIG_HOME"
test ! -e "$ESPANSO_TEST_LOG"

export WAYLAND_DISPLAY=wayland-0
if bash -euo pipefail "$setup" --check >/dev/null 2>&1; then
  echo 'Espanso service must skip a profile without configuration' >&2
  exit 1
fi
test ! -e "$XDG_CONFIG_HOME"
bash -euo pipefail "$setup" >/dev/null
config="$XDG_CONFIG_HOME/espanso"
grep -qxF '{}' "$config/config/default.yml"
grep -qF 'trigger: ":espanso"' "$config/match/base.yml"
grep -qxF -- '--user start espanso.service' "$ESPANSO_TEST_LOG"
grep -qxF -- '--user is-active --quiet espanso.service' "$ESPANSO_TEST_LOG"
rm "$ESPANSO_TEST_LOG"
bash -euo pipefail "$setup" --check
test ! -e "$ESPANSO_TEST_LOG"

printf '%s\n' 'auto_restart: false' > "$scratch/personal.yml"
mv "$config/match/base.yml" "$config/match/base.yaml"
rm "$config/config/default.yml"
ln -s "$scratch/personal.yml" "$config/config/default.yaml"
bash -euo pipefail "$setup" >/dev/null
test -L "$config/config/default.yaml"
test ! -e "$config/config/default.yml"
test ! -e "$config/match/base.yml"
grep -qxF 'auto_restart: false' "$scratch/personal.yml"

mkdir -p "$HOME/.espanso/config"
printf '%s\n' '{}' > "$HOME/.espanso/config/default.yml"
rm "$config/config/default.yaml"
bash -euo pipefail "$setup" --check
if ESPANSO_CONFIG_DIR="$scratch/unconfigured" bash -euo pipefail "$setup" --check >/dev/null 2>&1; then
  echo 'Espanso setup must honor an explicit config directory' >&2
  exit 1
fi

test ! -e "${aspect_root}/apply.sh"
shopt -s nullglob dotglob
manifests=("${aspect_root}"/manifests/*)
test "${#manifests[@]}" -eq 0

