# One current projection for the library, packaged tools and profile generator.
{
  domainCatalog,
  lib,
  version,
  schema ? 4,
}: let
  contract = import ../../../lib/profile-drafts/contract.nix {catalog = domainCatalog;};
  grouping = import ./_package-groups.nix { inherit contract; };
  projected = import ../../../lib/home-catalog.nix { inherit domainCatalog lib version; };
in
  if schema == contract.profileSchema
  then
    projected
    // {
      packageGroups = grouping.groups;
      roles = builtins.mapAttrs (name: role: role // {
        capabilities = contract.roles.${name}.capabilities or [];
      }) projected.roles;
      inherit (contract) profileSchema hostRoleCapabilities;
      capabilities = builtins.mapAttrs (name: cap: cap // {
        group = grouping.capabilityGroups.${name};
      }) contract.capabilities;
      packages = builtins.mapAttrs (name: pkg: pkg // {
        group = grouping.applicationGroups.${contract.optionalPackages.${name}} or null;
      }) projected.packages;
      hosts = (import ../../../lib/hosts.nix).choices;
    }
  else throw "Unsupported Foundation catalog profile schema; expected schema 4. Recreate the profile with foundation home profile."
