{
  id = "home/storage";
  metadata = { };
  dependencies = [ ];
  configuration = _: { pkgs, ... }: {
    home.packages = [ (import ./_package.nix { inherit pkgs; }) ];
  };
}
