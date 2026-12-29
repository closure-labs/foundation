# Compare the pure resolver and Den selections without building desktop software.
{ foundation }:
let
  inherit (foundation.lib) catalog profileDrafts mkHomeConfiguration;
  profile = (builtins.fromJSON (builtins.readFile ../profile.json)) // {
    roles = catalog.roleNames;
    capabilities = builtins.attrNames profileDrafts.contract.capabilities;
    packages = catalog.packageNames;
  };
  inherit ((mkHomeConfiguration { inherit profile; }).config.foundation.nami.manifest) sources;
in
builtins.mapAttrs (_: app: {
  available = builtins.elem (app.id or app.attribute) sources.${app.remote or app.input};
}) profileDrafts.contract.applications
