{
  lib,
  fetchurl,
  stdenvNoCC,
}:
let
  version = "0.178.0";
  target = "x86_64-unknown-linux-musl";
in
stdenvNoCC.mkDerivation {
  pname = "codex-bin";
  inherit version;

  src = fetchurl {
    url = "https://github.com/openai/codex/releases/download/rust-v${version}/codex-package-${target}.tar.gz";
    hash = "sha256-STYm1hi6SGyTItJz9HXSirVdRTAcSCfxSLcCo5N3qE0=";
  };

  # The upstream archive has no top-level directory.
  sourceRoot = "codex";
  unpackPhase = ''
    runHook preUnpack
    mkdir "$sourceRoot"
    tar -xzf "$src" -C "$sourceRoot"
    runHook postUnpack
  '';

  dontConfigure = true;
  dontBuild = true;
  # Keep the bundle layout and binary contents for upstream's integrity checks.
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    test -f codex-package.json
    test -x bin/codex
    mkdir -p "$out"
    cp -a . "$out"
    runHook postInstall
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    export HOME="$NIX_BUILD_TOP/codex-check-home"
    export CODEX_HOME="$HOME/.codex"
    export TMPDIR="$NIX_BUILD_TOP/codex-check-tmp"
    mkdir -p "$CODEX_HOME" "$TMPDIR"
    actual=$("$out/bin/codex" --version)
    printf '%s\n' "$actual"
    test "$actual" = "codex-cli $version"
    runHook postInstallCheck
  '';

  meta = {
    description = "Official OpenAI Codex CLI release bundle";
    homepage = "https://github.com/openai/codex";
    changelog = "https://github.com/openai/codex/releases/tag/rust-v${version}";
    license = lib.licenses.asl20;
    mainProgram = "codex";
    platforms = [ "x86_64-linux" ];
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
  };
}
