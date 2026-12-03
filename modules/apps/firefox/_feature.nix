{
  "id" = "apps/firefox";
  "metadata" = {
    package = {
      name = "firefox";
      label = "Firefox";
      description = "Mozilla web browser";
      category = "Browsers";
      order = 145;
    };
    "application" = {
      "attribute" = "firefox";
      "declaration" = "nix:nixpkgs-unstable:firefox";
      "graphical" = true;
      "input" = "nixpkgs-unstable";
      "provider" = "nix";
      "recipe" = "configured-firefox";
    };
  };
  "dependencies" = [
    "providers/nixpkgs-unstable"
    "providers/graphics"
  ];
  "schemaDependencies" = { };
  configuration = schema: import ./_home.nix;
}
