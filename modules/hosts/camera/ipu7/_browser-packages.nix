{ pkgs, lib, detector }: let
  chromiumLauncher = pkgs.writeShellScript "foundation-chromium-ipu-camera"
    (builtins.readFile ./_chromium-camera.sh);
in {
  firefox = package: (package.override (old: {
    extraPrefs = (old.extraPrefs or "") + ''
      if (getenv("FOUNDATION_FIREFOX_IPU_CAMERA") == "1") {
        lockPref("media.webrtc.camera.allow-pipewire", true);
      }
    '';
  })).overrideAttrs (old: {
    makeWrapperArgs = (old.makeWrapperArgs or []) ++ [
      "--run"
      ''if ${lib.escapeShellArg detector}; then export FOUNDATION_FIREFOX_IPU_CAMERA=1; else unset FOUNDATION_FIREFOX_IPU_CAMERA; fi''
    ];
  });

  chromium = package: package.overrideAttrs (old: {
    # Chromium's package-level commandLineArgs precede caller arguments. Inject
    # the dispatch at the final exec so both sets of feature switches are visible.
    # Nixpkgs builds this launcher with buildCommand, bypassing fixup hooks.
    buildCommand = old.buildCommand + ''
      substituteInPlace "$out/bin/chromium" \
        --replace-fail $'\nexec "' $'\nexec ${chromiumLauncher} ${detector} "'
      grep -Fq 'exec ${chromiumLauncher} ${detector} "' "$out/bin/chromium"
    '';
  });
}
