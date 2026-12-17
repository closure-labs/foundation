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
      ${lib.optionalString config.foundation.ungoogledChromium.useXWayland ''
        if [[ -n ''${DISPLAY:-} ]]; then
          # GTK reports logical pixels. XWayland needs the scaled X resource.
          if [[ -z ''${XCURSOR_SIZE:-} ]]; then
            while read -r key value; do
              if [[ $key == Xcursor.size: && $value =~ ^[1-9][0-9]*$ ]]; then
                export XCURSOR_SIZE="$value"
                break
              fi
            done < <(${pkgs.xrdb}/bin/xrdb -query 2>/dev/null || true)
          fi
          export XCURSOR_PATH="''${XCURSOR_PATH:-$HOME/.local/share/icons:$HOME/.icons}:/usr/share/icons:/usr/share/pixmaps"
          unset NIXOS_OZONE_WL
          set -- --ozone-platform=x11 "$@"
        fi
      ''}
      exec ${lib.getExe' chromium "chromium"} --class=${appId} --user-data-dir=${lib.escapeShellArg profileDirectory} "$@"
    '';
  };
in {
  options.foundation.ungoogledChromium.useXWayland = lib.mkOption {
    type = lib.types.bool;
    default = true; # 1Password/arboard#261
    description = "Use X11 when DISPLAY is available for Ungoogled Chromium clipboard compatibility.";
  };

  config.home.packages = [launcher];
  config.xdg.desktopEntries.${appId} = {
    name = "Ungoogled Chromium";
    settings.StartupWMClass = appId;
    exec = "${lib.getExe launcher} %U";
    icon = "${chromium}/share/icons/hicolor/128x128/apps/chromium.png";
    categories = ["Network" "WebBrowser"];
    mimeType = ["text/html" "x-scheme-handler/http" "x-scheme-handler/https"];
  };
}
