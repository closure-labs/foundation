{ pkgs }:
let
  source = pkgs.runCommand "foundation-dell-grub-source" { } ''
    mkdir -p "$out"
    cp ${./_assets/grub-console.py} "$out/grub-console.py"
    cp ${../../bootloader/_assets/bootloader.py} "$out/bootloader.py"
  '';
in
pkgs.writeShellApplication {
  name = "foundation-dell-grub";
  text = ''
    exec ${pkgs.python3}/bin/python3 -I ${source}/grub-console.py "$@"
  '';
}
