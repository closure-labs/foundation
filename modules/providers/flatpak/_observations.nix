{ config, lib, pkgs, ... }:
let
  enabled = config.services.flatpak.enable && config.systemd.user.enable;
  unit = "systemd/user/flatpak-managed-install.service";
  sourceFiles = [
    "service_observation.py"
    "foundation_observations.py"
    "flatpak_reconcile.py"
    "flatpak_activation.py"
  ];
  source =
    # A filter alone would silently omit a missing file or a symlink.
    assert builtins.all (file: builtins.readFileType (../../../scripts + "/${file}") == "regular") sourceFiles;
    builtins.path {
      name = "foundation-flatpak-observation-source";
      path = ../../../scripts;
      filter = path: type: type == "regular" && builtins.elem (baseNameOf path) sourceFiles;
    };
  check = ''env XDG_RUNTIME_DIR="''${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" ${pkgs.python3}/bin/python3 ${source}/flatpak_activation.py'';
  systemctl = lib.escapeShellArg config.systemd.user.systemctlPath;
  unitSource = if enabled then toString config.xdg.configFile.${unit}.source else null;
  manifest = pkgs.writeText "foundation-managed-flatpaks.json" (builtins.toJSON {
    schema = 1;
    inherit enabled;
    refs = if enabled then map (app: app.appId) config.services.flatpak.packages else [ ];
    unit = unitSource;
  });
  reconcile = original:
    let
      installMarker = "# Flatpak installation commands. The script manages the update lifecycles";
      refreshState = ''OLD_STATE="$(printf '%s\0%s' "$OLD_STATE" "$NEW_STATE" | ${pkgs.python3}/bin/python3 ${source}/flatpak_reconcile.py ${pkgs.flatpak}/bin/flatpak)"'';
    in
    pkgs.runCommand "foundation-flatpak-managed-install" { } ''
      cp ${original} "$out"
      chmod 755 "$out"
      substituteInPlace "$out" --replace-fail \
        ${lib.escapeShellArg installMarker} \
        ${lib.escapeShellArg "${refreshState}\n${installMarker}"}
    '';
  observe =
    original:
    pkgs.writeShellScript "foundation-observe-flatpak" ''
      exec ${pkgs.python3}/bin/python3 ${source}/service_observation.py ${lib.escapeShellArg (toString (reconcile original))}
    '';
in
{
  # Let the pinned provider re-run its normal install branch for a declared
  # app that is absent from the user installation. Keep persistent state,
  # updater policy and service under the provider's control.
  options.systemd.user.services = lib.mkOption {
    apply = lib.mapAttrs (
      name: unit:
      let
        commands = lib.toList (unit.Service.ExecStart or [ ]);
        original = if builtins.length commands == 1 then builtins.head commands else "";
      in
      if
        name == "flatpak-managed-install"
        && builtins.length commands == 1
        && lib.hasPrefix "${builtins.storeDir}/" (toString original)
        && lib.hasSuffix "-flatpak-managed-install" (toString original)
      then
        unit
        // {
          Service = unit.Service // {
            ExecStart = [ (observe original) ];
            EnvironmentFile = (lib.toList (unit.Service.EnvironmentFile or [ ])) ++ [
              "-%t/foundation-observation.env"
            ];
          };
        }
      else
        unit
    );
  };

  config = lib.mkMerge [
    {
      home.extraBuilderCommands = ''
        ln -s ${manifest} "$out/foundation-managed-flatpaks.json"
      '';
    }
    (lib.mkIf enabled {
      services.flatpak.restartOnFailure.enable = lib.mkDefault false;
      systemd.user.services.flatpak-managed-install = {
        Unit.JobTimeoutSec = lib.mkDefault "15min";
        # Leave time for the job to report back before sd-switch's 15-minute wait expires.
        Service.TimeoutStartSec = lib.mkDefault "14min";
      };

      home.activation.foundationFlatpakSnapshot = lib.hm.dag.entryBetween [ "reloadSystemd" ] [ "linkGeneration" ] ''
        if [[ ! -v DRY_RUN ]]; then
          foundationFlatpakStart=$(${check} snapshot ${systemctl} 2>/dev/null) || foundationFlatpakStart=0
        fi
      '';
      home.activation.flatpak-managed-install = lib.mkOverride 90 (lib.hm.dag.entryAfter [ "reloadSystemd" ] ''
        if [[ ! -v DRY_RUN ]] && ! ${check} finish ${systemctl} "$foundationFlatpakStart" ${lib.escapeShellArg unitSource}; then
          warnEcho "Managed Flatpak reconciliation is incomplete. Home Manager activation will continue. See journalctl --user -u flatpak-managed-install.service."
        fi
        unset foundationFlatpakStart
      '');
    })
  ];
}
