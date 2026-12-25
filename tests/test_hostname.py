import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('hostname_helper', str(PROJECT / 'config/rootfs/usr/local/sbin/farstation-hostname'))
spec = importlib.util.spec_from_loader(loader.name, loader)
helper = importlib.util.module_from_spec(spec)
loader.exec_module(helper)


class HostnameTest(unittest.TestCase):
    def test_physical_adapter_preference_and_permanent_address(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, bus in [('enusb', 'usb1'), ('eno1', 'pci1'), ('wlan0', 'pci2')]:
                (root / bus).mkdir()
                (root / name).mkdir()
                (root / name / 'device').symlink_to(root / bus)
            (root / 'wlan0/wireless').mkdir()
            links = [{'ifname': name, 'link_type': 'ether', 'address': mac} for name, mac in
                     [('enusb', '00:11:22:aa:bb:cc'), ('wlan0', '00:11:22:dd:ee:ff'), ('eno1', '02:11:22:00:00:01')]]
            links[-1]['permaddr'] = '00:11:22:12:34:56'
            self.assertEqual(helper.choose_mac(links, root), '00:11:22:12:34:56')
            self.assertEqual(helper.choose_mac(list(reversed(links)), root), '00:11:22:12:34:56')

    def test_virtual_or_missing_adapter_cannot_define_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                helper.choose_mac([{'ifname': 'veth0', 'link_type': 'ether', 'address': '02:11:22:33:44:55'}], Path(directory))
