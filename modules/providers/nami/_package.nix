# The same upstream CLI runs both sides of the daemon protocol.
{ stdenvNoCC, fetchurl }:
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "nami";
  version = "0.50.0";
  src = fetchurl {
    url = "https://namios.dev/releases/${finalAttrs.version}/nami-${finalAttrs.version}-x86_64-linux.tar.gz";
    hash = "sha256-fIHzfTYNayXw4vAQ1P87TK5HKV5f7rP22W8jfPjSJB0=";
  };
  # The binary has embedded bundle runtimes. Never strip or patch it.
  dontFixup = true;
  installPhase = ''
    install -Dm755 nami "$out/bin/nami"
  '';
  meta = {
    mainProgram = "nami";
    homepage = "https://namios.dev";
    platforms = [ "x86_64-linux" ];
  };
})
