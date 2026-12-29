{ foundation, profile }:
let
  home = foundation.lib.mkHomeConfiguration { inherit profile; };
  c = home.config;
  plan = foundation.lib.resolveProfile profile;
  installed = map (p: p.outPath) c.home.packages;
  inherit (c.foundation.nami) manifest;
  inherit (foundation.packages.x86_64-linux) nami tack;
in {
  drv = home.activationPackage.drvPath;
  packages = plan.applications;
  homeManagerCliInstalled = builtins.elem c.programs.home-manager.package.outPath installed;
  bootstrap = builtins.all (tool: builtins.elem tool.outPath installed) [ nami tack ];
  duplicateApps = builtins.filter (name: builtins.elem name [
    "firefox" "neovim" "bitwarden-desktop" "devenv" "jujutsu" "vlc" "xinux-software-center"
  ]) (map (p: p.pname or p.name) c.home.packages);
  gpu = c.targets.genericLinux.gpu.enable;
  graphics = plan.graphics.preferredBackend;
  applicationPlan = manifest == foundation.lib.namiFor profile;
  inherit (manifest) sources;
  native = plan.wrappedApplicationIds == [] && !(c.foundation ? launchers)
    && c.programs.firefox.package == null;
  daemonCheck = c.home.activation.checkFoundationNami;
  activation = c.home.activation.foundationNami;
  environment = c.home.sessionVariables;
  services = builtins.attrNames c.systemd.user.services;
  desktopEntries = builtins.attrNames c.xdg.desktopEntries;
  ghosttyConfigured = builtins.hasAttr "ghostty/config.ghostty" c.xdg.configFile;
}
