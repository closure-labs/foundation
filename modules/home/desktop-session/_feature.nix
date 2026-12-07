{
  id = "home/desktop-session";
  metadata = { };
  dependencies = [ ];
  schemaDependencies = { };
  configuration = _:
    { pkgs, ... }:
    { home.packages = [ (pkgs.callPackage ./_package.nix { }) ]; };
}
