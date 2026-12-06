{ inputs, ... }:
let
  inherit (import ./_checks.nix) checks profile;
in
{
  perSystem =
    { pkgs, system, ... }:
    let
      graph = builtins.toJSON (import ./_graph.nix);
      diagram = pkgs.writeText "foundation-architecture.md" (import ./_diagram.nix);
      generated = pkgs.writeText "foundation-ci-graph.json" (graph + "\n");
      api = inputs.self.lib;
      context = {
        inherit api inputs pkgs system diagram generated;
        home = inputs.self.homeConfigurations.${profile.identity.username};
        applications = api.mkApplications {
          inherit pkgs;
          releaseInfo = { };
        };
      };
      builders = builtins.listToAttrs (map (check: {
        inherit (check) name;
        value = check.build context;
      }) checks);
    in
    {
      packages.write-ci-graph = pkgs.writeShellApplication {
        name = "write-ci-graph";
        text = "cp ${generated} modules/ci/_graph.json\ncp ${diagram} docs/ARCHITECTURE.md";
      };
      checks =
        assert builtins.length checks == builtins.length (builtins.attrNames builders)
          || throw "Duplicate Foundation CI check name";
        builders;
    };
}
