{
  id = "home/storage";
  metadata = { };
  dependencies = [ ];
  schemaDependencies = { };
  configuration = _: { pkgs, ... }: {
    home.packages = [ (import ./_package.nix { inherit pkgs; }) ];
  };
}
