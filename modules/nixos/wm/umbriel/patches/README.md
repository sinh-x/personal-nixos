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
