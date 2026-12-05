let
  validAttribute = name:
    builtins.isString name
    && builtins.stringLength name <= 255
    && builtins.match "[A-Za-z0-9_][A-Za-z0-9_+'-]*(\\.[A-Za-z0-9_][A-Za-z0-9_+'-]*)*" name != null;
in
packages:
if
  !builtins.isList packages
  || !(builtins.all validAttribute packages)
  || builtins.length packages != builtins.length (builtins.attrNames (builtins.listToAttrs (
    map (name: { inherit name; value = null; }) packages
  )))
then throw "Invalid Foundation softwarePackages list: use unique Nixpkgs attribute paths"
else builtins.sort builtins.lessThan packages
