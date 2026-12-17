{
  config,
  foundationPackageSets,
  lib,
  pkgs,
  ...
}: let
  appId = "ungoogled-chromium";
  chromium = config.lib.nixGL.wrap (config.lib.foundationIpuCamera.chromium foundationPackageSets.nixpkgs-unstable.ungoogled-chromium);
  profileDirectory = config.xdg.configHome + "/ungoogled-chromium";
  launcher = pkgs.writeShellApplication {
    name = appId;
    text = ''
      exec ${lib.getExe' chromium "chromium"} --class=${appId} --user-data-dir=${lib.escapeShellArg profileDirectory} "$@"
    '';
  };
in {
  home.packages = [launcher];
  xdg.desktopEntries.${appId} = {
    name = "Ungoogled Chromium";
    settings.StartupWMClass = appId;
    exec = "${lib.getExe launcher} %U";
    icon = "${chromium}/share/icons/hicolor/128x128/apps/chromium.png";
    categories = ["Network" "WebBrowser"];
    mimeType = ["text/html" "x-scheme-handler/http" "x-scheme-handler/https"];
  };
}
