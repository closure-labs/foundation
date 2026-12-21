{
  "id" = "apps/gearlever";
  "metadata" = {
    "application" = {
      "attribute" = "gearlever";
      "declaration" = "nix:nixpkgs-desktop:gearlever";
      "graphical" = true;
      "input" = "nixpkgs-desktop";
      "provider" = "nix";
      "removeIconBuildFiles" = true;
    };
  };
  dependencies = [
    "providers/nixpkgs-desktop"
    "providers/graphics"
  ];
  configuration = schema:
    (import ../../profiles/composition/_application.nix {
      id = "gearlever";
      application = (import ./_feature.nix).metadata.application;
    });
}
