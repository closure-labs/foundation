# One current projection for the library, packaged tools and profile generator.
{
  domainCatalog,
  lib,
  version,
  schema ? 3,
}: let
  contract = import ../../../lib/profile-drafts/contract.nix {catalog = domainCatalog;};
  grouping = import ./_package-groups.nix { inherit contract; };
  roles = domainCatalog.rolesByName // contract.roles;
  selected =
    domainCatalog
    // {
      rolesByName = roles;
      roleNames = builtins.sort (a: b:
        if roles.${a}.order == roles.${b}.order
        then a < b
        else roles.${a}.order < roles.${b}.order)
      (builtins.attrNames roles);
    };
  projected = import ../../../lib/home-catalog.nix { domainCatalog = selected; inherit lib version; };
in
  if schema == 3
  then
    projected
    // {
      profileSchema = 3;
      packageGroups = grouping.groups;
      inherit (contract) hostRoleCapabilities;
      capabilities = builtins.mapAttrs (name: cap: cap // {
        group = grouping.capabilityGroups.${name};
      }) contract.capabilities;
      packages = builtins.mapAttrs (name: pkg: pkg // {
        group = grouping.applicationGroups.${contract.optionalPackages.${name}} or null;
      }) projected.packages;
      hosts = (import ../../../lib/hosts.nix).choices;
    }
  else throw "Unsupported Foundation catalog profile schema; expected schema 3. Recreate the profile with foundation home profile."
