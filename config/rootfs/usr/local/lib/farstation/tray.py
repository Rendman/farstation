"""Remove the native notification applet's drag handle through its D-Bus API."""
import threading
import sys
import xml.etree.ElementTree as ET

SERVICE = 'org.mate.panel.applet.NotificationAreaAppletFactory'
ROOT = '/org/mate/panel/applet/NotificationArea'
INTERFACE = 'org.mate.panel.applet.Applet'
HAS_HANDLE = 1 << 2


def remove_handles(call):
    xml = call(ROOT, 'org.freedesktop.DBus.Introspectable', 'Introspect', None)[0]
    nodes = ET.fromstring(xml).findall('node')
    if not any(node.get('name', '').isdecimal() for node in nodes):
        raise RuntimeError('No notification applet instances discovered at ' + ROOT)
    for node in nodes:
        child = node.get('name', '')
        if not child.isdecimal():
            continue
        path = ROOT + '/' + child
        flags = call(path, 'org.freedesktop.DBus.Properties', 'Get', (INTERFACE, 'Flags'))[0]
        if flags & HAS_HANDLE:
            call(path, 'org.freedesktop.DBus.Properties', 'Set', (INTERFACE, 'Flags', flags & ~HAS_HANDLE))
            # Confirm the applet accepted the change, rather than hiding its pixels.
            updated = call(path, 'org.freedesktop.DBus.Properties', 'Get', (INTERFACE, 'Flags'))[0]
            if updated & HAS_HANDLE:
                raise RuntimeError('Notification applet retained its handle flag')


def start():
    from gi.repository import Gio, GLib
    stop = threading.Event()

    def worker():
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

        def call(path, interface, method, values):
            params = None
            if method == 'Get':
                params = GLib.Variant('(ss)', values)
            elif method == 'Set':
                params = GLib.Variant('(ssv)', (values[0], values[1], GLib.Variant('u', values[2])))
            result = bus.call_sync(SERVICE, path, interface, method, params, None,
                                   Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
            return result.unpack()

        last_error = None
        while not stop.is_set():
            try:
                remove_handles(call)
                if last_error is not None:
                    print('FarStation tray: handle flag cleared and verified', file=sys.stderr, flush=True)
                last_error = None
            except (GLib.Error, ValueError, ET.ParseError, RuntimeError) as error:
                # Log changes once, including discovery failures, instead of
                # silently accepting an ineffective layout adjustment.
                message = str(error)
                if message != last_error:
                    print('FarStation tray: ' + message, file=sys.stderr, flush=True)
                last_error = message
            stop.wait(3)

    threading.Thread(target=worker, daemon=True, name='tray-layout').start()
    return stop
