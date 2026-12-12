{ foundationComposition, name, comment, url }:
let
  flatpak = foundationComposition.stockPackages.firefox.flatpak or null;
  command = if flatpak == null then "firefox" else "/usr/bin/flatpak run ${flatpak}";
in {
  inherit name comment;
  exec = "${command} --new-window ${url}";
  icon = if flatpak == null then "firefox" else flatpak;
  categories = [ "Office" ];
}
