# Drgnfly PA hooks (PAP-482)

## One-time setup as sinh

Keep the D02 archive outside the repository. The flake locks the **file**, not its parent. A cached Nix copy is not a durable source. Before the first rebuild, provision the verified runtime (not the verification tar) without overwriting an existing input:

```sh
(
  set -euC
  umask 077
  digest=591eb6604963f4375894851b6b119e9bc1578bae5db9adb90b60c0373dd972ce
  src="$HOME/Documents/ai-usage/deployments/d-884c00/artifacts/checks/d02-after-five/runtime-$digest.tar"
  dst="$HOME/.local/share/pa-platform/hook-inputs/d02/runtime.tar"
  printf '%s  %s\n' "$digest" "$src" | sha256sum -c -
  mkdir -p "$(dirname "$dst")" "$HOME/.local/state/pa-platform"
  cat "$src" > "$dst"
  printf '%s  %s\n' "$digest" "$dst" | sha256sum -c -
)
```

If the destination already exists, compare the digest rather than replacing it. Keep the state parent persistent, owned by sinh and not writable by others. Do not pre-create `hook-authority`. Include the new module and both `.mjs` files in the Git source before using a Git flake.

## Activation and recovery

Home Manager prepares the release after `linkGeneration`, before `installPackages`, and checks it again afterwards. Dry-run does not publish. The account's authority is `~/.local/state/pa-platform/hook-authority`. The shared PA output also changes both system services. Drain clients, keep an independent terminal, and avoid concurrent release administration. A system switch and a ledger update are **not** atomic.

The installer verifies the pinned manifest, module imports, capability digest, release tool and exact PA dispatcher. Repeated activation reuses the same record. A new locked PA output gets its own record. A changed policy, unexpected ledger revision, manual deselection or withdrawal requires owner review; do not delete the ledger or reinitialize it. No native host trust settings are changed.

For an interrupted automatic publication, first identify the effective Home Manager generation and PA package. Only for the matching intended generation, run its private `pa-hooks prepare` then `pa-hooks verify` as sinh. Do not run an old helper against a newer installation. Preserve prior store outputs for running sessions. A rollback needs a compatible eligible release for the restored package, or the original unbound package with its native-only warning. System rollback does not roll back the ledger.

After switching, check both services and fresh tracked sessions. Check interactive and headless Pi across two teams, activity, Todo and a safe tool-check denial. Check Codex and Claude separately. A successful activation preview alone does not verify host behavior.
