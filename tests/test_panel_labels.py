import configparser
import gettext
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalog', PROJECT / 'scripts/compile_translations.py')
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)


class PanelLabelsTest(unittest.TestCase):
    def test_catalog_disables_username(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'mate-panel.mo'
            catalog.write_catalog(json.loads((PROJECT / 'config/panel-labels.json').read_text()), path)
            with path.open('rb') as stream:
                translations = gettext.GNUTranslations(stream)
            self.assertEqual(translations.pgettext('panel:showusername', '1'), '0')
            self.assertEqual(translations.gettext('Unmodified label'), 'Unmodified label')


class SessionDefaultsTest(unittest.TestCase):
    def test_account_dialog_countdown_disabled_at_mate_schema_path(self):
        defaults = PROJECT / 'config/rootfs/etc/dconf/db/local.d'
        settings = configparser.ConfigParser()
        settings.read(defaults / '00-farstation')
        self.assertEqual(settings.getint('org/mate/desktop/session', 'logout-timeout'), 0)
        locks = (defaults / 'locks/03-desktop-defaults').read_text().splitlines()
        self.assertIn('/org/mate/desktop/session/logout-timeout', locks)
