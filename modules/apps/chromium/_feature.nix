{
  "id" = "apps/chromium";
  "metadata" = {
    "application" = {
      "attribute" = "chromium";
      "declaration" = "nix:nixpkgs:chromium";
      "graphical" = true;
      "input" = "nixpkgs";
      "provider" = "nix";
    };
  };
  "dependencies" = [ ];
  "schemaDependencies" = {
    "3" = [
      "providers/nixpkgs"
      "providers/graphics"
      "hosts/camera/ipu7"
    ];
  };
  configuration = schema:
    (import ../../profiles/composition/_application.nix {
      id = "chromium";
      configurePackage = config: config.lib.foundationIpuCamera.chromium;
      application = (import ./_feature.nix).metadata.application;
    });
}
