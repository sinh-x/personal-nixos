{
  lib,
  stdenvNoCC,
  fetchurl,
  autoPatchelfHook,
  makeWrapper,
}:
stdenvNoCC.mkDerivation rec {
  pname = "antigravity-cli";
  version = "1.6.0";

  src = fetchurl {
    url = "https://github.com/google-antigravity/antigravity-cli/releases/download/${version}/agy_cli_linux_x64.tar.gz";
    hash = "sha256-+of5ctKExpzC2tLtPwgMej7yKTq0l5isbzOKzX24tMY=";
  };

  nativeBuildInputs = [
    autoPatchelfHook
    makeWrapper
  ];

  # The upstream archive contains a single executable at its root.
  sourceRoot = ".";
  dontBuild = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 antigravity "$out/bin/agy"
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram "$out/bin/agy" --set AGY_CLI_DISABLE_AUTO_UPDATE 1
  '';

  meta = {
    description = "Google Antigravity command-line coding assistant";
    homepage = "https://github.com/google-antigravity/antigravity-cli";
    changelog = "https://github.com/google-antigravity/antigravity-cli/releases/tag/${version}";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    mainProgram = "agy";
    platforms = [ "x86_64-linux" ];
  };
}
