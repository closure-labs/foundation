{ config, lib, pkgs, ... }:
let
  installer = import ./_system-package.nix { inherit pkgs; };
  detector = pkgs.writeShellScript "foundation-has-ipu-camera" (builtins.readFile ./_has-ipu-camera.sh);
in {
  options.foundation.ipu7.system.enable = lib.mkEnableOption ''
    activation-time installation of the shared IPU7 camera policy.
    Installation can request sudo to manage root-owned WirePlumber files
  '';
  config = {
    lib.foundationIpuCamera = import ./_browser-packages.nix {
      inherit pkgs lib;
      detector = toString detector;
    };
    home.packages = [ installer ];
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
