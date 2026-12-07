setopt errexit nounset pipefail

assets=$1
test_root=$(mktemp -d)
trap 'rm -rf -- "$test_root"' EXIT
mkdir -p "$test_root"/{native,modern,picker,project,project/.secret}
ln -s "$(command -v find)" "$test_root/native/find"
for tool in eza batcat rg fdfind; do
  ln -s "$(whence -p true)" "$test_root/modern/$tool"
done

printf '#!%s\n' "$(command -v bash)" > "$test_root/picker/fzf"
cat >> "$test_root/picker/fzf" <<'BASH'
set -eu
[[ "$1 $2 $3" == '--read0 --print0 --no-multi' ]]
while IFS= read -r -d '' item; do
  [[ $item != */.secret/* ]]
  if [[ $item == "$FOUNDATION_TEST_SELECTION" ]]; then
    selected=$item
  fi
done
printf '%s\0' "$selected"
BASH
chmod +x "$test_root/picker/fzf"

ZVM_CURSOR_BEAM=beam
ZVM_CURSOR_BLOCK=block

(
  path=("$test_root/native")
  unset FZF_DEFAULT_COMMAND FZF_CTRL_T_COMMAND FZF_CTRL_T_OPTS
  source "$assets/aliases.zsh"
  source "$assets/fzf.zsh"
  source "$assets/bindings.zsh"
  [[ ! -v 'aliases[ls]' && ! -v 'aliases[cat]' && ! -v 'aliases[grep]' ]]
  [[ $aliases[ll] == 'ls -lh' && $aliases[la] == 'ls -lah' ]]
  [[ ! -v FZF_DEFAULT_COMMAND && ! -v FZF_CTRL_T_COMMAND ]]
  [[ $FZF_CTRL_T_OPTS == '--walker=file,follow,hidden' ]]
  before=$(bindkey '^R')
  zvm_after_init
  [[ $(bindkey '^R') == "$before" ]]
  (( ! $+widgets[_fzf_file_no_hidden] ))
)

(
  path=("$test_root/modern" "$test_root/picker" "$test_root/native")
  unset FZF_DEFAULT_COMMAND FZF_CTRL_T_COMMAND FZF_CTRL_T_OPTS
  source "$assets/aliases.zsh"
  source "$assets/fzf.zsh"
  source "$assets/bindings.zsh"
  [[ $aliases[ls] == 'eza --icons' && $aliases[cat] == batcat && $aliases[grep] == 'rg --color=auto' ]]
  [[ $FZF_DEFAULT_COMMAND == 'fdfind --type f --hidden --strip-cwd-prefix' ]]
  [[ $FZF_CTRL_T_OPTS == *"--preview 'batcat "* ]]
  fzf-history-widget() { :; }
  zle -N fzf-history-widget
  zvm_after_init
  [[ $(bindkey '^R') == *' fzf-history-widget' ]]
  [[ $(bindkey '^F') == *' _fzf_file_no_hidden' ]]
  [[ $(bindkey '^T') != *' fzf-file-widget' ]]
)

(
  path=("$test_root/picker" "$test_root/native")
  builtin cd "$test_root/project"
  export FOUNDATION_TEST_SELECTION=$'./file with spaces and a\nnewline.txt'
  print -r -- data > "$FOUNDATION_TEST_SELECTION"
  print -r -- hidden > .secret/omit.txt
  source "$assets/fzf.zsh"
  zle() { [[ $* == reset-prompt ]]; }
  LBUFFER=''
  _fzf_file_no_hidden
  words=( ${(z)LBUFFER} )
  [[ $#words == 1 && ${(Q)words[1]} == "$FOUNDATION_TEST_SELECTION" ]]
)
