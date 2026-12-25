"""Opt-in development build inputs; imported only by the image builder."""
import getpass
from pathlib import Path
import re
import subprocess


HASH = re.compile(r'\$6\$(?:rounds=[0-9]+\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}')


def password_hash(path):
    value = Path(path).read_text().strip()
    if not HASH.fullmatch(value):
        raise ValueError('Expected one SHA-512 crypt password hash ($6$); no plaintext passwords')
    return value


def credentials(args):
    choices = (args.authorized_key, args.password_hash, args.password_prompt)
    farstation = getattr(args, 'farstation_password_hash', None)
    if not args.development:
        if any(choices) or farstation:
            raise ValueError('Credential inputs require --development')
        return None
    if sum(bool(value) for value in choices) != 1:
        raise ValueError('--development requires exactly one of --authorized-key FILE, --password-hash FILE, --password-prompt')
    if args.authorized_key:
        key = Path(args.authorized_key).read_text().strip()
        if '\n' in key or not key.startswith(('ssh-ed25519 ', 'ssh-rsa ', 'ecdsa-sha2-')):
            raise ValueError('Expected one plain OpenSSH public key, without authorized_keys options')
        subprocess.run(['ssh-keygen', '-lf', args.authorized_key], check=True, capture_output=True)
        if farstation:
            raise ValueError('--farstation-password-hash needs password-mode development SSH')
        return {'mode': 'key', 'value': key + '\n'}
    if args.password_prompt:
        password = getpass.getpass('Development SSH password for farpoint-dev: ')
        if len(password) < 12:
            raise ValueError('Use at least 12 characters for the development password')
        if password != getpass.getpass('Repeat development SSH password: '):
            raise ValueError('Passwords differ')
        value = subprocess.run(['openssl', 'passwd', '-6', '-stdin'], input=password + '\n',
                               text=True, capture_output=True, check=True).stdout.strip()
    else:
        value = Path(args.password_hash).read_text().strip()
    if not HASH.fullmatch(value):
        raise ValueError('Expected one SHA-512 crypt password hash ($6$); no plaintext passwords')
    result = {'mode': 'password', 'value': value}
    if farstation:
        # The desktop account gets a password and password SSH too (no sudo).
        result['farstation'] = password_hash(farstation)
    return result


def stage(root, credential):
    path = root / 'tmp/farpoint-dev-credential'
    path.write_text(credential['value'])
    path.chmod(0o600)
    (root / 'tmp/farpoint-dev-auth-mode').write_text(credential['mode'])
    if credential.get('farstation'):
        path = root / 'tmp/farstation-credential'
        path.write_text(credential['farstation'])
        path.chmod(0o600)
