let
  app = import ../../profiles/composition/_nix-application-feature.nix {
    name = "google-chrome";
    input = "nixpkgs";
    graphical = true;
    label = "Google Chrome";
    configurePackage = config: config.lib.foundationIpuCamera.chrome;
  };
in app // {
  dependencies = app.dependencies ++ [ "hosts/camera/ipu7" ];
}
