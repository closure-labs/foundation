{ inputs, ... }:
let
  api = import ../../../lib { inherit inputs; };
  profile = builtins.fromJSON (builtins.readFile ../../../profile.json);
in
{
  flake = {
    lib = api;
    flakeModules.aspects = ../../home/construction/_aspects.nix;
    homeConfigurations.${profile.identity.username} = api.mkHomeConfiguration {
      inherit profile;
      modules = [ ../../../customize.nix ../../local.nix ];
    };
    templates.default = {
      path = ../../../templates/default;
      description = "Personal Home Manager flake importing Foundation";
    };
  };

  perSystem = { pkgs, system, ... }: let
    applications = api.mkApplications { inherit pkgs; };
    # Each of these commands is available through both nix build and nix run.
    commands = {
      inherit (applications) foundation;
      default = applications.foundation;
      nami = pkgs.callPackage ../../providers/nami/_package.nix {};
      tack = inputs.tack-tool.packages.${system}.default;
      home-apply = applications.homeApply;
      home-profile = applications.homeProfile;
      home-init = applications.homeInit;
      home-bootstrap = applications.homeBootstrap;
      home-update = applications.homeUpdate;
      home-migrate = applications.homeMigrate;
      app-status = applications.appStatus;
    };
  in {
    packages = commands // {
      role-cache = (api.mkHomeConfiguration {
        profile = profile // { roles = api.catalog.roleNames; };
      }).activationPackage;
      home-manager-template = api.mkConsumerTemplate { inherit pkgs; };
      home-profile-catalog = applications.profileCatalog;
      foundation-storage = applications.storage;
      user-nami = pkgs.writeText "user.nami" (api.namiFor profile).user;
    };

    apps = builtins.mapAttrs (_: package: {
      type = "app";
      program = pkgs.lib.getExe package;
    }) (commands // {
      firefox-preview = pkgs.writeShellApplication {
        name = "foundation-firefox-preview";
        runtimeInputs = [ pkgs.coreutils ];
        text = ''
          profile="$(mktemp -d)"
          trap 'rm -rf -- "$profile"' EXIT
          ${pkgs.lib.getExe commands.nami} try --package firefox firefox --no-remote --profile "$profile" "$@"
        '';
      };
      home-check = pkgs.writeShellApplication {
        name = "foundation-home-check";
        text = ''exec ${applications.foundation}/bin/foundation home check "$@"'';
      };
      home-configure = applications.configure;
      home-camera = applications.camera;
      home-storage = applications.storage;
    });

    devShells.ci = pkgs.mkShellNoCC {
      packages = with pkgs; [ bash jq python3 actionlint applications.yq ];
      passthru = { inherit (applications) yq; };
    };
  };
}
