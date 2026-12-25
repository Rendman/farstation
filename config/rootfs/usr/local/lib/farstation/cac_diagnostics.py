"""Read-only CAC checks. Never authenticate, change PINs, or access private keys."""
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import subprocess
import tempfile

MODULE = Path('/usr/lib/omnissa/horizon/pkcs11/libopenscpkcs11.so')


def command(*args):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=15, env={**os.environ, 'LC_ALL': 'C'})
        return result.returncode, result.stdout + result.stderr
    except (OSError, subprocess.TimeoutExpired):
        return 1, 'Command unavailable or timed out.'


def reader_rows(output):
    return re.findall(r'^\s*(\d+)\s+(Yes|No)\s+(.+)$', output, re.MULTILINE)


def token_slots(output):
    return [slot for slot, body in re.findall(r'^Slot \d+ \((0x[0-9a-fA-F]+)\):([^\n]*(?:\n(?!Slot ).*)*)', output, re.MULTILINE)
            if re.search(r'token label\s*:', body, re.IGNORECASE)]


def certificate_ids(output):
    return list(dict.fromkeys(re.findall(r'^\s*ID:\s*([0-9a-fA-F]+)\s*$', output, re.MULTILINE)))


def validity(output, now=None):
    dates = dict(re.findall(r'^(notBefore|notAfter)=(.+)$', output, re.MULTILINE))
    start, end = [datetime.strptime(dates[key], '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc)
                  for key in ('notBefore', 'notAfter')]
    now = now or datetime.now(timezone.utc)
    return 'Not yet valid' if now < start else 'Expired' if now > end else 'Valid dates'


def certificate_labels(output):
    """{id: label} of the certificate objects in pkcs11-tool --list-objects output."""
    labels = {}
    for block in re.split(r'^(?=Certificate Object)', output, flags=re.MULTILINE):
        identifier = re.search(r'^\s*ID:\s*([0-9a-fA-F]+)\s*$', block, re.MULTILINE)
        label = re.search(r'^\s*label:\s*(.*?)\s*$', block, re.MULTILINE)
        if block.startswith('Certificate Object') and identifier and label:
            labels.setdefault(identifier.group(1), label.group(1))
    return labels


def common_name(dn):
    """The CN of an RFC 2253 distinguished name, else the whole name."""
    match = re.search(r'(?:^|,)CN=((?:\\.|[^,])+)', dn)
    return re.sub(r'\\(.)', r'\1', match.group(1)) if match else dn


def extension(text, name):
    """The value lines of an X509v3 extension in `openssl x509 -text` output, joined, else ''."""
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if re.match(r'\s*X509v3 ' + re.escape(name) + r':', line):
            indent = len(line) - len(line.lstrip())
            values = []
            for value in lines[number + 1:]:
                if len(value) - len(value.lstrip()) <= indent:
                    break
                values.append(value.strip())
            return ' '.join(values)
    return ''


def certificate_details(names, text, now=None):
    """Details of one certificate from `openssl x509 -noout -subject -issuer -serial -fingerprint -sha256
    -startdate -enddate -nameopt RFC2253` (names) and `openssl x509 -noout -text` (text) output."""
    field = lambda key: (re.search(r'^' + key + r'=(.*)$', names, re.MULTILINE) or [None, ''])[1].strip()
    details = {'subject': field('subject'), 'issuer': field('issuer'), 'serial': field('serial'),
               'fingerprint': field(r'(?:sha256 Fingerprint|SHA256 Fingerprint)'),
               'not_before': field('notBefore'), 'not_after': field('notAfter'),
               'key_usage': extension(text, 'Key Usage'), 'extended_key_usage': extension(text, 'Extended Key Usage'),
               'alt_names': extension(text, 'Subject Alternative Name')}
    details['subject_cn'], details['issuer_cn'] = common_name(details['subject']), common_name(details['issuer'])
    algorithm = re.search(r'Public Key Algorithm:\s*(\S+)', text)
    bits = re.search(r'Public-Key:\s*\((\d+) bit\)', text)
    kind = {'rsaEncryption': 'RSA', 'id-ecPublicKey': 'EC'}.get(algorithm.group(1), algorithm.group(1)) if algorithm else ''
    details['key'] = f"{kind} {bits.group(1)}-bit".strip() if bits else kind
    usage = details['extended_key_usage']
    details['smart_card_logon'] = 'Microsoft Smartcard Login' in usage or '1.3.6.1.4.1.311.20.2.2' in usage
    try:
        end = datetime.strptime(details['not_after'], '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc)
        details['days_left'] = (end - (now or datetime.now(timezone.utc))).days
    except ValueError:
        details['days_left'] = None
    return details


SECTIONS = ('Software', 'Reader', 'Card', 'Certificates')
NOTE = ('Offline chain checks use system trust and public certificates on the card. Missing intermediate CAs '
        'can prevent verification even when Horizon login works. No online revocation, PIN, private-key '
        'signing, or Horizon-server authentication was tested. Copied reports leave out names, labels, '
        'and serial numbers.')


def diagnose(emit, certificate=None):
    """Run every check, calling emit(status, section, text) for each result. status is PASS, WARN, WAIT
    (needs the user, e.g. insert a card) or FAIL; section is one of SECTIONS. certificate(info), if given,
    receives each readable certificate: certificate_details() plus name, label, status, dates, chain
    and pem. emit() texts carry no names, labels or serials; certificate() info does (local display only)."""
    for package in ('pcscd', 'libpcsclite1', 'libccid', 'opensc', 'opensc-pkcs11'):
        code, text = command('dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', package)
        ok = code == 0 and text.startswith('installed ')
        emit('PASS' if ok else 'FAIL', 'Software',
             f"{package} {text.split()[-1]}" if ok else f'{package} is not installed')
    code, _ = command('systemctl', 'is-active', '--quiet', 'pcscd.socket')
    emit('PASS' if code == 0 else 'FAIL', 'Software',
         'Smart-card service (PC/SC) ready' if code == 0 else 'Smart-card service (PC/SC) is not running')
    if not MODULE.is_file():
        emit('FAIL', 'Software', 'Horizon smart-card module (PKCS #11) is missing')
        return
    emit('PASS', 'Software', f'Horizon smart-card module linked to {MODULE.resolve().name}')
    roots = list(Path('/usr/local/share/ca-certificates/dod').glob('*.crt'))
    emit('PASS' if roots else 'FAIL', 'Software',
         f'{len(roots)} DoD root certificates installed' if roots else 'No DoD root certificates installed')
    code, text = command('opensc-tool', '--list-readers')
    rows = reader_rows(text) if code == 0 else []
    if not rows:
        emit('FAIL', 'Reader', 'No card reader found. Check its USB connection.')
        return
    inserted = False
    for number, present, name in rows:
        emit('PASS', 'Reader', f'{name.strip()} connected')
        if present != 'Yes':
            emit('WAIT', 'Card', f'No card in {name.strip()}. Insert your card.')
            continue
        inserted = True
        emit('PASS', 'Card', f'Card inserted in {name.strip()}')
        for option, good, bad in [('--atr', 'Card responds', 'Card does not respond. Reseat it.'),
                                  ('--name', 'Card type recognized', 'Card type not recognized')]:
            code, _ = command('opensc-tool', '--reader', number, option)
            emit('PASS' if code == 0 else 'FAIL', 'Card', good if code == 0 else bad)
    if not inserted:
        return
    code, text = command('pkcs11-tool', '--module', str(MODULE), '--list-slots')
    slots = token_slots(text) if code == 0 else []
    if not slots:
        emit('WAIT', 'Card', 'Card not readable by Horizon yet. Reseat the card and run again.')
        return
    emit('PASS', 'Card', 'Card readable by Horizon' + (f' ({len(slots)} tokens)' if len(slots) > 1 else ''))
    # Certificates are public data; temporary files are removed on completion.
    with tempfile.TemporaryDirectory(prefix='farstation-cac.') as directory:
        directory = Path(directory)
        certificates = []
        for slot in slots[:8]:
            code, listing = command('pkcs11-tool', '--module', str(MODULE), '--slot', slot, '--list-objects', '--type', 'cert')
            identifiers = certificate_ids(listing) if code == 0 else []
            labels = certificate_labels(listing) if code == 0 else {}
            name = (lambda i: f'Certificate {i}') if len(slots) == 1 else (lambda i, s=slot: f'Certificate {s}/{i}')
            emit('PASS' if identifiers else 'WARN', 'Certificates',
                 f'{len(identifiers)} certificates on the card' if identifiers else 'No certificates readable on the card')
            for identifier in identifiers[:32]:
                der = directory / f'{slot}-{identifier}.der'
                code, _ = command('pkcs11-tool', '--module', str(MODULE), '--slot', slot, '--read-object', '--type', 'cert', '--id', identifier, '--output-file', str(der))
                if code != 0:
                    emit('WARN', 'Certificates', f'{name(identifier)}: could not be read')
                    continue
                pem = der.with_suffix('.pem')
                code, _ = command('openssl', 'x509', '-inform', 'DER', '-in', str(der), '-out', str(pem))
                if code != 0:
                    emit('FAIL', 'Certificates', f'{name(identifier)}: damaged')
                    continue
                code, names = command('openssl', 'x509', '-in', str(pem), '-noout', '-subject', '-issuer', '-serial',
                                      '-fingerprint', '-sha256', '-startdate', '-enddate', '-nameopt', 'RFC2253')
                try:
                    status = validity(names) if code == 0 else 'Unreadable dates'
                except (ValueError, KeyError):
                    status = 'Unreadable dates'
                _, text = command('openssl', 'x509', '-in', str(pem), '-noout', '-text')
                info = certificate_details(names if code == 0 else '', text)
                info.update(name=name(identifier), label=labels.get(identifier, ''), dates=status, pem=pem.read_text())
                certificates.append((name(identifier), pem, status, info))
        if certificates:
            bundle = directory / 'card-chain.pem'
            bundle.write_text(''.join(pem.read_text() for _, pem, _, _ in certificates))
            for label, pem, status, info in certificates:
                code, result = command('openssl', 'verify', '-CAfile', '/etc/ssl/certs/ca-certificates.crt', '-untrusted', str(bundle), str(pem))
                # Do not show raw OpenSSL output: it includes certificate subjects.
                reasons = re.findall(r'error \d+ at \d+ depth lookup: ([^\n]+)', result)
                info['chain'] = 'Trusted' if code == 0 else 'Incomplete: ' + ('; '.join(reasons) or 'verification could not complete')
                if status != 'Valid dates':
                    info['status'] = 'WARN'
                    emit('WARN', 'Certificates', f'{label}: {status.lower()}')
                elif code == 0:
                    info['status'] = 'PASS'
                    emit('PASS', 'Certificates', f'{label}: in date, trusted')
                else:
                    info['status'] = 'WARN'
                    emit('WARN', 'Certificates', f'{label}: in date, trust chain incomplete ({info["chain"][12:]})')
                if certificate:
                    certificate(info)
