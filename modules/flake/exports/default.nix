{ inputs, ... }: {
  flake = import ./_outputs.nix inputs;
}
