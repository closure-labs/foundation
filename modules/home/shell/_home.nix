{ foundationPackageSets, lib, ... }: {
  imports = [ ./_login-shell.nix ];
  programs = {
    git.enable = true;
    # nh can activate homes without installing the standalone CLI.
    home-manager.enable = true;
    nh = {
      enable = true;
      package = lib.mkDefault foundationPackageSets.nixpkgs-weekly.nh;
    };
    zsh.enable = true;
  };
}
