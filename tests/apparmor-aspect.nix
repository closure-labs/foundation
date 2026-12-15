{ foundation }:
let
  profile = preset: {
    schema = 4;
    foundation = preset;
    roles = [ ];
    packages = [ ];
    identity = {
      username = "alice";
      homeDirectory = "/var/home/alice";
    };
  };
  configuration = preset: modules:
    (foundation.lib.mkHomeConfiguration {
      profile = profile preset;
      inherit modules;
    }).config;
  dakota = configuration "bluefin-gnomeos" [ ];
  optedOut = configuration "bluefin-gnomeos" [ { foundation.apparmor.enable = false; } ];
  finite = configuration "finite" [ ];
  inherit (foundation.lib) dakotaAppArmor;
  # Check all presets with the pure graph, without constructing a home for each.
  loader = import ../modules/flake/features/_loader.nix { };
  selection = import ../modules/profiles/composition/_selection.nix;
  selectsExpectedAspects = preset:
    let
      selected = selection (profile preset);
      ids = loader.closure selected.schema selected.roots;
    in
    builtins.elem "home/selinux" ids &&
      (builtins.elem "home/apparmor" ids == (preset == "bluefin-gnomeos"));
  includesAspectOnce = config:
    builtins.length (builtins.filter (id: id == "home/apparmor") config.foundation.featureIds) == 1;
  ordered = hook: hook.after == [ "linkGeneration" ] && hook.before == [ "reloadSystemd" ];
  retainsSelinux = config:
    config.foundation.selinux.enable && ordered config.home.activation.foundationSelinux;
in
assert dakotaAppArmor.kernelArgument == "security=apparmor";
assert dakotaAppArmor.requiredProfiles == [ "ping" "/usr/lib/snapd/snap-confine" ];
assert builtins.all selectsExpectedAspects foundation.lib.catalog.foundationNames;
assert builtins.all retainsSelinux [ dakota optedOut finite ];
assert builtins.all includesAspectOnce [ dakota optedOut ];
assert dakota.foundation.apparmor.enable;
assert ordered dakota.home.activation.foundationAppArmor;
assert !optedOut.foundation.apparmor.enable;
assert !(optedOut.home.activation ? foundationAppArmor);
assert builtins.attrNames optedOut.home.activation ==
  builtins.filter (name: name != "foundationAppArmor") (builtins.attrNames dakota.home.activation);
assert builtins.attrNames optedOut.systemd.user.services == builtins.attrNames dakota.systemd.user.services;
assert !(builtins.elem "home/apparmor" finite.foundation.featureIds);
assert !(finite.foundation ? apparmor);
assert !(finite.home.activation ? foundationAppArmor);
dakota.home.activation.foundationAppArmor.data
