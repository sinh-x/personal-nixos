{
  # Snowfall Lib provides a customized `lib` instance with access to your flake's library
  # as well as the libraries available from your flake's inputs.
  lib,
  # An instance of `pkgs` with your overlays and packages applied is also available.
  pkgs,
  # You also have access to your flake's inputs.
  # All other arguments come from the module system.
  config,
  namespace,
  ...
}:
with lib;
let
  cfg = config.${namespace}.cli-apps.shell.fish;

  protectedDirs = [
    "~"
    "~/Documents"
    "~/git-repos"
    "~/Pictures"
    "~/Downloads"
    "~/.config"
    "~/.local"
    "~/.local/share"
    "/"
  ];
  protectedDirsStr = builtins.concatStringsSep " \\\n        " protectedDirs;
in
{
  options.${namespace}.cli-apps.shell.fish = {
    enable = mkEnableOption "Fish";
  };

  config = mkIf cfg.enable {
    programs.fish = {
      enable = true;
      loginShellInit = ''
        # ----- global sessions vars -----
      '';
      interactiveShellInit = ''
        # eval "/home/sinh/.conda/bin/conda" "shell.fish" "hook" $argv | source
        # auto_conda

        # ----- Bat (better cat) -----
        set -x BAT_THEME tokyonight_night

        # ----- sinh path -----
        fish_add_path $HOME/.config/sinh-x-scripts

        # ----- sinh-x plugin -----
        set sinh_git_folders (/usr/bin/env cat ~/.config/sinh-x-scripts/sinh_git_folders.txt | read -z)

        bind yy fish_clipboard_copy
        bind \cp fish_clipboard_paste

        alias cat "bat"

        function __zsafe_sessions
            command zellij list-sessions --short --no-formatting 2>/dev/null
        end

        complete -c za -f
        complete -c za -a '(__zsafe_sessions)'
        complete -c zsafe -f
        complete -c zsafe -a '(__zsafe_sessions)'

        function __herdr_sessions
            command herdr session list --json 2>/dev/null | jq -r '.sessions[].name' 2>/dev/null
        end

        function __herdr_agents
            command herdr agent list 2>/dev/null | jq -r '.result.agents[].agent' 2>/dev/null
        end

        complete -c ha -f
        complete -c ha -a '(__herdr_agents)'

        if command -q herdr
            source ${pkgs.herdr-fish-completions}/share/fish/vendor_completions.d/herdr.fish
            complete -c hr --wraps herdr
            complete -c herdr -n "__fish_herdr_using_subcommand session; and __fish_seen_subcommand_from attach" -f -a '(__herdr_sessions)'
        end

        # Auto-label herdr agent pane with CWD basename on startup
        __auto_label_herdr_pane

        fish_vi_key_bindings

        # Keep Alt+arrows available to Herdr; use Ctrl+arrows at the prompt.
        bind -M default ctrl-up history-token-search-backward
        bind -M default ctrl-down history-token-search-forward
        bind -M insert ctrl-up history-token-search-backward
        bind -M insert ctrl-down history-token-search-forward
      '';
      shellInitLast = ''
        source ~/.config/sinh-x-scripts/global_sessions_vars.fish
      '';
      shellAbbrs = {
        # ----- git abbr -----
        gs = "git status";
        ga = "git add";
        gc = "git commit";
        gcm = "git commit -m";
        gp = "git push";
        gpl = "git pull";
        gco = "git checkout";
        gb = "git branch";
        gba = "git branch -a";
        gbd = "git branch -d";
        gbm = "git branch -m";
        gl = "git log";
        gll = "git log --oneline";
        gd = "git diff";
        gds = "git diff --staged";
        gdc = "git diff --cached";
        gcl = "git clone";
        gcf = "git config --list";
        gsw = "git switch";
        lg = "lazygit";

        # ----- ls abbr -----
        lsg = "ls | grep";
        llg = "ls -l | grep";
        lag = "ls -la | grep";

        sshref = "rm ~/.ssh/known_hosts";

        # ----- general abbr -----
      };
      shellAliases = {
        # ----- general alias -----
        # Dev shells can put the non-Readline Bash ahead of the interactive build.
        bash = "${pkgs.bashInteractive}/bin/bash";
        vim = "nvim";
        ssha = "ssh-add";
        sshconfig = "nvim ~/.ssh/config";
        za = "zellij attach";
        zsafe = "zellij_attach_safe";
        hr = "herdr";
      };
      functions = {
        rm = {
          description = "rm wrapper with force-delete confirmation and protected directories";
          wraps = "rm";
          body = ''
            set -l protected \
                ${protectedDirsStr}

            set -l has_recursive false
            set -l has_force false
            set -l targets

            for arg in $argv
                switch $arg
                    case '-rf' '-fr' '-rfi' '-fri' '-fir' '-irf' '-ifr' '-rif'
                        set has_recursive true
                        set has_force true
                    case '-r' '--recursive' '-R'
                        set has_recursive true
                    case '-f' '--force'
                        set has_force true
                    case '-*'
                        # other flags, pass through
                    case '*'
                        set -a targets $arg
                end
            end

            if not $has_recursive; or not $has_force
                command rm $argv
                return $status
            end

            for target in $targets
                set -l resolved (realpath -- $target 2>/dev/null; or echo $target)
                for dir in $protected
                    set -l resolved_dir (realpath -- $dir 2>/dev/null; or echo $dir)
                    if test "$resolved" = "$resolved_dir"
                        set_color red
                        echo "BLOCKED: rm -rf on protected directory: $target ($resolved)"
                        set_color normal
                        return 1
                    end
                end
            end

            set_color yellow
            echo "rm -rf targets:"
            for target in $targets
                echo "  $target"
            end
            set_color normal

            read -l -P "Confirm permanent deletion? [y/N] " confirm
            switch $confirm
                case y Y yes Yes
                    command rm $argv
                    return $status
                case '*'
                    echo "Cancelled."
                    return 1
            end
          '';
        };
        check_conda = {
          body = ''
            if test -e .condaenv
                set env_name (cat .condaenv | string trim)

                if test -n "$env_name"
                    set current_env "$CONDA_DEFAULT_ENV"
                    if test -z "$current_env"
                        set current_env base
                    end

                    if not string match -q -- "$env_name" "$current_env"
                        echo "Activating Conda environment: $env_name"
                        conda activate "$env_name"
                    end
                end
            else
                if set -q CONDA_DEFAULT_ENV; and not string match -q -- "base" "$CONDA_DEFAULT_ENV"
                    echo "Deactivating Conda environment: $CONDA_DEFAULT_ENV"
                    conda deactivate
                end
            end
          '';
        };
        auto_conda = {
          # This tells fish to run this function when $PWD changes
          onVariable = "PWD";
          body = ''
            # Call the logic function
            check_conda
          '';
        };
        mullvad-on = {
          body = ''
            if test (hostname) != "Drgnfly"
              echo "mullvad-on: only available on Drgnfly"
              return 1
            end

            set -l nodes (tailscale exit-node list | grep -i mullvad)
            if test -z "$nodes"
              echo "No Mullvad exit nodes found"
              return 1
            end

            set -l first_node (echo $nodes | awk '{print $1}')
            set -l node_name (echo $nodes | awk '{print $2}')
            if not tailscale set --exit-node=$first_node --exit-node-allow-lan-access
              echo "Failed to connect to Mullvad exit node"
              return 1
            end
            echo "Connected to Mullvad exit node: $node_name ($first_node)"
          '';
        };
        mullvad-off = {
          body = ''
            if test (hostname) != "Drgnfly"
              echo "mullvad-off: only available on Drgnfly"
              return 1
            end

            if not tailscale set --exit-node=
              echo "Failed to disable exit node"
              return 1
            end
            echo "Exit node disabled, direct routing restored"
          '';
        };
        ha = {
          description = "Focus a herdr agent pane by label";
          body = ''
            if test (count $argv) -eq 0
                echo "Usage: ha <agent-label>"
                return 1
            end
            command herdr agent focus $argv[1]
          '';
        };
        __auto_label_herdr_pane = {
          description = "Auto-label herdr agent pane with CWD project name on startup";
          body = ''
            if not command -sq herdr
                return
            end
            set -l label (basename (pwd) 2>/dev/null)
            if test -z "$label"
                set label "unnamed"
            end
            set -l focused_id (command herdr agent list 2>/dev/null | jq -r '.result.agents[] | select(.focused == true) | .terminal_id' 2>/dev/null)
            if test -z "$focused_id"
                return
            end
            command herdr agent rename "$focused_id" "$label" 2>/dev/null
          '';
        };
        zellij_attach_safe = {
          description = "Attach to a Zellij session with EXITED/resurrection awareness";
          body = ''
            if test (count $argv) -eq 0
                command zellij attach
                return $status
            end

            set -l session $argv[1]
            set -l session_line

            command zellij list-sessions --no-formatting 2>/dev/null | while read -l line
                set -l listed_session (string split -m1 " " -- $line)[1]
                if test "$listed_session" = "$session"
                    set session_line $line
                    break
                end
            end

            if test -z "$session_line"
                set_color yellow
                echo "Zellij session '$session' was not found."
                echo "To create a new session intentionally, run: zellij attach --create $session"
                set_color normal
                return 1
            end

            if string match -q "*EXITED*" -- $session_line
                set_color yellow
                echo "Zellij session '$session' is EXITED; attach will resurrect cached state."
                echo "This does not reload default_layout, and may restore a blank/degraded serialized layout."
                echo "It will not force-run resurrected commands."
                set_color normal

                read -l -P "Choose: [a]ttach EXITED, [n]ew fresh session, or [c]ancel (default) " action
                switch $action
                    case a A attach ATTACH
                        command zellij attach $argv
                        return $status
                    case n N new NEW
                        set -l fresh_session "$session-fresh"
                        read -l -P "Fresh session name [$fresh_session]: " user_session
                        if test -n "$user_session"
                            set fresh_session $user_session
                        end
                        command zellij attach --create $fresh_session
                        return $status
                    case '*'
                        echo "Cancelled. No session was modified."
                        return 1
                end
            end

            command zellij attach $argv
          '';
        };
      };
      plugins = [
        {
          name = "sinh-x.fish";
          src = pkgs.fetchFromGitHub {
            owner = "sinh-x";
            repo = "sinh-x.fish";
            rev = "c5c129444aa1308ea64b8174fe83b53e8e9fe9f8";
            sha256 = "IYWufjnAPWCd/A5o4zCt4fxVHIAqrdeY+4Y/cCK6Ioc=";
          };
        }
        {
          name = "ggl";
          src = pkgs.fetchFromGitHub {
            owner = "sinh-x";
            repo = "ggl.fish";
            rev = "c7bbaa33a68ed2033a543598f22dd9b9443805d6";
            sha256 = "YnkX18J/1KDW5C0JpWIDmAQD3dfxJ68OmVttgI0v0iE=";
          };
        }
      ];
    };
  };
}
