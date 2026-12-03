{ lib, pkgs, ... }:
let
  probe = import ./_package.nix { inherit pkgs; };
in {
  home.activation.foundationBootloader = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    foundation_bootloader="$(${lib.getExe probe})"
  '';
}
