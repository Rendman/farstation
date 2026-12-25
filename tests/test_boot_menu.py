from pathlib import Path
import re
import tempfile
import unittest

from test_installer import PROJECT, builder

THEME = PROJECT / 'config/boot-theme'


class BootMenuTest(unittest.TestCase):
    def test_slot_version_file(self):
        self.assertEqual(builder.slot_version_cfg('0.1.42'), 'set slot_version="0.1.42"\nset slot_confirms=1\n')
        self.assertEqual(builder.slot_version_cfg('0.1.42-dirty'), 'set slot_version="0.1.42-dirty"\nset slot_confirms=1\n')
        for bad in ('', '0.1.42"; reboot; "', '0.1 42', '$x'):
            with self.assertRaises(ValueError):
                builder.slot_version_cfg(bad)

    def test_theme_fonts_are_the_built_ones(self):
        """Every font theme.txt names is one boot_fonts makes and load.cfg loads."""
        built = {name: (ttf, size) for name, ttf, size, _ in builder.BOOT_FONTS}
        loaded = re.search(r'for font in ([^;]+);', (THEME / 'load.cfg').read_text()).group(1).split()
        self.assertEqual(sorted(loaded), sorted(built))
        def grub_name(ttf, size):
            family = 'DejaVu Sans Mono' if 'Mono' in ttf else 'DejaVu Sans'
            return f'{family} {"Bold" if "Bold" in ttf else "Regular"} {size}'
        named = {grub_name(ttf, size) for ttf, size in built.values()}
        used = set(re.findall(r'"(DejaVu Sans(?: Mono)? \w+ \d+)"', (THEME / 'theme.txt').read_text()))
        used |= set(re.findall(r'gfxterm_font="([^"]+)"', (THEME / 'load.cfg').read_text()))
        self.assertIn('DejaVu Sans Mono Regular 14', used)
        self.assertLessEqual(used, named)

    def test_theme_images_exist(self):
        theme = (THEME / 'theme.txt').read_text()
        self.assertTrue((THEME / re.search(r'desktop-image: "([^"]+)"', theme).group(1)).is_file())
        style = re.search(r'selected_item_pixmap_style = "([^"]+)"', theme).group(1)
        for part in ('c', 'w', 'e'):
            self.assertTrue((THEME / style.replace('*', part)).is_file())

    def test_both_menus_load_the_theme_and_keep_their_entries(self):
        device = (PROJECT / 'config/grub.cfg').read_text()
        stick = (PROJECT / 'config/grub-installer.cfg').read_text()
        for cfg in (device, stick):
            self.assertIn('source ($esp)/EFI/farstation/theme/load.cfg', cfg)
            self.assertLess(cfg.index('theme/load.cfg'), cfg.index('menuentry'))
        self.assertEqual(re.findall(r'--id (\S+) \{', device), ['slot-a', 'slot-b', 'safe'])   # safe: boot counter
        self.assertIn('source ($esp)/EFI/farstation/active.cfg', device)   # farstation-update's switch
        self.assertIn('set timeout=3', device)
        self.assertEqual(re.findall(r'--id (\S+) \{', stick), ['install'])

    def test_boot_theme_sets_the_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            (root / 'tmp/boot-fonts').mkdir(parents=True)
            for name, *_ in builder.BOOT_FONTS:
                (root / f'tmp/boot-fonts/{name}.pf2').write_bytes(b'PFF2')
            target = Path(tmp) / 'esp/theme'
            builder.boot_theme(root, target, 'Install FarStation')
            theme = (target / 'theme.txt').read_text()
            self.assertIn('text = "Install FarStation"', theme)
            self.assertNotIn(builder.BOOT_HEADING, theme)
            self.assertTrue((target / 'load.cfg').is_file() and (target / 'dejavu_bold_32.pf2').is_file())

    def test_smooth_handoff_to_the_kernel(self):
        """The menu uses the monitor's own mode (no mode switch when the kernel takes over), and GRUB's text
        terminal fills the screen over the wallpaper instead of a black box, in a font small screens fit."""
        load = (THEME / 'load.cfg').read_text()
        self.assertIn('set gfxmode=auto\n', load)
        self.assertLess(load.index('set gfxterm_font='), load.index('terminal_output gfxterm'))
        self.assertIn('background_image -m stretch $theme_dir/background.png', load)
        theme = (THEME / 'theme.txt').read_text()
        for line in ('terminal-left: "0"', 'terminal-top: "0"', 'terminal-width: "100%"',
                     'terminal-height: "100%"', 'terminal-border: "0"'):
            self.assertIn(line + '\n', theme)
        self.assertIn('0x2500-0x257f', builder.BOOT_FONT_RANGE)   # the editor's box-drawing border


if __name__ == '__main__':
    unittest.main()
