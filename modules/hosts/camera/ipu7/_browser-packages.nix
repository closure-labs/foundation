{ pkgs, lib, detector }: let
  chromiumLauncher = pkgs.writeShellScript "foundation-chromium-ipu-camera"
    (builtins.readFile ./_chromium-camera.sh);
  # Dispatch at makeWrapper's final exec so both package and caller flags are visible.
  patchLauncher = executable: ''
    substituteInPlace "$out/bin/${executable}" \
      --replace-fail $'\nexec "' $'\nexec ${chromiumLauncher} ${detector} "'
  '';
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
    # Chromium uses runCommand, bypassing install hooks.
    buildCommand = old.buildCommand + patchLauncher "chromium";
  });

  chrome = package: package.overrideAttrs (old: {
    # Keep the google-chrome symlink created by the original postInstall.
    postInstall = (old.postInstall or "") + patchLauncher "google-chrome-stable";
  });
}
