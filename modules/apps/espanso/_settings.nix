{ lib, pkgs, ... }:
let
  espanso = pkgs.espanso-wayland;
  setup = pkgs.writeShellApplication {
    name = "espanso-setup";
    runtimeInputs = [ pkgs.coreutils espanso ];
    text = builtins.readFile ./_setup.sh;
  };
in {
  home.packages = [ setup ];

  systemd.user.services.espanso = {
    Unit = {
      Description = "Espanso text expander";
      After = [ "graphical-session-pre.target" ];
      PartOf = [ "graphical-session.target" ];
      ConditionEnvironment = [ "WAYLAND_DISPLAY" "!XDG_SESSION_TYPE=x11" ];
      StartLimitIntervalSec = 60;
      StartLimitBurst = 3;
    };
    Service = {
      Type = "exec";
      ExecCondition = "${lib.getExe setup} --check";
      ExecStart = "${lib.getExe espanso} daemon";
      Restart = "on-failure";
      RestartSec = 3;
    };
    Install.WantedBy = [ "graphical-session.target" ];
  };
}
