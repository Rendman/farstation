import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location('cac', Path(__file__).resolve().parents[1] / 'config/rootfs/usr/local/lib/farstation/cac_diagnostics.py')
cac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cac)


class CacDiagnosticsTest(unittest.TestCase):
    def test_reader_presence(self):
        self.assertEqual(cac.reader_rows('Nr. Card Features Name\n0 Yes Reader A\n1 No Reader B\n'), [('0','Yes','Reader A'), ('1','No','Reader B')])

    def test_slots_ignore_empty_readers_and_omit_identity(self):
        output = 'Slot 0 (0x0): Reader\n  token label        : Personal Name\n  serial num         : 123\nSlot 1 (0x1): Reader\n  (empty)\nSlot 2 (0x2): Reader\n  token label: Another Name\n'
        self.assertEqual(cac.token_slots(output), ['0x0', '0x2'])

    def test_certificate_ids_only(self):
        self.assertEqual(cac.certificate_ids('Certificate Object\n  label: Personal Name\n  ID: 01\n  ID: 02\n  ID: 01\n'), ['01','02'])

    def test_validity_dates(self):
        dates = 'notBefore=Jan  1 00:00:00 2026 GMT\nnotAfter=Dec 31 23:59:59 2026 GMT\n'
        for year, expected in [(2025,'Not yet valid'), (2026,'Valid dates'), (2027,'Expired')]:
            self.assertEqual(cac.validity(dates, datetime(year, 6, 1, tzinfo=timezone.utc)), expected)

    def test_command_is_noninteractive_and_bounded(self):
        with patch.object(cac.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, 'ok', '')
            self.assertEqual(cac.command('opensc-tool', '--list-readers'), (0,'ok'))
            self.assertEqual(run.call_args.kwargs['stdin'], subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs['timeout'], 15)


class DiagnoseResultsTest(unittest.TestCase):
    def run_with(self, responses, module_exists=True):
        def fake(*args):
            for prefix, reply in responses:
                if args[:len(prefix)] == prefix:
                    return reply
            return 1, ''
        results = []
        with patch.object(cac, 'command', side_effect=fake), \
             patch.object(cac, 'MODULE', Path(__file__) if module_exists else Path('/nonexistent/module.so')):
            cac.diagnose(lambda *r: results.append(r))
        for status, section, text in results:
            self.assertIn(status, ('PASS', 'WARN', 'WAIT', 'FAIL'))
            self.assertIn(section, cac.SECTIONS)
            self.assertTrue(text and '\n' not in text)
        return results

    def test_missing_module_stops_with_failure(self):
        results = self.run_with([], module_exists=False)
        self.assertEqual(results[-1][:2], ('FAIL', 'Software'))

    def test_no_reader(self):
        results = self.run_with([])
        self.assertEqual(results[-1][:2], ('FAIL', 'Reader'))

    def test_empty_reader_asks_for_card(self):
        readers = (0, 'Nr. Card Features Name\n0 No Reader A\n')
        results = self.run_with([(('opensc-tool', '--list-readers'), readers)])
        self.assertEqual(results[-1], ('WAIT', 'Card', 'No card in Reader A. Insert your card.'))


class CertificateDetailsTest(unittest.TestCase):
    NAMES = ('subject=CN=DOE.JOHN.Q.1234567890,OU=USA,OU=PKI,OU=DoD,O=U.S. Government,C=US\n'
             'issuer=CN=DOD ID CA-70,OU=PKI,OU=DoD,O=U.S. Government,C=US\n'
             'serial=0A1B\nsha256 Fingerprint=2F:3F\n'
             'notBefore=Jan  1 00:00:00 2026 GMT\nnotAfter=Dec 31 23:59:59 2026 GMT\n')
    TEXT = ('        Subject Public Key Info:\n            Public Key Algorithm: rsaEncryption\n'
            '                Public-Key: (2048 bit)\n        X509v3 extensions:\n'
            '            X509v3 Key Usage: critical\n                Digital Signature\n'
            '            X509v3 Extended Key Usage: \n                TLS Web Client Authentication, Microsoft Smartcard Login\n'
            '            X509v3 Subject Alternative Name: \n                othername: UPN:1234567890@mil\n'
            '    Signature Algorithm: sha256WithRSAEncryption\n')

    def test_details(self):
        d = cac.certificate_details(self.NAMES, self.TEXT, datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual((d['subject_cn'], d['issuer_cn']), ('DOE.JOHN.Q.1234567890', 'DOD ID CA-70'))
        self.assertEqual(d['key_usage'], 'Digital Signature')
        self.assertEqual(d['extended_key_usage'], 'TLS Web Client Authentication, Microsoft Smartcard Login')
        self.assertEqual(d['alt_names'], 'othername: UPN:1234567890@mil')
        self.assertEqual((d['key'], d['smart_card_logon'], d['days_left']), ('RSA 2048-bit', True, 30))

    def test_labels(self):
        listing = ('Certificate Object; type = X.509 cert\n  label:      Certificate for PIV Authentication\n  ID:         01\n'
                   'Certificate Object; type = X.509 cert\n  label:      Certificate for Digital Signature\n  ID:         02\n')
        self.assertEqual(cac.certificate_labels(listing), {'01': 'Certificate for PIV Authentication',
                                                           '02': 'Certificate for Digital Signature'})
