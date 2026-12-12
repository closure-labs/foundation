{ config, lib, ... }: {
  # Keep the existing integration with Bluefin's stock Fzf binary.
  # HM's pinned Fzf module cannot be enabled without installing its package,
  # so keep the explicit Finite shell integration as declarative configuration.
  programs.zsh.initContent = lib.mkIf (!config.programs.fzf.enable && config.programs.fzf.enableZshIntegration) (
    lib.mkOrder 910 ''
      if [[ -x /usr/bin/fzf ]]; then
        source <(/usr/bin/fzf --zsh)
      elif [[ -x /home/linuxbrew/.linuxbrew/bin/fzf ]]; then
        if (( ! $+commands[fzf] )); then
          path+=(/home/linuxbrew/.linuxbrew/bin)
        fi
        source <(/home/linuxbrew/.linuxbrew/bin/fzf --zsh)
      fi
    ''
  );
}
