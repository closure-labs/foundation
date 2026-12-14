{ profileComposition }:
{ profile, homeConfig ? null }:
let
  resolved = profileComposition.resolve profile;
  inherit (profileComposition) contract;
  hostApplications = contract.hostApplications.${resolved.profile.foundation} or [];
  applications = builtins.attrValues resolved.applications;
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
