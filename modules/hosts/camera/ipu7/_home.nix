{ config, lib, pkgs, ... }:
let
  installer = import ./_system-package.nix { inherit pkgs; };
  browsers = config.foundation.ipu7.browsers.enable;
  source = builtins.path {
    name = "foundation-ipu7-browser-defaults";
    path = ./.;
    filter = path: type: type == "regular" && builtins.elem (baseNameOf path) [ "_browsers.py" "_check.py" ];
  };
  selected = config.foundation.nami.manifest.sources.nixpkgs;
  defaults = "${pkgs.python3}/bin/python3 -IB ${source}/_browsers.py"
    + lib.optionalString (builtins.elem "firefox" selected) " --firefox"
    + lib.optionalString (builtins.elem "google-chrome" selected) " --chrome";
in {
  options.foundation.ipu7.browsers.enable = lib.mkEnableOption
    "PipeWire camera defaults in Firefox and Google Chrome on Intel IPU7 machines"
    // { default = true; };
  options.foundation.ipu7.system.enable = lib.mkEnableOption ''
    activation-time installation of the shared IPU7 camera policy.
    Installation can request sudo to manage root-owned WirePlumber files
  '';
  config = {
    home.packages = [ installer ];
    # Seed unlocked profiles synchronously, including on first activation
    # before a user systemd instance is available.
    home.activation.foundationIpu7Browsers = lib.mkIf browsers
      (lib.hm.dag.entryAfter [ "installPackages" "linkGeneration" "reloadSystemd" ] ''
        run ${defaults} || {
          rc=$?
          if [[ $rc != 75 ]]; then exit "$rc"; fi
          ${config.systemd.user.systemctlPath} --user start foundation-ipu7-browsers.service ||
            echo "Foundation will retry the IPU7 camera settings at next login." >&2
        }
      '');
    systemd.user.services.foundation-ipu7-browsers = lib.mkIf browsers {
      Unit = {
        Description = "Apply PipeWire camera defaults when browser profiles are unlocked";
        ConditionPathExistsGlob = [
          "|/sys/bus/pci/drivers/intel-ipu7/????:??:??.?"
          "|/sys/bus/pci/drivers/ipu7/????:??:??.?"
        ];
      };
      Service = {
        Type = "exec";
        ExecStart = "${defaults} --wait-with ${pkgs.inotify-tools}/bin/inotifywait";
      };
      Install.WantedBy = [ "default.target" ];
    };
    # Hardware detection is runtime-only. No capture or legacy repair occurs.
    home.activation.foundationIpu7 = lib.mkIf config.foundation.ipu7.system.enable
      (lib.hm.dag.entryAfter [ "linkGeneration" ] ''
        if [[ -n "''${DRY_RUN:-}" ]]; then
          ${lib.getExe installer} install --dry-run
        else
          ${lib.getExe installer} install
        fi
      '');
  };
}
