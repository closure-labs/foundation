{ profileComposition }:
{ profile, homeConfig ? null }:
let
  resolved = profileComposition.resolve profile;
  inherit (profileComposition) contract;
  selected = import ./_selection-normalized.nix resolved.profile;
  loader = import ../../flake/features/_loader.nix {};
  prefix = "apps/";
  isApp = id: builtins.substring 0 (builtins.stringLength prefix) id == prefix;
  applicationIds = map (id: builtins.substring (builtins.stringLength prefix) (builtins.stringLength id) id)
    (builtins.filter isApp (loader.closure selected.schema selected.roots));
  hostApplications = contract.hostApplications.${resolved.profile.foundation} or [];
  applications = map (id: resolved.applications.${id} or contract.applications.${id})
    (builtins.filter (id: builtins.hasAttr id contract.applications && !(builtins.elem id hostApplications)) applicationIds);
  hasFirefox = homeConfig == null
    || ((homeConfig.programs.firefox.enable or true) && (homeConfig.programs.firefox.package or true) != null);
  flatpak = homeConfig.services.flatpak or {};
in {
  inherit (resolved) stockPackages;
  nix = map (app: app.attribute)
    (builtins.filter (app: app.provider == "nix" && (app.attribute != "firefox" || hasFirefox)) applications);
  flatpak =
    if homeConfig == null then map (app: app.id) (builtins.filter (app: app.provider == "flatpak") applications)
    else if flatpak.enable or false then map (app: app.appId) flatpak.packages
    else [];
  host = map (id: contract.applications.${id}.attribute) hostApplications;
}
