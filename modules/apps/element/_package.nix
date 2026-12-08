{ pkgs, package }:
pkgs.symlinkJoin {
  inherit (package) name meta;
  paths = [ package ];
  postBuild = ''
    # nixGL rewrites absolute package paths in desktop launchers.
    desktop="$out/share/applications/element-desktop.desktop"
    install -m 0444 "$(readlink -f "$desktop")" "$desktop.new"
    substituteInPlace "$desktop.new" \
      --replace-fail 'Exec=element-desktop %u' "Exec=$out/bin/element-desktop %u"
    mv -f "$desktop.new" "$desktop"
  '';
}
