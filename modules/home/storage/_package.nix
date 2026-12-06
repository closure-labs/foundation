{ pkgs }:
pkgs.writeShellApplication {
  name = "foundation-storage";
  runtimeInputs = with pkgs; [ btrfs-progs python3 util-linux ];
  text = ''exec python3 ${./_diagnose.py} "$@"'';
}
