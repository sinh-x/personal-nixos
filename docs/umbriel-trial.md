# Drgnfly Umbriel + Noctalia trial (NX-077)

Drgnfly uses password login, with **Umbriel** (without a trial suffix) as the
explicit default greeter command and Niri selectable as a fallback. This source selection does not activate the system
or establish human acceptance, independent review or live-session qualification.
Do not activate an incomplete or failed candidate.

## Baseline and scope

Implementation starts in the selected ticket worktree on
`feature/NX-077-umbriel-noctalia-trial`, base
`7527a4413bba6de26c761cec5905e772f078cfe0`. The approved analysis is
`d-725020-NX-077-analysis`, content revision 1, SHA-256
`3129fff9f91189d132af4cf389e7cbfdff9b37515a2fe0a5aa02bfee3abd541e`.
The selected base adds the committed PA-server integration to the analysis's
`31c03a9` baseline. Preserve that integration and existing lock nodes. Do not copy
uncommitted state from the canonical checkout.

The original NX-077 source baseline had 112 shortcut triggers, 17 window-rule
blocks and eight named workspaces. Its template and shared extras matched the
analysis at that point:

- `modules/home/wm/niri/niri_config/config.kdl`: SHA-256
  `e928ee2929aa8078e574445ed69be55a4bdb86ed03ce93978780ba145bc29e65`.
- `home/sinh/niri-extras.nix`: SHA-256
  `4b65b9c99c6f10b3e2db159a719f4d616c4759e8d0debce133c042bf05dd6a1c`.
- Initial committed `flake.lock`: SHA-256
  `f3a342df7f5b6288d72c51dcb25c863b8acb2e5f0090442fa62b4560903a1d5d`.

Installed-KDL equality remains unverified; do not bypass the earlier denied read.
Secret Service ownership is observable, but does not prove that a collection is
unlocked or that Noctalia history persists. Never export secrets, add a credential
store without direction, use plaintext keys or migrate Niri's cliphist silently.

## Session isolation

The trial options are `modules.wm.umbriel.enable` (NixOS) and
`sinh-x.wm.umbriel.enable` (Home Manager). Both module defaults are false; the
checked candidate opts in only Drgnfly. `modules.wm.umbriel.defaultSession` defaults
to false, but Drgnfly sets it to true to select Umbriel by default at the greeter,
retaining the isolated Niri session as a fallback. The multi-session greeter uses
an explicit `--cmd` for the selected session: session-directory ordering alone
does not establish tuigreet's default. Set it to false to default to Niri while
keeping Umbriel selectable. The desktop entry is labelled `Umbriel`; the internal
`umbriel-trial-session` launcher name remains unchanged for compatibility. Drgnfly explicitly disables
`modules.wm.niri.greetd.autoLogin.enable`: password login supplies PAM with the
password needed to unlock the existing login keyring. A differently configured
keyring may still require manual unlocking; verify this after a fresh login.
Nothing is activated by editing or building this source. Phase commits are not
permission to activate unqualified defaults. The source fixtures exercise disabled,
selectable-only and Umbriel-default modes with the real translation, plus password
login without an `initial_session` and the existing greetd-to-login PAM wiring.

When enabled, the greeter boundary calls the documented `niri-session` and
`start-umbriel` launchers, rather than starting the compositor binary directly.
It serializes transitions in the private user runtime directory, refuses an active
or starting compositor, and stops stale portal backends only at the inactive
session boundary. The selected launcher imports the fresh identity and supplies
compositor readiness. Logout/failure cleans the selected service/target and stale
activation environment; no in-session blanket portal restart is used as a repair.

