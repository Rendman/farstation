import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('tray', Path(__file__).resolve().parents[1] / 'config/rootfs/usr/local/lib/farstation/tray.py')
tray = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tray)


class TrayTest(unittest.TestCase):
    def test_discovers_instance_preserves_expand_flags_and_verifies_change(self):
        flags = {23: 7, 24: 2}
        writes = []

        def call(path, interface, method, values):
            if method == 'Introspect':
                return ('<node><node name="23"/><node name="24"/><node name="invalid"/></node>',)
            instance = int(path.rsplit('/', 1)[1])
            if method == 'Get':
                return (flags[instance],)
            writes.append((instance, values[2]))
            flags[instance] = values[2]
            return ()

        tray.remove_handles(call)
        self.assertEqual(writes, [(23, 3)])
        tray.remove_handles(call)
        self.assertEqual(writes, [(23, 3)])

    def test_missing_instance_is_reported_instead_of_silent_success(self):
        with self.assertRaisesRegex(RuntimeError, 'No notification applet instances'):
            tray.remove_handles(lambda *args: ('<node/>',))
