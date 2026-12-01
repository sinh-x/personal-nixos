"""Search, state and dispatch for the file drawer, independent of GTK."""

import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from threading import Event

MAX_RESULTS = 100
DEFAULT_MAX_ENTRIES = 20_000
MAX_PINS = 200
MAX_RECENT = 30
MAX_JSON = 2 * 1024 * 1024


def xdg_file(variable, fallback, name):
    base = Path(os.environ.get(variable, ""))
    if not base.is_absolute():
        base = Path.home() / fallback
    return base / "umbriel-file-drawer" / name


def absolute_path(value):
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("Expected an absolute path")
    path = Path(value)
    if path.anchor != "/" or ".." in path.parts or str(path) != value:
        raise ValueError("Expected an absolute path without redundant components")
    return path


def read_json(path):
    with path.open("rb") as source:
        data = source.read(MAX_JSON + 1)
    if len(data) > MAX_JSON:
        raise ValueError("JSON exceeds the size limit")
    try:
        return json.loads(data)
    except RecursionError as exc:
        raise ValueError("JSON is too deeply nested") from exc


def load_roots(path):
    try:
        values = read_json(path)
    except FileNotFoundError:
        return ()
    if not isinstance(values, list) or len(values) > 32:
        raise ValueError("roots.json must be a list of at most 32 absolute folder paths")
    roots = tuple(dict.fromkeys(absolute_path(value) for value in values))
    if Path("/") in roots:
        raise ValueError("Choose specific folders rather than the filesystem root")
    return roots


def load_max_entries(path):
    try:
        settings = read_json(path)
    except FileNotFoundError:
        return DEFAULT_MAX_ENTRIES
    if not isinstance(settings, dict) or set(settings) != {"maxEntries"}:
        raise ValueError("search.json must contain a maxEntries setting")
    maximum = settings["maxEntries"]
    if type(maximum) is not int or maximum < 0:
        raise ValueError("maxEntries must be a nonnegative integer")
    return maximum


def require_kind(path, predicate):
    # lstat the components as well as the leaf: lstat alone would follow an
    # intermediate symlink. These are trusted local roots, not a sandbox
    # against races between path validation and use.
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(parent.lstat().st_mode):
            raise NotADirectoryError(str(parent))
    if not predicate(path.lstat().st_mode):
        raise ValueError(f"Not an eligible path: {path}")


def validate_file(path, roots):
    path = absolute_path(str(path))
    if not any(root in path.parents for root in roots):
        raise ValueError("File is outside the configured search folders")
    require_kind(path, stat.S_ISREG)


def display(value):
    # GTK needs valid UTF-8; keep filenames with control bytes on one line.
    # Keep the actual Path independently so display text is never dispatched.
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in str(value))


@dataclass(frozen=True)
class SearchResult:
    paths: tuple = ()
    notices: tuple = ()


def search(roots, query, cancelled: Event, limit=MAX_RESULTS, budget=DEFAULT_MAX_ENTRIES):
    if not query or cancelled.is_set():
        return SearchResult()
    if not roots:
        return SearchResult(notices=("No search folders configured. Add absolute paths to roots.json.",))

    needle = query.casefold()
    matches = set()
    notices = []
    pending = []
    for root in reversed(roots):
        if cancelled.is_set():
            return SearchResult()
        try:
            require_kind(root, stat.S_ISDIR)
        except (OSError, ValueError):
            notices.append(f"Search folder unavailable: {display(root)}")
        else:
            pending.append(root)
    ceiling = budget
    visited = set()
    while pending:
        if cancelled.is_set():
            return SearchResult()
        folder = pending.pop()
        if folder in visited:
            continue
        visited.add(folder)
        try:
            require_kind(folder, stat.S_ISDIR)
            with os.scandir(folder) as entries:
                for entry in entries:
                    if cancelled.is_set():
                        return SearchResult()
                    if ceiling:
                        if budget == 0:
                            notices.append(f"Search stopped after {ceiling:,} entries.")
                            pending.clear()
                            break
                        budget -= 1
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(Path(entry.path))
                        elif needle in entry.name.casefold() and entry.is_file(follow_symlinks=False):
                            path = Path(entry.path)
                            if path in matches:
                                continue
                            if len(matches) == limit:
                                notices.append(f"Showing only the first {limit} matches.")
                                pending.clear()
                                break
                            matches.add(path)
                    except OSError:
                        if "Some entries became unavailable." not in notices:
                            notices.append("Some entries became unavailable.")
        except (OSError, ValueError):
            if folder in roots:
                notices.append(f"Search folder unavailable: {display(folder)}")
            elif "Some subfolders could not be searched." not in notices:
                notices.append("Some subfolders could not be searched.")
    paths = tuple(sorted(matches, key=lambda p: (p.name.casefold(), str(p))))
    return SearchResult(paths, tuple(notices))


