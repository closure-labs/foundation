{
  domainCatalog,
  lib,
  version,
}: {
  schema = 4;
  profileCapabilities = builtins.fromJSON (builtins.readFile ../../../lib/profile-capabilities.json);
  inherit version;
  foundations =
    lib.mapAttrs (
      _: foundation: {
        inherit (foundation) name template;
        desktop = foundation.desktop or "gnome";
        profiles = lib.mapAttrs (_: profile: profile.name) (foundation.profiles or {});
      }
    )
    domainCatalog.foundationsByName;
  hardware = lib.genAttrs domainCatalog.homeHardwareNames (
    name: {
      inherit (domainCatalog.hardwareByName.${name}) imageHardware label name;
    }
  );
  roles =
    lib.mapAttrs (
      _: role: {
        inherit (role) label name order;
      }
    )
    domainCatalog.rolesByName;
  packages =
    lib.mapAttrs (
      _: package: {
        inherit (package) description label name order;
        category = package.category or null;
      }
    )
    domainCatalog.packagesByName;
}
