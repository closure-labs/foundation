{ resolved, contract, homeConfig ? null }:
let
  plan = import ../../providers/nami/_plan.nix { inherit resolved contract; };
  sources = homeConfig.foundation.nami.manifest.sources or plan.rendered.sources;
in {
  inherit (resolved) stockPackages;
  inherit (plan) host;
  inherit (sources) formula nami;
  nix = sources.nixpkgs;
  flatpak = sources.flathub;
}
