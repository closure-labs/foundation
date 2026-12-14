inputs: let
    system = "x86_64-linux";
    pkgs = inputs.nixpkgs.legacyPackages.${system};
    api = import ../../../lib {inherit inputs;};
    profile = builtins.fromJSON (builtins.readFile ../../../profile.json);
    home = api.mkHomeConfiguration {
      inherit profile;
      modules = [../../../customize.nix ../../local.nix];
    };
    applications = api.mkApplications {inherit pkgs;};
    tack = inputs.tack-tool.packages.${system}.default;
  in {
    lib = api;
    flakeModules.aspects = ../../home/construction/_aspects.nix;
    homeConfigurations.${profile.identity.username} = home;
    packages.${system} = {
      foundation = applications.foundation;
      default = applications.foundation;
      inherit tack;
      # Realize shared app and service dependencies without changing the default home.
      role-cache = (api.mkHomeConfiguration {
        profile = profile // { roles = api.catalog.roleNames; };
      }).activationPackage;
      home-apply = applications.homeApply;
      home-manager-template = api.mkConsumerTemplate {inherit pkgs;};
      home-profile-catalog = pkgs.writeText "home-profile-catalog.json" (builtins.toJSON api.homeCatalog);
      home-profile = applications.homeProfile;
      home-init = applications.homeInit;
      home-bootstrap = applications.homeBootstrap;
      home-update = applications.homeUpdate;
      home-migrate = applications.homeMigrate;
      app-status = applications.appStatus;
      foundation-storage = applications.storage;
      xinux-software-center = import ../../apps/xinux-software-center/_package.nix {
        pkgs = inputs.nixpkgs-unstable.legacyPackages.${system};
        foundationCommand = applications.foundation;
      };
    };
    apps.${system} = let
      app = package: { type = "app"; program = pkgs.lib.getExe package; };
    in {
      default = app applications.foundation;
      tack = app tack;
      foundation = app applications.foundation;
      firefox-preview = app (pkgs.writeShellApplication {
        name = "foundation-firefox-preview";
        runtimeInputs = [pkgs.coreutils];
        text = ''
          profile="$(mktemp -d -t foundation-firefox-preview.XXXXXXXX)"
          trap 'rm -rf -- "$profile"' EXIT
          ${pkgs.lib.getExe inputs.nixpkgs-unstable.legacyPackages.${system}.firefox} \
            --no-remote --profile "$profile"
        '';
      });
      home-profile = app applications.homeProfile;
      home-init = app applications.homeInit;
      home-bootstrap = app applications.homeBootstrap;
      home-check = app (pkgs.writeShellApplication {
        name = "foundation-home-check";
        text = ''exec ${applications.foundation}/bin/foundation home check "$@"'';
      });
      home-apply = app applications.homeApply;
      home-update = app applications.homeUpdate;
      home-migrate = app applications.homeMigrate;
      home-configure = app applications.configure;
      home-camera = app applications.camera;
      home-storage = app applications.storage;
      app-status = app applications.appStatus;
    };
    templates.default = {
      path = ../../../templates/default;
      description = "Personal Home Manager flake importing Foundation";
    };
    devShells.${system}.ci = pkgs.mkShellNoCC {
      packages = with pkgs; [bash jq python3 actionlint yq-go];
    };
  }
