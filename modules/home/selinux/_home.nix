{ config, lib, pkgs, ... }:
let
  verifier = pkgs.callPackage ./_verifier.nix { };
  directories = lib.unique [
    config.xdg.configHome
    config.xdg.dataHome
    "${config.xdg.configHome}/systemd/user"
    "${config.xdg.dataHome}/applications"
  ];
in
{
  options.foundation.selinux.enable = lib.mkOption {
    type = lib.types.bool;
    default = true;
    description = ''
      Check the Home Manager activation directories against the live SELinux
      policy on hosts with SELinux enabled. The check is advisory and read-only.
    '';
  };

  config = lib.mkIf config.foundation.selinux.enable {
    home.activation.foundationSelinux = lib.hm.dag.entryBetween [ "reloadSystemd" ] [ "linkGeneration" ] ''
      if [[ ! -v DRY_RUN ]]; then
        PATH="/usr/sbin:/usr/bin:/sbin:/bin" ${lib.getExe' pkgs.coreutils "timeout"} --kill-after=1s 12s ${lib.getExe verifier} \
          /sys/fs/selinux/enforce ${lib.escapeShellArgs ([ config.home.homeDirectory ] ++ directories)} || \
          warnEcho "Foundation SELinux: could not run the activation check."
      fi
    '';
  };
}
