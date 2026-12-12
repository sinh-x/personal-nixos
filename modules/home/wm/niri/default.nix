{
  lib,
  config,
  pkgs,
  namespace,
  osConfig ? null,
  ...
}:
with lib;
let
  cfg = config.${namespace}.wm.niri;
in
{
  options.${namespace}.wm.niri = {
    enable = mkEnableOption "Niri config using hm";

    isolateShellServices = mkOption {
      type = types.bool;
      default = false;
      description = "Own Niri shell daemons with Niri-only user units for the multi-session trial.";
    };

    screenshotWatcherTarget = mkOption {
      type = types.str;
      default = "graphical-session.target";
      description = "Session target owning the legacy image-and-path screenshot watcher.";
    };

    monitors = {
      primary = mkOption {
        type = types.nullOr types.str;
        default = null;
        description = "Primary monitor name (e.g., eDP-1). Auto-detected if null.";
        example = "eDP-1";
      };
    };

    extraWorkspaces = mkOption {
      type = types.lines;
      default = "";
      description = "Additional workspace definitions in KDL format. May use @PRIMARY_OUTPUT@ placeholder.";
    };

    extraWindowRules = mkOption {
      type = types.lines;
      default = "";
      description = "Additional window rules in KDL format.";
    };

    extraKeybinds = mkOption {
      type = types.lines;
      default = "";
      description = "Additional keybinds in KDL format (inserted inside binds block).";
    };

    startupScript = mkOption {
      type = types.nullOr types.lines;
      default = null;
      description = "Custom startup_apps script content. If null, the default script is used.";
    };
  };

  config = mkIf cfg.enable {
    home =
      let
        primaryOutput = if cfg.monitors.primary != null then cfg.monitors.primary else "eDP-1";
        configTemplate = builtins.readFile ./niri_config/config.kdl;
        fileManager = osConfig.modules.wm.niri.fileManager or pkgs.thunar;
        spawnAtStartupApps = ''spawn-at-startup "bash" "-c" "~/.config/niri/scripts/startup_apps"'';
        # Two-pass substitution: first insert user content (which may contain @PRIMARY_OUTPUT@),
        # then resolve @PRIMARY_OUTPUT@ in the combined result
        withUserContent =
          builtins.replaceStrings
            [
              "@WORKSPACE_EXTRA@"
              "@WINDOW_RULES_EXTRA@"
              "@KEYBINDS_EXTRA@"
              "@SPAWN_AT_STARTUP_APPS@"
              "@FILE_MANAGER@"
            ]
            [
              cfg.extraWorkspaces
              cfg.extraWindowRules
              cfg.extraKeybinds
              spawnAtStartupApps
              (lib.getExe fileManager)
            ]
            configTemplate;
        resolvedConfig = builtins.replaceStrings [ "@PRIMARY_OUTPUT@" ] [ primaryOutput ] withUserContent;
        managedStartup = [
          ''spawn-at-startup "bash" "-c" "~/.config/niri/scripts/statusbar"''
          ''spawn-at-startup "mako"''
          ''spawn-at-startup "awww-daemon"''
          ''spawn-at-startup "bash" "-c" "sleep 1 && ~/.config/niri/scripts/wallpaper --default"''
          ''spawn-at-startup "wl-paste" "--type" "text" "--watch" "cliphist" "store"''
          ''spawn-at-startup "wl-paste" "--type" "image" "--watch" "cliphist" "store"''
          ''spawn-at-startup "fcitx5"''
        ];
        configText =
          if cfg.isolateShellServices then
            builtins.replaceStrings managedStartup (map (_: "") managedStartup) resolvedConfig
          else
            resolvedConfig;
        workspaceMonitorsScript = builtins.replaceStrings [ "@PRIMARY_OUTPUT@" ] [ primaryOutput ] (
          builtins.readFile ./niri_config/scripts/workspace_monitors
        );
      in
      {
        packages = with pkgs; [
          jq
          socat
          inotify-tools # For screenshot watcher
          wl-clipboard # For clipboard operations
          libnotify # For notifications
          hyprpicker # Color picker for Wayland
          rofi # App launcher used by rofi_launcher and other scripts
        ];

        file = {
          ".config/niri/config.kdl".text = configText;
          ".config/niri/scripts" = {
            source =
              if cfg.isolateShellServices then
                lib.cleanSourceWith {
                  src = ./niri_config/scripts;
                  # Recursive files otherwise shadow the explicit rendered ones.
                  filter =
                    path: _type:
                    let
                      name = baseNameOf path;
                    in
                    name != "workspace_monitors" && !(cfg.startupScript != null && name == "startup_apps");
                }
              else
                ./niri_config/scripts;
            recursive = true;
          };
          ".config/niri/scripts/workspace_monitors" = {
            text = workspaceMonitorsScript;
            executable = true;
          };
          ".config/mako" = {
            source = ./niri_config/mako;
            recursive = true;
          };
          ".config/niri/rofi" = {
            source = ./niri_config/rofi;
            recursive = true;
          };
          ".config/niri/theme" = {
            source = ./niri_config/theme;
            recursive = true;
          };
          ".config/niri/wallpapers" = {
            source = ./niri_config/wallpapers;
            recursive = true;
          };
          ".config/waybar" = {
            source = ./niri_config/waybar;
            recursive = true;
          };
        }
        // (lib.optionalAttrs (cfg.startupScript != null) {
          ".config/niri/scripts/startup_apps" = {
            text = cfg.startupScript;
            executable = true;
          };
        });
      };

    # Dedicated session units own Fcitx5; do not also use its XDG autostart.
    # Existing operator file conflicts are left to Home Manager/operator handling.
    xdg.configFile."autostart/org.fcitx.Fcitx5.desktop" = mkIf cfg.isolateShellServices {
      text = ''
        [Desktop Entry]
        Type=Application
        Name=Fcitx5 (session service owned)
        Hidden=true
      '';
    };

    # Screenshot watcher service - copies both image + path to clipboard
    systemd.user.services = {
      screenshot-watcher = {
        Unit = {
          Description = "Watch for new screenshots and copy to clipboard";
          After = [ cfg.screenshotWatcherTarget ];
          PartOf = [ cfg.screenshotWatcherTarget ];
        };
        Service = {
          Type = "simple";
          ExecStart = "${pkgs.writeShellScript "screenshot-watcher" ''
            WATCH_DIR="$HOME/Pictures/Screenshots"
            ICON_DIR="$HOME/.config/mako/icons"

            mkdir -p "$WATCH_DIR"

            ${pkgs.inotify-tools}/bin/inotifywait -m -e close_write --format '%w%f' "$WATCH_DIR" | while read -r filepath; do
              [[ "$filepath" != *.png ]] && continue
              sleep 0.2
              [[ ! -s "$filepath" ]] && continue

              # Copy path to clipboard (clipboard manager saves this)
              echo -n "$filepath" | ${pkgs.wl-clipboard}/bin/wl-copy
              sleep 0.1
              # Copy image to clipboard (becomes active item)
              ${pkgs.wl-clipboard}/bin/wl-copy < "$filepath"

              ${pkgs.libnotify}/bin/notify-send -h string:x-canonical-private-synchronous:screenshot \
                -u low -i "''${ICON_DIR}/picture.png" \
                "Screenshot Saved" \
                "Clipboard: image + path"
            done
          ''}";
          Restart = "on-failure";
          RestartSec = 5;
        };
        Install = {
          WantedBy = [ cfg.screenshotWatcherTarget ];
        };
      };
    }
    // lib.optionalAttrs cfg.isolateShellServices (
      import ./session-services.nix {
        inherit pkgs;
        inherit (config.home) homeDirectory;
        inputMethodPackage = if osConfig == null then pkgs.fcitx5 else osConfig.i18n.inputMethod.package;
      }
    );
  };
}
