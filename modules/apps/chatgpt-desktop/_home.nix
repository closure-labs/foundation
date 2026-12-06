{config, lib, pkgs, ...}: let
  desktopId = "chatgpt.desktop";
  contentType = "x-scheme-handler/codex";
in {
  xdg.mimeApps.defaultApplications = lib.mkIf config.xdg.mimeApps.enable {
    ${contentType} = lib.mkDefault [desktopId];
  };

  home.activation.chatgptDesktop = lib.hm.dag.entryAfter ["installPackages"] ''
    (
      export XDG_DATA_HOME=${lib.escapeShellArg config.xdg.dataHome}
      export XDG_CONFIG_HOME=${lib.escapeShellArg config.xdg.configHome}
      export XDG_DATA_DIRS=${lib.escapeShellArg "${config.home.profileDirectory}/share"}:''${XDG_DATA_DIRS:-/usr/local/share:/usr/share}

      desktop="$XDG_DATA_HOME/applications/${desktopId}"
      # Previous versions of the package registered a symlink to the raw entry.
      if [[ -L "$desktop" ]]; then
        target=$(${pkgs.coreutils}/bin/readlink -- "$desktop")
        if [[ "$target" =~ ^${builtins.storeDir}/[a-z0-9]{32}-chatgpt-[^/]+/share/applications/chatgpt\.desktop$ ]]; then
          launcher="''${target%/share/applications/${desktopId}}/lib/chatgpt/codex-launcher"
          if [[ ! -e "$target" ]] || { [[ -r "$launcher" ]] &&
            ${lib.getExe pkgs.gnugrep} -Fqx "desktop_source=\"$target\"" "$launcher"; }; then
            run rm -- "$desktop"
          fi
        fi
      fi

      ${lib.optionalString (!config.xdg.mimeApps.enable) ''
        # Leave externally managed MIME files to their owner.
        if [[ ! -L "$XDG_CONFIG_HOME/mimeapps.list" ]]; then
          if [[ "$(${lib.getExe' pkgs.xdg-utils "xdg-mime"} query default ${contentType})" != ${desktopId} ]]; then
            run ${lib.getExe' pkgs.glib "gio"} mime ${contentType} ${desktopId}
          fi
        fi
      ''}
    )
  '';
}
