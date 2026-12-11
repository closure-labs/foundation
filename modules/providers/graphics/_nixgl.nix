{ lib, pkgs, ... }:
let
  system = pkgs.stdenv.hostPlatform.system;
  wrapVendor = package:
    let executable = lib.getExe package;
    in pkgs.writeShellScriptBin (builtins.baseNameOf executable) ''
      . ${../../home/desktop-session/_detect.sh}
      . ${./_wayland.sh}
      foundation_prefer_wayland "$@"
      exec ${executable} "$@"
    '';
  wrapVendors = lib.mapAttrs (name: package:
    if builtins.elem name [ "nixGLIntel" "nixGLNvidia" ] then wrapVendor package else package);
in {
  # Home Manager resolves these launchers before its optional Vulkan wrapper
  # and app entry point. Its package, desktop and service wrapping stays intact.
  options.targets.genericLinux.nixGL.packages = lib.mkOption {
    apply = packages:
      if packages == null then null
      else wrapVendors packages
        // lib.optionalAttrs (builtins.hasAttr system packages) {
          ${system} = wrapVendors packages.${system};
        }
        // lib.optionalAttrs (packages ? auto) {
          auto = wrapVendors packages.auto;
        };
  };
}
