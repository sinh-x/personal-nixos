# Based on Luciole's upstream nix/package.nix, using the repository's pinned nixpkgs.
{
  lib,
  stdenv,
  fetchFromGitHub,
  meson,
  ninja,
  pkg-config,
  python3,
  wayland-scanner,
  wayland,
  wayland-protocols,
  libglvnd,
  libxkbcommon,
  freetype,
  fontconfig,
  cairo,
  glib,
  glib-networking,
  gsettings-desktop-schemas,
  dconf,
  gvfs,
  curl,
  libxml2,
  pango,
  harfbuzz,
  libpng,
  libarchive,
  xz,
  acl,
  libwebp,
  librsvg,
  gdk-pixbuf,
  libglycin,
  glycin-loaders,
  stb,
  ffmpeg,
  ffmpegthumbnailer,
  bat,
  bubblewrap,
  poppler-utils,
  _7zz,
  nlohmann_json,
  tomlplusplus,
  autoAddDriverRunpath,
  makeWrapper,
  adwaita-icon-theme,
  shared-mime-info,
  xdg-terminal-exec,
}:
let
  rev = "cee9d89f85be28be2a7439f300edaccf13da9454";
  # Keep the upstream sandboxed image loaders local to Luciole and its librsvg.
  pixbufWithGlycin = gdk-pixbuf.overrideAttrs (previous: {
    buildInputs = (previous.buildInputs or [ ]) ++ [ libglycin ];
    mesonFlags =
      builtins.filter (
        flag:
        !(lib.any (name: lib.hasPrefix "-D${name}=" flag) [
          "glycin"
          "builtin_loaders"
          "png"
          "jpeg"
          "gif"
          "tiff"
          "others"
          "legacy_xpm"
        ])
      ) previous.mesonFlags
      ++ [
        "-Dglycin=enabled"
        "-Dbuiltin_loaders=glycin"
        "-Dpng=disabled"
        "-Djpeg=disabled"
        "-Dgif=disabled"
        "-Dtiff=disabled"
        "-Dothers=disabled"
        "-Dlegacy_xpm=disabled"
      ];
    # GdkPixbuf decodes a PNG while compiling its test resources.
    preBuild = (previous.preBuild or "") + ''
      export XDG_DATA_DIRS="${glycin-loaders}/share:${shared-mime-info}/share:''${XDG_DATA_DIRS:-}"
    '';
  });
in
stdenv.mkDerivation {
  pname = "luciole";
  version = "1.1.0";

  src = fetchFromGitHub {
    owner = "noctalia-dev";
    repo = "luciole";
    inherit rev;
    hash = "sha256-xAcx7kw0XKDF33/76PbunuN19CEMWNm08Wsde/cvU48=";
  };

  nativeBuildInputs = [
    meson
    ninja
    pkg-config
    python3
    wayland-scanner
    autoAddDriverRunpath
    makeWrapper
  ];

  buildInputs = [
    wayland
    wayland-protocols
    libglvnd
    libxkbcommon
    freetype
    fontconfig
    cairo
    glib
    curl
    libxml2
    pango
    harfbuzz
    libpng
    libarchive
    xz
    acl
    libwebp
    pixbufWithGlycin
    (librsvg.override { gdk-pixbuf = pixbufWithGlycin; })
    stb
    nlohmann_json
    tomlplusplus
  ];

  # GNU LTO archives need the compiler's plugin-aware tools.
  preConfigure = lib.optionalString stdenv.cc.isGNU ''
    export AR="${stdenv.cc.cc}/bin/gcc-ar"
    export RANLIB="${stdenv.cc.cc}/bin/gcc-ranlib"
  '';

  mesonBuildType = "release";
  mesonFlags = [
    "-Dtests=disabled" # Match upstream's release derivation; test the installed CLI below.
    (lib.mesonOption "build_revision" (builtins.substring 0 12 rev))
  ];

  postFixup = ''
    wrapProgram "$out/bin/luciole" \
      --suffix PATH : ${
        lib.makeBinPath [
          xdg-terminal-exec
          ffmpeg
          ffmpegthumbnailer
          bat
          bubblewrap
          poppler-utils
          _7zz
        ]
      } \
      --suffix GIO_EXTRA_MODULES : ${
        lib.makeSearchPath "lib/gio/modules" [
          gvfs
          glib-networking
          dconf.lib
        ]
      } \
      --suffix XDG_DATA_DIRS : ${glib.getSchemaDataDirPath gsettings-desktop-schemas}:${
        lib.makeSearchPath "share" [
          adwaita-icon-theme
          shared-mime-info
          glycin-loaders
        ]
      }
  '';

  doInstallCheck = stdenv.buildPlatform.canExecute stdenv.hostPlatform;
  installCheckPhase = ''
    runHook preInstallCheck
    test -f "$out/share/applications/dev.noctalia.luciole.desktop"
    python3 ../tests/cli_test.py "$out/bin/luciole" "$version"
    runHook postInstallCheck
  '';

  meta = {
    description = "Native Wayland file manager";
    homepage = "https://noctalia.dev/luciole";
    license = lib.licenses.mit;
    mainProgram = "luciole";
    platforms = [
      "x86_64-linux"
      "aarch64-linux"
    ];
  };
}
