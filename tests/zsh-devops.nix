{ foundation }:
let
  inherit (foundation.lib) inputs mkHomeConfiguration;
  inherit (inputs.nixpkgs) lib;
  pkgs = inputs.nixpkgs.legacyPackages.x86_64-linux;
  mkHome = platform: capabilities: modules: mkHomeConfiguration {
    profile = {
      schema = 4;
      foundation = platform;
      hardware = "generic-x86_64";
      roles = [ ];
      packages = [ ];
      inherit capabilities;
      identity = {
        username = "alice";
        homeDirectory = "/home/alice";
      };
    };
    inherit modules;
  };
  devops = platform: mkHome platform [ "devops" ] [ ];
  fzfPackageCount = home:
    let
      fzf = home.config.programs.fzf.package;
      name = lib.getName fzf;
    in
    # Resolve store paths only for Fzf packages, not unrelated desktop closures.
    builtins.length (builtins.filter (package:
      lib.getName package == name && package.outPath == fzf.outPath
    ) home.config.home.packages);
  stockFzf = home: lib.hasInfix "/usr/bin/fzf --zsh" home.config.programs.zsh.initContent;
  managedFzf = home: expected:
    let
      fzf = builtins.unsafeDiscardStringContext (toString home.config.programs.fzf.package);
      sourced = script: lib.hasInfix "source ${fzf}/share/fzf/${script}.zsh" home.config.programs.zsh.initContent;
    in
    builtins.all (script: sourced script == expected) [ "key-bindings" "completion" ];
  stockHomes = map devops [ "bluefin" "bluefin-dx" "bluefin-gnomeos" "finite" ];
  silverblue = devops "silverblue";
  fish = (mkHome "silverblue" [ "devops" ] [ { foundation.defaultShell = "fish"; } ]).config;
  managedHomes = [ silverblue (devops "bazzite") ];
  noDevops = mkHome "silverblue" [ ] [ ];
  disabled = mkHome "silverblue" [ "devops" ] [ { programs.fzf.enable = false; } ];
  explicit = mkHome "bluefin" [ "devops" ] [ { programs.fzf.enable = true; } ];
  ghosttyConfig = "ghostty/config.ghostty";
  personalGhostty = mkHome "bluefin-gnomeos" [ "devops" ] [ {
    xdg.configFile."ghostty/config.ghostty".text = "font-size = 14";
  } ];
  zshFiles = silverblue.config.home.file;
  assets = ../modules/capabilities/devops/_assets/rootfs/usr/share/finite/zsh;
in
assert builtins.all (home: stockFzf home && managedFzf home false && fzfPackageCount home == 0) stockHomes;
assert builtins.all (home: !stockFzf home && managedFzf home true && fzfPackageCount home == 1) managedHomes;
assert builtins.all (home: !stockFzf home && managedFzf home false && fzfPackageCount home == 0) [ noDevops disabled ];
assert !stockFzf explicit && managedFzf explicit true && fzfPackageCount explicit == 1;
assert !(builtins.hasAttr ghosttyConfig (devops "bluefin-gnomeos").config.xdg.configFile);
assert personalGhostty.config.xdg.configFile.${ghosttyConfig}.text == "font-size = 14";
assert lib.hasInfix (builtins.unsafeDiscardStringContext (lib.getExe silverblue.config.programs.zsh.package))
  silverblue.config.xdg.configFile.${ghosttyConfig}.text;
assert silverblue.config.foundation.defaultShell == null;
assert !(silverblue.config.home.activation ? foundationShell);
assert !(fish.home.sessionVariables ? SHELL);
assert !(lib.hasInfix "export SHELL=" fish.programs.zsh.initContent);
assert !(lib.hasInfix "command = " fish.xdg.configFile.${ghosttyConfig}.text);
assert builtins.elem "writeBoundary" fish.home.activation.checkFoundationShell.before;
assert builtins.elem "installPackages" fish.home.activation.foundationShell.after;
assert lib.hasInfix "alice fish" fish.home.activation.foundationShell.data;
assert lib.hasInfix "/home/alice/.config/zsh/.zshenv" zshFiles.".zshenv".text;
assert lib.hasInfix ''export ZDOTDIR="/home/alice/.config/zsh"'' zshFiles.".config/zsh/.zshenv".text;
pkgs.runCommand "foundation-zsh-devops" {
  nativeBuildInputs = with pkgs; [ bash findutils zsh ];
} ''
  zsh -f -i ${./zsh-devops.zsh} ${assets}
  touch "$out"
''
