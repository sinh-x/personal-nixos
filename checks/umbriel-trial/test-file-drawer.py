#!/usr/bin/env python3
"""NX-079 V2/V3: synthetic roots, generations, desktop argv and state faults."""

import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
from drawer import (DEFAULT_MAX_ENTRIES, MAX_RECENT, Results, SearchResult,
                    State, StateStore, load_max_entries, load_roots, open_file,
                    search, set_pin, xdg_file)


class FileDrawer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.a = self.base / "allowed A"
        self.b = self.base / "allowed B"
        self.outside = self.base / "outside"
        for folder in (self.a, self.b, self.outside):
            folder.mkdir()
        self.roots = self.a, self.b
        self.first, self.second, self.other = (folder / "Config.toml" for folder in (*self.roots, self.outside))
        for path in (self.first, self.second, self.other):
            path.touch()
        state_home = self.base / "state"
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(state_home)}):
            self.store = StateStore(xdg_file("XDG_STATE_HOME", ".local/state", "state.json"))
        self.assertEqual(self.store.path, state_home / "umbriel-file-drawer/state.json")
        self.calls = []

    def find(self, roots=None, query="config", **kwargs):
        return search(self.roots if roots is None else roots, query, Event(), **kwargs)

    def opener(self, code):
        def run(argv, *, capture_output, timeout):
            self.calls.append(argv)
            self.assertTrue(capture_output)
            self.assertGreater(timeout, 0)
            return subprocess.CompletedProcess(argv, code)
        return run

    def dispatch(self, path, code=0):
        return open_file(self.store, self.roots, path, "/fake/gio", run=self.opener(code))

    def test_scoped_filename_search(self):
        nested = self.a / "config-folder"
        nested.mkdir()
        (nested / "no-match.txt").touch()
        mine = nested / "CONFIG YAML"
        mine.touch()
        os.mkfifo(self.a / "config pipe")
        (self.a / "config-file-link").symlink_to(self.other)
        (self.a / "config-inner-link").symlink_to(self.first)
        (self.b / "redirect").symlink_to(self.outside, target_is_directory=True)
        self.assertEqual(self.find(roots=(*self.roots, nested), query="cOnFiG"),
                         SearchResult((mine, self.first, self.second)))
        self.assertEqual(self.find(query=""), SearchResult())

    def test_explicit_roots_and_notices(self):
        config = self.base / "roots.json"
        self.assertEqual(load_roots(config), ())
        self.assertIn("No search folders configured", self.find(roots=()).notices[0])
        config.write_text(json.dumps([str(self.a), str(self.b), str(self.a)]))
        self.assertEqual(load_roots(config), self.roots)
        for invalid in ('["/"]', '["../outside"]', '{"roots": []}', '[42]', 'broken['):
            config.write_text(invalid)
            with self.assertRaises(ValueError):
                load_roots(config)
        linked = self.base / "linked"
        linked.symlink_to(self.outside, target_is_directory=True)
        found = self.find(roots=(self.base / "missing", linked, *self.roots))
        self.assertEqual(found.paths, (self.first, self.second))
        self.assertEqual(len(found.notices), 2)
        self.assertTrue(all("unavailable" in notice for notice in found.notices))

    def test_configured_scan_budget(self):
        config = self.base / "search.json"
        self.assertEqual(load_max_entries(config), 20_000)
        config.write_text('{"maxEntries": 1}')
        self.assertEqual(self.find(budget=load_max_entries(config)),
                         SearchResult((self.first,), ("Search stopped after 1 entries.",)))
        config.write_text('{"maxEntries": 0}')
        unlimited = load_max_entries(config)
        self.assertEqual(unlimited, 0)
        self.assertEqual(self.find(budget=unlimited), SearchResult((self.first, self.second)))
        for invalid in ('[]', '{}', '{"maxEntries": -1}', '{"maxEntries": true}',
                        '{"maxEntries": 2.5}', '{"maxEntries": "0"}'):
            config.write_text(invalid)
            with self.assertRaises(ValueError):
                load_max_entries(config)

    def test_limits_and_cancellation(self):
        found = self.find(limit=1, budget=0)
        self.assertEqual(len(found.paths), 1)
        self.assertIn("first 1", found.notices[0])
        cancelled = Event()
        cancelled.set()
        for budget in (0, DEFAULT_MAX_ENTRIES):
            self.assertEqual(search(self.roots, "config", cancelled, budget=budget), SearchResult())

    def test_replaced_query_never_resolves_old_selection(self):
        rows = Results()
        original = rows.replace()
        self.assertTrue(rows.publish(original, (self.first,)))
        self.assertEqual(rows.resolve(original, 0), self.first)
        newer = rows.replace()
        # Enter while the replacement query is outstanding must do nothing.
        self.assertIsNone(rows.resolve(original, 0))
        self.assertIsNone(rows.resolve(newer, 0))
        # Out-of-order response cannot repaint after new results.
        self.assertTrue(rows.publish(newer, (self.second,)))
        self.assertFalse(rows.publish(original, (self.first,)))
        self.assertEqual(rows.resolve(newer, 0), self.second)
        cleared = rows.replace()
        self.assertTrue(rows.publish(cleared, ()))
        self.assertFalse(rows.publish(newer, (self.second,)))
        self.assertIsNone(rows.resolve(cleared, 0))
        self.assertEqual(self.calls, [])

    def test_pins_persist_without_open_and_do_not_erase_recent(self):
        self.assertEqual(set_pin(self.store, self.roots, self.second, True), State((self.second,), ()))
        self.assertEqual(self.calls, [])
        reopened = StateStore(self.store.path)
        self.assertEqual(reopened.load(), State((self.second,), ()))
        self.assertEqual(set_pin(reopened, self.roots, self.second, True).pinned, (self.second,))
        self.dispatch(self.second)
        self.second.unlink()
        self.assertEqual(set_pin(reopened, self.roots, self.second, False), State((), (self.second,)))
        self.assertEqual(self.store.load(), State((), (self.second,)))
        self.assertTrue(self.first.exists())

    def test_exact_dispatch_only_and_deduplicated_bounded_history(self):
        self.assertFalse(self.store.path.exists())
        self.assertEqual(self.dispatch(self.second).state, State((), (self.second,)))
        self.assertEqual(self.calls, [["/fake/gio", "open", "--", str(self.second)]])
        strange = self.a / "-quoted '; $(no)\n.txt"
        strange.touch()
        self.assertEqual(self.dispatch(strange).message, "")
        self.assertEqual(self.calls[-1], ["/fake/gio", "open", "--", str(strange)])
        for i in range(MAX_RECENT + 1):
            path = self.a / str(i)
            path.touch()
            self.assertEqual(self.dispatch(path).message, "")
        self.dispatch(self.second)
        state = StateStore(self.store.path).load()
        self.assertEqual(len(state.recent), MAX_RECENT)
        self.assertEqual(len(set(state.recent)), MAX_RECENT)
        self.assertEqual(state.recent[0], self.second)
        self.dispatch(self.second)
        self.assertEqual(self.store.load(), state)
        self.assertNotIn(self.other, state.recent)

    def test_missing_outside_and_redirected_files_do_not_dispatch(self):
        self.assertIn(self.second, self.find().paths)
        self.second.rename(self.b / "moved")
        self.assertIn("Cannot open", self.dispatch(self.second).message)
        self.assertIn("Cannot open", self.dispatch(self.other).message)
        self.second.symlink_to(self.other)
        self.assertIn("Cannot open", self.dispatch(self.second).message)
        self.second.unlink()
        self.b.rename(self.base / "old-B")
        self.b.symlink_to(self.outside, target_is_directory=True)
        self.assertIn("Cannot open", self.dispatch(self.second).message)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.store.path.exists())

    def test_rejected_dispatch_does_not_touch_recent(self):
        self.dispatch(self.first)
        prior = self.store.path.read_bytes()
        self.assertIn("rejected", self.dispatch(self.second, code=2).message)
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.assertEqual(self.calls[-1], ["/fake/gio", "open", "--", str(self.second)])

    def test_atomic_save_fault_preserves_prior_bytes(self):
        set_pin(self.store, self.roots, self.first, True)
        self.dispatch(self.first)
        prior = self.store.path.read_bytes()
        self.calls.clear()
        with patch("drawer.os.replace", side_effect=OSError(errno.EACCES, "fixture")):
            with self.assertRaises(OSError):
                set_pin(self.store, self.roots, self.second, True)
            self.assertEqual(self.store.path.read_bytes(), prior)
            self.assertEqual(self.calls, [])
            result = self.dispatch(self.second)
        self.assertEqual(result.message, "Opened, but Recent could not be saved.")
        self.assertIsNone(result.state)
        self.assertEqual(self.calls, [["/fake/gio", "open", "--", str(self.second)]])
        self.assertEqual(self.store.path.read_bytes(), prior)
        self.assertEqual(self.store.load(), State((self.first,), (self.first,)))
        self.assertEqual(list(self.store.path.parent.glob(".state-*")), [])

    def test_corrupt_state_is_not_replaced(self):
        self.store.path.parent.mkdir(parents=True)
        self.store.path.write_bytes(b"broken JSON {")
        with self.assertRaises(ValueError):
            self.store.load()
        with self.assertRaises(ValueError):
            set_pin(self.store, self.roots, self.first, True)
        self.assertEqual(self.dispatch(self.first).message, "Opened, but Recent could not be saved.")
        self.assertEqual(self.store.path.read_bytes(), b"broken JSON {")

    def test_serialization_preserves_independent_updates(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(set_pin, StateStore(self.store.path), self.roots, p, True)
                       for p in (self.first, self.second)]
            for future in futures:
                future.result()
        self.assertEqual(set(self.store.load().pinned), {self.first, self.second})
        self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
