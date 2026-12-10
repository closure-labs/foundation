# Ordered roots for an already normalized profile.
p:
let
  catalog = import ../../../lib/catalog.nix;
  platform = catalog.foundationsByName.${p.foundation};
  contract = import ../../../lib/profile-drafts/contract.nix { inherit catalog; };
  roleCapabilities = contract.hostRoleCapabilities.${p.foundation} or {};
  capabilities = builtins.concatMap (role: roleCapabilities.${role} or []) p.roles
    ++ p.capabilities;
  unique = builtins.foldl' (choices: choice:
    if builtins.elem choice choices then choices else choices ++ [ choice ]) [ ];
  selected = [
    "profiles/composition"
  ]
  ++ map (name: "capabilities/${name}") contract.commonCapabilities
  ++ map (name: "roles/${name}") p.roles
  ++ map (name: "capabilities/${name}") (unique capabilities)
  ++ (if p.host.camera then [ "capabilities/camera-controls" ] else [ ])
  ++ map (name: "apps/${name}") p.packages
  ++ [
    "hosts/identity"
    "hosts/machines/${p.host.formFactor}"
    "hosts/cpu/${p.host.cpu}"
    "hosts/models/${p.host.model}"
  ]
  ++ map (name: "hosts/gpu/${name}") p.host.gpus;
in
{
  schema = p.schema;
  roots = [
    "home/base"
    "profiles/foundations/${p.foundation}"
    platform.osFeature
  ]
  ++ (if p.host.desktop == "gnome" then [ "hosts/desktops/gnome" ] else [ ])
  ++ selected;
}
