import ../../profiles/composition/_nix-application-feature.nix {
  name = "audio-player";
  input = "nixpkgs";
  attribute = "decibels";
  graphical = true;
}
