{
  stdenvNoCC,
  glib,
  gobject-introspection,
  gtk4,
  python3,
  wrapGAppsHook4,
}:
let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenvNoCC.mkDerivation {
  pname = "umbriel-file-drawer";
  version = "1";
  src = ./file-drawer;

  nativeBuildInputs = [
    gobject-introspection
    wrapGAppsHook4
  ];
  buildInputs = [ gtk4 ];

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin" "$out/share/umbriel-file-drawer"
    cp *.py "$out/share/umbriel-file-drawer/"
    cat > "$out/bin/umbriel-file-drawer" <<EOF
    #!${stdenvNoCC.shell}
    export GDK_BACKEND=wayland
    exec ${python}/bin/python3 -B "$out/share/umbriel-file-drawer/popup.py" ${glib.bin}/bin/gio
    EOF
    chmod +x "$out/bin/umbriel-file-drawer"
    runHook postInstall
  '';
}
