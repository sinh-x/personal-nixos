"""Standalone GTK4 file drawer, launched as a floating Umbriel window."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk

APP_ID = "io.github.sinh_x.UmbrielFileDrawer"


class Drawer(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="Umbriel File Drawer")
        self.set_default_size(580, 360)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        body.set_margin_top(16)
        body.set_margin_bottom(16)
        body.set_margin_start(16)
        body.set_margin_end(16)
        self.set_child(body)

        self.query = Gtk.Entry(placeholder_text="Search files")
        body.append(self.query)
        for title in ("Pinned", "Recent"):
            body.append(Gtk.Label(label=title, xalign=0))

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key_pressed)
        self.add_controller(keys)

    def on_key_pressed(self, _controller, key, _code, _modifiers):
        if key == Gdk.KEY_Escape:
            self.close()
            return True
        return False


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = self.get_active_window() or Drawer(self)
        window.query.grab_focus()
        window.present()


if __name__ == "__main__":
    raise SystemExit(Application().run())
