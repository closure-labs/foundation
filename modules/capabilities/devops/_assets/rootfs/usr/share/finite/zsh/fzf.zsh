if (( $+commands[fd] )); then
  : "${FZF_DEFAULT_COMMAND=fd --type f --hidden --strip-cwd-prefix}"
elif (( $+commands[fdfind] )); then
  : "${FZF_DEFAULT_COMMAND=fdfind --type f --hidden --strip-cwd-prefix}"
fi

if [[ -v FZF_DEFAULT_COMMAND ]]; then
  export FZF_DEFAULT_COMMAND
  export FZF_CTRL_T_COMMAND="${FZF_CTRL_T_COMMAND-${FZF_DEFAULT_COMMAND}}"
fi

export FZF_DEFAULT_OPTS='
  --height=60%
  --layout=reverse
  --border=rounded
  --prompt="  "
  --pointer="  "
  --preview-window=right:65%:wrap:border-left
'

_foundation_fzf_preview=''
if (( $+commands[bat] )); then
  _foundation_fzf_preview='bat --color=always --style=plain,numbers --line-range=:500 {}'
elif (( $+commands[batcat] )); then
  _foundation_fzf_preview='batcat --color=always --style=plain,numbers --line-range=:500 {}'
fi

if [[ ! -v FZF_CTRL_T_OPTS ]]; then
  FZF_CTRL_T_OPTS='--walker=file,follow,hidden'
  if [[ -n $_foundation_fzf_preview ]]; then
    FZF_CTRL_T_OPTS+=" --preview '${_foundation_fzf_preview}'"
  fi
  export FZF_CTRL_T_OPTS
fi

_foundation_fzf_visible_files() {
  if (( $+commands[fd] )); then
    command fd --type f --strip-cwd-prefix --print0
  elif (( $+commands[fdfind] )); then
    command fdfind --type f --strip-cwd-prefix --print0
  else
    command find . -mindepth 1 -name '.*' -prune -o -type f -print0
  fi
}

_fzf_file_no_hidden() {
  local result
  local -a preview
  if [[ -n $_foundation_fzf_preview ]]; then
    preview=(--preview "$_foundation_fzf_preview")
  fi
  if IFS= read -r -d '' result < <(_foundation_fzf_visible_files | command fzf --read0 --print0 --no-multi "${preview[@]}"); then
    if [[ $result == -* ]]; then
      result="./$result"
    fi
    LBUFFER+=${(q)result}
  fi
  zle reset-prompt
}
if (( $+commands[fzf] )); then
  zle -N _fzf_file_no_hidden
fi
