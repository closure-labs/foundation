{ stylix }:
let
  schemes = stylix.inputs.tinted-schemes.outPath + "/base16";
  preset = scheme: accent:
    { config, foundationHost ? { desktop = "gnome"; }, lib, ... }:
    let
      gnome = foundationHost.desktop == "gnome";
    in
    {
      imports = [ stylix.homeModules.stylix ];

      stylix = {
        enable = lib.mkDefault true;
        autoEnable = lib.mkDefault false;
        polarity = lib.mkDefault "dark";
        base16Scheme = lib.mkDefault scheme;
        targets = {
          gnome.enable = lib.mkDefault false;
          gtk = {
            enable = lib.mkDefault gnome;
            fonts.enable = lib.mkDefault false;
            flatpakSupport.enable = lib.mkDefault false;
          };
        };
      };

      dconf.settings."org/gnome/desktop/interface" = lib.mkIf (gnome && config.stylix.enable) {
        color-scheme = lib.mkDefault "prefer-dark";
        accent-color = lib.mkDefault accent;
      };
    };
in
{
  foundation-slate = preset ./_assets/foundation-slate.yaml "teal";
  catppuccin-mocha = preset (schemes + "/catppuccin-mocha.yaml") "purple";
  gruvbox-dark-hard = preset (schemes + "/gruvbox-dark-hard.yaml") "orange";
}
