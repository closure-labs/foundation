{
  config,
  inputs,
  lib,
  ...
}: {
  imports = [ ./_nixgl.nix ./_launchers.nix ];

  fonts.fontconfig.enable = true;

  # Generic Linux sets XCURSOR_PATH, which replaces libwayland's default
  # search path. Retain the locations for user-installed cursor themes.
  home.sessionSearchVariables.XCURSOR_PATH = lib.mkBefore [
    "${config.xdg.dataHome}/icons"
    "${config.home.homeDirectory}/.icons"
  ];

  # A cold Flatpak install exceeded sd-switch's two-minute default in the VM.
  # Allow sd-switch to wait for the managed installation during activation.
  systemd.user.servicesStartTimeoutMs = 15 * 60 * 1000;

  # The generic-Linux default appends the manager's inherited value on every
  # reload, duplicating D-Bus service search paths. Use declared directories
  # and retain both Flatpak export locations without growing the variable.
  # Extend xdg.systemDirs.data to add paths; an explicit stronger override
  # can replace this value when a consumer needs full control.
  systemd.user.sessionVariables.XDG_DATA_DIRS = lib.mkOverride 90 (
    lib.concatStringsSep ":" (lib.unique (
      ["${config.xdg.dataHome}/flatpak/exports/share"]
      ++ config.xdg.systemDirs.data
      ++ ["/var/lib/flatpak/exports/share"]
    ))
  );

  targets.genericLinux = {
    enable = true;
    gpu.enable = false;
    nixGL = {
      packages = inputs.nixGL.packages;
      defaultWrapper = lib.mkDefault "mesa";
      vulkan.enable = lib.mkDefault false;
    };
  };

  services.flatpak = {
    enable = true;
    uninstallUnmanaged = false;
    # Drop runtimes no installed application needs while preserving extra apps.
    uninstallUnused = true;
    update.auto.enable = false;
  };

  xdg.enable = true;
}
