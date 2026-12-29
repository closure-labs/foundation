{ inputs, self, ... }:
let
  system = "x86_64-linux";
  foundation = import ./_system.nix {
    inherit (inputs) nix-system-graphics;
    inherit (self.packages.${system}) nami;
  };
in {
  flake.systemModules.foundation = foundation;
  flake.systemConfigs.default = inputs.system-manager.lib.makeSystemConfig {
    modules = [
      foundation
      {
        nixpkgs.hostPlatform = system;
        system-manager.allowAnyDistro = true;
      }
    ];
  };

  perSystem = { system, ... }: {
    packages.system-manager = inputs.system-manager.packages.${system}.default;
  };
}
