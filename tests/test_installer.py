import importlib.machinery
import importlib.util
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
ROOTFS = PROJECT / 'config/rootfs'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, 'path', [str(PROJECT / 'scripts'), *sys.path]):
        loader.exec_module(module)
    return module


installer = load('farstation_installer', ROOTFS / 'usr/local/bin/farstation-installer')
builder = load('image_builder_installer', PROJECT / 'scripts/build-image')
GIB = 1 << 30


def disk(name, size, children=None, **extra):
    return {'name': name, 'type': 'disk', 'size': size, 'ro': False, 'children': children, **extra}


def farstation_parts(slot=2147483648):
    return [{'name': f'p{i}', 'type': 'part', 'partlabel': label, 'size': size}
            for i, (label, size) in enumerate([('FAR_EFI', 256 << 20), ('FAR_A', slot), ('FAR_B', slot),
                                               ('persistence', GIB)], 1)]


class InstallerTest(unittest.TestCase):
    def test_installer_mode_only_from_the_stick(self):
        self.assertTrue(installer.installer_mode('boot=live farstation.installer=1 console=tty0'))
        self.assertFalse(installer.installer_mode('boot=live farstation.slot=A'))
        self.assertFalse(installer.installer_mode('farstation.installer=10'))

    def test_candidates_skip_stick_small_readonly_and_virtual_disks(self):
        devices = [disk('sda', 32 * GIB), disk('mmcblk0', 58 * GIB), disk('mmcblk0boot0', 4 << 20),
                   disk('loop0', 8 * GIB), disk('zram0', 8 * GIB), disk('sr0', 8 * GIB),
                   disk('nvme0n1', 256 * GIB, ro=True), disk('sdb', 4 * GIB),
                   {'name': 'sda1', 'type': 'part', 'size': 8 * GIB}]
        names = [d['name'] for d in installer.candidates(devices, 'sda')]
        self.assertEqual(names, ['mmcblk0'])

    def test_keep_offered_only_for_a_farstation_layout(self):
        self.assertTrue(installer.has_farstation(disk('mmcblk0', 58 * GIB, farstation_parts())))
        self.assertFalse(installer.has_farstation(disk('mmcblk0', 58 * GIB, farstation_parts(GIB))))
        self.assertFalse(installer.has_farstation(disk('mmcblk0', 58 * GIB, farstation_parts()[:3])))
        self.assertFalse(installer.has_farstation(disk('sda', 58 * GIB)))

    def test_describe(self):
        self.assertEqual(installer.describe(disk('mmcblk0', 62_500_000_000, tran='mmc', model=None)),
                         'Built-in eMMC, 62 GB (mmcblk0)')
        self.assertIn('— USB', installer.describe(disk('sdb', 64 * GIB, tran='usb', model='Flash  Drive')))

    def test_stick_layout_matches_its_boot_configuration(self):
        partitions, total = builder.installer_layout(2048)
        (esp, *_), (payload, _, start, end) = partitions
        self.assertEqual(end - start, 2048)            # FAR_INSTALL is exactly a slot: copied into A and B
        self.assertLess(total * 1048576, 4_000_000_000)  # fits a 4 GB stick
        embedded = (PROJECT / 'config/grub-installer-embedded.cfg').read_text()
        menu = (PROJECT / 'config/grub-installer.cfg').read_text()
        self.assertIn(f'--label {esp} ', embedded)
        self.assertLessEqual(len(esp), 11)             # FAT label limit
        self.assertIn(f'--label {payload} ', menu)
        self.assertIn(f'live-media=/dev/disk/by-partlabel/{payload} ', menu)
        self.assertIn('farstation.installer=1', menu)
        self.assertNotIn(' persistence ', menu.split('linux', 1)[1].split('\n', 1)[0] + ' ')

    def test_install_script_matches_the_image_layout(self):
        script = (ROOTFS / 'usr/local/sbin/farstation-install').read_text()
        config = dict(line.split('=', 1) for line in (PROJECT / 'config/build.conf').read_text().splitlines()
                      if '=' in line and not line.startswith('#'))
        self.assertIn(f'size={config["ESP_MIB"]}MiB, type=uefi, name=FAR_EFI', script)
        self.assertEqual(script.count(f'size={config["SLOT_MIB"]}MiB, type=linux'), 2)
        self.assertIn(f'MIN_BYTES=$(({config["DISK_MIB"]} * 1048576))', script)
        self.assertEqual(installer.MIN_BYTES, int(config['DISK_MIB']) * 1048576)
        self.assertIn("== FAR_INSTALL", script)
        self.assertIn('farstation.installer=1', script)
        names = re.search(r"\[\[ \$names == '([^']*) ' \]\]", script).group(1).split()
        self.assertEqual(names, installer.FARSTATION_PARTS)

    def test_installer_programs_executable_and_autostarted(self):
        configure = (ROOTFS / 'tmp/configure-image').read_text()
        self.assertIn("'sbin/farstation-install'", configure)
        self.assertIn("'bin/farstation-installer'", configure)
        autostart = (ROOTFS / 'etc/xdg/autostart/farstation-installer.desktop').read_text()
        self.assertIn('Exec=/usr/local/bin/farstation-installer\n', autostart)
        self.assertIn('efibootmgr', (PROJECT / 'config/packages.txt').read_text().split())


if __name__ == '__main__':
    unittest.main()
