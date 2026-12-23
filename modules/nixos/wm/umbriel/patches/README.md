# Umbriel global workspaces

Apply only `nx-087-global-workspaces.patch` to Umbriel
`a1330f28e65d08b335a328dec7e9de51f66fa92a`. Upstream owns persistent
global names, including empty and parked workspaces. The patch adds
`workspace-switch-existing`, manual `consolidate-external`, and version 1
of `workspace-placement`. The compositor keeps the session, generation
and pending reservation across watcher restarts. Never replay an apply.

Before rebasing, repeat the stock and patched identity tests, native and
integrated harness cases in `checks/umbriel-session-wiring`, and both
Umbriel Nix checks. Keep fault injection confined to disposable test builds.
