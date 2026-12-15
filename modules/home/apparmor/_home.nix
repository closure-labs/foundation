{ config, lib, pkgs, ... }:
let
  verifier = pkgs.callPackage ./_verifier.nix { };
in
{
  options.foundation.apparmor.enable = lib.mkOption {
    type = lib.types.bool;
    default = true;
    description = ''
      Report Dakota's live AppArmor and loader status during activation.
      This read-only check cannot enable, disable or reload system policy.
    '';
  };

  config = lib.mkIf config.foundation.apparmor.enable {
    home.activation.foundationAppArmor = lib.hm.dag.entryBetween [ "reloadSystemd" ] [ "linkGeneration" ] ''
      if [[ ! -v DRY_RUN ]]; then
        ${lib.getExe' pkgs.coreutils "timeout"} --kill-after=1s 8s ${lib.getExe verifier} --activation || \
          warnEcho "Foundation could not confirm Dakota AppArmor status. Check the host policy."
      fi
    '';
  };
}