Noctalia and the trial Fcitx5 client follow `umbriel-session.target` and bind to
`umbriel.service`. The existing host Fcitx5 package, Lotus server, Secret Service,
Polkit and authentication policy remain in use. Niri retains its old shell stack,
binaries, desktop bindings and shell settings, but trial isolation moves its seven configured shell
startup processes into Niri-only user units. Pinned Niri spawns independent scopes,
so relying on child-process ancestry alone would leak owners across logout. Mako
uses its D-Bus activation unit name with a Niri condition. Shell units require an
already-active compositor/target without pulling either up on a D-Bus request;
teardown follows the bound target. Fcitx's XDG autostart is
hidden only while explicit per-session services own it. No unrelated app scopes or
operator processes are killed. Begin the first trial from a fresh candidate boot
or an operator-qualified clean session: greeter logout alone does not qualify
unowned processes retained from an older generation.
A repository-owned `niri-session.target` (without implicit target ordering) binds
these units and its legacy screenshot watcher to Niri: upstream Niri v26.04 does
not provide that target. The trial-only scripts bundle excludes raw templates
that would shadow explicitly rendered helpers; other hosts keep their old source.
The global Home Manager session target is not changed. Operator UI overrides or independently started
services can still conflict and must be qualified during the real session trial.

The pinned public [installation manual](https://github.com/noctalia-dev/umbriel/blob/a1330f28e65d08b335a328dec7e9de51f66fa92a/docs/user/installation.md)
and [configuration manual](https://github.com/noctalia-dev/umbriel/blob/a1330f28e65d08b335a328dec7e9de51f66fa92a/docs/user/configuration.md)
document these public launcher/readiness/configuration APIs. They are independent
sources, not a workaround to retrieve previously denied upstream files. That
source-access incident remains unresolved; do not retry those coordinates without
owner-qualified access. Live lifecycle and portal round-trip UAT remain mandatory.

## Accepted trial-only differences

During the d-74af86 implementation continuation, Sinh explicitly selected shared
scrolling instead of a compositor patch. At the pinned Umbriel revision,
`Mod+TouchpadScrollUp/Down` shares `Mod+WheelUp/Down` and its 150 ms cooldown.
`Mod+Shift+touchpad` also moves columns between workspaces, unlike the unbound
Niri input. Two pairs of translated source triggers share one target each.
This is an exact trial-only deviation, not UAT, general shortcut-waiver authority
or a change to Niri.

Sinh also explicitly accepted `Mod+I` dismissing all active Noctalia notifications,
rather than only one notification. `Mod+Shift+I` retains its all-dismiss behavior.
The pinned Noctalia CLI has all-dismiss but no single/latest-dismiss command. This
second exact difference applies only to the trial and is not general deviation
approval.

The current ledger covers all 112 Niri triggers and 112 Umbriel target chords
(114 ledger entries including the drawer and manual consolidation). Niri's Alt+Arrow focus shortcuts were
removed by the Herdr navigation change; NX-082 does not reintroduce them.

## Translation and IPC contracts

`modules/home/wm/umbriel/bindings.nix` is the executable source-to-target
shortcut ledger. The [Drgnfly keyboard reference](keyboard-shortcuts.md#umbriel-desktop)
lists the configured chords by task. `settings.nix` owns eight persistent global workspace declarations,
four unchanged output profiles and 17 rule dispositions. Sixteen rule blocks
have candidate translations; the Drgnfly Zoom block remains unimplemented pending
consented metadata and is not copied to direct Xwayland. Obtain consent-backed auxiliary/main/startup
metadata before adding any Zoom predicates. Do not inherit NX-061 exceptions.

Use `Super+1..5` for ordinary native switches. `Super+6..8` follows the
unique existing external name wherever attached, even when empty. An absent,
parked or ambiguous target does nothing. Shifted numbers move whole columns.

After unplugging, wait at least half a second with only the laptop enabled.
To keep working across all eight names, simply continue using them. To move
their contents permanently, press `Super+Ctrl+Home` once. External terminal,
browser and code windows join the matching main names. Attached dialogs follow
their roots. Pinned and scratchpad windows stay separate. Layout and fullscreen
may change. Reconnecting brings back the external names with only their new
contents. If the batch refuses or stops partway, inspect membership before
trying again. The watcher never invokes this action.

The adapter parses bounded JSON and sends typed IPC fields. Window IDs remain
opaque strings; titles are sanitized display labels, never commands. Browser and
Ghostty selectors focus existing windows only, requery selected IDs, and do nothing
on cancel, no match, malformed/custom/out-of-range selection or stale identity.
Tab traversal and bottom-expel use explicit column/row inventories; whole-column
moves use native column actions, not loops moving individual windows. These are
candidate semantics requiring the fixed real Niri/trial comparison, not a claim
of live parity from a binding count.

All eight names are initially declared exactly once on the laptop. On login and
500 ms after the last observed output identity, enablement or active-size change,
`umbriel-workspaces.service` verifies a fresh output snapshot and reconciles
placement. The three `ext-*` names go to the enabled external with the most active
pixels (width × height, ties by ascending connector name); the other five stay on
the laptop. With no enabled external, all eight go on the laptop. With the laptop
disabled, all eight use the same best-external fallback. Focus, scale, DPMS and
manual workspace moves alone do not trigger healthy reconciliation. A replacement
on the same connector must expose an identity change or a disconnect edge.

The watcher checks all eight IDs and locations against the compositor before
reserving one transfer at a time. The compositor follows the latest selection,
including an empty workspace. A lost reply requires fresh readback. Unresolved
reservations survive watcher restarts until the source binding or display
generation changes. Check window continuity before unplugging and reconnecting.
Closing the last window keeps the persistent name and ID.

If duplicates appear, save work and record redacted IDs, locations and counts.
Only Sinh may move a uniquely identified populated copy to an empty destination
using supported controls. Verify the full map before and after each group.
Stop and escalate if both copies contain windows, identity is uncertain or
ambiguity persists. Never delete a copy or consolidate to repair duplicates.
Automatic placement waits for all eight names to resolve uniquely.

The watcher does not move individual windows, recreate names, or reload the compositor.
If a name is missing or ambiguous, a source is stale, or the active mode cannot
be verified, it waits for safe readback. A permanently missing name requires
operator diagnosis; the watcher logs one blocker per unresolved placement episode
without a desktop notification or service restart. Inspect it with
`journalctl --user -u umbriel-workspaces.service -b`. Physical hotplug, workspace
and window continuity, and same-connector swaps still require operator qualification.

Routes use the current workspace output, not its ID prefix or original connector.
Smart spawn requeries after focus/topology changes and refuses unresolved or
substituted targets. The compositor supplies the launch token; an accepted IPC
reply is not application readiness. Neither Niri nor Umbriel autostarts Vivaldi;
it remains installed, and interactive browser launch still uses BROWSER/Zen.
Umbriel's one-shot app autostart waits up to 20 seconds for verified placement,
then launches Discord, Signal, Telegram and Viber. Logseq is no longer installed
or autostarted. After a two-second delay, startup revalidates `main-term` and
launches Ghostty last if the destination remains safe. Neither wait holds the
routing lock.
App startup does not wait for Noctalia: a locked keyring must not suppress the app
sequence. Noctalia's encrypted-storage guard is unchanged and may still refuse the
shell. The delay and accepted spawn replies do not prove app readiness or final
focus; those remain fresh-login UAT. Startup runs once per compositor session, not
on config reload, and a partial sequence is not automatically retried.

The bounded check is `nix build .#checks.x86_64-linux.umbriel-trial --no-link
--no-write-lock-file`. It validates the actual rendered TOML with the pinned
`umbriel config validate -c <file> --json`, checks the full source ledger and runs
injected-IPC/control negative fixtures without connecting to the desktop. It also
checks assembled Home Manager symlink identities so recursive files cannot shadow
the rendered Niri helper/config, Noctalia config or Fcitx autostart override. The
candidate Niri binary validates its generated KDL; this is not installed-KDL
comparison. Source checks do not establish real capture, input, locking or display
behavior.

## Capture, power and persistence safeguards

`umbriel-capture` uses Noctalia region/window/focused-screen commands with per-call
annotation enabled and automatic save/copy/pipe/copy-on-close disabled. Save and
Copy leave the editor open for retry. The five screenshot menu entries retain the
focused-screen, region, window and 5/10-second focused-screen choices. No helper
exports a screenshot itself or starts the Niri image/path watcher. Actual explicit
Save/Copy/Cancel and failed-delivery recovery remain human UAT, not fixture claims.

Recordings use wf-recorder with optional audio and an explicit structured output
selection. A selected region must belong to one enabled output; an ambiguous
cross-output region or changed output geometry is refused, not silently retargeted.
Each display has private runtime state containing a random native-unit ownership
marker, never a shared PID. Stop validates the transient unit, marker, session
relationship and SIGINT policy before finalizing. A stale record cannot signal an
unrelated process. Requisite prevents a recorder from starting an ended compositor;
PartOf stops it with the trial target. Failed starts save no active claim. Native
unit shutdown and playable MP4 finalization still require operator qualification.

`umbriel-controls` retains MPD transport bindings/the existing MPD menu (including
repeat/random/seek), caps speaker volume at 100%, targets the default microphone,
and uses brightnessctl rather than the Niri helper's missing light dependency.
The only sleep action shown is labelled Hibernate. Its command, and Noctalia's
underlying suspend override, invoke the same serialized swaylock ready-FD gate.
Noctalia's second lock UI is disabled. A ten-second newline acknowledgement and
client-liveness check precede ordinary systemctl hibernate; EOF, error, timeout or
duplicate requests dispatch no power. Denial leaves the lock in place. The guard
never kills a possibly secure locker and retains its singleton until that client
exits. It uses explicit swaylock options without daemonization/profile inheritance,
preserving the existing PAM policy. No fail-open hook or privilege fallback is used.
All-output security, compositor blanking after locker failure and resume remain UAT.

Noctalia storage explicitly uses the existing Secret Service, with no key file.
A metadata-only ExecStartPre checks an existing default collection's unlocked flag
without activation, unlocking, secret reads or provider setup. A missing or locked
collection refuses shell startup and reports the owner action. This does not prove
that Noctalia can consume the key or persist its own data; text/image history across
actual logins is still mandatory. Any persistence failure blocks qualification:
stop and ask Sinh, rather than accept memory-only history or configure a new store. Niri cliphist is not
imported, altered or migrated. Diagnostics use no-autostart D-Bus notification calls
so a failed trial shell cannot accidentally activate the old Mako owner.

## Qualification and recovery

Only Drgnfly may enable the trial. Preserve the Niri bridge patch and other hosts.
Before operator activation, require scoped configuration/parser/fixture checks
and a non-activating Drgnfly build on the exact candidate. Keep failures visible.
Sinh alone performs privileged system activation and real capture/sharing,
Vietnamese input, mixed-DPI/hotplug, clipboard persistence, Zoom, lock and
hibernate/resume qualification. No live private content capture is authorized.

Before any operator trial:

1. Save work, preserve the known-good boot generation, match the report's exact
   commit/lock/toplevel identities, and resolve operator-owned config conflicts
   without deleting state. Sinh alone chooses and performs test activation; use
   the reviewed ticket worktree explicitly, never a different checkout by default.
2. Qualify Niri → Umbriel → Niri: greeter entries/password login, fresh activation
   identity, one bar/notification/Fcitx/clipboard owner, cleanup and portal routing.
3. Compare the fixed shortcut, rule and layout cases, all eight names, mixed-DPI
   hotplug/routing, existing-window selectors, smart spawn and app readiness. Obtain
   consented direct-Xwayland Zoom metadata before implementing its missing rule.
4. Using non-private operator-approved samples, exercise capture Save/Copy/Cancel
   and delivery failures, screen/region/audio recording and playable finalization,
   Vietnamese input, notifications/utilities and text/image clipboard persistence
   across real logins. Do not mistake collection metadata for persistence.
5. Qualify all-output lock security, refusal/duplicate/crash behavior and actual
   Hibernate/resume. Record unmet cases and exact deviations, then obtain separate
   independent review and owner disposition. A build cannot waive any of these.

### NX-082: physical workspace placement on Drgnfly

Use the exact independently reviewed candidate, after Sinh separately authorizes
and performs test activation. Start with disposable tiled and floating windows
on the named workspaces, and a pinned window if available. Compare workspace IDs
and window membership locally before and after each case; share continuity
results, not window titles or raw IDs. Pinned windows remain output-owned under
native Umbriel semantics.

| Case | Operator procedure and expected result |
| --- | --- |
| U1 — login, attach, detach | Log in laptop-only, verify all eight names on `eDP-1` and the normal app sequence once. Attach one enabled external, then detach it; verify only the `ext-*` group follows it when connected, all eight return to the laptop, the windows survive, and startup apps do not replay. |
| U2 — ranking and focus | With two enabled externals, compare their active pixel areas and verify the higher-area target. If hardware permits an equal-area pair, verify the lexical connector tie-break. If safe to disable the laptop, verify all eight on the best external. Focus other workspaces and test DPMS without a topology change: neither should undo a manual workspace transfer. |
| U3 — same connector | Deliberately move `ext-browser` off-target, then replace the external on the same connector, keeping the active size equal if possible. Verify an identity-change or absence event and a settled reassignment. If the IPC stream cannot distinguish the swap, record that coverage gap. |
| U4 — missing name | If a name naturally disappears during disconnect, verify a single journal blocker and unchanged watcher invocation/restart count, no desktop alert and no unsafe placement. Verify recovery only if all names return uniquely. Do not delete workspaces or reload Umbriel to force this case. |

Observe state with these read-only commands. The output-event trace prints only
connector names, enabled states, active dimensions and identity-change flags;
monitor identities are compared in memory, not printed. Run it before the swap.

```sh
umbriel workspaces --json | jq '[.[] | select(.named) | {name, output, window_count}]'
systemctl --user show umbriel-workspaces.service -p ActiveState -p InvocationID -p NRestarts
journalctl --user -b -u umbriel-workspaces.service --since '5 minutes ago' --no-pager

timeout 60s umbriel subscribe outputs | jq --unbuffered -nc '
  foreach inputs as $event ({prior:{}, rows:[]};
    .prior as $before
    | .prior = ($event.data | map({key:.name,value:.config_name}) | from_entries)
    | .rows = [$event.data[] | .name as $name | {
        connector:$name, enabled,
        active:[.modes[] | select(.current) | [.width,.height]],
        identity_changed:(($before | has($name)) and ($before[$name] != .config_name))
      }];
    .rows)'
```

Record the candidate commit, lock digest, toplevel output, time and each case's
result. Stop if workspace/window continuity or routing fails, preserve redacted
evidence, and leave missing hardware or unobserved failures marked not run.

A failed trial must retain the Niri greeter entry. Log out and select Niri first.
If the greeter is unusable, Sinh selects the previous known-good NixOS generation
from the boot menu. Do not remove previous generations while testing. No automatic
promotion, merge, push or worktree retirement follows from a successful build.

### NX-083: status-bar readings

The Umbriel bar keeps one top bar per active output and the pinned start/end
widgets. Its center lane shows CPU package temperature, aggregate CPU usage, RAM
usage percentage, disk used percentage for `/`, and one native clock as
`%a %b %d, %Y · %H:%M:%S`: weekday, abbreviated month, day, calendar year (`%Y`,
not the ISO week-based `%G`) and 24-hour time with second ticks. The temperature,
CPU, RAM and disk widgets use text plus their native glyph and units, with no
gauge, graph or hover reveal. No second clock is placed at the right. The clock
remains local time and keeps its existing actions.

The readings come from the shared Noctalia System Monitor, not a second poller or
a hardcoded `hwmonN` path. The monitor auto-discovers the CPU sensor, samples the
shared CPU metrics every five seconds, memory every two seconds and disk every ten
seconds (the pinned defaults), and tints the temperature reading at 60 and 75 °C.
This polling cadence is shared with the expanded System panel, which keeps its
history graphs. The tint is not a Waybar color-class equivalent. RAM and disk keep
the native sysmon warning tints.

At cold startup with no readable sensor the temperature label is `--`; CPU, RAM,
disk and the clock continue. A later valid sample appears within two configured
polls without a session restart. After a successful read, a failed later read
leaves the last value displayed without a freshness marker; the pinned service
keeps retrying and recovers on a valid read. That informational limitation is
accepted, not a claim of continuous freshness or a thermal alarm.

UAT on the real Drgnfly laptop: at normal scale confirm all requested readings are
visible in one center group and the seconds advance; compare the bar with the
System panel at idle and under ordinary load, then close the panel and confirm the
bar keeps updating; attach and detach an external monitor; finally log out to Niri
and confirm its existing Waybar is unchanged. Confirm the auto-discovered sensor
is the CPU package. If a GUI override masks the layout, preserve it and report the
affected key; do not reset operator settings.

Current implementation progress, check evidence and phase commits are recorded in
the producing deployment's primary HTML report, not in this maintained guide.
