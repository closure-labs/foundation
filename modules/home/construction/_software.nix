{
  foundationComposition,
  foundationPackageSets,
  lib,
  ...
}:
let
  packages = foundationPackageSets.nixpkgs;
  resolve = name:
    let
      package = lib.attrByPath (lib.splitString "." name) null packages;
    in
    if lib.isDerivation package
    then package
    else throw "Foundation software package '${name}' is not a package in the locked stable Nixpkgs";
in
{
  # Older profiles may still request an application now supplied by the image.
  home.packages = map resolve (builtins.filter (name: !(foundationComposition.stockPackages ? ${name}))
    (foundationComposition.profile.softwarePackages or []));
}
