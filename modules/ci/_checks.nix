let
  profile = builtins.fromJSON (builtins.readFile ../../profile.json);
  loader = import ../flake/features/_loader.nix { };
  selection = import ../profiles/composition/_selection.nix;
  profileRoots = profile: (selection profile).roots;
  defaultRoots = profileRoots profile;
  unique = builtins.foldl' (roots: id: if builtins.elem id roots then roots else roots ++ [ id ]) [ ];
  workstation = foundation: desktop: profile // {
    inherit foundation;
    host = profile.host // { inherit desktop; };
  };
  gnomeosDeveloperProfile = (workstation "bluefin-gnomeos" "gnome") // {
    roles = [ "developer" ];
    capabilities = [ ];
    packages = [ ];
  };

in
{
  inherit profile;

  # Check order is also the order exported by the full CI plan. Builders stay
  # lazy so planning only needs the descriptor graph and profile selection.
  checks = [
    {
      name = "home";
      roots = defaultRoots;
      build = { home, ... }: home.activationPackage;
    }
    {
      name = "desktop-security";
      roots = profileRoots (workstation "bluefin-gnomeos" "gnome");
      build = { api, applications, inputs, pkgs, system, ... }:
        let
          pilot = api.mkHomeConfiguration { profile = workstation "bluefin-gnomeos" "gnome"; };
          closure = pkgs.closureInfo { rootPaths = [ pilot.activationPackage ]; };
          desktop = inputs.nixpkgs-desktop.legacyPackages.${system};
        in
        pkgs.runCommand "foundation-desktop-security" { nativeBuildInputs = [ pkgs.go ]; } ''
          paths=${closure}/store-paths
          grep -Fx '${applications.zenity}' "$paths"
          grep -Fx '${desktop.ffmpeg-headless.lib}' "$paths"
          if grep -E -- '-ffmpeg-headless-(8[.]1[.]3|9[.]0[.]2)(-|$)' "$paths"; then
            echo "Unpatched FFmpeg in the GNOME OS home" >&2
            exit 1
          fi
          test "$(grep -E -- '-yq-go-[0-9]' "$paths")" = '${applications.yq}'
          go version -m ${applications.yq}/bin/yq > build-info
          grep -E 'dep[[:space:]]+golang.org/x/net[[:space:]]+v0[.]65[.]0[[:space:]]' build-info
          echo 'test: 1' | ${applications.yq}/bin/yq -o=json -I=0 | grep -Fx '{"test":1}'
          touch "$out"
        '';
    }
    {
      name = "password-managers";
      roots = [ "home/password-managers" ];
      build = { inputs, ... }: (import ../../tests/password-managers.nix {foundation = inputs.self;}).build;
    }
    {
      name = "profile-command";
      roots = defaultRoots;
      build = { pkgs, home, ... }:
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
    }
    {
      name = "nami-profiles";
      roots = builtins.attrNames loader.features;
      build = args: import ../../tests/nami-profiles.nix (args // { inherit profile; });
    }
    {
      name = "profile-generation";
      roots = builtins.attrNames loader.features;
      automation = true;
      build = { api, pkgs, home, applications, ... }:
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
              applications.yq
            ];
          }
          ''
            bash ${../../tests/profile-generation.sh} ${applications.homeProfile}/bin/foundation-home-profile ${applications.profileCatalog}
            bash ${../../tests/foundation-cli.sh} ${applications.foundation}/bin/foundation ${applications.storage}/bin/foundation-storage
            touch "$out"
          '';
    }
    {
      name = "check-tack-pins";
      roots = [ "flake/framework" ];
      automation = true;
      build = { inputs, pkgs, ... }:
        let
          denLock = builtins.fromJSON (builtins.readFile (inputs.den.outPath + "/templates/ci/flake.lock"));
          tackLock = builtins.fromJSON (builtins.readFile ../../.tack/pins.lock.json);
        in
        assert denLock.nodes.gen.locked.rev == tackLock.gen.rev
          || throw "Use the gen revision tested by the pinned Den commit";
        pkgs.runCommand "foundation-tack-pins" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          cmp ${../../.tack/default.nix} ${inputs.tack-tool.outPath}/.tack/default.nix
          python3 ${../../tests/check-tack-pins.py} \
            ${../../flake.lock} ${../../.tack/pins.toml} ${../../.tack/pins.lock.json}
          touch "$out"
        '';
    }
    {
      name = "ci-graph";
      roots = [ ];
      automation = true;
      build = { pkgs, inputs, system, generated, diagram, ... }:
        let
          plannedChecks = (import ./_plans.nix).full.checks;
          publicChecks = builtins.attrNames inputs.self.checks.${system};
        in
        assert builtins.sort builtins.lessThan plannedChecks == publicChecks
          || throw "Register all Foundation checks in modules/ci/_checks.nix";
        pkgs.runCommand "foundation-ci-graph" { } ''
          cmp ${generated} ${./_graph.json}
          cmp ${diagram} ${../../docs/ARCHITECTURE.md}
          touch "$out"
        '';
    }
    {
      # Build the public constructor with immutable fixture source metadata.
      name = "consumer-template";
      roots = [ "flake/exports" "home/commands" ];
      build = { api, pkgs, ... }: api.mkConsumerTemplate {
        inherit pkgs;
        releaseInfo = {
          inherit (api.sourceInfo) version;
          schema = 1;
          compatibility = 1;
          rev = "0000000000000000000000000000000000000000";
          narHash = "sha256-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";
        };
      };
    }
    {
      name = "desktop-session";
      roots = unique ([ "apps/espanso" ] ++ builtins.concatMap profileRoots [
        (workstation "finite" "gnome")
        (workstation "bluefin" "gnome")
        (workstation "bazzite" "kde")
      ]);
      build = { inputs, pkgs, ... }:
        let
          session = pkgs.callPackage ../home/desktop-session/_package.nix { };
        in
        assert import ../../tests/desktop-session.nix { foundation = inputs.self; };
        pkgs.runCommand "foundation-desktop-session-check" {
          nativeBuildInputs = [ pkgs.bash pkgs.python3 ];
        } ''
          FOUNDATION_SESSION_DETECTOR=${../home/desktop-session/_detect.sh} \
            python3 ${../../tests/test_desktop_session.py}
          session=${pkgs.lib.getExe session}
          "$session" --help
          test "$(XDG_SESSION_TYPE=wayland DISPLAY=:0 "$session")" = wayland
          test "$(XDG_SESSION_TYPE=x11 "$session")" = x11
          test "$(XDG_SESSION_TYPE=tty "$session")" = tty
          touch "$out"
        '';
    }
    {
      name = "stylix-profiles";
      roots = unique ([ "flake/exports" ] ++ builtins.concatMap profileRoots [
        (workstation "finite" "gnome")
        (workstation "silverblue" "gnome")
        (workstation "bluefin" "gnome")
        (workstation "bazzite" "kde")
      ]);
      build = { inputs, pkgs, ... }:
        let
          stylesheets = import ../../tests/stylix-profiles.nix { foundation = inputs.self; };
        in
        pkgs.runCommand "foundation-stylix-profiles" { } ''
          for stylesheet in ${pkgs.lib.concatMapStringsSep " " toString stylesheets}; do
            test -s "$stylesheet"
          done
          touch "$out"
        '';
    }
    {
      name = "apparmor-aspect";
      roots = unique (builtins.concatMap profileRoots [
        (workstation "bluefin-gnomeos" "gnome")
        (workstation "finite" "gnome")
      ]);
      build = { inputs, pkgs, system, ... }:
        let
          verifier = pkgs.callPackage ../home/apparmor/_verifier.nix { fixtureRoot = "./fixture"; };
          packages = inputs.self.packages.${system};
          activation = import ../../tests/apparmor-aspect.nix { foundation = inputs.self; };
          # Exercise the actual Den hook against fixture files, never the builder's host.
          command = pkgs.lib.getExe packages.dakota-apparmor-verify;
          testActivation = builtins.replaceStrings [ command ] [ (pkgs.lib.getExe verifier) ] activation;
          hook = pkgs.writeText "activation.sh" testActivation;
        in
        assert testActivation != activation;
        pkgs.runCommand "foundation-apparmor-aspect" {
          nativeBuildInputs = [ pkgs.bash pkgs.coreutils pkgs.gnugrep pkgs.findutils ];
        } ''
          bash ${../../tests/apparmor-runtime.sh} ${pkgs.lib.getExe verifier} ${packages.dakota-apparmor} ${hook}
          touch "$out"
        '';
    }
    {
      name = "selinux-aspect";
      roots = unique (builtins.concatMap profileRoots [
        (workstation "finite" "gnome")
        (workstation "silverblue" "gnome")
      ]);
      build = { inputs, pkgs, ... }:
        let
          verifier = pkgs.callPackage ../home/selinux/_verifier.nix { };
        in
        assert import ../../tests/selinux-aspect.nix { foundation = inputs.self; };
        pkgs.runCommand "foundation-selinux-aspect" {
          nativeBuildInputs = [ pkgs.bash pkgs.coreutils pkgs.diffutils pkgs.gnugrep ];
        } ''
          bash ${../../tests/selinux-runtime.sh} ${pkgs.lib.getExe verifier}
          touch "$out"
        '';
    }
    {
      name = "gnomeos-developer-tools";
      roots = profileRoots gnomeosDeveloperProfile;
      build = { api, pkgs, ... }:
        let
          home = api.mkHomeConfiguration { profile = gnomeosDeveloperProfile; };
          names = home.config.foundation.nami.manifest.sources.nixpkgs;
        in
        assert builtins.all (name: !(builtins.elem name names)) [ "devcontainer" "just" ];
        assert builtins.all (name: builtins.elem name names) [ "podman-compose" "uv" ];
        pkgs.writeText "foundation-gnomeos-developer-tools.nami" home.config.foundation.nami.manifest.user;
    }
    {
      name = "zsh-devops";
      roots = unique (builtins.concatMap profileRoots (map
        (case: case // { capabilities = [ "devops" ]; })
        [
          (workstation "finite" "gnome")
          (workstation "bluefin" "gnome")
          (workstation "bluefin-dx" "gnome")
          (workstation "bluefin-gnomeos" "gnome")
          (workstation "silverblue" "gnome")
          (workstation "bazzite" "kde")
        ]));
      build = { inputs, ... }: import ../../tests/zsh-devops.nix { foundation = inputs.self; };
    }
  ];
}
