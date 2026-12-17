{ api, pkgs, profile, ... }:
let
  configFor = foundation: packages: modules:
    (api.mkHomeConfiguration {
      profile = profile // { inherit foundation packages; };
      inherit modules;
    }).config;
  dakota = configFor "bluefin-gnomeos";
  selected = dakota [ "firefox" "ungoogled-chromium" ] [ ];
  companion = config: config.foundation.firefox.enableNativeCompanion;
  id = "ungoogled-chromium";
  entry = selected.xdg.desktopEntries.${id};
  wrapperFor = config: pkgs.lib.findFirst (p: (p.name or "") == id) null config.home.packages;
  wrapper = wrapperFor selected;
  chromium = enabled: wrapperFor (dakota [ id ] [ {
    foundation.ungoogledChromium.useXWayland = enabled;
  } ]);
in
assert companion selected;
assert selected.programs.firefox.package == null;
assert builtins.any (p: (p.name or "") == "firefox-nix") selected.home.packages;
assert !(companion (dakota [ ] [ ]));
assert !(companion (dakota [ "firefox" ] [ { foundation.firefox.enableNativeCompanion = false; } ]));
assert !(companion (configFor "finite" [ "firefox" ] [ ]));
assert pkgs.lib.hasInfix "--ozone-platform=x11" (chromium true).text;
assert !(pkgs.lib.hasInfix "--ozone-platform=x11" (chromium false).text);
assert entry.settings.StartupWMClass == id;
assert entry.exec == "${pkgs.lib.getExe wrapper} %U";
assert pkgs.lib.hasInfix "--class=${id} " wrapper.text;
pkgs.runCommand "browser-launchers" { } "touch $out"
