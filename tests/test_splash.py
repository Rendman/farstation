from pathlib import Path
import re
import unittest

PROJECT = Path(__file__).resolve().parents[1]
ROOTFS = PROJECT / 'config/rootfs'
THEME = ROOTFS / 'usr/share/plymouth/themes/farstation'
SCRIPT = (THEME / 'farstation.script').read_text()
STAGES = re.findall(r'names\[\d\] = "(\w+)";', SCRIPT)


class SplashTest(unittest.TestCase):
    def test_every_stage_has_both_icons(self):
        self.assertEqual(STAGES, ['firmware', 'storage', 'devices', 'network', 'sound', 'desktop'])
        for stage in STAGES:
            for suffix in ('', '-dim'):
                self.assertTrue((THEME / f'icon-{stage}{suffix}.png').is_file(), stage + suffix)
        for image in re.findall(r'Image\("([\w.-]+\.png)"\)', SCRIPT):
            self.assertTrue((THEME / image).is_file(), image)

    def test_every_later_stage_is_reported_by_an_enabled_unit(self):
        configure = (ROOTFS / 'tmp/configure-image').read_text()
        enabled = re.search(r"for stage in \(([^)]*)\)", configure).group(1)
        self.assertEqual(re.findall(r"'(\w+)'", enabled), STAGES[1:])   # the kernel stage is lit from the start
        self.assertIn('*SPLASH_UNITS', configure)
        for stage in STAGES[1:]:
            unit = (ROOTFS / f'etc/systemd/system/farstation-splash-{stage}.service').read_text()
            self.assertIn(f'ExecStart=-/usr/bin/plymouth update --status={stage}\n', unit)
            self.assertIn('ConditionKernelCommandLine=splash\n', unit)
            self.assertIn('[Install]\nWantedBy=', unit)

    def test_desktop_stage_comes_before_the_splash_ends(self):
        unit = (ROOTFS / 'etc/systemd/system/farstation-splash-desktop.service').read_text()
        self.assertIn('Before=lightdm.service plymouth-quit.service\n', unit)

    def test_theme_selected_and_shipped(self):
        self.assertIn('Theme=farstation\n', (ROOTFS / 'etc/plymouth/plymouthd.conf').read_text())
        descriptor = (THEME / 'farstation.plymouth').read_text()
        self.assertIn('ModuleName=script\n', descriptor)
        self.assertIn('ScriptFile=/usr/share/plymouth/themes/farstation/farstation.script\n', descriptor)
        packages = (PROJECT / 'config/packages.txt').read_text().split()
        self.assertIn('plymouth', packages)
        self.assertIn('plymouth-label', packages)   # text: messages and the shutdown caption

    def test_every_boot_entry_shows_the_splash(self):
        for name in ('grub.cfg', 'grub-installer.cfg'):
            lines = [line for line in (PROJECT / 'config' / name).read_text().splitlines()
                     if line.strip().startswith('linux ')]
            self.assertTrue(lines)
            for line in lines:
                options = line.split()
                for option in ('quiet', 'splash', 'plymouth.ignore-serial-consoles'):
                    self.assertIn(option, options)
                # The serial console stays last (it is the system console), so the splash must ignore it.
                self.assertEqual(options[-1], 'console=ttyS0,115200')

    def test_script_assigns_shared_state_globally(self):
        """In Plymouth scripts an assignment inside a function makes a local unless it says global."""
        for body in re.findall(r'fun \w+\([^)]*\) \{(.*?)\n\}', SCRIPT, re.S):
            for name in ('reached', 'glow', 'message_sprite'):
                self.assertNotRegex(body, rf'(?<![.\w]){name}(\[i\])? =(?!=)')


if __name__ == '__main__':
    unittest.main()
