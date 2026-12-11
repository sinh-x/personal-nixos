{
  lib,
  stdenv,
  fetchurl,
  dpkg,
  autoPatchelfHook,
  makeWrapper,
  addDriverRunpath,
  asar,
  alsa-lib,
  at-spi2-core,
  atk,
  bash,
  cairo,
  cups,
  dbus,
  expat,
  glib,
  gtk3,
  libayatana-appindicator,
  libcap_ng,
  libgbm,
  libGL,
  libnotify,
  libpulseaudio,
  libseccomp,
  libsecret,
  libuuid,
  libx11,
  libxcb,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxkbcommon,
  libxrandr,
  libxtst,
  nspr,
  nss,
  pango,
  pipewire,
  procps,
  systemd,
  wayland,
  xdg-utils,
}:
let
  version = "18.57950.2";

  # NixOS has no FHS paths for these helpers. This follows the approach in
  # https://github.com/aaddrick/claude-desktop-debian/blob/423f63c39d7df61aafad33d84bc0b3d23b2c3c0d/nix/claude-desktop.nix
  # without using a community-built app binary.
  helpers = {
    "/bin/bash" = "${bash}/bin/bash";
    "/bin/ps" = "${procps}/bin/ps";
    "/usr/bin/busctl" = "${systemd}/bin/busctl";
    "/usr/bin/pgrep" = "${procps}/bin/pgrep";
    "/usr/bin/secret-tool" = "${libsecret}/bin/secret-tool";
  };
in
stdenv.mkDerivation {
  pname = "claude-desktop";
  inherit version;

  src = fetchurl {
    url = "https://downloads.claude.ai/claude-desktop/apt/stable/pool/main/c/claude-desktop/claude-desktop_${version}_amd64.deb";
    # SHA-256 from Anthropic's signed APT package index.
    hash = "sha256-3kJgefRGIEh9FZs2jTEp69a9iNl1bvnc60EEiW27uPQ=";
  };

  nativeBuildInputs = [
    asar
    autoPatchelfHook
    dpkg
    makeWrapper
  ];

  buildInputs = [
    alsa-lib
    at-spi2-core
    atk
    cairo
    cups
    dbus
    expat
    glib
    gtk3
    libcap_ng
    libgbm
    libseccomp
    libx11
    libxcb
    libxcomposite
    libxdamage
    libxext
    libxfixes
    libxkbcommon
    libxrandr
    nspr
    nss
    pango
    pipewire
    stdenv.cc.cc.lib
    systemd
  ];

  # Loaded dynamically by Electron rather than listed in the ELF dependencies.
  runtimeDependencies = map lib.getLib [
    libayatana-appindicator
    libnotify
    libpulseaudio
    libsecret
    libuuid
    libxtst
    pipewire
    wayland
  ];

  # Bundled ANGLE also needs the OpenGL dispatcher and host graphics drivers.
  appendRunpaths = [
    "${lib.getLib libGL}/lib"
    "${addDriverRunpath.driverLink}/lib"
  ];

  unpackPhase = ''
    runHook preUnpack
    # Extract payload only; never run Debian maintainer scripts or retain SUID.
    dpkg-deb --fsys-tarfile "$src" | tar -x --no-same-owner --no-same-permissions
    runHook postUnpack
  '';

  dontConfigure = true;
  dontBuild = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/lib" "$out/share"
    cp -a usr/lib/claude-desktop "$out/lib/"
    cp -a usr/share/{applications,icons} "$out/share/"

    # Keep Electron next to its resources and use Chromium's user-namespace
    # sandbox. Do not add --no-sandbox or change host security settings.
    chmod 0755 "$out/lib/claude-desktop/chrome-sandbox"
    makeWrapper "$out/lib/claude-desktop/claude-desktop" "$out/bin/claude-desktop" \
      --prefix PATH : ${lib.makeBinPath [ xdg-utils ]} \
      --prefix VK_ADD_DRIVER_FILES : "${addDriverRunpath.driverLink}/share/vulkan/icd.d"
    substituteInPlace "$out/share/applications/com.anthropic.Claude.desktop" \
      --replace-fail 'Exec=claude-desktop' "Exec=$out/bin/claude-desktop"
    runHook postInstall
  '';

  postInstall = ''
    resources="$out/lib/claude-desktop/resources"
    work=$(mktemp -d)
    asar extract "$resources/app.asar" "$work/app"
    pushd "$work/app"
    ${lib.concatStringsSep "\n" (
      lib.mapAttrsToList (fhs: store: ''
        if ! matches=$(grep -rlF --include='*.js' '"${fhs}"' .); then
          echo 'Claude Desktop helper path changed: ${fhs}' >&2
          exit 1
        fi
        while IFS= read -r file; do
          substituteInPlace "$file" --replace-fail '"${fhs}"' '"${store}"'
          rm -f "compile-cache/$(basename "$file")".*.jsc
        done <<< "$matches"
      '') helpers
    )}
    popd

    # Retain the original unpack layout and metadata of the native sidecars.
    find "$resources/app.asar.unpacked" -type f -printf '%P\n' | sort > "$work/unpacked"
    glob="{$(sed "s|^|$work/app/|" "$work/unpacked" | paste -sd,)}"
    asar pack "$work/app" "$work/app.asar" --unpack "$glob"
    asar list --is-pack "$work/app.asar" \
      | sed -n 's|^unpack *: /||p' | sort | diff "$work/unpacked" -
    diff -r "$resources/app.asar.unpacked" "$work/app.asar.unpacked"
    mv "$work/app.asar" "$resources/app.asar"
  '';

  preFixup = ''
    addAutoPatchelfSearchPath "$out/lib/claude-desktop"
  '';

  meta = {
    description = "Anthropic Claude Desktop for Linux (official beta binary)";
    homepage = "https://code.claude.com/docs/en/desktop-linux";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    mainProgram = "claude-desktop";
    platforms = [ "x86_64-linux" ];
  };
}
