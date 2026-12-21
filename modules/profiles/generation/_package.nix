{
  pkgs,
  source,
  yq ? import ../../providers/nixpkgs/_yq.nix pkgs,
}:
pkgs.writeShellApplication {
  name = "foundation-home-profile";
  runtimeInputs = [pkgs.python3 pkgs.nix yq];
  text = ''
    exec python3 ${source}/scripts/home.py profile "$@"
  '';
}
