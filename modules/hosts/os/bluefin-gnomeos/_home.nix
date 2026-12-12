{ lib, pkgs, ... }: {
  imports = [ ../../../home/shell/_host-fzf.nix ];

  # Home Manager can generate Git configuration and link manual pages while
  # the workstation supplies the commands that read them.
  programs.git.package = lib.mkDefault null;
  programs.man.package = lib.mkDefault null;

  # Home Manager runs this tool in its profile builder to index application
  # MIME types. Dakota already supplies the public tool and stock MIME data.
  xdg.mime.sharedMimeInfoPackage =
    lib.mkDefault (lib.addMetaAttrs { outputsToInstall = []; } pkgs.shared-mime-info);
}
