{
  perSystem = { pkgs, ... }: let
    package = import ./_system-package.nix { inherit pkgs; };
  in {
    packages.ipu7-system = package;
    apps.ipu7-system = {
      type = "app";
      program = "${package}/bin/foundation-ipu7-system";
    };
  };
}
