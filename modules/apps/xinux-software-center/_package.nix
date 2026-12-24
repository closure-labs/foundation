{
  pkgs,
  foundationCommand,
}: let
  inherit (pkgs) lib;
  source = pkgs.fetchFromGitHub {
    owner = "xinux-org";
    repo = "software-center";
    rev = "261199f050a02a02e952df7aff910bd760365550";
    hash = "sha256-yqQttSgki4BTIHTjepvCsGC5UkCQYYBIExaPcKPoLMg=";
  };
  # AppStream descriptions and icons are separate from Foundation's Nixpkgs
  # package index. Use the dataset locked by this version of the front end.
  appstreamData = pkgs.stdenvNoCC.mkDerivation {
    pname = "xinux-appstream-data";
    version = "2026-05-27";
    src = pkgs.fetchFromGitHub {
      owner = "bahrom04-lab";
      repo = "nixos-appstream-data-fork";
      rev = "a76fc5b7a61bca4f7a0b6890eb1aa22169a692d0";
      hash = "sha256-XvfEuWs3XglA8F8pcZJs6Dt2HGTUEOrldkbZ+LKWcaw=";
    };
    nativeBuildInputs = [pkgs.appstream];
    dontConfigure = true;
    dontBuild = true;
    installPhase = ''
      runHook preInstall
      bash ./updated_build.sh all
      mkdir -p "$out/share/app-info/xmls" "$out/share/app-info/icons/nixos"
      cp dest/*.gz "$out/share/app-info/xmls/"
      cp -r dest/icons/64x64 dest/icons/128x128 "$out/share/app-info/icons/nixos/"
      runHook postInstall
    '';
  };
  gui = pkgs.stdenv.mkDerivation {
    pname = "xinux-software-center";
    version = "0.5.0";
    src = source;
    patches = [./_foundation.patch];

    cargoDeps = pkgs.rustPlatform.fetchCargoVendor {
      src = source;
      hash = "sha256-wBP+GURaH4jJ/Uu/xyjSPOr4bBlPfLlu9UBDytigjhs=";
    };
    nativeBuildInputs = with pkgs; [
      appstream
      cargo
      desktop-file-utils
      gettext
      glib
      meson
      ninja
      pkg-config
      rustPlatform.cargoSetupHook
      rustc
      wrapGAppsHook4
    ];
    buildInputs = with pkgs; [
      adwaita-icon-theme
      aws-lc
      gdk-pixbuf
      glib
      gtk4
      gtksourceview5
      libadwaita
      librsvg
      libxml2
      openssl
      sqlite
      wayland
    ];

    postPatch = ''
      # relm4-icons-build otherwise serializes randomly ordered GVDB children.
      # Patch the writable Cargo copy after the registry archives are verified.
      substituteInPlace "$cargoDepsCopy"/*/relm4-icons-build-0.11.0/src/lib.rs \
        --replace-fail 'use std::collections::{BTreeMap, HashMap};' 'use std::collections::BTreeMap;' \
        --replace-fail 'let mut icons: HashMap<String, IconData> = HashMap::new();' \
          'let mut icons: BTreeMap<String, IconData> = BTreeMap::new();'
      substituteInPlace src/lib.rs \
        --replace-fail './result/share/app-info' '${appstreamData}/share/app-info'
      substituteInPlace src/meson.build \
        --replace-fail "cargo_env = [ 'CARGO_HOME=' + meson.project_build_root() / 'cargo-home' ]" 'cargo_env = []' \
        --replace-fail "cargo, 'build'," "cargo, 'build', '--offline', '--locked', '--package', 'nix-software-center',"
      # Foundation applies user changes through Home Manager.
      substituteInPlace meson.build \
        --replace-fail "subdir('nsc-helper/src')" "" \
        --replace-fail "dependency('polkit-gobject-1', version: '>= 0.103')" ""
      sed -i '/^# Policy file$/,/^# GSchema$/{ /^# GSchema$/!d; }' data/meson.build
      substituteInPlace data/uz.xinux.NixSoftwareCenter.desktop.in.in \
        --replace-fail 'Name=Software Center' 'Name=Nix Software Center'
    '';
    preBuild = ''
      export CARGO_BUILD_JOBS="$NIX_BUILD_CORES"
      export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1
    '';
    preFixup = ''
      gappsWrapperArgs+=(
        --prefix PATH : ${lib.makeBinPath [pkgs.gtk3 pkgs.sqlite]}
      )
    '';

    meta = {
      description = "GTK software catalog for Nixpkgs with Foundation Home Manager integration";
      homepage = "https://github.com/xinux-org/software-center";
      license = lib.licenses.gpl3Only;
      mainProgram = "nix-software-center";
      platforms = ["x86_64-linux"];
    };
  };
in
  pkgs.symlinkJoin {
    inherit (gui) name pname version meta;
    paths = [gui];
    # The compiled GUI can be cached independently of the revision-specific CLI.
    passthru = { inherit appstreamData gui; };
    nativeBuildInputs = [pkgs.makeWrapper];

    postBuild = ''
      rm "$out/bin/nix-software-center"
      makeWrapper "${gui}/bin/nix-software-center" "$out/bin/nix-software-center" \
        --prefix PATH : "${lib.makeBinPath [foundationCommand]}" \
        --suffix PATH : /nix/var/nix/profiles/default/bin
    '';
  }
