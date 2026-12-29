# Preview without evaluating Home Manager. Use the same application
# declarations and host ownership rules that the Den aspects contribute.
{ resolved, contract }:
let
  apps = builtins.attrValues resolved.applications;
  from = provider: builtins.filter (app: app.provider == provider) apps;
  attributes = provider: map (app: app.attribute) (from provider);
  host = map (id: contract.applications.${id}.attribute)
    (contract.hostApplications.${resolved.profile.foundation} or []);
  additions = builtins.filter (name:
    !(resolved.stockPackages ? ${name}) && !(builtins.elem name host)
    && !(builtins.elem name [ "tack" "nami" "xinux-software-center" ]))
    (resolved.profile.softwarePackages or []);
in {
  inherit host additions;
  rendered = import ./_render.nix {
    inherit (resolved.profile.identity) username;
    nixpkgs = attributes "nix" ++ additions;
    formula = attributes "homebrew";
    flathub = map (app: app.id) (from "flatpak");
    nami = attributes "nami";
  };
}
