{ foundation }:
let
  inherit (foundation.lib) inputs mkHomeConfiguration stylixProfiles;
  profile = builtins.fromJSON (builtins.readFile ../profile.json);
  pkgs = inputs.nixpkgs.legacyPackages.${profile.host.system};
  inherit (pkgs) lib;
  workstation = name: desktop: profile // {
    foundation = name;
    host = profile.host // { inherit desktop; };
  };
  cases = [
    {
      workstationName = "finite";
      preset = "foundation-slate";
      accent = "teal";
      background = "161c23";
      gtkAccent = "80c8e6";
    }
    {
      workstationName = "silverblue";
      preset = "catppuccin-mocha";
      accent = "purple";
      background = "1e1e2e";
      gtkAccent = "89b4fa";
    }
    {
      workstationName = "bluefin";
      preset = "gruvbox-dark-hard";
      accent = "orange";
      background = "1d2021";
      gtkAccent = "83a598";
    }
    {
      workstationName = "finite";
      preset = "vates-dark";
      accent = "purple";
      background = "1a1b38";
      gtkAccent = "8f84ff";
      gtkWarning = "f08019";
      gtkSelection = "9b92ff";
    }
    {
      workstationName = "bluefin";
      preset = "darcula";
      accent = "orange";
      background = "2b2b2b";
      gtkAccent = "bda2cc";
      gtkWarning = "e19a62";
    }
  ];

  gnomeInterface = config: config.dconf.settings."org/gnome/desktop/interface" or { };

  checkTheme = { name, config, accent, background, gtkAccent, gtkWarning ? null, gtkSelection ? null }:
    let
      interface = gnomeInterface config;
      gtk3 = config.xdg.configFile."gtk-3.0/gtk.css".source;
      gtk4 = config.xdg.configFile."gtk-4.0/gtk.css".source;
    in
    assert config.stylix.enable;
    assert !config.stylix.autoEnable;
    assert config.stylix.polarity == "dark";
    assert interface.color-scheme == "prefer-dark";
    assert interface.accent-color == accent;
    assert !config.stylix.targets.gnome.enable;
    assert config.stylix.targets.gtk.enable;
    assert !config.stylix.targets.gtk.flatpakSupport.enable;
    assert gtk3 == gtk4;
    pkgs.runCommand "foundation-${name}-gtk.css" { } ''
      assert_color() {
        # Stylix appends per-theme overrides. Check the final definition.
        awk -v name="$1" -v expected="#$2" '
          $1 == "@define-color" && $2 == name {
            color = $3
            sub(/;$/, "", color)
          }
          END {
            if (tolower(color) != expected) {
              printf "Expected %s = %s, got %s\n", name, expected, color > "/dev/stderr"
              exit 1
            }
          }
        ' ${gtk4}
      }

      assert_color window_bg_color ${background}
      assert_color accent_color ${gtkAccent}
      assert_color accent_bg_color ${gtkAccent}
      ${lib.optionalString (gtkWarning != null) ''
        assert_color warning_color ${gtkWarning}
        assert_color warning_bg_color ${gtkWarning}
      ''}
      ${lib.optionalString (gtkSelection != null) ''
        sed -n '/^selection {$/,/^}$/p' ${gtk4} | tr '[:upper:]' '[:lower:]' > selection.css
        diff -u - selection.css <<'EOF'
        selection {
          background-color: #${gtkSelection};
          color: #${background};
        }
        EOF
      ''}
      cp ${gtk4} "$out"
    '';

  checkWorkstation = { workstationName, preset, ... } @ case:
    let
      config = (mkHomeConfiguration {
        profile = workstation workstationName "gnome";
        modules = [ ({ foundationThemes, ... }: {
          imports = [ foundationThemes.${preset} ];
        }) ];
      }).config;
    in
    checkTheme ((builtins.removeAttrs case [ "workstationName" "preset" ]) // { inherit config; name = preset; });

  assertNoGtkStylesheet = config:
    assert !(config.xdg.configFile ? "gtk-3.0/gtk.css");
    assert !(config.xdg.configFile ? "gtk-4.0/gtk.css");
    true;

  assertNoDesktopTheme = config:
    let interface = gnomeInterface config;
    in
    assert !(interface ? color-scheme);
    assert !(interface ? accent-color);
    assertNoGtkStylesheet config;

  assertNoDefaultTheme = name: desktop:
    let config = (mkHomeConfiguration { profile = workstation name desktop; }).config;
    in
    assert !(config.stylix.enable or false);
    assertNoDesktopTheme config;

  kde = (mkHomeConfiguration {
    profile = workstation "bazzite" "kde";
    modules = [ stylixProfiles.foundation-slate ];
  }).config;

  nativeGnome = (mkHomeConfiguration {
    profile = workstation "finite" "gnome";
    modules = [ stylixProfiles.foundation-slate { stylix.targets.gtk.enable = false; } ];
  }).config;

  standalone = (inputs.home-manager.lib.homeManagerConfiguration {
    inherit pkgs;
    modules = [
      stylixProfiles.foundation-slate
      { home = { inherit (profile.identity) homeDirectory username; stateVersion = "26.05"; }; }
    ];
  }).config;
in
assert assertNoDefaultTheme "finite" "gnome";
assert assertNoDefaultTheme "bazzite" "kde";
assert kde.stylix.enable;
assert !kde.stylix.targets.gtk.enable;
assert assertNoDesktopTheme kde;
assert (gnomeInterface nativeGnome).color-scheme == "prefer-dark";
assert (gnomeInterface nativeGnome).accent-color == "teal";
assert assertNoGtkStylesheet nativeGnome;
map checkWorkstation cases ++ [
  (checkTheme {
    name = "standalone-foundation-slate";
    config = standalone;
    accent = "teal";
    background = "161c23";
    gtkAccent = "80c8e6";
  })
]
