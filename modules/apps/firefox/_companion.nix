{ pkgs, firefox }:
pkgs.runCommand "firefox-nix" {
  nativeBuildInputs = [ pkgs.makeWrapper pkgs.desktop-file-utils ];
  meta.mainProgram = "firefox-nix";
} ''
  mkdir -p "$out/bin" "$out/share/applications"
  # Separate Firefox's remote instance and GNOME window identity. Keeping
  # remoting enabled lets a second click open a window in the native browser.
  makeWrapper ${firefox}/bin/firefox "$out/bin/firefox-nix" \
    --set MOZ_APP_REMOTINGNAME firefox-nix \
    --set MOZ_DESKTOP_FILE_NAME firefox-nix \
    --add-flags '--name firefox-nix'

  # Keep the upstream translations and actions. Give every action the same
  # native launcher, and leave MIME handler registration to the primary browser.
  desktop="$out/share/applications/firefox-nix.desktop"
  substitute ${firefox}/share/applications/firefox.desktop "$desktop" \
    --replace-fail 'Exec=firefox --name firefox' "Exec=$out/bin/firefox-nix" \
    --replace-fail 'Exec=firefox ' "Exec=$out/bin/firefox-nix "
  desktop-file-edit --set-name='Firefox Nix' --set-key=StartupWMClass --set-value=firefox-nix \
    --set-icon='${firefox}/share/icons/hicolor/128x128/apps/firefox.png' --remove-key=MimeType "$desktop"
  desktop-file-validate "$desktop"
''
