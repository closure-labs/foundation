{ config, lib, pkgs, ... }:
let
  shell = config.foundation.defaultShell;
  command = lib.escapeShellArgs [
    "${pkgs.python3}/bin/python3" "-I" "${./_login-shell.py}"
    config.home.username shell
  ];
in {
  options.foundation.defaultShell = lib.mkOption {
    type = lib.types.nullOr (lib.types.strMatching "[a-zA-Z][a-zA-Z0-9._+-]*");
    default = null;
    example = "fish";
    description = "Login shell name from the host's /etc/shells. Leave null to preserve the account setting.";
  };

  config.home.activation = lib.mkIf (shell != null) {
    # Check before switching. Resolve again when applying to handle a host
    # update between these steps. Home Manager's run respects dry runs.
    checkFoundationShell = lib.hm.dag.entryBefore [ "writeBoundary" ] ''
      run ${command} --check
    '';
    foundationShell = lib.hm.dag.entryAfter [ "installPackages" "linkGeneration" "reloadSystemd" ] ''
      run ${command}
    '';
  };
}
