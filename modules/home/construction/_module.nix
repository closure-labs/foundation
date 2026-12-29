{
  den,
  inputs,
  lib,
  foundationProfile,
  foundationComposition,
  foundationModules,
  foundationPackageSets,
  ...
}: let
  # The version-controlled profile selects the account, roles and packages.
  vars = foundationProfile;
  selection = import ../../profiles/composition/_selection-normalized.nix vars;
  system = vars.host.system;
  pkgs = foundationPackageSets.nixpkgs;
  applications = (import ../../../lib { inherit inputs; }).mkApplications { inherit pkgs; };

in {
  imports = [./_aspects.nix];
  den.homes.${system}.${vars.identity.username} = {
    userName = vars.identity.username;
    inherit pkgs;
    aspect = den.aspects.finite-home;
    instantiate = {
      modules,
      pkgs,
      ...
    }:
      inputs.home-manager.lib.homeManagerConfiguration {
        inherit modules pkgs;
        extraSpecialArgs = {
          inherit inputs foundationComposition foundationPackageSets;
          foundationThemes = inputs.self.lib.stylixProfiles;
          foundationHost = vars.host;
          finiteHomeAssets = {
            devops = ../../capabilities/devops/_assets/rootfs/usr/share/finite;
          };
        };
      };
  };

  den.aspects = {
    finite-home = {
      includes = map (id: den.aspects.foundation.${id}) selection.roots;
      homeManager = { config, ... }: {
        assertions = [{
          assertion = let
            loader = import ../../flake/features/_loader.nix {};
          in builtins.sort builtins.lessThan config.foundation.featureIds
            == builtins.sort builtins.lessThan (loader.closure selection.schema selection.roots);
          message = "Resolved Den membership differs from the declared dependency graph";
        }];
        home = {
          username = lib.mkForce vars.identity.username;
          homeDirectory = lib.mkForce vars.identity.homeDirectory;
          packages = [ applications.foundation inputs.self.packages.${system}.tack ];
          sessionVariables = {
            FINITE_FOUNDATION = vars.foundation;
            FINITE_HARDWARE = vars.hardware;
            FINITE_PACKAGES = lib.concatStringsSep "," vars.packages;
            FINITE_ROLES = lib.concatStringsSep "," vars.roles;
          };
        };
        imports = foundationModules ++ [./_config-root.nix];
      };
    };
  };
}
