{
  id = "home/desktop-session";
  metadata = { };
  dependencies = [ ];
  configuration = _:
    { pkgs, ... }:
    { home.packages = [ (pkgs.callPackage ./_package.nix { }) ]; };
}
