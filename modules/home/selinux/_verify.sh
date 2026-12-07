enforce=$1
home_directory=$2
shift 2
export LC_ALL=C

report() {
  printf 'Foundation SELinux: %s\n' "$1" >&2
}

# The kernel mode takes precedence over configuration files and host utilities.
# getenforce also works when libselinux discovers a different selinuxfs mount.
mode=
if [[ -e $enforce ]]; then
  mode=$("$coreutils/cat" -- "$enforce" 2>/dev/null) || mode=
  case $mode in
    1) mode=Enforcing ;;
    0) mode=Permissive ;;
    *) mode=Unknown ;;
  esac
fi
if [[ $mode == "" || $mode == Unknown ]] && command -v getenforce >/dev/null; then
  mode=$("$coreutils/timeout" 2s getenforce 2>/dev/null) || mode=Unknown
fi

case $mode in
  Enforcing|Permissive) report "$mode" ;;
  ""|Disabled) exit 0 ;;
  *) report "could not determine the live mode"; exit 0 ;;
esac

# Canonicalize /home on OSTree and keep the check within the account. A
# directory redirected elsewhere can belong to a different host policy.
if ! IFS= read -rd '' home_directory < <("$coreutils/realpath" -ez -- "$home_directory"); then
  report "could not resolve the home directory"
  exit 0
fi

# Policy agreement alone can miss a fallback context on the account root.
if command -v stat >/dev/null &&
  context=$("$coreutils/timeout" 2s stat -c '%C' -- "$home_directory" 2>/dev/null); then
  case $context in
    *:default_t:*|*:unlabeled_t:*) report "home directory has a fallback context ($context)" ;;
  esac
fi

if ! command -v restorecon >/dev/null; then
  report "host restorecon is unavailable; skipping the policy comparison"
  exit 0
fi

directories=("$home_directory")
for directory in "$@"; do
  [[ -d $directory ]] || continue
  IFS= read -rd '' resolved < <("$coreutils/realpath" -ez -- "$directory") || continue
  if [[ $resolved == "${home_directory%/}/"* && $resolved != "$home_directory" ]]; then
    directories+=("$resolved")
  fi
done

# restorecon expands arguments with libc glob even when passed after `--`.
# Escape them so unusual but valid XDG directory names stay literal.
for index in "${!directories[@]}"; do
  path=${directories[index]}
  path=${path//\\/\\\\}
  path=${path//\*/\\*}
  path=${path//\?/\\?}
  path=${path//\[/\\[}
  directories[index]=${path//\{/\\\{}
done

# A bounded dry run reports policy differences without touching labels or
# recursing through user data, managed symlinks, or the Nix store.
if ! "$coreutils/timeout" 5s restorecon -n -v -- "${directories[@]}"; then
  report "host restorecon could not complete the label check"
fi
