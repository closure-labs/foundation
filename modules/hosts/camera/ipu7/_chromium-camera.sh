# Nixpkgs has already expanded its platform switches and any caller arguments.
detector=$1
shift
if ! "$detector"; then exec "$@"; fi

browser=$1
shift
args=("$@")
enabled=
disabled=
enable_index=
for i in "${!args[@]}"; do
    case ${args[i]} in
        --) break ;;
        --enable-features) enable_index=$i; enabled= ;;
        --enable-features=*) enable_index=$i; enabled=${args[i]#*=} ;;
        --disable-features) disabled= ;;
        --disable-features=*) disabled=${args[i]#*=} ;;
    esac
done

# Chromium uses the last occurrence of each switch. Keep explicit opt-outs
# and feature trial/parameter bindings supplied by the caller.
feature=WebRtcPipeWireCamera
has_camera() {
    case ",$1," in
        *",$feature,"*|*",$feature<"*|*",$feature:"*) return 0 ;;
        *) return 1 ;;
    esac
}
if ! has_camera "$disabled" && ! has_camera "$enabled"; then
    if [[ -n $enable_index ]]; then
        args[enable_index]="--enable-features=${enabled:+$enabled,}$feature"
    else
        args=("--enable-features=$feature" "${args[@]}")
    fi
fi
exec "$browser" "${args[@]}"
