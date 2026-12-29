{ config, lib, pkgs, ... }:
let
  cfg = config.foundation.passwordManagers;
  desktop = lib.findFirst (p: lib.getName p == "bitwarden-desktop")
    (if builtins.elem "bitwarden-desktop" (config.foundation.nami.nixpkgs or [])
     then "${config.home.homeDirectory}/.local/state/nami/profile"
     else null)
    config.home.packages;
  manifest = {
    name = "com.8bit.bitwarden";
    description = "Bitwarden desktop <-> browser bridge";
    path = "${desktop}/libexec/desktop_proxy";
    type = "stdio";
    # Match Bitwarden's production Chrome, beta, Edge and Opera allowlist.
    allowed_origins = map (id: "chrome-extension://${id}/") [
      "nngceckbapebfimnlniiiahkandclblb"
      "hccnnhgbibccigepcmlgppchkpfdophk"
      "jbkfoedolllekgbhcbcoahefnbanhhlh"
      "ccnckbpmaceehanjmeomladnmlffdjgn"
    ];
  };
in {
  options.foundation.passwordManagers.bitwarden = {
    browserIntegration = lib.mkEnableOption "Bitwarden integration for Foundation's Ungoogled Chromium profile" // {
      default = true;
    };
    biometrics = lib.mkEnableOption "offer Bitwarden system authentication setup on interactive switches" // {
      default = true;
    };
  };

  config = lib.mkIf (cfg.enable && desktop != null && pkgs.stdenv.hostPlatform.isLinux) (lib.mkMerge [
    # Bitwarden rewrites its own Firefox, Chrome and Chromium hosts on startup.
    # Its Linux directory list does not include this separate user data directory.
    (lib.mkIf cfg.bitwarden.browserIntegration {
      xdg.configFile."ungoogled-chromium/NativeMessagingHosts/com.8bit.bitwarden.json".text =
        builtins.toJSON manifest;
    })
    (lib.mkIf cfg.bitwarden.biometrics {
      home.activation.foundationBitwarden = {
        after = [ "linkGeneration" ];
        before = [ ];
        data = ''
          run ${pkgs.python3}/bin/python3 -I ${./_bitwarden.py} \
            ${lib.escapeShellArg "${desktop}/share/polkit-1/actions/com.bitwarden.Bitwarden.policy"}
        '';
      };
    })
  ]);
}
