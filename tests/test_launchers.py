from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
from pathlib import Path
import re
import sys
import types
import unittest

PROJECT = Path(__file__).resolve().parents[1]
ROOTFS = PROJECT / 'config/rootfs'


class LauncherTest(unittest.TestCase):
    def test_launcher_programs_made_executable(self):
        """Every /usr/local program a FarStation launcher runs is on configure-image's chmod 755 list: GLib
        won't load a launcher whose program isn't executable, and the menu applet then lost the entry
        (once, with an older applet, the whole top panel)."""
        configure = (ROOTFS / 'tmp/configure-image').read_text()
        for desktop in (ROOTFS / 'usr/share/applications').glob('*.desktop'):
            m = re.search(r'^Exec=(/usr/local/\S+)', desktop.read_text(), re.M)
            if not m:
                continue
            name = m.group(1)[len('/usr/local/'):]
            self.assertIn(f"'{name}'", configure, f'{desktop.name}: {m.group(1)} is not made executable')

    def test_menu_survives_unusable_launcher(self):
        menu = (ROOTFS / 'usr/local/bin/farstation-menu').read_text()
        self.assertIn('except TypeError', menu)


class _Item:
    def __init__(self, label=None):
        self.label, self.submenu = label, None
    def set_submenu(self, menu): self.submenu = menu
    def connect(self, *_args): pass


class _Separator(_Item):
    pass


class _Menu:
    def __init__(self): self.children = []
    def append(self, item): self.children.append(item)
    def get_children(self): return list(self.children)


def load_menu(installed):
    """farstation-menu with stand-ins for GTK and GLib; installed: the launchers that load."""
    gtk = types.SimpleNamespace(MenuItem=_Item, SeparatorMenuItem=_Separator, Menu=_Menu, MenuBar=_Menu)
    gio = types.SimpleNamespace(DesktopAppInfo=types.SimpleNamespace(
        new=lambda name: object() if name in installed else None))
    repo = types.SimpleNamespace(Gio=gio, Gtk=gtk, MatePanelApplet=None)
    gi = types.SimpleNamespace(require_version=lambda *_: None, repository=repo)
    saved = {k: sys.modules.get(k) for k in ('gi', 'gi.repository')}
    sys.modules.update({'gi': gi, 'gi.repository': repo})
    try:
        path = str(ROOTFS / 'usr/local/bin/farstation-menu')
        spec = spec_from_loader('farstation_menu', SourceFileLoader('farstation_menu', path))
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for k, v in saved.items():
            if v is None: sys.modules.pop(k, None)
            else: sys.modules[k] = v


def shape(menu):
    return [('-' if isinstance(i, _Separator) else (i.label, shape(i.submenu)) if i.submenu else i.label)
            for i in menu.get_children()]


class MenuTest(unittest.TestCase):
    ALL = {'farstation-horizon.desktop', 'farpoint.desktop', 'farstation-browser.desktop',
           'farstation-terminal.desktop', 'farstation-settings.desktop', 'farstation-about.desktop'}

    def test_tools_flyout_holds_the_browser_and_terminal(self):
        menu = load_menu(self.ALL)
        self.assertEqual(shape(menu.build_menu(menu.MENUS['Applications'], None)),
                         ['Omnissa Horizon', 'Farpoint', '-', ('Tools', ['Web Browser', 'Terminal'])])
        self.assertEqual(shape(menu.build_menu(menu.MENUS['System'], None)), ['Settings', '-', 'About FarStation'])

    def test_missing_launchers_leave_no_empty_flyout_or_stray_separator(self):
        menu = load_menu(self.ALL - {'farstation-browser.desktop'})
        self.assertEqual(shape(menu.build_menu(menu.MENUS['Applications'], None)),
                         ['Omnissa Horizon', 'Farpoint', '-', ('Tools', ['Terminal'])])
        menu = load_menu(self.ALL - {'farstation-browser.desktop', 'farstation-terminal.desktop'})
        self.assertEqual(shape(menu.build_menu(menu.MENUS['Applications'], None)), ['Omnissa Horizon', 'Farpoint'])
        menu = load_menu({'farstation-terminal.desktop', 'farstation-about.desktop'})
        self.assertEqual(shape(menu.build_menu(menu.MENUS['Applications'], None)), [('Tools', ['Terminal'])])
        self.assertEqual(shape(menu.build_menu(menu.MENUS['System'], None)), ['About FarStation'])


class BrowserTest(unittest.TestCase):
    def test_browser_installed_with_its_launcher_and_policies(self):
        packages = (PROJECT / 'config/packages.txt').read_text().split()
        self.assertIn('firefox-esr', packages)
        launcher = (ROOTFS / 'usr/share/applications/farstation-browser.desktop').read_text()
        self.assertIn('Exec=/usr/bin/firefox-esr %u\n', launcher)
        icon = re.search(r'^Icon=(\S+)', launcher, re.M).group(1)
        self.assertTrue((ROOTFS / icon.lstrip('/')).is_file())
        # Debian's /usr/lib/firefox-esr/distribution is a symlink to this folder: copying a folder over that
        # symlink fails the build, so the file goes where the link points.
        self.assertFalse((ROOTFS / 'usr/lib/firefox-esr').exists())
        policies = json.loads((ROOTFS / 'usr/share/firefox-esr/distribution/policies.json').read_text())['policies']
        for name in ('DisableTelemetry', 'DisableFirefoxStudies', 'DisableAppUpdate', 'DontCheckDefaultBrowser'):
            self.assertIs(policies[name], True, name)
        # No Firefox Suggest: its database is ~32 MB of the persistent overlay, and typing goes to Mozilla.
        self.assertEqual(policies['FirefoxSuggest'], {'WebSuggestions': False, 'SponsoredSuggestions': False,
                                                      'ImproveSuggest': False, 'Locked': True})
        self.assertEqual(policies['Preferences']['browser.urlbar.quicksuggest.enabled'],
                         {'Value': False, 'Status': 'locked'})
        # No disk cache: the profile lives in the persistent overlay (/home), which stays small.
        self.assertEqual(policies['Preferences']['browser.cache.disk.enable'], {'Value': False, 'Status': 'locked'})

    def test_profile_persists(self):
        self.assertIn('/home union', (PROJECT / 'config/persistence.conf').read_text().splitlines())


if __name__ == '__main__':
    unittest.main()
