"""Standalone GTK4 file drawer, launched as a floating Umbriel window."""

import sys
from threading import Condition, Event, Thread

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from drawer import (DEFAULT_MAX_ENTRIES, IO_ERRORS, Results, State, StateStore,
                    display, load_max_entries, load_roots, open_file, search,
                    set_pin, xdg_file)

APP_ID = "io.github.sinh_x.UmbrielFileDrawer"


class SearchWorker:
    """One worker with one replaceable pending query. Nothing scans on startup."""

    def __init__(self, roots, budget, deliver):
        self.roots = roots
        self.budget = budget
        self.deliver = deliver
        self.condition = Condition()
        self.pending = None
        self.stopped = False
        Thread(target=self.run, daemon=True).start()

    def submit(self, generation, query, cancelled):
        with self.condition:
            self.pending = (generation, query, cancelled)
            self.condition.notify()

    def stop(self):
        with self.condition:
            self.stopped = True
            self.condition.notify()

    def run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None or self.stopped)
                if self.stopped:
                    return
                generation, query, cancelled = self.pending
                self.pending = None
            result = search(self.roots, query, cancelled, budget=self.budget)
            if not cancelled.is_set():
                GLib.idle_add(self.deliver, generation, result)


class Drawer(Gtk.ApplicationWindow):
    def __init__(self, application, gio):
        super().__init__(application=application, title="Umbriel File Drawer")
        self.gio = gio
        self.set_default_size(580, 360)
        self.results = Results()
        self.cancelled = Event()
        self.debounce = 0
        self.closed = self.busy = False
        self.store = StateStore(xdg_file("XDG_STATE_HOME", ".local/state", "state.json"))
        self.state_error = self.root_error = self.search_error = ""
        try:
            self.state = self.store.load()
        except IO_ERRORS:
            self.state = State()
            self.state_error = "Drawer state could not be read. Existing data will not be overwritten."
        roots_path = xdg_file("XDG_CONFIG_HOME", ".config", "roots.json")
        try:
            self.roots = load_roots(roots_path)
        except IO_ERRORS:
            self.roots = ()
            self.root_error = "Cannot read roots.json. Use a JSON list of absolute folder paths."
        search_path = roots_path.with_name("search.json")
        try:
            budget = load_max_entries(search_path)
        except IO_ERRORS:
            budget = DEFAULT_MAX_ENTRIES
            self.search_error = f"Invalid search.json. Using the default {budget:,}-entry limit."
        self.worker = SearchWorker(self.roots, budget, self.show_search)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.set_margin_top(16)
        body.set_margin_bottom(16)
        body.set_margin_start(16)
        body.set_margin_end(16)
        self.set_child(body)

        self.query = Gtk.Entry(placeholder_text="Search filenames")
        self.query.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "edit-clear-symbolic")
        self.query.connect("icon-release", lambda *_: self.query.set_text(""))
        self.query.connect("changed", self.change_query)
        self.query.connect("activate", lambda *_: self.open_selection())
        body.append(self.query)

        self.warning = self.message_label(body)
        self.update_warning()
        self.search_message = self.message_label(body)
        self.rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=False)
        self.rows.connect("row-selected", lambda *_: self.update_actions())
        self.rows.connect("row-activated", lambda _box, row: self.open_selection(row))
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll.set_child(self.rows)
        body.append(self.scroll)

        self.status = self.message_label(body)
        actions = Gtk.Box(spacing=8)
        self.pin = Gtk.Button(label="Pin")
        self.pin.connect("clicked", lambda *_: self.toggle_pin())
        self.open = Gtk.Button(label="Open")
        self.open.connect("clicked", lambda *_: self.open_selection())
        actions.append(self.open)
        actions.append(self.pin)
        hint = Gtk.Label(label="↑ ↓ Select   Enter Open   Ctrl+P Pin/Unpin   Esc Close", wrap=True)
        hint.add_css_class("dim-label")
        actions.append(hint)
        body.append(actions)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key_pressed)
        self.add_controller(keys)
        self.connect("close-request", self.on_close)
        self.show_groups()

    @staticmethod
    def message_label(body):
        label = Gtk.Label(xalign=0, wrap=True, visible=False, selectable=False)
        body.append(label)
        return label

    @staticmethod
    def message(label, text):
        label.set_label(text)
        label.set_visible(bool(text))

    def update_warning(self):
        self.message(self.warning, "\n".join(filter(None, (
            self.root_error, self.search_error, self.state_error,
        ))))

    def on_close(self, _window):
        if self.busy:
            return True
        self.closed = True
        self.cancelled.set()
        if self.debounce:
            GLib.source_remove(self.debounce)
            self.debounce = 0
        self.worker.stop()
        return False

    def change_query(self, entry):
        self.cancelled.set()
        self.cancelled = Event()
        generation = self.results.replace()
        self.rows.remove_all()
        self.update_actions()
        if not self.busy:
            self.message(self.status, "")
        if self.debounce:
            GLib.source_remove(self.debounce)
            self.debounce = 0
        query = entry.get_text()
        if not query:
            self.show_groups()
            return
        self.message(self.search_message, "Searching…")
        self.debounce = GLib.timeout_add(110, self.submit_search, generation, query, self.cancelled)

    def submit_search(self, generation, query, cancelled):
        self.debounce = 0
        self.worker.submit(generation, query, cancelled)
        return GLib.SOURCE_REMOVE

    def show_search(self, generation, result):
        if not self.closed and self.results.publish(generation, result.paths):
            self.message(self.search_message, "\n".join(result.notices) or (
                "" if result.paths else "No matching files."
            ))
            self.render((("Search", result.paths, None),))
        return GLib.SOURCE_REMOVE

    def show_groups(self):
        self.message(self.search_message, "")
        self.results.publish(self.results.replace(), self.state.pinned + self.state.recent)
        self.render((("Pinned", self.state.pinned, "No pinned files."),
                     ("Recent", self.state.recent, "No files opened through this drawer.")))

    def render(self, groups):
        self.rows.remove_all()
        index = 0
        first = None
        for title, paths, empty in groups:
            heading = Gtk.Label(label=title, xalign=0, margin_top=8, margin_bottom=4)
            heading.add_css_class("heading")
            self.add_static(heading)
            if not paths and empty:
                label = Gtk.Label(label=empty, xalign=0)
                label.add_css_class("dim-label")
                self.add_static(label)
            for path in paths:
                row = Gtk.ListBoxRow()
                row.selection_id = (self.results.generation, index)
                index += 1
                row.set_tooltip_text(display(path))
                text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=4, margin_bottom=4)
                text.append(Gtk.Label(label=display(path.name), xalign=0, ellipsize=Pango.EllipsizeMode.END))
                parent = Gtk.Label(label=display(path.parent), xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
                parent.add_css_class("dim-label")
                text.append(parent)
                row.set_child(text)
                self.rows.append(row)
                if first is None:
                    first = row
        self.rows.select_row(first)
        self.scroll.get_vadjustment().set_value(0)
        self.update_actions()

    def add_static(self, child):
        row = Gtk.ListBoxRow(selectable=False, activatable=False, focusable=False)
        row.set_child(child)
        self.rows.append(row)

    def selection(self, row=None):
        if row is None:
            row = self.rows.get_selected_row()
        if row is not None and hasattr(row, "selection_id"):
            return self.results.resolve(*row.selection_id)
        return None

    def update_actions(self):
        path = self.selection()
        available = path is not None and not self.busy
        self.pin.set_sensitive(available)
        self.open.set_sensitive(available)
        self.pin.set_label("Unpin" if path in self.state.pinned else "Pin")

    def move_selection(self, step):
        row = self.rows.get_selected_row()
        index = row.get_index() if row is not None else (-1 if step > 0 else self.count_rows())
        while candidate := self.rows.get_row_at_index(index + step):
            index += step
            if candidate.get_selectable():
                self.rows.select_row(candidate)
                adjustment = self.scroll.get_vadjustment()
                area = candidate.get_allocation()
                adjustment.clamp_page(area.y, area.y + area.height)
                return

    def count_rows(self):
        last = self.rows.get_last_child()
        return last.get_index() + 1 if last is not None else 0

    def on_key_pressed(self, _controller, key, _code, modifiers):
        if key == Gdk.KEY_Escape:
            self.close()
            return True
        if key in (Gdk.KEY_p, Gdk.KEY_P) and modifiers & Gdk.ModifierType.CONTROL_MASK:
            self.toggle_pin()
            return True
        focus = self.get_focus()
        if key in (Gdk.KEY_Down, Gdk.KEY_Up) and focus and (focus == self.query or focus.is_ancestor(self.query)):
            self.move_selection(1 if key == Gdk.KEY_Down else -1)
            return True
        return False

    def toggle_pin(self):
        path = self.selection()
        if path is None or self.busy:
            return
        pin = path not in self.state.pinned

        def change():
            try:
                state = set_pin(self.store, self.roots, path, pin)
                return state, "Pinned." if pin else "Unpinned.", False
            except IO_ERRORS as exc:
                return None, f"Pin change not saved: {display(exc)}", False

        self.start_action("Saving pin change…", change)

    def open_selection(self, row=None):
        path = self.selection(row)
        if path is None or self.busy:
            return

        def dispatch():
            result = open_file(self.store, self.roots, path, self.gio)
            return result.state, result.message, not result.message

        self.start_action("Opening…", dispatch)

    def start_action(self, message, action):
        self.busy = True
        self.update_actions()
        self.message(self.status, message)

        def run():
            GLib.idle_add(self.end_action, *action())

        Thread(target=run, daemon=True).start()

    def end_action(self, state, message, should_close):
        self.busy = False
        if state is not None:
            self.state = state
            self.state_error = ""
            self.update_warning()
            if not self.query.get_text():
                self.show_groups()
        self.update_actions()
        self.message(self.status, message)
        if should_close:
            self.close()
        return GLib.SOURCE_REMOVE


class Application(Gtk.Application):
    def __init__(self, gio):
        super().__init__(application_id=APP_ID)
        self.gio = gio

    def do_activate(self):
        window = self.get_active_window() or Drawer(self, self.gio)
        window.query.grab_focus()
        window.present()


if __name__ == "__main__":
    raise SystemExit(Application(sys.argv[1]).run([]))
