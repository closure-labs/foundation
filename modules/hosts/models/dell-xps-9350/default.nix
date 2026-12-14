{
  perSystem = { pkgs, ... }: let
    package = import ./_package.nix { inherit pkgs; };
  in {
    packages.dell-grub = package;
    apps.dell-grub = {
      type = "app";
      program = "${package}/bin/foundation-dell-grub";
    };
  };
}
