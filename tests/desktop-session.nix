{ foundation }:
let
  profile = builtins.fromJSON (builtins.readFile ../profile.json);
  makeHome = name: desktop: modules: foundation.lib.mkHomeConfiguration {
    profile = profile // {
      foundation = name;
      host = profile.host // { inherit desktop; };
    } // (if name == "finite" then { capabilities = [ "support-tools" ]; } else { });
    inherit modules;
  };
  cursorVariables = vars: builtins.intersectAttrs { XCURSOR_THEME = null; XCURSOR_SIZE = null; } vars;
  checkProfile = name: desktop:
    let
      home = makeHome name desktop [ ];
      inherit (home) config pkgs;
      expectedPackage = pkgs.callPackage ../modules/home/desktop-session/_package.nix { };
      installed = builtins.filter (package: pkgs.lib.getName package == "foundation-session")
        config.home.packages;
      espanso = config.systemd.user.services.espanso;
    in
    assert builtins.filter (id: id == "home/desktop-session") config.foundation.featureIds == [ "home/desktop-session" ]
      || throw "${name} must select the desktop session aspect once";
    assert map (package: package.outPath) installed == [ expectedPackage.outPath ]
      || throw "${name} must install exactly one Foundation session detector";
    assert builtins.all (name: !(builtins.hasAttr name config.home.sessionVariables)) [
      "WAYLAND_DISPLAY"
      "WAYLAND_SOCKET"
      "XDG_SESSION_TYPE"
      "MOZ_ENABLE_WAYLAND"
    ] || throw "${name} must leave session detection to the runtime";
    assert cursorVariables config.systemd.user.sessionVariables == { }
      || throw "${name} must leave the cursor to the host until configured";
    assert name != "finite" || (
      espanso.Unit.After == [ "graphical-session-pre.target" ]
      && espanso.Unit.PartOf == [ "graphical-session.target" ]
      && espanso.Install.WantedBy == [ "graphical-session.target" ]
      && espanso.Unit.ConditionEnvironment == [ "WAYLAND_DISPLAY" "!XDG_SESSION_TYPE=x11" ]
      && espanso.Service.Type == "exec"
      && espanso.Service.ExecStart == [ "\"${config.home.homeDirectory}/.local/state/nami/profile/bin/espanso\" daemon" ]
      && pkgs.lib.hasSuffix "/bin/espanso-setup --check" espanso.Service.ExecCondition
    ) || throw "Espanso must run as a foreground daemon in configured Wayland sessions";
    assert name != "bluefin" || (
      !(config.systemd.user.sessionVariables ? MOZ_ENABLE_WAYLAND)
      && config.systemd.user.sessionVariables.NIXOS_OZONE_WL == "1"
      && config.home.sessionVariables.NIXOS_OZONE_WL == "1"
    ) || throw "Bluefin must defer Firefox policy to its wrapper and keep the current Ozone compatibility setting";
    true;

  cursorModule = { pkgs, ... }: {
    gtk.enable = true;
    home.pointerCursor = {
      package = pkgs.adwaita-icon-theme;
      name = "Adwaita";
      size = 37;
      gtk.enable = true;
    };
  };
  finiteCursor = makeHome "finite" "gnome" [ cursorModule { home.sessionVariables.NIXOS_OZONE_WL = ""; } ];
  finiteManager = finiteCursor.config.systemd.user.sessionVariables;
  finiteEnvironment = finiteCursor.config.xdg.configFile."environment.d/10-home-manager.conf".text;
  finiteInterface = finiteCursor.config.dconf.settings."org/gnome/desktop/interface";
  bluefinOverride = (makeHome "bluefin" "gnome" [ cursorModule {
    home.sessionVariables = { XCURSOR_SIZE = 41; NIXOS_OZONE_WL = ""; };
    systemd.user.sessionVariables = { XCURSOR_THEME = "Manager theme"; NIXOS_OZONE_WL = "1"; };
  } ]).config;
  disabledCursor = (makeHome "finite" "gnome" [ cursorModule {
    home.pointerCursor.enable = false;
    home.sessionVariables = { XCURSOR_SIZE = 41; NIXOS_OZONE_WL = null; };
  } ]).config;
  kdeCursor = (makeHome "bazzite" "kde" [ cursorModule ]).config;
in
assert checkProfile "finite" "gnome";
assert checkProfile "bluefin" "gnome";
assert checkProfile "bazzite" "kde";
assert cursorVariables finiteManager == { XCURSOR_THEME = "Adwaita"; XCURSOR_SIZE = "37"; };
assert finiteManager.NIXOS_OZONE_WL == "";
assert finiteInterface.cursor-theme == "Adwaita" && finiteInterface.cursor-size == 37;
assert finiteCursor.pkgs.lib.hasInfix "\nXCURSOR_SIZE=37\n" finiteEnvironment;
assert finiteCursor.pkgs.lib.hasInfix "\nXCURSOR_THEME=Adwaita\n" finiteEnvironment;
assert cursorVariables bluefinOverride.systemd.user.sessionVariables == {
  XCURSOR_THEME = "Manager theme";
  XCURSOR_SIZE = "41";
};
assert bluefinOverride.systemd.user.sessionVariables.NIXOS_OZONE_WL == "1";
assert bluefinOverride.home.sessionVariables.NIXOS_OZONE_WL == "";
assert cursorVariables disabledCursor.systemd.user.sessionVariables == { };
assert !(disabledCursor.systemd.user.sessionVariables ? NIXOS_OZONE_WL);
assert cursorVariables kdeCursor.systemd.user.sessionVariables == { };
true
