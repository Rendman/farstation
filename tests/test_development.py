import argparse
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
DEV = PROJECT / 'config/development/rootfs'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


inputs = load('development_inputs', PROJECT / 'scripts/development.py')
keys = load('development_keys', DEV / 'usr/local/sbin/farpoint-dev-hostkeys')
configure = load('development_configure', DEV / 'tmp/configure-development')


class DevelopmentTest(unittest.TestCase):
    def options(self, **kwargs):
        return argparse.Namespace(**dict(dict(development=False, authorized_key=None, password_hash=None,
                                              password_prompt=False, farstation_password_hash=None), **kwargs))

    def test_default_has_no_credentials_and_rejects_stray_input(self):
        self.assertIsNone(inputs.credentials(self.options()))
        with self.assertRaises(ValueError):
            inputs.credentials(self.options(password_prompt=True))
        with self.assertRaises(ValueError):
            inputs.credentials(self.options(development=True))
        with self.assertRaises(ValueError):
            inputs.credentials(self.options(development=True, password_prompt=True, authorized_key='key'))

    def test_public_private_and_multiline_key_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / 'key'
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
            result = inputs.credentials(self.options(development=True, authorized_key=str(key) + '.pub'))
            self.assertEqual(result['mode'], 'key')
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(development=True, authorized_key=str(key)))
            public = Path(str(key) + '.pub')
            public.write_text(public.read_text() * 2)
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(development=True, authorized_key=str(public)))

    def test_password_hash_rejects_plaintext_and_accepts_openssl(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hash'
            path.write_text('not-a-password-hash')
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(development=True, password_hash=path))
            value = subprocess.run(['openssl', 'passwd', '-6', '-stdin'], input='fixture-password\n',
                                   text=True, capture_output=True, check=True).stdout.strip()
            path.write_text(value)
            self.assertEqual(inputs.credentials(self.options(development=True, password_hash=path)),
                             {'mode': 'password', 'value': value})

    def test_farstation_password_hash_requires_development_password_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hash'
            value = subprocess.run(['openssl', 'passwd', '-6', '-stdin'], input='fixture-password\n',
                                   text=True, capture_output=True, check=True).stdout.strip()
            path.write_text(value)
            other = Path(directory) / 'other'
            other.write_text(subprocess.run(['openssl', 'passwd', '-6', '-stdin'], input='other-password\n',
                                            text=True, capture_output=True, check=True).stdout.strip())
            result = inputs.credentials(self.options(development=True, password_hash=path,
                                                     farstation_password_hash=other))
            self.assertEqual(result['farstation'], other.read_text())
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(farstation_password_hash=other))
            key = Path(directory) / 'key'
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(development=True, authorized_key=str(key) + '.pub',
                                                farstation_password_hash=other))
            other.write_text('plaintext')
            with self.assertRaises(ValueError):
                inputs.credentials(self.options(development=True, password_hash=path,
                                                farstation_password_hash=other))
            root = Path(directory) / 'root'
            (root / 'tmp').mkdir(parents=True)
            inputs.stage(root, result)
            self.assertEqual((root / 'tmp/farstation-credential').read_text(), result['farstation'])
            self.assertEqual((root / 'tmp/farstation-credential').stat().st_mode & 0o777, 0o600)

    def test_chroot_configuration_farstation_password_and_ssh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ('tmp', 'etc/ssh', 'etc/sudoers.d', 'home/farpoint-dev', 'usr/local/bin'):
                (root / folder).mkdir(parents=True, exist_ok=True)
            (root / 'tmp/farpoint-dev-auth-mode').write_text('password')
            (root / 'tmp/farpoint-dev-credential').write_text('$6$dev')
            (root / 'tmp/farstation-credential').write_text('$6$desk')
            (root / 'usr/local/bin/farstation-menu').write_text(
                "'Applications': [('Omnissa Horizon', 'farstation-horizon.desktop')],")
            def rooted(*args):
                return root / str(Path(*args)).lstrip('/')
            with patch.object(configure, 'Path', side_effect=rooted), patch.object(configure, 'run') as run:
                run.return_value.stdout = 'package manifest\n'
                configure.main()
            calls = [(c.args, c.kwargs.get('input')) for c in run.call_args_list]
            self.assertIn((('chpasswd', '-e'), 'farstation:$6$desk\n'), calls)
            self.assertIn((('chpasswd', '-e'), 'farpoint-dev:$6$dev\n'), calls)
            self.assertFalse((root / 'tmp/farstation-credential').exists())
            self.assertIn('AllowUsers farpoint-dev farstation\n', (root / 'etc/ssh/farpoint-dev-sshd.conf').read_text())
            self.assertEqual((root / 'etc/sudoers.d/farpoint-dev').read_text(),
                             'farpoint-dev ALL=(ALL:ALL) NOPASSWD: ALL\n')

    def test_hostkeys_stable_across_runs_different_between_devices(self):
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory) / 'one', Path(directory) / 'two'
            first.mkdir()
            second.mkdir()
            keys.initialize(first)
            before = {p.name: p.read_bytes() for p in (first / 'dev-ssh').iterdir()}
            keys.initialize(first)
            self.assertEqual(before, {p.name: p.read_bytes() for p in (first / 'dev-ssh').iterdir()})
            keys.initialize(second)
            self.assertNotEqual((first / 'dev-ssh/ssh_host_ed25519_key.pub').read_bytes(),
                                (second / 'dev-ssh/ssh_host_ed25519_key.pub').read_bytes())
            self.assertEqual((first / 'dev-ssh').stat().st_mode & 0o777, 0o700)
            self.assertEqual((first / 'dev-ssh/ssh_host_ed25519_key').stat().st_mode & 0o777, 0o600)

    def test_partial_keys_fail_without_silently_rotating(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'dev-ssh').mkdir()
            with self.assertRaises(subprocess.CalledProcessError):
                keys.initialize(root)

    def test_chroot_configuration_auth_modes_no_shared_hostkeys(self):
        for mode in ('key', 'password'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for folder in ('tmp', 'etc/ssh', 'etc/sudoers.d', 'home/farpoint-dev', 'usr/local/bin'):
                    (root / folder).mkdir(parents=True, exist_ok=True)
                (root / 'tmp/farpoint-dev-auth-mode').write_text(mode)
                credential = root / 'tmp/farpoint-dev-credential'
                credential.write_text('fixture')
                (root / 'etc/ssh/ssh_host_ed25519_key').touch()
                (root / 'usr/local/bin/farstation-menu').write_text(
                    "'Applications': [('Omnissa Horizon', 'farstation-horizon.desktop')],")
                def rooted(*args):
                    path = Path(*args)
                    return root / str(path).lstrip('/')
                with patch.object(configure, 'Path', side_effect=rooted), patch.object(configure, 'run') as run:
                    run.return_value.stdout = 'package manifest\n'
                    configure.main()
                config = (root / 'etc/ssh/farpoint-dev-sshd.conf').read_text()
                self.assertIn('PermitRootLogin no', config)
                self.assertIn('KbdInteractiveAuthentication no', config)
                self.assertIn('AllowUsers farpoint-dev', config)
                self.assertIn('PasswordAuthentication ' + ('yes' if mode == 'password' else 'no'), config)
                self.assertIn('AuthenticationMethods ' + ('password' if mode == 'password' else 'publickey'), config)
                self.assertFalse(credential.exists())
                self.assertFalse(list((root / 'etc/ssh').glob('ssh_host_*')))
                # Farpoint is in the base menu (both images); the development step leaves the menu alone.
                self.assertNotIn('Farpoint', (root / 'usr/local/bin/farstation-menu').read_text())
                if shutil.which('visudo'):
                    subprocess.run([shutil.which('visudo'), '-cf', str(root / 'etc/sudoers.d/farpoint-dev')],
                                   check=True, capture_output=True)
                if shutil.which('sshd'):
                    hostkey = root / 'hostkey'
                    subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(hostkey)], check=True)
                    # Replace only HostKey paths: exercise actual sshd option parsing,
                    # without requiring system users/root or starting a network listener.
                    config_path = root / 'etc/ssh/farpoint-dev-sshd.conf'
                    config_path.write_text('\n'.join(
                        line for line in config.splitlines() if not line.startswith('HostKey ')) +
                        '\nHostKey ' + str(hostkey) + '\n')
                    effective = subprocess.run([shutil.which('sshd'), '-T', '-f', str(config_path)],
                                               check=True, text=True, capture_output=True).stdout.lower()
                    self.assertIn('permitrootlogin no', effective)
                    self.assertIn('passwordauthentication ' + ('yes' if mode == 'password' else 'no'), effective)
                    self.assertIn('authenticationmethods ' + ('password' if mode == 'password' else 'publickey'), effective)


if __name__ == '__main__':
    unittest.main()
