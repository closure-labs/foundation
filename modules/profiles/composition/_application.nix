# A Den application contributes one source declaration. The Nami provider
# merges the selected aspects once, including shared role dependencies.
{ name, attribute ? name, graphical ? false, source ? "nixpkgs", package ? null, settings ? null }:
let
  provider = {
    nixpkgs = "nix";
    formula = "homebrew";
    flathub = "flatpak";
    nami = "nami";
  }.${source};
  application = { inherit graphical provider; } // (
    if source == "flathub" then {
      id = attribute;
      remote = source;
      declaration = "flatpak:flathub:${attribute}";
    } else {
      inherit attribute;
      input = source;
      declaration = "${provider}:${source}:${attribute}";
    }
  );
in
assert source != "formula" || !graphical;
assert source != "flathub" || graphical;
{
  id = "apps/${name}";
  metadata = { inherit application; }
    // (if package == null then {} else { package = package // {inherit name;}; });
  dependencies = [ "providers/nami" ];
  configuration = _: { foundationComposition, lib, ... }: {
    imports = lib.optional (settings != null) settings;
    foundation.nami.${source} = lib.mkIf
      (foundationComposition.applications.${name}.provider != "host") [ attribute ];
  };
}
