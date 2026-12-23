# Local Umbriel patches (Drgnfly only)

## nx-084-retire-redundant-declaration.patch

NX-084. This patch applies to the pinned `noctalia-dev/umbriel` input
(`b56b66ce66b4cf84d34e522d3ad63a82b215ccd9`, narHash
`sha256-Pfnu8U7taFHVr88V6dK6LOR+ANCOgfVCVn4aQ7DVUsc=`). Re-check and regenerate it
when the input is upgraded. Do not broaden it.

It adds two IPC commands, documented in the patched `docs/user/ipc.md`:

- `workspace-inventory`: workspaces with an inventory generation and guard state,
  read in one event-loop turn.
- `workspace-retire-redundant <name> <survivor-id> <survivor-output> <redundant-id>
  <redundant-output> <generation>`: retires one inert local copy of a named
  declaration whose name belongs to a populated workspace that was transferred to
  another output. It changes nothing unless every guard holds in the same turn.

Declaration lineage comes from a new flag set only when a workspace is created or
renamed from its own output's named declaration. Equal names never count as lineage.
The redundant object is demoted exactly as stock duplicate reconciliation does. The
name is then recorded as transferred away, which is the state an ordinary transfer
leaves behind. The survivor is never touched.

### Native fixture (V1)

These are headless harness checks with no live session:
`tests/harness/checks/workspace/retire_redundant{,_refusals,_races,_groups}.sh`. They
create the observed class through stock paths only: transfer, output loss, a
declaration change while the output is gone, then reconnect.

```sh
cp -r /nix/store/<pinned-source> umbriel-src   # the store path of the locked umbriel input
chmod -R u+w umbriel-src && cd umbriel-src && patch -p1 < .../nx-084-retire-redundant-declaration.patch
nix develop 'path:/nix/store/<pinned-source>#packages.x86_64-linux.default' -c bash -c \
  'meson setup build-debug --buildtype=debug -Dtests=enabled && meson compile -C build-debug umbriel harness-clients'
bash tests/harness/check.sh ./build-debug/umbriel workspace/retire_redundant
```

The stock `output/` checks spawn `foot`. Provide it, for example with `nix shell nixpkgs#foot`,
when running regression suites.

### Consumers (P2)

`modules/nixos/wm/umbriel/default.nix` builds the patched package once from the pinned
input. Home Manager takes the same derivation from `osConfig`, so the CLI, the
`umbriel.service` unit and the Umbriel login all run one build. The Niri session is
unchanged.

The placement watcher (`modules/home/wm/umbriel/ipc.py`, `DeclarationRecovery`) calls
`workspace-retire-redundant` only when a managed name is duplicated. It must first
pre-qualify the same class as the native guard: exactly one duplicate group with two
copies, an `ext-*` name, a populated and transferred survivor on the ranked external, and
an inert declaration on the enabled laptop. It sends at most one request per
`(outputs, generation)` state. It never replays a refused or unconfirmed request unchanged.
Normal moves run only after a readback shows unique names and an unchanged survivor. On a
stock compositor the inventory command is missing, so placement stays blocked as before.
Injected fixtures: `RecoveryFixtures` in `checks/umbriel-session-wiring/test-ipc.py`.

## return-empty-workspace-transfers.patch

Applied after NX-084. On output removal or disable, stock Umbriel evacuates workspaces
through their views, so an empty transferred workspace would disappear. This patch
moves the original empty workspace back to an enabled output that uniquely declares
its name, if no other enabled output already has that name. It does not select the
workspace on the destination. Occupied workspaces and the duplicate-retirement IPC
retain their existing behavior.

A populated transfer uses a temporary workspace during evacuation. Closing its
last window can remove that workspace while the original declaration remains
suppressed by the transfer. After native window restoration runs at idle, an
enabled dynamic group may release that suppression for `ext-term`, `ext-browser`
or `ext-code` if it alone declares the name, no stored workspace (including
reservations) owns it, and no displaced window still needs it. The ordinary
dynamic inventory code then provides the declaration. The watcher can move it
on the next placement pass. Keep these names aligned with `RECOVERABLE` in
`modules/home/wm/umbriel/ipc.py`.

`checks/umbriel-session-wiring/empty-transfer.sh` checks identity, destination
selection, and name uniqueness across removal/reconnect and disable/re-enable, with
an existing same-name collision on another output. It also checks a live window
through reconnect, then closes it while disconnected and verifies that the
declaration returns and can move again. Run with `foot` and `jq` on PATH from the repository root
on a machine with a DRM render device (the sandboxed Nix check has none):

```sh
scratch=$(mktemp -d)
CHECK_DIR="$PWD/checks/umbriel-session-wiring" CHECK_DURATIONS_FILE="$scratch/timings" \
  bash <pinned-source>/tests/harness/check.sh <patched-package>/bin/umbriel empty-transfer -j1
```

This uses private sockets and does not touch the running desktop.
