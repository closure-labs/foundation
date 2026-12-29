{inputs}: let
  inherit (inputs.nixpkgs) lib;
  version = lib.removeSuffix "\n" (builtins.readFile ../../../VERSION);
  sourceMetadata = builtins.fromJSON (builtins.readFile ../../../foundation.json);
  catalog = import ../../../lib/catalog.nix;
  hosts = import ../../../lib/hosts.nix;
  # Share lazy imports across home evaluations, including apps and user services.
  packageSetsFor = system: packagePolicy: import ../../providers/nixpkgs/_package-sets.nix {
    inherit inputs system packagePolicy;
  };
  defaultSets = lib.genAttrs hosts.choices.systems (system: packageSetsFor system {});
  profileComposition = import ../../profiles/composition/_resolver.nix {inherit catalog;};
  normalizeProfile = profileComposition.normalize;
  sourceInfo = {
    inherit version;
    inherit (sourceMetadata) releasePins;
    compatibility = 1;
    schema = 1;
    rev = inputs.self.rev or null;
    narHash = inputs.self.narHash or null;
    lastModified = inputs.self.lastModified or 0;
  };
  homeCatalogForSchema = schema:
    import ../../../lib/profile-catalog.nix {
      domainCatalog = catalog;
      inherit lib version schema;
    };
  homeCatalog = homeCatalogForSchema 4;
  mkApplications = {
    pkgs,
    releaseInfo ? sourceInfo,
  }:
    import ../../../lib/applications.nix {
      inherit pkgs;
      tack = inputs.tack-tool.packages.${pkgs.stdenv.hostPlatform.system}.default;
      nami = inputs.self.packages.${pkgs.stdenv.hostPlatform.system}.nami;
      yq = import ../../providers/nixpkgs/_yq.nix inputs.nixpkgs.legacyPackages.${pkgs.stdenv.hostPlatform.system};
      zenity = inputs.nixpkgs-desktop.legacyPackages.${pkgs.stdenv.hostPlatform.system}.zenity;
      nh = inputs.nixpkgs-weekly.legacyPackages.${pkgs.stdenv.hostPlatform.system}.nh;
      source = ../../..;
      sourceInfo = releaseInfo;
    };
in {
  inputs = builtins.removeAttrs inputs ["self"];
  dakotaAppArmor = (import ../../home/apparmor/_feature.nix).metadata.vendorPolicy;
  ciPlans = import ../../ci/_plans.nix;
  ciGraph = import ../../ci/_graph.nix;
  discoveredFeatures = builtins.attrNames (import ../features/_loader.nix {}).features;
  inherit catalog homeCatalog homeCatalogForSchema sourceInfo mkApplications normalizeProfile;
  inherit hosts;
  inherit (homeCatalog) profileCapabilities;
  profileDrafts = builtins.removeAttrs profileComposition ["resolveNormalized"];
  resolveProfile = profileComposition.resolve;
  stylixProfiles = import ../../home/construction/_stylix-profiles.nix { stylix = inputs.foundation-stylix; };
  namiFor = profile: (import ../../providers/nami/_plan.nix {
    inherit (profileComposition) contract;
    resolved = profileComposition.resolve profile;
  }).rendered;
  softwareInventory = { profile, homeConfig ? null }: import ../../profiles/composition/_software-inventory.nix {
    inherit (profileComposition) contract;
    inherit homeConfig;
    resolved = profileComposition.resolve profile;
  };
  profileChanges = {
    schema = 1;
    preview = import ../../../lib/profile-changes.nix {inherit catalog;};
  };
  mkHomeCatalog = {
    domainCatalog ? catalog,
    schema ? 4,
  }:
    import ../../../lib/profile-catalog.nix {inherit domainCatalog lib version schema;};
  compatibility = 1;
  mkHomeConfiguration = {
    profile,
    modules ? [],
    extraInputs ? {},
    packagePolicy ? {},
  }: let
    normalized = normalizeProfile profile;
    constructorInputs =
      if !builtins.isAttrs extraInputs then
        throw "Foundation mkHomeConfiguration.extraInputs must be an attribute set of unrelated personal inputs"
      else let
        collisions = builtins.attrNames (builtins.intersectAttrs inputs extraInputs);
      in
        if collisions != [] then
          throw ("Foundation mkHomeConfiguration.extraInputs cannot replace owned inputs: "
            + builtins.concatStringsSep ", " collisions
            + ". Rename personal inputs (for example personal-nixpkgs) and reference them in personal modules; change Foundation-owned pins in Foundation's source.")
        else inputs // extraInputs;
    evaluated = builtins.seq constructorInputs (lib.evalModules {
      specialArgs = {
        inputs = constructorInputs;
        foundationProfile = normalized;
        foundationComposition = profileComposition.resolveNormalized normalized;
        foundationModules = modules;
        foundationPackageSets =
          if packagePolicy == {} then defaultSets.${normalized.host.system}
          else packageSetsFor normalized.host.system packagePolicy;
      };
      modules = [inputs.den.flakeModule inputs.den.flakeOutputs.homeConfigurations ../../home/construction/_module.nix];
    });
  in
    evaluated.config.flake.homeConfigurations.${normalized.identity.username};
  mkConsumerTemplate = {
    pkgs,
    releaseInfo ? sourceInfo,
  }: let
    metadata = pkgs.writeText "foundation-source.json" (builtins.toJSON releaseInfo);
    source = import ../../../lib/helper-source.nix ../../..;
  in
    pkgs.runCommand "foundation-consumer-${version}" {nativeBuildInputs = [pkgs.python3];} ''
      python3 ${source}/scripts/home.py template --source ${source} --metadata ${metadata} --output "$out"
    '';
}
