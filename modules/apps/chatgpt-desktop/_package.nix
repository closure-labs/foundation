{package}:
package.overrideAttrs (old: {
  postInstall = (old.postInstall or "") + ''
    # Home Manager installs the nixGL-wrapped desktop entry and registers its URI.
    substituteInPlace "$out/lib/chatgpt/codex-launcher" \
      --replace-fail 'data_home="''${XDG_DATA_HOME:-''${HOME:+$HOME/.local/share}}"' 'data_home=""' \
      --replace-fail 'exec "$chatgpt" "$@"' '. ${../../home/desktop-session/_detect.sh}
    . ${./_launch.sh}'
  '';
})
