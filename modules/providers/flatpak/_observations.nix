{ lib, pkgs, ... }:
let
  source = pkgs.runCommand "foundation-flatpak-observation-source" { } ''
    mkdir -p "$out"
    cp ${../../../scripts/service_observation.py} "$out/service_observation.py"
    cp ${../../../scripts/foundation_observations.py} "$out/foundation_observations.py"
    cp ${../../../scripts/flatpak_reconcile.py} "$out/flatpak_reconcile.py"
  '';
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
  # updater policy and the activation DAG under the provider's control.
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
        && lib.hasPrefix "/nix/store/" (toString original)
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
}
