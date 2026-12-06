{ profileComposition }:
profile:
let
  resolved = profileComposition.resolve profile;
  inherit (profileComposition) contract;
  selected = import ./_selection.nix resolved.profile;
  loader = import ../../flake/features/_loader.nix {};
  prefix = "apps/";
  isApp = id: builtins.substring 0 (builtins.stringLength prefix) id == prefix;
  applicationIds = map (id: builtins.substring (builtins.stringLength prefix) (builtins.stringLength id) id)
    (builtins.filter isApp (loader.closure selected.schema selected.roots));
  hostApplications = contract.hostApplications.${resolved.profile.foundation} or [];
  applications = map (id: resolved.applications.${id} or contract.applications.${id})
    (builtins.filter (id: builtins.hasAttr id contract.applications && !(builtins.elem id hostApplications)) applicationIds);
in {
  nix = map (app: app.attribute) (builtins.filter (app: app.provider == "nix") applications);
  flatpak = map (app: app.id) (builtins.filter (app: app.provider == "flatpak") applications);
  host = map (id: contract.applications.${id}.attribute) hostApplications;
}
