{ inputs, lib, ... }: {
  # Keep the shared aspect entry point small; application selection stays in
  # schema-3 profile composition.

  imports = [ ./_membership.nix ];
  home = {
    username = lib.mkDefault "finite";
    homeDirectory = lib.mkDefault "/var/home/finite";
    # Compatibility for consumers created before their scaffold pinned this.
    stateVersion = lib.mkOptionDefault "26.05";
  };

  nix.package = null;

}
