# Drgnfly home config - Emberroot clone with impermanence
# This will be installed on the new 2TB SSD
{
  inputs,
  lib,
  pkgs,
  ...
}:
let
  lmtMail = inputs.learning-management-tools.packages.${pkgs.stdenv.hostPlatform.system}.lmt-mail;

  # Moneydance 2024.4 ships with Java 21; avoid the failing Java 25/JavaFX build.
  moneydance = pkgs.moneydance.override {
    openjdk25 = pkgs.openjdk21;
  };

  # Keep Drgnfly's Pi current without moving the shared nixpkgs pin.
  # Pins from nixpkgs d180e7aa755dc4d8dd2fdaea35b5d4894feb09b8.
  piCodingAgent =
    let
      version = "1.11.0";
      npmDepsHash = "sha256-ehyKZrAkc15DEhNZhLSx3PkvmBmXBFTxPlAeWEX9iX8=";
      src = pkgs.fetchFromGitHub {
        owner = "earendil-works";
        repo = "pi";
        tag = "v${version}";
        hash = "sha256-mpYCgSricM4sIPjjlb88CszuQAwZXpFoWERLAKnA3MI=";
      };
    in
    pkgs.pi-coding-agent.overrideAttrs {
      inherit version src npmDepsHash;
      npmDeps = pkgs.fetchNpmDeps {
        inherit src;
        name = "pi-coding-agent-${version}-npm-deps";
        hash = npmDepsHash;
      };
      modelData = pkgs.fetchurl {
        url = "https://registry.npmjs.org/@earendil-works/pi-ai/-/pi-ai-${version}.tgz";
        hash = "sha256-sczS9723h+2NfuclXnNUppH5oKYQit28ZjfvdRRT7gE=";
      };
    };
in
{
  imports = [
    ./global
    ./niri-extras.nix
    ./pa-hooks
  ];

  home = {
    packages = with pkgs; [
      anydesk
      brightnessctl
      aegisub
      nixos-anywhere
      acpilight
      sct # for setting color temperature
      sound-theme-freedesktop # notification sounds
      mermaid-cli # mmdc - diagram generation from text
      # openai-whisper # Speech-to-text temporarily deferred during the upgrade.
      pa-platform # PA platform with bundled Pi vimmode
      obsidian
      learning-management-tools # lmt-ideas, lmt-organize-knowledge, lmt-setup-obsidian
      lmtMail # gmail-download, lmt-mail
      moneydance
      lgtm
      andafin-jira-mcp
      bitbucket-cli-avivsinai # bkt - Bitbucket Cloud and Data Center CLI
      antigravity-cli
      neon-cli # Official Neon CLI, pinned independently of the WebDAV library
      personal-google-mcp
      piCodingAgent
      claude-desktop
    ];

    sessionVariables = {
      EDITOR = "nvim";
      BROWSER = "zen-twilight";
      LEFT_MONITOR = "eDP-1";
    };

    sessionPath = [
      "$HOME/.cargo/bin"
    ];
  };

  # Manual webcam preview and recording; no automatic capture or startup.
  programs.obs-studio.enable = true;

  xdg.desktopEntries.moneydance = {
    name = "Moneydance";
    exec = "${moneydance}/bin/moneydance";
    terminal = false;
    type = "Application";
    categories = [
      "Office"
      "Finance"
    ];
  };

  xdg.mimeApps = {
    enable = true;
    defaultApplications = {
      "x-scheme-handler/claude" = "com.anthropic.Claude.desktop";
      "inode/directory" = "dev.noctalia.luciole.desktop";

      # Browser - Zen Twilight
      "x-scheme-handler/http" = "zen-twilight.desktop";
      "x-scheme-handler/https" = "zen-twilight.desktop";
      "x-scheme-handler/chrome" = "zen-twilight.desktop";
      "text/html" = "zen-twilight.desktop";
      "application/xhtml+xml" = "zen-twilight.desktop";
      "application/x-extension-htm" = "zen-twilight.desktop";
      "application/x-extension-html" = "zen-twilight.desktop";
      "application/x-extension-shtml" = "zen-twilight.desktop";
      "application/x-extension-xhtml" = "zen-twilight.desktop";
      "application/x-extension-xht" = "zen-twilight.desktop";
    };
  };

  sinh-x = {
    apps = {
      sinh-x = {
        enable = true;
        zeroclaw.enable = false;
      };
      web = {
        browser = {
          chrome = true;
          edge = true;
        };
        vivaldi.enable = true;
        zen-browser.enable = true;
      };
      utilities.enable = true;
      themes.enable = true;
      input-cfg.enable = true;
    };

    office.enable = true;

    multimedia = {
      mpd.enable = true;
      utilities.enable = true;
      tools = {
        kdenlive.enable = true;
      };
    };

    cli-apps = {
      utilities.enable = true;
      terminal = {
        ghostty.enable = true;
        kitty.enable = true;
        warp.enable = true;
      };
      shell.fish.enable = true;
      shell.zsh.enable = false;
      starship.enable = true;
      multiplexers.zellij.enable = false;
      multiplexers.herdr.enable = true;
      editor.neovim.enable = true;
      backup.enable = true;
      gmail-downloader = {
        enable = true;
        executable = "${lmtMail}/bin/gmail-download";
      };
      nix.enable = true;
      tools = {
        asciinema.enable = true;
        below.enable = true;
        gurk.enable = false;
      };
    };

    coding = {
      editor.vscode.enable = false;
      docker.enable = true;
      codex = {
        enable = true;
        package = pkgs.codex-bin;
      };
      claudecode.enable = true;
      opencode.enable = true;
      droid.enable = true;
      super-productivity.enable = false;
      devbox.enable = true;
      flutter.enable = true;
    };

    social-apps = {
      discord = true;
      element = true;
      messenger = false;
      slack = false;
      viber = true;
      zoom = true;
      telegram = true;
      signal = true;
      zca-listener = true;
    };

    security = {
      bitwarden.enable = true;
      sops.enable = true;
    };

    wm = {
      bspwm = {
        enable = false;
        monitors = {
          primary = "eDP-1";
          externalPosition = "left"; # External monitor to the left of primary
          externalMaxResolution = 4000;
        };
        workspaces.distribution = "split"; # 1-5,11-15 left; 6-10,16-20 right
      };
      hyprland.enable = false;
      umbriel.enable = true;
      niri = {
        enable = true;
        monitors.primary = "eDP-1";
        extraWindowRules = lib.mkAfter ''
          // NX-061: observed auxiliary titles only; main/home remain tiled.
          window-rule {
              match app-id="^zoom$" title="^meeting bottombar popup$"
              match app-id="^zoom$" title="^Toolbar Menu$"
              // The Drgnfly bridge marks only the verified utility signature.
              // Plain "Zoom Workplace" also occurs during main-meeting startup.
              match app-id="^zoom[.]utility$" title="^Zoom Workplace$"
              open-floating true
          }
        '';
      };
    };

    personal-scripts.enable = true;

    # Note: Full home persistence is handled by NixOS module (modules.impermanence.users)
    # To switch to selective persistence later, enable this and configure specific paths:
    # impermanence.enable = true;
  };
}
