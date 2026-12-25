import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'scripts'))
import farpoint  # noqa: E402


def make_bundle(path, files=None, manifest=None, extra=None):
    """A bundle tarball like deploy/farstation/make-bundle's."""
    files = files if files is not None else {
        'install.sh': b'#!/bin/sh\necho installed "$@"\n', 'packages.txt': b'# runtime\nlibopus0\nlibssl3t64\n',
        'farpoint-client': b'\x7fELF fake', 'farpoint.desktop': b'[Desktop Entry]\n'}
    if manifest is None:
        manifest = {'format': 2, 'target': 'debian13-amd64', 'version': '0.1.1', 'built': 100,
                    'files': {n: hashlib.sha256(d).hexdigest() for n, d in files.items()}}
    with tarfile.open(path, 'w') as tar:
        def add(name, data):
            info = tarfile.TarInfo('farpoint/' + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for n, d in files.items():
            add(n, d)
        add('farpoint-bundle.json', json.dumps(manifest).encode())
        for info, data in (extra or []):
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    return path


class FarpointBundleTest(unittest.TestCase):
    def test_valid_bundle_extracts_with_packages(self):
        with tempfile.TemporaryDirectory() as d:
            b = farpoint.extract(make_bundle(Path(d) / 'b.tar'), Path(d) / 'out')
            self.assertEqual(b['version'], '0.1.1')
            self.assertEqual(b['packages'], ['libopus0', 'libssl3t64'])
            self.assertTrue((b['dir'] / 'install.sh').is_file())

    def test_digest_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            files = {'install.sh': b'x', 'packages.txt': b'', 'farpoint-client': b'c', 'farpoint.desktop': b'd'}
            m = {'format': 2, 'target': 'debian13-amd64', 'files': {n: hashlib.sha256(v).hexdigest() for n, v in files.items()}}
            m['files']['farpoint-client'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'does not match'):
                farpoint.extract(make_bundle(Path(d) / 'b.tar', files, m), Path(d) / 'out')

    def test_unlisted_file_and_wrong_format_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            info = tarfile.TarInfo('farpoint/stowaway')
            info.size = 1
            with self.assertRaisesRegex(ValueError, 'differ'):
                farpoint.extract(make_bundle(Path(d) / 'a.tar', extra=[(info, b'x')]), Path(d) / 'out')
            with self.assertRaisesRegex(ValueError, 'format 2'):
                farpoint.extract(make_bundle(Path(d) / 'b.tar', manifest={'format': 1, 'target': 'debian13-amd64'}),
                                 Path(d) / 'out')

    def test_links_and_escapes_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            link = tarfile.TarInfo('farpoint/evil')
            link.type = tarfile.SYMTYPE
            link.linkname = '/etc/shadow'
            with self.assertRaisesRegex(ValueError, 'not a regular file'):
                farpoint.extract(make_bundle(Path(d) / 'a.tar', extra=[(link, None)]), Path(d) / 'out')
            escape = tarfile.TarInfo('farpoint/../../escape')
            escape.size = 1
            with self.assertRaisesRegex(ValueError, 'unexpected path'):
                farpoint.extract(make_bundle(Path(d) / 'b.tar', extra=[(escape, b'x')]), Path(d) / 'out')

    def test_missing_bundle_explains_how_to_make_it(self):
        with self.assertRaisesRegex(ValueError, 'make-bundle'):
            farpoint.bundle_path({'FARPOINT_BUNDLE': 'nowhere/none.tar'}, PROJECT)

    def test_install_runs_firmware_mode_in_chroot_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as d:
            b = farpoint.extract(make_bundle(Path(d) / 'b.tar'), Path(d) / 'out')
            root = Path(d) / 'root'
            (root / 'tmp').mkdir(parents=True)
            calls = []
            farpoint.install(root, b, ['farstation', 'farpoint-dev'], run=lambda a, check: calls.append(a))
            self.assertEqual(calls, [['chroot', str(root), 'sh', '/tmp/farpoint-bundle/install.sh', '--firmware',
                                      'farstation', 'farpoint-dev']])
            self.assertFalse((root / 'tmp/farpoint-bundle').exists())

    def test_session_logs_persist(self):
        """Farpoint's session logs (compressed, 30 days, 100 MB at most) survive reboots, for looking into an
        evening's problems the next day; farstation-persistence adds the path to devices installed earlier."""
        self.assertIn('/var/log/farpoint union', (PROJECT / 'config/persistence.conf').read_text().splitlines())

    def test_persistence_never_adds_a_path_the_firmware_lacks(self):
        """A union path without its directory in the squashfs makes live-boot panic on the next boot."""
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            (d / 'lower/var/log/farpoint').mkdir(parents=True)
            (d / 'persistence/p4').mkdir(parents=True)
            conf = d / 'persistence/p4/persistence.conf'
            conf.write_text('/home union\n')
            (d / 'wanted').write_text('/home union\n/var/log/farpoint union\n/var/lib/nothing union\n')
            env = {**os.environ, 'FARSTATION_WANTED': str(d / 'wanted'), 'FARSTATION_LOWER': str(d / 'lower'),
                   'FARSTATION_PERSISTENCE': str(d / 'persistence')}
            run = subprocess.run(['bash', str(PROJECT / 'config/rootfs/usr/local/sbin/farstation-persistence')],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(conf.read_text().splitlines(), ['/home union', '/var/log/farpoint union'])
            self.assertIn('/var/lib/nothing', run.stderr)

    def test_base_menu_lists_farpoint(self):
        menu = (PROJECT / 'config/rootfs/usr/local/bin/farstation-menu').read_text()
        self.assertIn("('Farpoint', 'farpoint.desktop')", menu)


if __name__ == '__main__':
    unittest.main()
