{ config, inputs, lib, pkgs, foundationComposition, ... }:
let
  cfg = config.foundation.nami;
  cli = inputs.self.packages.${pkgs.stdenv.hostPlatform.system}.nami;
  profile = "${config.home.homeDirectory}/.local/state/nami/profile";
  plan = import ./_plan.nix {
    resolved = foundationComposition;
    inherit (inputs.self.lib.profileDrafts) contract;
  };
  names = description: lib.mkOption {
    inherit description;
    type = lib.types.listOf lib.types.str;
    default = [];
  };
  manifest = import ./_render.nix {
    username = config.home.username;
    inherit (cfg) nixpkgs formula flathub nami;
  };
  # Nami resolves binaries outside the Nix evaluator. Preserve consumer
  # license restrictions for catalog apps without instantiating them.
  unfree = {
    _1password-gui = "1password";
    _1password-cli = "1password-cli";
    google-chrome = "google-chrome";
    zoom-us = "zoom";
    chatgpt = "chatgpt";
    claude-code = "claude-code";
    steam = "steam";
    packer = "packer";
  };
  permitted = name: pkgs.config.allowUnfreePredicate { inherit name; };
  catalogPackages = map (app: app.attribute) (builtins.filter (app: app.provider == "nix")
    (builtins.attrValues foundationComposition.applications));
  check = name:
    if unfree ? ${name} then permitted unfree.${name}
    else if !(builtins.elem name catalogPackages) then
      # Fail closed for arbitrary Nixpkgs selections under a restricted policy.
      let package = lib.attrByPath (lib.splitString "." name) null pkgs;
      in lib.isDerivation package && builtins.isString package.outPath
    else true;
  setup = pkgs.writeText "foundation.nami" cfg.manifest.setup;
in {
  imports = [
    # Preserve the simple list in existing consumer templates.
    (lib.mkRenamedOptionModule [ "services" "flatpak" "packages" ] [ "foundation" "nami" "flathub" ])
  ];
  options.foundation.nami = {
    nixpkgs = names "Nixpkgs attributes to install through Nami.";
    formula = names "Homebrew formulae for binaries unavailable from Nixpkgs.";
    flathub = names "Flathub IDs for applications unavailable from Nixpkgs.";
    nami = names "Nami's bundled packages.";
    manifest = lib.mkOption {
      type = lib.types.attrs;
      readOnly = true;
      description = "Merged Nami sources, editable-account preview and managed package set.";
    };
  };
  config = {
    foundation.nami = {
      nixpkgs = plan.additions;
      inherit manifest;
    };
    assertions = [{
      assertion = pkgs.config.allowUnfree || (
        builtins.all check manifest.sources.nixpkgs
        && (!(builtins.elem "claude-desktop" cfg.nami) || permitted "claude-desktop")
      );
      message = "Foundation packagePolicy rejected a Nami package.";
    }];
    home.packages = [ cli ];
    home.sessionPath = [ "${profile}/bin" ];
    systemd.user.sessionVariables.PATH =
      lib.mkDefault "${profile}/bin:${config.home.profileDirectory}/bin:$PATH";
    xdg.systemDirs.data = lib.mkBefore [ "${profile}/share" ];
    home.extraBuilderCommands = ''
      ln -s ${setup} "$out/foundation.nami"
    '';
    # Fail before Home Manager changes any files on an unprepared host.
    home.activation.checkFoundationNami = lib.hm.dag.entryBefore [ "writeBoundary" ] ''
      if [[ -z "''${DRY_RUN:-}" ]]; then
        namiRoot="''${NAMI_ROOT:-}"
        if [[ ! -S "$namiRoot/run/nami/daemon.sock" &&
              ! -S "$namiRoot/nix/var/nami/daemon.sock" &&
              ! -S "$namiRoot/nami/daemon.sock" &&
              ! -S "$namiRoot/nix/var/tray/daemon.sock" ]]; then
          echo "Foundation needs the Nami daemon. Check nami-daemon.service and prepare the host as described in docs/NAMI.md." >&2
          exit 1
        fi
      fi
    '';
    home.activation.foundationNami = lib.hm.dag.entryBetween
      [ "installPackages" "linkGeneration" ] [ "writeBoundary" ] ''
        # The default activation PATH omits the distribution's Flatpak.
        PATH="$PATH:/usr/bin:/bin" run ${pkgs.python3}/bin/python3 -I ${./_activate.py} ${lib.getExe cli} ${setup} ${lib.escapeShellArg config.home.username}
      '';
  };
}
