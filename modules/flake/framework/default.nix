{ inputs, ... }: {
  systems = (import ../../../lib/hosts.nix).choices.systems;
  perSystem = { system, ... }: {
    _module.args.pkgs = inputs.nixpkgs.legacyPackages.${system};
  };
}
