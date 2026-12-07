{ foundation }:
let
  profile = {
    schema = 3;
    roles = [ ];
    packages = [ ];
    identity = {
      username = "alice";
      homeDirectory = "/var/home/alice";
    };
  };
  configuration = preset: modules:
    (foundation.lib.mkHomeConfiguration {
      profile = profile // { foundation = preset; };
      inherit modules;
    }).config;
  silverblue = configuration "silverblue" [ ];
  finite = configuration "finite" [ ];
  optedOut = configuration "silverblue" [ { foundation.selinux.enable = false; } ];
  includesAspectOnce = config:
    builtins.length (builtins.filter (id: id == "home/selinux") config.foundation.featureIds) == 1;
  hasOrderedHook = config:
    let hook = config.home.activation.foundationSelinux;
    in hook.after == [ "linkGeneration" ] && hook.before == [ "reloadSystemd" ];
in
assert builtins.all includesAspectOnce [ silverblue finite optedOut ];
assert builtins.all (config: config.foundation.selinux.enable) [ silverblue finite ];
assert builtins.all hasOrderedHook [ silverblue finite ];
assert !optedOut.foundation.selinux.enable;
assert !(optedOut.home.activation ? foundationSelinux);
assert builtins.attrNames optedOut.home.activation ==
  builtins.filter (name: name != "foundationSelinux") (builtins.attrNames silverblue.home.activation);
assert builtins.attrNames optedOut.systemd.user.services == builtins.attrNames silverblue.systemd.user.services;
true
