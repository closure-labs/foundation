let
  plans = import ./_plans.nix;
  loader = import ../flake/features/_loader.nix { };
  inherit (loader) features;
  root = ../..;
  files =
    relative:
    let
      entries = builtins.readDir (root + "/${relative}");
    in
    builtins.concatLists (
      map (
        name:
        let
          path = "${relative}/${name}";
        in
        if name == "__pycache__" then [] else if entries.${name} == "directory" then files path else [ path ]
      ) (builtins.attrNames entries)
    );
  selection = import ../profiles/composition/_selection.nix;
  profiles = builtins.fromJSON (builtins.readFile ./profiles/_cases.json);
  cases = builtins.mapAttrs (_: group: builtins.mapAttrs (_: selection) group) profiles;
  manifestCheck = check: {
    inherit (check) name;
    value = builtins.deepSeq (loader.closure loader.current check.roots) {
      schema = loader.current;
      inherit (check) roots;
    };
  };
  declarations = (import ./_checks.nix).checks;
in
{
  schema = 1;
  inherit plans;
  features = builtins.mapAttrs (id: f: {
    directory = "modules/${id}/";
    descriptorHash = builtins.hashString "sha256" (
      builtins.readFile (root + "/modules/${id}/_feature.nix")
    );
    files = files "modules/${id}";
    dependencies = f.dependencies;
  }) features;
  inherit cases;
  checks = builtins.listToAttrs (map manifestCheck declarations);
  fullChecks = plans.full.checks;
}
