{ pkgs }:
let
  sourceFiles = [
    "_system.py"
    "_policy.conf"
  ];
  source =
    # A filter alone would silently omit a missing file or a symlink.
    assert builtins.all (file: builtins.readFileType (./. + "/${file}") == "regular") sourceFiles;
    builtins.path {
      name = "foundation-ipu7-system-source";
      path = ./.;
      filter = path: type: type == "regular" && builtins.elem (baseNameOf path) sourceFiles;
    };
in pkgs.writeShellApplication {
  name = "foundation-ipu7-system";
  text = ''exec ${pkgs.python3}/bin/python3 -I ${source}/_system.py "$@"'';
}
