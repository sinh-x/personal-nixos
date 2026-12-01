# Umbriel file drawer (NX-079)

On Drgnfly's Umbriel session, **Super+Shift+E** opens one file drawer. With the
search box empty, it shows **Pinned** before **Recent**. This does not replace
**Alt+F1** (Noctalia app launcher) or **Super+E** (Thunar), and it does not add a
binding to Niri.

## Choose search folders

Create `umbriel-file-drawer/roots.json` under `$XDG_CONFIG_HOME` (default
`~/.config`). Use a JSON array of trusted, absolute local directory paths, for
example:

```json
["/home/your-user/Documents/Notes", "/home/your-user/Projects/configs"]
```

Use real paths without `~`, `..` or symlink components. Close and reopen the
popup after editing this file. With no config or an empty array, searching
shows a setup hint and never falls back to scanning home. Search matches
filenames without regard to case, shows the parent path, and reads no file
contents. Do not use it as a sandbox for directories that other users can
modify concurrently.

### Change the scan limit

By default, a search visits up to 20,000 entries. To change that limit, create
`search.json` next to `roots.json`. For example, to remove the entry limit:

```json
{"maxEntries": 0}
```

A positive integer sets a custom limit. Close and reopen the drawer to apply
changes. An unlimited scan can take longer in large folders; typing a new query
or clearing it still cancels the old scan. Results still show at most 100
matching files, and the drawer reports unavailable folders and truncation.

## Use the drawer

- Type to switch to Search; clear the field to return to Pinned and Recent.
- Use **↑/↓** to select and **Enter** to open via the current desktop association.
- Use **Ctrl+P** or **Pin/Unpin** to change pins without opening or deleting the
  file. Unpinning doesn't remove an independent Recent entry.
- **Escape** closes the idle drawer. If your IME is composing, Escape may cancel
  composition first.

Recent keeps at most 30 distinct paths opened through this drawer. It does not
read history from other apps. A stale or out-of-scope entry is never retargeted;
a stale pin can still be unpinned. A desktop opener accepting a file is not proof
that the target app finished opening it. If the opener accepted it but the state
couldn't be saved, the popup reports that separately and does not retry the open.

Pins and Recent are stored in `umbriel-file-drawer/state.json` under
`$XDG_STATE_HOME` (default `~/.local/state`). They contain local paths, not file
contents. If state is unreadable or damaged, the drawer reports the error rather
than replacing it. Keep the file for recovery. To roll back the product, return
to the previous generation; this does not remove the local state. Thunar remains
available.

## Operator checks after approval to test a generation

1. In Drgnfly Umbriel, try the physical chord twice, then type and use the IME.
   Check focus, placement, one popup, empty groups and Escape. Verify **Alt+F1**
   and **Super+E** still work. Check the Niri fallback separately.
2. Use two harmless same-name files in separate configured folders, an outside
   duplicate and two file types with existing associations. Search, choose by
   parent path, pin without opening, open the intended file, and reopen to check
   Recent and unpin behavior. An outside open from Thunar must not enter Recent.
3. Clear a query quickly, including while results are pending. Move a pinned
   test file and verify that selecting it reports failure without opening its
   twin. Test the history-save warning only with disposable `XDG_STATE_HOME`:
   close the normal drawer and run the executable shown in the rendered
   `Mod+Shift+E` action with `XDG_STATE_HOME` pointing at a new private temporary
   directory. Seed a harmless Recent entry, then remove owner write permission
   from that isolated `umbriel-file-drawer` directory (leave its existing files
   readable). Open a different harmless file in the isolated drawer: it should
   dispatch once, warn that Recent couldn't be saved, and preserve the earlier
   entry. Restore directory write permission after the test. Do not use your
   actual data directory for this fault test.

Record the exact generation, output/scale and observed results. Build or fixture
success does not mark these operator checks as passed.
