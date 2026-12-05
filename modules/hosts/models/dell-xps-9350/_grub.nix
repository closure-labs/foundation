{ config, lib, pkgs, ... }:
let
  cfg = config.foundation.dellGrub;
  installer = import ./_package.nix { inherit pkgs; };
in {
  options.foundation.dellGrub.enable = lib.mkEnableOption ''
    activation-time configuration of the graphical console on the Dell model
    when booted through GRUB on an EFI OSTree host. Installation can request
    sudo to manage root-owned boot files
  '';
  config = {
    # Retain the command with the opt-out so removal remains available.
    home.packages = [ installer ];
    home.activation.foundationDellGrub = lib.mkIf cfg.enable (lib.hm.dag.entryAfter [ "linkGeneration" "foundationBootloader" ] ''
      if [[ "$foundation_bootloader" == grub ]]; then
        if [[ -n "''${DRY_RUN:-}" ]]; then
          ${lib.getExe installer} install --dry-run
        else
          ${lib.getExe installer} install
        fi
      fi
    '');
  };
}
