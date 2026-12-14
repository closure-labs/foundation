# Shared schema-4 composition contract.
{
  catalog,
  applicationContract ? import ../../../lib/profile-drafts/contract.nix {inherit catalog;},
}: let
  contract = applicationContract;
  hosts = import ../../../lib/hosts.nix;
  verification = builtins.fromJSON (builtins.readFile ../../../lib/profile-drafts/flathub-verification.json);
  fail = message: throw "Invalid Foundation profile: ${message}";
  unique = values:
    builtins.attrNames (builtins.listToAttrs (map (name: {
        inherit name;
        value = null;
      })
      values));
  ordered = choices:
    builtins.sort (a: b:
      if choices.${a}.order == choices.${b}.order
      then a < b
      else choices.${a}.order < choices.${b}.order);
  selection = choices: values:
    builtins.isList values
    && builtins.all (name: builtins.isString name && builtins.hasAttr name choices) values
    && builtins.length values == builtins.length (unique values);
  loader = import ../../flake/features/_loader.nix {};
  normalize = profile:
    if !builtins.isAttrs profile
    then fail "expected an object"
    else if !builtins.isInt (profile.schema or null) || profile.schema != contract.profileSchema
    then fail "unsupported profile schema; expected schema 4. Back up profile.json and recreate it with foundation home profile before updating or applying."
    else let
      foundation = catalog.foundationsByName.${profile.foundation};
      host = hosts.normalizeWithDesktop (foundation.desktop or "gnome")
        (profile.host or (hosts.fromHardware (profile.hardware or "generic-x86_64")));
      hardware = hosts.hardwareFor host;
      identity = profile.identity or null;
      roles = profile.roles or [];
      packages = profile.packages or [];
      # Accept the former optional ID in saved profiles, then omit it from the selection.
      packageChoices = catalog.packagesByName // { xinux-software-center = null; };
      # Keep saved selections for the former additional browser working.
      requested = profile.capabilities or [];
      browser = name: if name == "chromium" then "google-chrome" else name;
    in
      if !selection contract.roles roles
      then fail "invalid or duplicate roles"
      else if !selection packageChoices packages
      then fail "invalid or duplicate packages"
      else if !builtins.elem (profile.foundation or null) catalog.foundationNames
      then fail "unsupported foundation"
      else if !builtins.elem hardware catalog.homeHardwareNames
      then fail "unsupported hardware"
      else if
        !builtins.isAttrs identity
        || !builtins.isString (identity.username or null)
        || builtins.match "[a-z_][a-z0-9_-]*[$]?" identity.username == null
        || !builtins.isString (identity.homeDirectory or null)
        || builtins.match "/.+" identity.homeDirectory == null
      then fail "invalid account identity"
      else if profile ? host && profile ? hardware && profile.hardware != hardware
      then fail "host contradicts the derived hardware adapter; omit hardware or use ${hardware}"
      else if !selection (contract.capabilities // { chromium = null; }) requested
      then fail "invalid or duplicate capabilities"
      else
        profile
        // {
          inherit host hardware;
          roles = ordered contract.roles roles;
          packages = ordered catalog.packagesByName (builtins.filter (name: builtins.hasAttr name catalog.packagesByName) packages);
          capabilities = ordered contract.capabilities (unique (map browser requested));
        }
        // (if profile ? softwarePackages then {
          softwarePackages = (import ../../../lib/software-packages.nix) profile.softwarePackages;
        } else {});
  declarationsFor = applications: ids:
    builtins.sort builtins.lessThan (map (id: applications.${id}.declaration) ids);
  resolveNormalized = normalized: let
    selection = import ./_selection-normalized.nix normalized;
    members = builtins.listToAttrs (map (id: { name = id; value = true; })
      (loader.closure selection.schema selection.roots));
    selected = prefix: choices:
      builtins.filter (name: builtins.hasAttr "${prefix}/${name}" members) (builtins.attrNames choices);
    effectiveCapabilities = ordered contract.capabilities (selected "capabilities" contract.capabilities);
    applicationIds = selected "apps" contract.applications;
    hostApplications = contract.hostApplications.${normalized.foundation} or [];
    applications = builtins.listToAttrs (map (name: {
      inherit name;
      value =
        if builtins.elem name hostApplications
        then {
          inherit (contract.applications.${name}) graphical;
          provider = "host";
          declaration = "host:${name}";
        }
        else contract.applications.${name};
    }) applicationIds);
    selectedFlatpaks = builtins.filter (id: applications.${id}.provider == "flatpak") applicationIds;
    allowed = builtins.all (id: let
      app = applications.${id};
      evidence = verification.applications.${app.id} or {};
    in
      (evidence.verified or false) == true)
    selectedFlatpaks;
  in
    if !allowed
    then fail "Flatpak provider lacks recorded publisher verification"
    else {
      profile = normalized;
      stockPackages = if normalized.foundation == "bluefin-gnomeos"
        then import ../../hosts/os/bluefin-gnomeos/_stock-packages.nix {
          inherit (contract) applications;
          inherit hostApplications;
        }
        else {};
      inherit applicationIds applications effectiveCapabilities;
      declarations = declarationsFor applications applicationIds;
      wrappedApplicationIds = builtins.filter (name:
        applications.${name}.provider == "nix" && applications.${name}.graphical)
      applicationIds;
      inherit (contract) graphics infrastructure;
    };
in {
  inherit contract verification normalize resolveNormalized;
  resolve = profile: resolveNormalized (normalize profile);
  status = "draft";
  activationAllowed = false;
}
