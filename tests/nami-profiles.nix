{ api, inputs, pkgs, system, profile, ... }:
let
  inherit (pkgs) lib;
  contract = api.profileDrafts.contract;
  everything = profile // {
    roles = api.catalog.roleNames;
    capabilities = builtins.attrNames contract.capabilities;
    packages = api.catalog.packageNames;
    softwarePackages = [ "firefox" "jujutsu" "hello" "tack" ];
  };
  manifestFor = p: (api.mkHomeConfiguration { profile = p; }).config.foundation.nami.manifest;
  all = manifestFor everything;
  steamAllowed = packagePolicy: (builtins.tryEval (api.mkHomeConfiguration {
    inherit packagePolicy;
    profile = profile // { capabilities = [ "steam" ]; };
  }).activationPackage.drvPath).success;
  dakota = manifestFor (everything // {
    foundation = "bluefin-gnomeos";
    softwarePackages = [ "git" "ghostty" "just" "tmux" "firefox" "devcontainer" "gnome-maps" "python3" "hello" ];
  });
  gaming = manifestFor (everything // { foundation = "bazzite"; });
  cli = lib.getExe inputs.self.packages.${system}.nami;
  selected = all.sources.nixpkgs;
  custom = (api.mkHomeConfiguration {
    inherit profile;
    modules = [{
      foundation.nami.nixpkgs = [ "hello" "firefox" ];
      foundation.nami.formula = [ "example-tool" ];
    }];
  }).config.foundation.nami.manifest;
in
assert all == api.namiFor everything;
assert !(steamAllowed { unfree = "deny"; });
assert steamAllowed { unfree = "allowlist"; allowedUnfreePackages = [ "steam" ]; };
assert builtins.all (name: builtins.elem name selected)
  [ "hello" "firefox" "chatgpt" "codex" "claude-code" "devenv" "jujutsu" "kdePackages.kdenlive" ];
assert selected == lib.unique selected;
assert !(builtins.elem "tack" selected);
assert all.sources.formula == [];
assert all.sources.nami == [ "claude-desktop" "nami-gui" ];
assert builtins.elem "io.github.zaedus.spider" all.sources.flathub;
assert builtins.all (name: !(builtins.elem name dakota.sources.nixpkgs))
  [ "git" "ghostty" "just" "tmux" "firefox" "devcontainer" "gnome-maps" "python3" ];
assert builtins.elem "hello" dakota.sources.nixpkgs;
assert builtins.all (name: !(builtins.elem name gaming.sources.nixpkgs)) [ "steam" "lutris" ];
assert custom.sources.formula == [ "example-tool" ] && builtins.elem "hello" custom.sources.nixpkgs;
pkgs.runCommand "foundation-nami-profiles" {} ''
  export HOME="$TMPDIR/home" NAMI_ROOT="$TMPDIR/root" NAMI_NO_MIGRATE=1
  mkdir -p "$HOME"
  cat ${pkgs.writeText "user.nami" all.user} > user.nami
  ${cli} check user.nami
  cp ${pkgs.writeText "foundation.nami" all.setup} foundation.nami
  cat > user.nami <<'EOF'
  user finite {
    keep-settings false
    packages {
      ./foundation.nami
    }
  }
  EOF
  ${cli} check user.nami
  ${cli} show --flat user.nami > "$out"
  grep -q jujutsu "$out"
''
