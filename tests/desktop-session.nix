{ foundation }:
let
  profile = builtins.fromJSON (builtins.readFile ../profile.json);
  checkProfile = name: desktop:
    let
      home = foundation.lib.mkHomeConfiguration {
        profile = profile // {
          foundation = name;
          host = profile.host // { inherit desktop; };
        } // (if name == "finite" then { capabilities = [ "support-tools" ]; } else { });
      };
      inherit (home) config pkgs;
      expectedPackage = pkgs.callPackage ../modules/home/desktop-session/_package.nix { };
      installed = builtins.filter (package: pkgs.lib.getName package == "foundation-session")
        config.home.packages;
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
    assert name != "finite" || config.systemd.user.services.espanso.Unit.ConditionEnvironment == "!XDG_SESSION_TYPE=x11"
      || throw "The selected Wayland Espanso service must skip known X11 sessions";
    assert name != "bluefin" || (
      !(config.systemd.user.sessionVariables ? MOZ_ENABLE_WAYLAND)
      && config.systemd.user.sessionVariables.NIXOS_OZONE_WL == "1"
      && config.home.sessionVariables.NIXOS_OZONE_WL == "1"
    ) || throw "Bluefin must defer Firefox policy to its wrapper and keep the current Ozone compatibility setting";
    true;
in
assert checkProfile "finite" "gnome";
assert checkProfile "bluefin" "gnome";
assert checkProfile "bazzite" "kde";
true
