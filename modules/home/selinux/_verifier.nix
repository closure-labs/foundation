{ coreutils, writeShellApplication }:
writeShellApplication {
  name = "foundation-selinux-verify";
  text = ''
    coreutils=${coreutils}/bin
  '' + builtins.readFile ./_verify.sh;
}
