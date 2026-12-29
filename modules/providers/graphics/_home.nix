{ config, lib, pkgs, ... }:
{
  fonts.fontconfig.enable = true;
  xdg.enable = true;
  targets.genericLinux = {
    enable = true;
    # The system-manager module owns /run/opengl-driver for every account.
    gpu.enable = false;
  };

  home.sessionSearchVariables.XCURSOR_PATH = lib.mkBefore [
    "${config.xdg.dataHome}/icons"
    "${config.home.homeDirectory}/.icons"
  ];

  # Include application exports for D-Bus activated apps as well as shells.
  systemd.user.sessionVariables.XDG_DATA_DIRS = lib.mkOverride 90 (
    lib.concatStringsSep ":" (lib.unique (
      [ "${config.xdg.dataHome}/flatpak/exports/share" ]
      ++ config.xdg.systemDirs.data
      ++ [ "/var/lib/flatpak/exports/share" ]
    ))
  );

  # Remove only symlinks through the retired Foundation GNOME profile.
  home.activation.foundationRefreshLaunchers = lib.hm.dag.entryAfter [ "installPackages" "linkGeneration" ] ''
    run ${pkgs.python3}/bin/python3 ${./_refresh-launchers.py} ${lib.escapeShellArg config.xdg.dataHome}
  '';
}
