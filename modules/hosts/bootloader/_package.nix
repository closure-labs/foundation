{ pkgs }:
pkgs.writeShellApplication {
  name = "foundation-bootloader";
  text = ''
    exec ${pkgs.python3}/bin/python3 -I ${./_assets/bootloader.py} "$@"
  '';
}