class Results:
    """Rows are valid only for the current query generation."""

    def __init__(self):
        self.generation = 0
        self.paths = ()

    def replace(self):
        self.generation += 1
        self.paths = ()
        return self.generation

    def publish(self, generation, paths):
        if generation != self.generation:
            return False
        self.paths = tuple(paths)
        return True

    def resolve(self, generation, index):
        if generation == self.generation and 0 <= index < len(self.paths):
            return self.paths[index]
        return None


@dataclass(frozen=True)
class State:
    pinned: tuple = ()
    recent: tuple = ()


class StateStore:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            mode = self.path.lstat().st_mode
        except FileNotFoundError:
            return State()
        if not stat.S_ISREG(mode):
            raise ValueError("Drawer state must be a regular file")
        data = read_json(self.path)
        if (not isinstance(data, dict) or set(data) != {"version", "pinned", "recent"}
                or type(data["version"]) is not int or data["version"] != 1):
            raise ValueError("Unrecognized drawer state format")

        def paths(key, limit):
            values = data[key]
            if not isinstance(values, list) or len(values) > limit:
                raise ValueError(f"Invalid drawer state: {key}")
            result = tuple(absolute_path(value) for value in values)
            if len(set(result)) != len(result):
                raise ValueError(f"Duplicate drawer state entry: {key}")
            return result

        return State(paths("pinned", MAX_PINS), paths("recent", MAX_RECENT))

    def _write(self, state):
        data = json.dumps({"version": 1, "pinned": list(map(str, state.pinned)),
                           "recent": list(map(str, state.recent))}).encode() + b"\n"
        if len(data) > MAX_JSON:
            raise ValueError("Drawer state exceeds the size limit")
        fd, temp = tempfile.mkstemp(prefix=".state-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(data)
                target.flush()
                os.fsync(target.fileno())
            # The rename is the commit point: never report a later cleanup
            # failure as though the previous state were still installed.
            os.replace(temp, self.path)
        except OSError:
            try:
                Path(temp).unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def update(self, transform):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Reload under the lock so another session's changes are not lost.
            prior = self.load()
            state = transform(prior)
            if state != prior:
                self._write(state)
            return state


IO_ERRORS = (OSError, ValueError)


def set_pin(store, roots, path, pin):
    if pin:
        validate_file(path, roots)

    def update(state):
        pins = state.pinned
        if pin and path not in pins:
            if len(pins) == MAX_PINS:
                raise ValueError("Pinned list is full; unpin a file first")
            pins += (path,)
        elif not pin:
            pins = tuple(item for item in pins if item != path)
        return State(pins, state.recent)

    return store.update(update)


@dataclass(frozen=True)
class OpenResult:
    state: State | None
    message: str


def open_file(store, roots, path, gio, run=subprocess.run):
    try:
        validate_file(path, roots)
    except IO_ERRORS:
        return OpenResult(None, "Cannot open this file: it is unavailable or outside the search folders.")
    try:
        result = run([gio, "open", "--", str(path)], capture_output=True, timeout=15)
        if result.returncode != 0:
            return OpenResult(None, "The desktop opener rejected this file.")
    except subprocess.TimeoutExpired:
        return OpenResult(None, "The desktop opener timed out; Recent was not changed.")
    except OSError:
        return OpenResult(None, "The desktop opener could not be started.")

    try:
        updated = store.update(lambda state: State(
            state.pinned, ((path,) + tuple(p for p in state.recent if p != path))[:MAX_RECENT],
        ))
    except IO_ERRORS:
        return OpenResult(None, "Opened, but Recent could not be saved.")
    return OpenResult(updated, "")
