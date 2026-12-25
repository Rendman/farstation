"""GTK 3 appliance dialogs with asynchronous privileged operations."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk


def message(parent, title, text, error=False):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                               message_type=Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO,
                               buttons=Gtk.ButtonsType.OK, text=title)
    dialog.format_secondary_text(text)
    dialog.run()
    dialog.destroy()


def run_operation(title, description, command, success_text, outcome=None):
    """outcome (a dict), if given, gets 'ok' when the operation ends."""
    window = Gtk.Window(title=title)
    window.set_default_size(480, 140)
    window.set_position(Gtk.WindowPosition.CENTER)
    window.set_resizable(False)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    box.set_border_width(20)
    window.add(box)
    label = Gtk.Label(label=description)
    label.set_line_wrap(True)
    box.pack_start(label, False, False, 0)
    bar = Gtk.ProgressBar()
    bar.set_show_text(True)
    bar.set_text('Working…')
    box.pack_start(bar, False, False, 0)
    # Closing the window must never hide an ongoing disk write.
    window.connect('delete-event', lambda *_: True)
    window.show_all()
    state = {'finished': False}

    def pulse():
        if state['finished']:
            return GLib.SOURCE_REMOVE
        bar.pulse()
        return GLib.SOURCE_CONTINUE

    timer = GLib.timeout_add(100, pulse)

    def finish(ok, output):
        state['finished'] = True
        if outcome is not None:
            outcome['ok'] = ok
        GLib.source_remove(timer)
        bar.set_fraction(1 if ok else 0)
        bar.set_text('Complete' if ok else 'Failed')
        message(window, title + (' Complete' if ok else ' Failed'),
                success_text if ok else (output.strip()[-6000:] or 'The operation failed without an error message.'),
                error=not ok)
        window.destroy()
        Gtk.main_quit()

    def completed(process, result, *_data):
        try:
            _ok, output, _error = process.communicate_utf8_finish(result)
            finish(process.get_successful(), output)
        except GLib.Error as error:
            finish(False, str(error))

    def start():
        try:
            process = Gio.Subprocess.new(command, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
            process.communicate_utf8_async(None, None, completed)
        except GLib.Error as error:
            finish(False, str(error))
        return GLib.SOURCE_REMOVE

    # Paint the progress window before launching the privileged worker.
    GLib.timeout_add(100, start)
    Gtk.main()
