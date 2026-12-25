import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('certificates', PROJECT / 'scripts/import-certificates.py')
certificates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(certificates)


class CertificatesTest(unittest.TestCase):
    def test_roots_only_deduplicated_and_zip_paths_not_extracted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, ca in [('root', 'TRUE'), ('leaf', 'FALSE')]:
                subprocess.run([
                    'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                    '-keyout', str(root / f'{name}.key'), '-out', str(root / f'{name}.pem'),
                    '-subj', f'/CN={name}', '-days', '1', '-addext', f'basicConstraints=critical,CA:{ca}',
                ], check=True, capture_output=True)
            pem = (root / 'root.pem').read_bytes() + (root / 'leaf.pem').read_bytes()
            p7 = certificates.openssl('crl2pkcs7', '-nocrl', '-certfile', '/dev/stdin', '-outform', 'DER', data=pem)
            archive = root / 'bundle.zip'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('../../escaped.p7b', p7)
                bundle.writestr('duplicate.pem', pem)
            certificates.import_roots(archive, root / 'out')
            files = list((root / 'out').glob('*.crt'))
            self.assertEqual(len(files), 1)
            self.assertIn(b'CN=root', certificates.openssl('x509', '-noout', '-subject', data=files[0].read_bytes()))
            self.assertFalse((root.parent / 'escaped.p7b').exists())

    def test_empty_bundle_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with zipfile.ZipFile(root / 'empty.zip', 'w') as bundle:
                bundle.writestr('README.txt', 'No certificates')
            with self.assertRaisesRegex(ValueError, 'No self-signed'):
                certificates.import_roots(root / 'empty.zip', root / 'out')


class SmokeTest(unittest.TestCase):
    def invoke(self, log, program):
        return subprocess.run([
            sys.executable, str(PROJECT / 'scripts/qemu-smoke.py'), str(log),
            sys.executable, '-c', program,
        ], capture_output=True, text=True, env={**os.environ, 'QEMU_BOOT_TIMEOUT': '3'})

    def test_readiness_marker_succeeds_and_stops_process(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / 'serial.log'
            program = f'import pathlib,time; pathlib.Path({str(log)!r}).write_text("FARSTATION_READY"); time.sleep(30)'
            result = self.invoke(log, program)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_early_exit_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.invoke(Path(directory) / 'serial.log', 'pass')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('before readiness', result.stderr)

    def test_timeout_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.invoke(Path(directory) / 'serial.log', 'import time; time.sleep(30)')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('timed out', result.stderr)


if __name__ == '__main__':
    unittest.main()
