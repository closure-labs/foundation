{ pkgs, ... }: let espanso = pkgs.espanso-wayland; in {
  systemd.user.services.espanso = {
    Unit = {
      Description = "Espanso text expander";
      After = ["graphical-session.target"];
      PartOf = ["graphical-session.target"];
      # This package uses Wayland. Missing session metadata is possible in the
      # user manager during startup, so skip only an explicitly known X11 login.
      ConditionEnvironment = "!XDG_SESSION_TYPE=x11";
    };
    Service = {
      ExecStart = "${espanso}/bin/espanso launcher";
      Restart = "on-failure";
      RestartSec = 3;
    };
    Install.WantedBy = ["graphical-session.target"];
  };
}
