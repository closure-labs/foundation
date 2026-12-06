{ inputs }:
let
  system = "x86_64-linux";
  pkgs = inputs.nixpkgs.legacyPackages.${system};
  api = inputs.self.lib;
  profile = builtins.fromJSON (builtins.readFile ../../profile.json);
  home = inputs.self.homeConfigurations.${profile.identity.username};
  applications = api.mkApplications {
    inherit pkgs;
    releaseInfo = { };
  };
in
{
  check-tack-pins =
    let
      denLock = builtins.fromJSON (builtins.readFile (inputs.den.outPath + "/templates/ci/flake.lock"));
      tackLock = builtins.fromJSON (builtins.readFile ../../.tack/pins.lock.json);
    in
    assert denLock.nodes.gen.locked.rev == tackLock.gen.rev
      || throw "Use the gen revision tested by the pinned Den commit";
    pkgs.runCommand "foundation-tack-pins" {nativeBuildInputs = [pkgs.python3];} ''
    cmp ${../../.tack/default.nix} ${inputs.tack-tool.outPath}/.tack/default.nix
    python3 ${../../tests/check-tack-pins.py} \
      ${../../flake.lock} ${../../.tack/pins.toml} ${../../.tack/pins.lock.json}
    touch "$out"
  '';
  home = home.activationPackage;
  password-managers = (import ../../tests/password-managers.nix {foundation = inputs.self;}).build;
  # Build the actual exported constructor. Fixture metadata keeps path:.
  # checks pure while still exercising the packaged Python module context.
  consumer-template = api.mkConsumerTemplate {
    inherit pkgs;
    releaseInfo = {
      inherit (api.sourceInfo) version;
      schema = 1;
      compatibility = 1;
      rev = "0000000000000000000000000000000000000000";
      narHash = "sha256-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";
    };
  };
  profile-command =
    pkgs.runCommand "foundation-profile-command"
      {
        nativeBuildInputs = with pkgs; [
          bash
          coreutils
        ];
      }
      ''
        bash ${../../tests/profile-command.sh} \
          ${pkgs.writeText "install-packages.sh" home.config.home.activation.installPackages.data} \
          ${pkgs.lib.escapeShellArg home.config.home.profileDirectory}
        touch "$out"
      '';
  nixgl-wrapper = import ../../tests/nixgl-wrapper.nix { foundation = inputs.self; };
  desktop-icons = import ../../tests/icon-packages.nix { foundation = inputs.self; };
  stylix-profiles =
    let
      stylesheets = import ../../tests/stylix-profiles.nix { foundation = inputs.self; };
    in
    pkgs.runCommand "foundation-stylix-profiles" { } ''
      for stylesheet in ${pkgs.lib.concatMapStringsSep " " toString stylesheets}; do
        test -s "$stylesheet"
      done
      touch "$out"
    '';
  xinux-software-center =
    let
      softwareCenter = inputs.self.packages.${system}.xinux-software-center;
      selected = api.mkHomeConfiguration {
        profile = profile // {
          packages = [ "xinux-software-center" ];
          softwarePackages = [ "hello" ];
        };
      };
      installed = map (pkg: pkg.outPath) selected.config.home.packages;
      launcher = selected.config.lib.nixGL.wrap softwareCenter;
      desktopInventory = api.softwareInventory { profile = profile // { roles = [ "developer" ]; }; };
      gamingInventory = api.softwareInventory { profile = profile // { foundation = "bazzite"; roles = [ "gaming" ]; }; };
      customizedInventory = api.softwareInventory {
        inherit profile;
        homeConfig = {
          programs.firefox.enable = false;
          services.flatpak = {
            enable = true;
            packages = [{ appId = "net.lutris.Lutris"; }];
          };
        };
      };
    in
    assert builtins.elem launcher.outPath installed;
    assert builtins.elem pkgs.hello.outPath installed;
    assert builtins.elem "firefox" desktopInventory.nix;
    assert builtins.elem "opentofu" desktopInventory.nix;
    assert builtins.elem "lutris" gamingInventory.host;
    assert !(builtins.elem "lutris" gamingInventory.nix);
    assert !(builtins.elem "firefox" customizedInventory.nix);
    assert customizedInventory.flatpak == [ "net.lutris.Lutris" ];
    pkgs.runCommand "foundation-xinux-software-center-check" { } ''
      test -x ${launcher}/bin/nix-software-center
      test -f ${launcher}/share/applications/uz.xinux.NixSoftwareCenter.desktop
      touch "$out"
    '';
  profile-generation =
    let
      storageHome = api.mkHomeConfiguration {
        profile = profile // {
          capabilities = (profile.capabilities or [ ]) ++ [ "storage-diagnostics" ];
        };
      };
      hasStorage = configuration:
        builtins.any (package: pkgs.lib.getName package == "foundation-storage") configuration.config.home.packages;
    in
    assert !(hasStorage home);
    assert hasStorage storageHome;
    pkgs.runCommand "foundation-profile-generation"
      {
        nativeBuildInputs = with pkgs; [
          bash
          coreutils
          jq
          yq-go
        ];
      }
      ''
        bash ${../../tests/profile-generation.sh} ${applications.homeProfile}/bin/foundation-home-profile ${applications.profileCatalog}
        bash ${../../tests/foundation-cli.sh} ${applications.foundation}/bin/foundation ${applications.storage}/bin/foundation-storage
        touch "$out"
      '';
}
