# Drgnfly keyboard shortcuts: Umbriel, Herdr, and Fish

[Umbriel desktop](#umbriel-desktop) · [Herdr panes and tabs](#herdr-panes-and-tabs) · [Fish command line](#fish-command-line)

This reference describes the **repository configuration** for Drgnfly, not necessarily the generation your session has loaded. It covers the configured Umbriel chords and Herdr overrides, plus Fish’s local shortcuts and common defaults. Use the live lookup below for version-specific defaults and plugins.

| What you want to control | Which layer | Show the active keys |
| --- | --- | --- |
| Desktop windows, monitors, or desktop workspaces | Umbriel | `Super+/` |
| Panes, tabs, agents, or workspaces inside the terminal | Herdr | `Ctrl+B` then `?` |
| The text or history at a Fish prompt | Fish | `bind`, or `bind -M insert` / `bind -M default` / `bind -M visual` |

Umbriel’s global keys can intercept a chord before the terminal sees it; the terminal emulator can also consume chords before Herdr or Fish. In Herdr, **Prefix** means press `Ctrl+B`, release it, then press the next key. A chord such as `Alt+Left` is pressed together, with no prefix. `Super` is the Windows/logo key.

## Umbriel desktop

Source: [Umbriel bindings](../modules/home/wm/umbriel/bindings.nix), [desktop settings](../modules/home/wm/umbriel/settings.nix), and the [Umbriel guide](umbriel-trial.md#translation-and-ipc-contracts). These are for the Umbriel session, not Niri.

### Launchers and pickers

| Keys | Action |
| --- | --- |
| `Super+Return`, `Super+T` | Open a terminal (`Return` is Enter) |
| `Alt+F1` | Noctalia app launcher |
| `Alt+F2` | Rofi command runner |
| `Super+O` | Toggle workspace overview |
| `Super+N`, `Super+B` | Network menu, Bluetooth menu |
| `Super+E`, `Super+Shift+E` | Open Luciole, open the [file drawer](umbriel-file-drawer.md#use-the-drawer) |
| `Super+Shift+W` | Launch the browser |
| `Ctrl+Alt+W` | Pick an existing window |
| `Ctrl+Alt+T`, `Ctrl+Alt+B` | Pick an existing Ghostty window, pick an existing browser window |
| `Super+Ctrl+W` | Noctalia wallpaper panel |
| `Super+M` | MPD music menu |
| `Super+R` | Administrative Rofi launcher |
| `Super+/` | Toggle Umbriel’s shortcut cheat sheet |

In the file drawer: type to search; use `Up` / `Down` to select, `Enter` to open, `Ctrl+P` to pin or unpin, and `Esc` to close.

### Windows and columns

| Keys | Action |
| --- | --- |
| `Super+Left`, `Super+Right`, `Super+Up`, `Super+Down` | Focus a window in that direction |
| `Super+H`, `Super+L`, `Super+K`, `Super+J` | Same: left, right, up, down |
| `Super+Shift+Left`, `Super+Shift+Right`, `Super+Shift+H`, `Super+Shift+L` | Move the column left or right |
| `Super+Shift+Up`, `Super+Shift+Down`, `Super+Shift+K`, `Super+Shift+J` | Move the window up or down |
| `Super+Ctrl+Left`, `Super+Ctrl+Right`, `Super+Ctrl+H`, `Super+Ctrl+L` | Decrease or increase the primary size |
| `Super+-`, `Super+=` | Also decrease or increase the primary size |
| `Super+Ctrl+Up`, `Super+Ctrl+Down`, `Super+Ctrl+K`, `Super+Ctrl+J` | Decrease or increase the secondary size |
| `Super+W` | Cycle through the preset primary sizes |
| `Super+[` | Pull a window in from the right |
| `Super+]` | Expel the current column’s bottom window to the right |
| `Super+Ctrl+[`, `Super+Ctrl+]` | Consume or expel a window to the left or right |
| `Super+Tab`, `Super+Shift+Tab` | Focus the next or previous tiled window in workspace order |
| `Super+C` | Close the focused window |
| `Super+F`, `Super+Shift+F` | Toggle maximize, toggle fullscreen |
| `Super+Space`, `Super+Shift+Space` | Toggle floating, switch focus between tiled and floating windows |

### Workspaces and monitors

| Keys | Action |
| --- | --- |
| `Super+1–5` | Switch directly to the corresponding main workspace |
| `Super+6–8` | Follow an existing external workspace on either screen, even when empty. Missing or ambiguous targets do nothing. |
| `Super+Ctrl+Home` | With only the laptop display enabled and stable, permanently move the contents of each external workspace to its matching main workspace. Reconnecting leaves moved windows there. |
| `Super+Shift+1–8` | Move the focused column to a named workspace |
| `Ctrl+Alt+Up`, `Ctrl+Alt+Down` | Previous or next workspace |
| `Ctrl+Alt+Shift+Up`, `Ctrl+Alt+Shift+Down` | Move the column to the previous or next workspace |
| `Super+WheelUp`, `Super+WheelDown` | Previous or next workspace; touchpad scrolling uses the same routes |
| `Super+Shift+WheelUp`, `Super+Shift+WheelDown` | Move the column to the previous or next workspace |
| `Super+,`, `Super+.` | Focus the left or right monitor |
| `Super+Shift+,`, `Super+Shift+.` | Move the column to the left or right monitor |
| `Super+Ctrl+Shift+Left`, `Super+Ctrl+Shift+Right` | Also move the column to the left or right monitor |
| `Super+Ctrl+,`, `Super+Ctrl+.` | Move the workspace to the left or right monitor |

| Number | Workspace | Number | Workspace |
| --- | --- | --- | --- |
| `1` | `main-term` | `5` | `email` |
| `2` | `main-browser` | `6` | `ext-term` |
| `3` | `main-code` | `7` | `ext-browser` |
| `4` | `chat` | `8` | `ext-code` |

### Capture, notifications, and system controls

| Keys | Action |
| --- | --- |
| `Print`, `Super+Print` | Region screenshot |
| `Ctrl+Print`, `Shift+Print` | Window screenshot, focused-screen screenshot |
| `Super+A` | Screenshot menu |
| `Super+S`, `Super+Shift+S` | Recording menu, toggle recording |
| `Super+P` | Color picker |
| `` Ctrl+` `` | Noctalia clipboard panel |
| `Super+I`, `Super+Shift+I` | Dismiss **all** active notifications |
| `Super+X`, `Super+Shift+P` | Power menu |
| `Ctrl+Alt+Delete` | Quit the Umbriel session |
| `XF86AudioRaiseVolume`, `XF86AudioLowerVolume`, `XF86AudioMute`, `XF86AudioMicMute` | Volume up, volume down, speaker mute, microphone mute |
| `XF86MonBrightnessUp`, `XF86MonBrightnessDown` | Brightness up or down |
| `XF86AudioNext`, `XF86AudioPrev`, `XF86AudioPlay`, `XF86AudioStop` | MPD next, previous, play/pause, stop |

## Herdr panes and tabs

Source: [Herdr config](../modules/home/cli-apps/herdr/config.toml) and [upstream keyboard guide](https://herdr.dev/docs/keyboard/). Press **Prefix then `?`** to see active bindings, including defaults; type `/` there to filter. The vertical split in this checkout is **Prefix then `/`**, replacing Prefix then `d`. A running session on an older configuration may still show `d`.

### Layout and navigation

| Keys | Action |
| --- | --- |
| Prefix then `/`, Prefix then `-` | Split right (side by side), split down (stacked) |
| `Alt+Left`, `Alt+Right`, `Alt+Up`, `Alt+Down` | Focus a pane in that direction |
| Prefix then `Left`, `Right`, `Up`, `Down` or `h`, `l`, `k`, `j` | Also focus a pane in that direction |
| Prefix then `Tab` / `Shift+Tab` | Cycle to the next / previous pane |
| Prefix then `Shift+h` / `Shift+j` / `Shift+k` / `Shift+l` | Swap panes left / down / up / right |
| Prefix then `z` / `r` | Toggle pane zoom / enter pane resize mode |
| Prefix then `x` / `Shift+p` | Close / rename the pane |
| Prefix then `c` | Create a tab |
| `Alt+Shift+Left`, `Alt+Shift+Right` or Prefix then `p`, `n` | Previous / next tab |
| Prefix then `Shift+Left` / `Shift+Right` | Move the current tab toward the front / back |
| Prefix then `Shift+t` / `Shift+x` | Rename / close the tab |
| `Alt+Shift+Up`, `Alt+Shift+Down` | Previous / next Herdr workspace |
| Prefix then `1–9` | Jump to a Herdr **workspace**, not a tab as in the upstream default |
| Prefix then `m` or `w` | Enter Navigate mode. Repeat the arrows or `h/j/k/l` to focus panes without re-entering the prefix. Leave with `Enter` or `Esc`. |
| Prefix then `a` | Open the configured agent-only picker |
| Prefix then `Alt+1–9` | Focus an agent by its index |
| Prefix then `g` | Go To picker for agents and terminals; press `/` in the picker to search |

### Session and scrollback

| Keys | Action |
| --- | --- |
| Prefix then `Shift+n` / `Shift+w` / `Shift+d` | Create / rename / close workspace |
| Prefix then `Shift+g` | Create a Git worktree |
| Prefix then `o` | Jump to the notification target |
| Prefix then `b` / `s` | Toggle sidebar / open settings |
| Prefix then `Shift+r` | Reload Herdr configuration |
| Prefix then `q` | Detach the client without stopping the running session |
| Prefix then `e` | Open pane scrollback in `$EDITOR` |
| Prefix then `[` | Enter copy mode: `/` searches, `n` / `N` repeat, `v` starts selection, `y` copies, and `Esc` / `q` leave the mode |
| `Ctrl+V` in a remote Herdr client | Send a clipboard image to the remote session |

## Fish command line

Sources: [Fish module](../modules/home/cli-apps/fish/default.nix) and [Fish integrations](../modules/home/cli-apps/utilities/default.nix). These keys apply at a **Fish prompt**, not while a full-screen application is running in the pane. `default` is Fish’s Vi **normal** mode; a new prompt normally starts in **insert** mode.

### Editing, history, and finding files

| Keys | Mode | Action |
| --- | --- | --- |
| `Esc` | Insert | Switch to normal mode; dismisses an active completion pager first |
| `i`, `a` | Normal | Insert at the cursor, or append after it |
| `h`, `l` / `b`, `w`, `e` | Normal | Move by characters / words |
| `0`, `$` | Normal | Move to the beginning or end of the line |
| `k`, `j` | Normal | Navigate history or move by line |
| `x`, `u` | Normal | Delete a character, undo |
| `v` | Normal | Begin a visual selection |
| `y` | Visual | Yank the selection into Fish’s kill ring |
| `p` | Normal | Paste from Fish’s kill ring |
| `yy` (two presses) | Normal | Local binding: copy the command line to the system clipboard |
| `Ctrl+P` | Normal | Local binding: paste from the system clipboard |
| `Tab` | Insert or normal | Fish completion |
| `Shift+Tab` | Insert or normal | fzf completion when loaded; check `bind` on the running shell |
| `Up`, `Down` | Insert or normal | Standard Fish history search or line movement; Atuin does not take over `Up` |
| `Ctrl+Left`, `Ctrl+Right` | Insert or normal | Move backward or forward by token; the Corne previous/next-word keys already send these chords |
| `Ctrl+Up`, `Ctrl+Down` | Insert or normal | Search history backward or forward for a match to the token at the cursor |
| `Ctrl+R` | Insert or normal | Fuzzy history search with **Atuin**, not fzf |
| `Ctrl+T` | Insert or normal | fzf file/path picker; insert the selected path on the command line |
| `Alt+C` | Insert or normal | fzf directory picker; change directory after selection |

Inside Herdr, use **Ctrl+Arrow** for Fish prompt navigation or token history and **Alt+Arrow** for Herdr pane focus.

For the complete active map, run these in the Fish shell you use. Plain `bind` lists the loaded bindings; `-M` narrows the view to a mode. `bind --user` lists overrides (including integration bindings), while `bind --preset` lists defaults.

```fish
bind
bind -M insert
bind -M default
bind -M visual
abbr --show
alias
```

### Command shortcuts

Abbreviations expand as you type, for example `gs` followed by `Space`. Aliases and functions are invoked as commands. This is the list declared in the Fish module; `abbr --show` and `alias` also show local or plugin additions.

| Abbreviation | Expands to |
| --- | --- |
| `gs`, `ga` | `git status`, `git add` |
| `gc`, `gcm` | `git commit`, `git commit -m` |
| `gp`, `gpl` | `git push`, `git pull` |
| `gco`, `gsw` | `git checkout`, `git switch` |
| `gb`, `gba`, `gbd`, `gbm` | `git branch`, `git branch -a`, `git branch -d`, `git branch -m` |
| `gl`, `gll` | `git log`, `git log --oneline` |
| `gd`, `gds`, `gdc` | `git diff`, `git diff --staged`, `git diff --cached` (both staged forms are equivalent) |
| `gcl`, `gcf`, `lg` | `git clone`, `git config --list`, `lazygit` |
| `lsg`, `llg`, `lag` | Filter the output of `ls`, `ls -l`, or `ls -la` with `grep` |
| `sshref` | Removes the entire `~/.ssh/known_hosts` file; not a harmless refresh |

| Alias or helper | Action |
| --- | --- |
| `hr` | Run `herdr`; inherits Herdr command completion |
| `ha <agent-label>` | Focus a Herdr agent pane; `Tab` offers agent labels |
| `herdr session attach` + `Tab` | Complete known Herdr session names |
| `cat`, `vim`, `bash` | Use `bat`, `nvim`, or the configured interactive Bash |
| `ssha`, `sshconfig` | Run `ssh-add`, or open `~/.ssh/config` in Neovim |
| `za`, `zsafe` | Attach to a Zellij session directly or with exited-session handling; requires Zellij (its Drgnfly module is disabled) |
| `z <query>`, `zi <query>` | Jump to a remembered directory or pick one interactively with zoxide |
