# Build a synthetic application through the actual pinned HM/nixGL machinery.
{foundation}: let
  profile = (builtins.fromJSON (builtins.readFile ../profile.json)) // {schema = 4;};
  home = foundation.lib.mkHomeConfiguration {inherit profile;};
  pkgs = home.pkgs;
  inherit (pkgs) lib;
  app = pkgs.runCommand "foundation-wrapper-fixture" {meta.mainProgram = "fixture";} ''
    mkdir -p "$out/bin" "$out/share/applications" "$out/share/dbus-1/services" "$out/share/systemd/user"
    cat > "$out/bin/fixture" <<'EOF'
    #!${pkgs.runtimeShell}
    if [[ ''${1-} == --backend-probe ]]; then
      shift
      printf '%s\n' "''${XDG_SESSION_TYPE-<unset>}" "''${DISPLAY-<unset>}" "''${GDK_BACKEND-<unset>}" \
        "''${QT_QPA_PLATFORM-<unset>}" "''${ELECTRON_OZONE_PLATFORM_HINT-<unset>}" "''${DRI_PRIME-<unset>}" "$@"
    else
      printf 'wrapped fixture: %s\n' "$1"
    fi
    EOF
    chmod +x "$out/bin/fixture"
    printf '[Desktop Entry]\nType=Application\nName=Fixture\nExec=%s/bin/fixture desktop\n' "$out" > "$out/share/applications/fixture.desktop"
    printf '[D-BUS Service]\nName=org.foundation.Fixture\nExec=%s/bin/fixture dbus\n' "$out" > "$out/share/dbus-1/services/fixture.service"
    printf '[Service]\nExecStart=%s/bin/fixture service\n' "$out" > "$out/share/systemd/user/fixture.service"
  '';
  wrapped = home.config.lib.nixGL.wrap app;
  wrappedOffload = home.config.lib.nixGL.wrapOffload app;
  chatgpt = pkgs.stdenvNoCC.mkDerivation {
    pname = "chatgpt";
    version = "fixture";
    src = pkgs.runCommand "chatgpt_fixture_amd64.deb" {
      urls = [ "https://example.invalid/latest/chatgpt_amd64.deb" ];
      outputHashMode = "flat";
      outputHash = "sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=";
    } ''touch "$out"'';
    dontUnpack = true;
    meta.mainProgram = "chatgpt";
    installPhase = ''
      runHook preInstall
      mkdir -p "$out/bin" "$out/lib/chatgpt" "$out/share/applications"
      bundle="$out/lib/chatgpt/resources/plugins/openai-bundled"
      mkdir -p "$bundle/plugins/visualize/.codex-plugin"
      printf '{}' > "$bundle/plugins/visualize/.codex-plugin/plugin.json"
      touch "$bundle/runner"
      chmod +x "$bundle/runner"
      resources="$out/lib/chatgpt/resources"
      mkdir -p "$resources/cua_node/bin" "$resources/cua_node/lib/node_modules" "$resources/plugin-signatures/openai-bundled"
      for program in codex cua_node/bin/node cua_node/bin/node_repl; do
        printf '#!%s\nexit 0\n' "${pkgs.runtimeShell}" > "$resources/$program"
        chmod +x "$resources/$program"
      done
      touch "$resources/plugin-signatures/openai-bundled/browser.json"
      touch "$resources/.bundle-metadata"
      cat > "$out/lib/chatgpt/codex-launcher" <<'EOF'
      #!${pkgs.runtimeShell}
      chatgpt="@chatgpt@"
      mkdir_bin="${pkgs.coreutils}/bin/mkdir"
      desktop_source="@desktopSource@"
      data_home="''${XDG_DATA_HOME:-''${HOME:+$HOME/.local/share}}"
      if [ -n "$data_home" ]; then
        mkdir -p "$data_home/applications"
        ln -sfn "$desktop_source" "$data_home/applications/chatgpt.desktop"
      fi
      exec "$chatgpt" "$@"
      EOF
      cat > "$out/lib/chatgpt/fixture" <<'EOF'
      #!${pkgs.runtimeShell}
      if [[ ''${1-} == --plugin-resources ]]; then
        printf '%s\n' "$CODEX_ELECTRON_BUNDLED_PLUGINS_RESOURCES_PATH"
        exit 0
      fi
      printf '%s\n' "$@"
      EOF
      substituteInPlace "$out/lib/chatgpt/codex-launcher" \
        --replace-fail @chatgpt@ "$out/lib/chatgpt/fixture" \
        --replace-fail @desktopSource@ "$out/share/applications/chatgpt.desktop"
      chmod +x "$out/lib/chatgpt/codex-launcher" "$out/lib/chatgpt/fixture"
      ln -s ../lib/chatgpt/codex-launcher "$out/bin/chatgpt"
      printf '[Desktop Entry]\nType=Application\nName=ChatGPT fixture\nExec=%s/bin/chatgpt %%U\nMimeType=x-scheme-handler/codex;\n' "$out" \
        > "$out/share/applications/chatgpt.desktop"
      runHook postInstall
    '';
  };
  configuredChatGPT = import ../modules/apps/chatgpt-desktop/_package.nix {package = chatgpt;};
  wrappedChatGPT =
    assert configuredChatGPT.src.urls == [ "https://persistent.oaistatic.com/codex-app-prod/linux/deb/pool/main/c/chatgpt/chatgpt_fixture_amd64.deb" ];
    assert configuredChatGPT.src.outPath == chatgpt.src.outPath;
    home.config.lib.nixGL.wrap configuredChatGPT;
  element = pkgs.runCommand "element-desktop-fixture" {meta.mainProgram = "element-desktop";} ''
    mkdir -p "$out/bin" "$out/share/applications"
    cat > "$out/bin/element-desktop" <<'EOF'
    #!${pkgs.runtimeShell}
    printf '%s\n' "$@" > "$ELEMENT_FIXTURE_URI_FILE"
    EOF
    chmod +x "$out/bin/element-desktop"
    cat > "$out/share/applications/element-desktop.desktop" <<'EOF'
    [Desktop Entry]
    Type=Application
    Name=Element
    Exec=element-desktop %u
    Icon=element
    MimeType=x-scheme-handler/element;x-scheme-handler/io.element.desktop;
    StartupWMClass=Element
    EOF
  '';
  wrappedElement = home.config.lib.nixGL.wrap (import ../modules/apps/element/_package.nix {inherit pkgs; package = element;});
  ghostty = pkgs.runCommand "ghostty-fixture" {version = "fixture";} ''
    mkdir -p "$out/bin" "$out/share/applications"
    printf '#!${pkgs.runtimeShell}\nprintf "Ghostty fixture received: %%s\\n" "$1"\n' > "$out/bin/ghostty"
    chmod +x "$out/bin/ghostty"
    printf '[Desktop Entry]\nType=Application\nName=Ghostty fixture\nExec=%s/bin/ghostty %%U\nDBusActivatable=true\n' "$out" \
      > "$out/share/applications/com.mitchellh.ghostty.desktop"
  '';
  wrappedGhostty = home.config.lib.nixGL.wrap (import ../modules/apps/ghostty/_package.nix {pkgs = pkgs // {inherit ghostty;};});
  firefoxCompanion = import ../modules/apps/firefox/_companion.nix {
    inherit pkgs;
    firefox = pkgs.runCommand "firefox-fixture" {} ''
      mkdir -p "$out/bin" "$out/share/applications"
      cp ${pkgs.writeShellScript "firefox" ''
        printf '%s\n' "$MOZ_APP_REMOTINGNAME" "$MOZ_DESKTOP_FILE_NAME" "$@"
      ''} "$out/bin/firefox"
      cat > "$out/share/applications/firefox.desktop" <<'EOF'
      [Desktop Entry]
      Type=Application
      Name=Firefox
      Exec=firefox --name firefox %U
      MimeType=text/html;
      Actions=new-private-window;
      [Desktop Action new-private-window]
      Name=New Private Window
      Exec=firefox --private-window %U
      EOF
    '';
  };

  # Nixpkgs Chromium generates its launcher with runCommand (no fixup phase).
  chromiumArgv = pkgs.writeShellScript "chromium-print-argv" ''printf '%s\n' "$@"'';
  chromium = pkgs.runCommand "chromium-fixture" {meta.mainProgram = "chromium";} ''
    mkdir -p "$out/bin"
    cat > "$out/bin/chromium" <<'EOF'
    #!${pkgs.runtimeShell}
    exec "${chromiumArgv}" --enable-features=WaylandWindowDecorations "$@"
    EOF
    chmod +x "$out/bin/chromium"
  '';
  chrome = pkgs.runCommand "chrome-fixture" {
    nativeBuildInputs = [pkgs.makeWrapper];
    meta.mainProgram = "google-chrome-stable";
    postInstall = ''
      ln -s "$out/bin/google-chrome-stable" "$out/bin/google-chrome"
    '';
  } ''
    makeWrapper ${chromiumArgv} "$out/bin/google-chrome-stable" \
      --add-flags "--enable-features=WaylandWindowDecorations"
    runHook postInstall
  '';
  ipuBrowsers = import ../modules/hosts/camera/ipu7/_browser-packages.nix {
    inherit pkgs lib;
    detector = pkgs.writeShellScript "fixture-has-ipu" ''test -e "$PWD/ipu-device"'';
  };
  wrappedChromium = home.config.lib.nixGL.wrap (ipuBrowsers.chromium chromium);
  configuredChrome = ipuBrowsers.chrome chrome;
  wrappedChrome = home.config.lib.nixGL.wrap configuredChrome;

  fixtureHome = "/foundation-launchers-test";
  chatgptConfig = enable:
    (foundation.lib.mkHomeConfiguration {
      profile = profile // {identity = profile.identity // {homeDirectory = fixtureHome;};};
      modules = [
        ../modules/apps/chatgpt-desktop/_home.nix
        {
          xdg = {
            dataHome = "${fixtureHome}/xdg-data";
            configHome = "${fixtureHome}/xdg-config";
            mimeApps.enable = enable;
          };
        }
      ];
    }).config;
  unmanaged = chatgptConfig false;
  managed = chatgptConfig true;
  activation = config: pkgs.writeText "chatgpt-activation" config.home.activation.chatgptDesktop.data;
  cursorPaths = managed.home.sessionSearchVariables.XCURSOR_PATH;
  cursorExport = pkgs.writeText "cursor-path.sh" (
    managed.lib.shell.export "XCURSOR_PATH" (managed.lib.shell.prependToVar ":" "XCURSOR_PATH" cursorPaths)
  );
in
  assert managed.xdg.mimeApps.defaultApplications."x-scheme-handler/codex" == ["chatgpt.desktop"];
  pkgs.runCommand "foundation-nixgl-launch-paths" {nativeBuildInputs = [pkgs.glib.bin pkgs.python3];} ''
    test "${app}" != "${wrapped}"
    for file in share/applications/fixture.desktop share/dbus-1/services/fixture.service share/systemd/user/fixture.service; do
      grep -F '${wrapped}/bin/fixture' "${wrapped}/$file"
      if grep -F '${app}/bin/fixture' "${wrapped}/$file"; then exit 1; fi
    done
    grep -F nixGLCombinedWrapper '${wrapped}/bin/fixture'
    '${wrapped}/bin/fixture' 'argument with spaces' > result.txt
    grep -Fx 'wrapped fixture: argument with spaces' result.txt

    (
      export XCURSOR_PATH="$PWD/inherited/icons"
      source ${cursorExport}
      expected=${lib.escapeShellArg "${fixtureHome}/xdg-data/icons:${fixtureHome}/.icons:${managed.home.profileDirectory}/share/icons:/usr/share/icons:/usr/share/pixmaps"}
      test "$XCURSOR_PATH" = "$expected:$PWD/inherited/icons"
    )

    profileArg="--profile-directory=Profile 2"
    test -L ${configuredChrome}/bin/google-chrome
    check_camera_args() {
      for browser in ${wrappedChromium}/bin/chromium ${wrappedChrome}/bin/google-chrome{,-stable}; do
        diff -u <(printf '%s\n' "--enable-features=$1" "$profileArg") \
          <("$browser" "$profileArg")
      done
    }
    check_camera_args WaylandWindowDecorations
    touch ipu-device
    check_camera_args WaylandWindowDecorations,WebRtcPipeWireCamera

    fixtureDirectory="$PWD/fixture-home"
    export XDG_CURRENT_DESKTOP=GNOME
    export XDG_CONFIG_HOME="$fixtureDirectory/xdg-config"
    export XDG_DATA_HOME="$fixtureDirectory/xdg-data"
    profileDirectory=$(printf '%s' ${lib.escapeShellArg unmanaged.home.profileDirectory} | sed "s|${fixtureHome}|$fixtureDirectory|g")
    export XDG_DATA_DIRS="$profileDirectory/share"
    mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME/applications" "$(dirname "$profileDirectory")"
    ln -s ${wrappedChatGPT} "$profileDirectory"

    # Match the production activation environment without building the whole home.
    sed "s|${fixtureHome}|$fixtureDirectory|g" ${activation unmanaged} > activate-chatgpt
    sed "s|${fixtureHome}|$fixtureDirectory|g" ${activation managed} > activate-managed-chatgpt
    run() { "$@"; }
    assert_gio_exec() {
      python3 ${./check-chatgpt-gio.py} ${lib.getLib pkgs.glib}/lib/libgio-2.0.so.0 "$1"
    }
    desktop="$XDG_DATA_HOME/applications/chatgpt.desktop"
    mimeapps="$XDG_CONFIG_HOME/mimeapps.list"
    printf '[Desktop Entry]\nType=Application\nName=Previous Codex handler\nExec=%s/bin/chatgpt %%U\nMimeType=x-scheme-handler/codex;\n' ${chatgpt} \
      > "$XDG_DATA_HOME/applications/previous-codex.desktop"
    printf '[Default Applications]\ntext/plain=example.desktop;\nx-scheme-handler/codex=previous-codex.desktop;\n' > "$mimeapps"
    source ./activate-chatgpt
    grep -Fx 'text/plain=example.desktop;' "$mimeapps"
    grep -Fx 'x-scheme-handler/codex=chatgpt.desktop' "$mimeapps"

    # The old package's desktop entry takes precedence before activation.
    ln -s ${chatgpt}/share/applications/chatgpt.desktop "$desktop"
    assert_gio_exec ${chatgpt}/bin/chatgpt
    source ./activate-chatgpt
    test ! -L "$desktop"
    assert_gio_exec ${wrappedChatGPT}/bin/chatgpt
    grep -Fx 'Exec=${wrappedChatGPT}/bin/chatgpt %U' "${wrappedChatGPT}/share/applications/chatgpt.desktop"

    export XDG_CACHE_HOME="$fixtureDirectory/cache"
    unset CODEX_ELECTRON_BUNDLED_PLUGINS_RESOURCES_PATH
    launcher=${wrappedChatGPT}/bin/chatgpt
    "$launcher" --plugin-resources > first &
    firstPid=$!
    "$launcher" --plugin-resources > second
    wait "$firstPid"
    cmp first second
    resources=$(cat first)
    bundle="$resources/plugins/openai-bundled"
    original="${configuredChatGPT}/lib/chatgpt/resources"
    for entry in codex cua_node plugin-signatures .bundle-metadata; do
      test -L "$resources/$entry"
      test "$original/$entry" -ef "$resources/$entry"
    done
    "$resources/cua_node/bin/node_repl"
    "$resources/cua_node/bin/node"
    test -d "$resources/cua_node/lib/node_modules"
    test -f "$resources/plugin-signatures/openai-bundled/browser.json"
    manifest="$bundle/plugins/visualize/.codex-plugin/plugin.json"
    test -x "$bundle/runner"
    test ! -x "$manifest"
    test "$(stat -c %a "$resources")" = 700
    grep -Fx '{}' "$manifest"
    printf 'rewritten' > "$manifest"
    touch "$bundle/plugins/visualize/.codex-plugin/new"
    # A cache generated by the earlier launcher contains only the writable plugins.
    rm "$resources/codex" "$resources/cua_node" "$resources/plugin-signatures" "$resources/.bundle-metadata"
    test "$("$launcher" --plugin-resources)" = "$resources"
    test "$original/cua_node/bin/node_repl" -ef "$resources/cua_node/bin/node_repl"
    test "$original/codex" -ef "$resources/codex"
    grep -Fx rewritten "$manifest"
    test "$(CODEX_ELECTRON_BUNDLED_PLUGINS_RESOURCES_PATH=/explicit "$launcher" --plugin-resources)" = /explicit

    python3 ${./check-nixgl-wayland.py} \
      ${wrapped}/bin/fixture ${wrappedOffload}/bin/fixture ${wrappedChatGPT}/bin/chatgpt
    test ! -e "$desktop"

    ln -s ${builtins.storeDir}/00000000000000000000000000000000-chatgpt-old/share/applications/chatgpt.desktop "$desktop"
    source ./activate-chatgpt
    test ! -L "$desktop"

    cp ${wrappedChatGPT}/share/applications/chatgpt.desktop other.desktop
    sed 's/^Name=.*/Name=User-owned desktop entry/' other.desktop > "$desktop"
    source ./activate-chatgpt
    grep -Fx 'Name=User-owned desktop entry' "$desktop"
    rm "$desktop"
    ln -s "$PWD/other.desktop" "$desktop"
    source ./activate-chatgpt
    test "$(readlink "$desktop")" = "$PWD/other.desktop"

    ln -sfn ${wrappedChatGPT}/share/applications/chatgpt.desktop "$desktop"
    source ./activate-chatgpt
    test "$(readlink "$desktop")" = "${wrappedChatGPT}/share/applications/chatgpt.desktop"

    rm "$desktop" "$mimeapps"
    source ./activate-managed-chatgpt
    test ! -e "$mimeapps"
    printf '[Default Applications]\ntext/plain=example.desktop;\n' > external-mimeapps.list
    ln -s "$PWD/external-mimeapps.list" "$mimeapps"
    source ./activate-chatgpt
    test -L "$mimeapps"
    test "$(cat external-mimeapps.list)" = "$(printf '[Default Applications]\ntext/plain=example.desktop;')"

    elementDesktop='${wrappedElement}/share/applications/element-desktop.desktop'
    grep -Fx 'Exec=${wrappedElement}/bin/element-desktop %u' "$elementDesktop"
    diff -u <(grep -v '^Exec=' '${element}/share/applications/element-desktop.desktop') \
      <(grep -v '^Exec=' "$elementDesktop")
    grep -F nixGLCombinedWrapper '${wrappedElement}/bin/element-desktop'

    # A desktop launcher can see a different Element executable on its PATH.
    mkdir competing
    printf '#!${pkgs.runtimeShell}\nprintf "competing Element\\n" >"$ELEMENT_FIXTURE_URI_FILE"\n' > competing/element-desktop
    chmod +x competing/element-desktop
    export ELEMENT_FIXTURE_URI_FILE="$PWD/element-result.txt"
    elementUri='element://foundation-fixture?room=example%20room'
    PATH="$PWD/competing:$PATH" gio launch "$elementDesktop" "$elementUri"
    for attempt in {1..50}; do
      test ! -s "$ELEMENT_FIXTURE_URI_FILE" || break
      sleep 0.1
    done
    grep -Fx "$elementUri" "$ELEMENT_FIXTURE_URI_FILE"

    ghosttyDesktop='${wrappedGhostty}/share/applications/com.mitchellh.ghostty.desktop'
    grep -Fx 'DBusActivatable=false' "$ghosttyDesktop"
    grep -Fx 'Exec=${wrappedGhostty}/bin/ghostty %U' "$ghosttyDesktop"
    grep -F nixGLCombinedWrapper '${wrappedGhostty}/bin/ghostty'
    firefoxDesktop='${firefoxCompanion}/share/applications/firefox-nix.desktop'
    test ! -e '${firefoxCompanion}/share/applications/firefox.desktop'
    grep -Fx 'Name=Firefox Nix' "$firefoxDesktop"
    grep -Fx 'Exec=${firefoxCompanion}/bin/firefox-nix %U' "$firefoxDesktop"
    grep -Fx 'Exec=${firefoxCompanion}/bin/firefox-nix --private-window %U' "$firefoxDesktop"
    if grep -q '^MimeType=' "$firefoxDesktop"; then exit 1; fi
    '${firefoxCompanion}/bin/firefox-nix' --private-window 'https://example.org/' > firefox-args
    printf '%s\n' firefox-nix firefox-nix --name firefox-nix --private-window 'https://example.org/' | diff - firefox-args
    touch "$out"
  ''
