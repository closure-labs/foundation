# Pure, deterministic projection. Keep source names separate until rendering
# so a formula or a Flatpak can never silently shadow a Nixpkgs selection.
{ username, nixpkgs ? [], formula ? [], flathub ? [], nami ? [] }:
let
  unique = values: builtins.attrNames (builtins.listToAttrs
    (map (name: { inherit name; value = true; }) values));
  sources = builtins.mapAttrs (_: unique) { inherit nixpkgs formula flathub nami; };
  names = builtins.filter (source: sources.${source} != []) [ "nixpkgs" "formula" "flathub" "nami" ];
  all = builtins.concatMap (source: sources.${source}) names;
  lines = indent: values: builtins.concatStringsSep "\n" (map (v: indent + v) values);
  imports = builtins.concatStringsSep "\n" (map (source: ''
    from ${source} import {
    ${lines "  " sources.${source}}
    }
  '') names);
  packages = ''
    packages {
    ${lines "    " all}
      }
  '';
  render = header: ''
    ${imports}
    ${header}
      ${packages}}
  '';
in
assert builtins.match "[a-z_][a-z0-9_-]*[$]?" username != null;
assert builtins.all (name: builtins.match "[A-Za-z0-9_][A-Za-z0-9_+.'@-]*" name != null) all
  || throw "Invalid Nami package name";
assert builtins.length all == builtins.length (unique all)
  || throw "A Foundation package was requested from more than one Nami source";
{
  inherit sources;
  setup = render "setup foundation {";
  user = render "user ${username} {\n  keep-settings false";
}
