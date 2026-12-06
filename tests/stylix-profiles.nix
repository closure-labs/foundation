{ foundation }:
let
  inherit (foundation.lib) mkHomeConfiguration;
  profile = builtins.fromJSON (builtins.readFile ../profile.json);
  workstation = name: desktop: profile // {
    foundation = name;
    host = profile.host // { inherit desktop; };
  };
  cases = [
    { workstationName = "finite"; preset = "foundation-slate"; accent = "teal"; background = "161c23"; }
    { workstationName = "silverblue"; preset = "catppuccin-mocha"; accent = "purple"; background = "1e1e2e"; }
    { workstationName = "bluefin"; preset = "gruvbox-dark-hard"; accent = "orange"; background = "1d2021"; }
    { workstationName = "finite"; preset = "vates-dark"; accent = "purple"; background = "1a1b38"; gtkAccent = "8f84ff"; }
    { workstationName = "bluefin"; preset = "darcula"; accent = "orange"; background = "2b2b2b"; gtkAccent = "bda2cc"; }
  ];
  assertTheme = { workstationName, preset, accent, background, gtkAccent ? null }:
    let
      home = mkHomeConfiguration {
        profile = workstation workstationName "gnome";
        modules = [ ({ foundationThemes, ... }: {
          imports = [ foundationThemes.${preset} ];
        }) ];
      };
      inherit (home) config;
      interface = config.dconf.settings."org/gnome/desktop/interface";
      gtk3 = config.xdg.configFile."gtk-3.0/gtk.css".source;
      gtk4 = config.xdg.configFile."gtk-4.0/gtk.css".source;
    in
    assert builtins.hasAttr preset foundation.lib.stylixProfiles;
    assert config.stylix.enable;
    assert !config.stylix.autoEnable;
    assert pkgsLib.toLower config.lib.stylix.colors.base00 == background;
    assert gtkAccent == null || pkgsLib.toLower config.lib.stylix.colors.base0D == gtkAccent;
    assert interface.color-scheme == "prefer-dark";
    assert interface.accent-color == accent;
    assert !config.stylix.targets.gnome.enable;
    assert config.stylix.targets.gtk.enable;
    assert !config.stylix.targets.gtk.flatpakSupport.enable;
    assert gtk3 == gtk4;
    gtk4;
  assertNoDefaultTheme = name: desktop:
    let
      config = (mkHomeConfiguration { profile = workstation name desktop; }).config;
      interface = config.dconf.settings."org/gnome/desktop/interface" or { };
    in
    assert !(config.stylix.enable or false);
    assert !(interface ? color-scheme);
    assert !(interface ? accent-color);
    assert !(config.xdg.configFile ? "gtk-4.0/gtk.css");
    true;
  pkgsLib = foundation.lib.inputs.nixpkgs.lib;
  nativeGnome = (mkHomeConfiguration {
    profile = workstation "finite" "gnome";
    modules = [ ({ foundationThemes, ... }: {
      imports = [ foundationThemes.foundation-slate ];
      stylix.targets.gtk.enable = false;
    }) ];
  }).config;
in
assert assertNoDefaultTheme "finite" "gnome";
assert assertNoDefaultTheme "bazzite" "kde";
assert nativeGnome.dconf.settings."org/gnome/desktop/interface".color-scheme == "prefer-dark";
assert !(nativeGnome.xdg.configFile ? "gtk-4.0/gtk.css");
map assertTheme cases
