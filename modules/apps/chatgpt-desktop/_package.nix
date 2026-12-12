{package}:
package.overrideAttrs (old: {
  # The upstream fetcher pins the versioned Debian filename and hash, but downloads /latest/.
  src = old.src.overrideAttrs (source: {
    urls = [ "https://persistent.oaistatic.com/codex-app-prod/linux/deb/pool/main/c/chatgpt/${source.name}" ];
  });

  postInstall = (old.postInstall or "") + ''
    # Home Manager installs the nixGL-wrapped desktop entry and registers its URI.
    substituteInPlace "$out/lib/chatgpt/codex-launcher" \
      --replace-fail 'data_home="''${XDG_DATA_HOME:-''${HOME:+$HOME/.local/share}}"' 'data_home=""' \
      --replace-fail 'exec "$chatgpt" "$@"' '. ${../../home/desktop-session/_detect.sh}
    . ${./_launch.sh}'
  '';
})
