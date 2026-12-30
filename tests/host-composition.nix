{
  foundation,
  profile,
}: let
  home = foundation.lib.mkHomeConfiguration {inherit profile;};
  c = home.config;
  host = builtins.fromJSON c.xdg.configFile."finite/host.json".text;
  isDell = host.model == "dell-xps-9350";
  adminOptIn = (foundation.lib.mkHomeConfiguration {
    inherit profile;
    modules = [ ({ lib, ... }: {
      foundation = lib.optionalAttrs isDell { dellGrub.enable = true; } // {
        ipu7.browsers.enable = false;
        ipu7.system.enable = host.camera;
      };
    }) ];
  }).config.home.activation;
  composition = foundation.lib.resolveProfile profile;
in {
  drv = home.activationPackage.drvPath;
  baseTools = {
    gitConfig = c.programs.git.enable;
    gitFromHost = c.programs.git.package == null;
    manPages = builtins.elem "man" c.home.extraOutputsToInstall;
    manFromHost = c.programs.man.package == null;
    mimeIndex = c.xdg.mime.enable;
    mimeFromHost = c.xdg.mime.sharedMimeInfoPackage.meta.outputsToInstall or null == [];
  };
  inherit host;
  environment = c.home.sessionVariables;
  services = builtins.attrNames c.systemd.user.services;
  determinateModule = builtins.elem "providers/determinate" c.foundation.featureIds;
  gnomeosModule = builtins.elem "hosts/os/gnomeos" c.foundation.featureIds;
  hostNix = c.nix.package == null;
  preparation = home.pkgs.lib.hasInfix "foundation-prepare" c.home.extraBuilderCommands;
  packageNames = c.foundation.nami.manifest.sources.nixpkgs;
  desktopProviders = home.pkgs.lib.genAttrs [ "extension-manager" "refine" "steam" "lutris" "ghostty" ] (
    name: composition.applications.${name}.provider or null
  );
  hostDeclarations = builtins.filter (home.pkgs.lib.hasPrefix "host:") composition.declarations;
  bootloaderActivation = c.home.activation.foundationBootloader.data;
  dellGrubActivation = c.home.activation.foundationDellGrub.data or null;
  ipu7Activation = c.home.activation.foundationIpu7.data or null;
  ipu7BrowserActivation = c.home.activation.foundationIpu7Browsers.data;
  ipu7BrowserOptOut = adminOptIn ? foundationIpu7Browsers;
  ipu7BrowserUnit = c.systemd.user.services.foundation-ipu7-browsers.Unit;
  dellGrubOptIn = if isDell then adminOptIn.foundationDellGrub.data else null;
  dellGrubOptInAfter = if isDell then adminOptIn.foundationDellGrub.after else [ ];
  ipu7OptIn = if host.camera then adminOptIn.foundationIpu7.data else null;
  files = builtins.attrNames c.xdg.configFile;
  launcherProfile = if c.xdg.dataFile ? "foundation/gnome-profile"
    then toString c.xdg.dataFile."foundation/gnome-profile".source == toString c.home.path
    else null;
  refreshAfter = c.home.activation.foundationRefreshLaunchers.after;
  appMemoryPolicy = c.xdg.configFile."systemd/user/app.slice.d/60-memory-budget.conf".text or null;
  batteryPercentage = c.dconf.settings."org/gnome/desktop/interface".show-battery-percentage or null;
  dconfBus = if c.home.activation ? foundationGnomeDconfBus then {
    inherit (c.home.activation.foundationGnomeDconfBus) before after;
  } else null;
  graphics = composition.graphics.preferredBackend;
  gpu = c.targets.genericLinux.gpu.enable;
  firefox = c.programs.firefox.package.outPath or null;
  stateVersion = c.home.stateVersion;
  catalog = (foundation.lib.homeCatalogForSchema 4).hosts;
}
