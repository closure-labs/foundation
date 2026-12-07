{ stylix }:
let
  schemes = stylix.inputs.tinted-schemes.outPath + "/base16";
  preset = scheme: accent:
    args@{ config, lib, ... }:
    let
      # Home Manager resolves named module arguments before applying defaults.
      foundationHost = args.foundationHost or (config._module.args.foundationHost or { });
      gnome = (foundationHost.desktop or "gnome") == "gnome";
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
  vates-dark = { config, lib, ... }: {
    imports = [ (preset ./_assets/vates-dark.yaml "purple") ];

    stylix.targets.gtk.extraCss = let
      inherit (config.lib.stylix.colors) withHashtag;
    in lib.mkBefore ''
      @define-color warning_color ${withHashtag.base09};
      @define-color warning_bg_color ${withHashtag.base09};

      /* Use the lighter XO violet at full opacity for selected text. */
      selection {
        background-color: ${withHashtag.base0E};
        color: ${withHashtag.base00};
      }
    '';
  };
  darcula = { lib, ... }: {
    imports = [ (preset (schemes + "/darcula.yaml") "orange") ];

    stylix.override = lib.mkDefault {
      base08 = "F08C8C";
      base0B = "8EB97B";
      base0D = "BDA2CC";
      base0E = "E19A62";
    };
  };
}
