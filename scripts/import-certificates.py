#!/usr/bin/env python3
"""Import self-signed CA roots from a PKCS #7 ZIP without extracting ZIP paths."""
import hashlib
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile


def openssl(*args, data=None):
    return subprocess.run(['openssl', *args], input=data, capture_output=True, check=True).stdout


def import_roots(archive, destination):
    destination = pathlib.Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    roots = {}
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            if entry.is_dir() or pathlib.Path(entry.filename).suffix.lower() not in {'.p7b', '.p7c', '.pem', '.cer', '.crt'}:
                continue
            if entry.file_size > 20 * 1024 * 1024:
                raise ValueError(f'Certificate member too large: {entry.filename}')
            contents = bundle.read(entry)
            for encoding in ('DER', 'PEM'):
                try:
                    pem = openssl('pkcs7', '-inform', encoding, '-print_certs', data=contents)
                    break
                except subprocess.CalledProcessError:
                    pem = b''
            if not pem:
                pem = contents
            for cert in re.findall(rb'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', pem, re.S):
                subject = openssl('x509', '-noout', '-subject', '-nameopt', 'RFC2253', data=cert).split(b'=', 1)[1].strip()
                issuer = openssl('x509', '-noout', '-issuer', '-nameopt', 'RFC2253', data=cert).split(b'=', 1)[1].strip()
                text = openssl('x509', '-noout', '-text', data=cert)
                if subject != issuer or b'CA:TRUE' not in text:
                    continue
                with tempfile.NamedTemporaryFile() as candidate:
                    candidate.write(cert + b'\n')
                    candidate.flush()
                    openssl('verify', '-check_ss_sig', '-no_check_time', '-CAfile', candidate.name, candidate.name)
                der = openssl('x509', '-outform', 'DER', data=cert)
                roots[hashlib.sha256(der).hexdigest()] = cert + b'\n'
    if not roots:
        raise ValueError('No self-signed CA roots found in certificate bundle')
    for fingerprint, cert in roots.items():
        (destination / f'dod-{fingerprint}.crt').write_bytes(cert)
    print(f'Imported {len(roots)} unique CA roots into {destination}')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: import-certificates.py BUNDLE.zip DESTINATION')
    import_roots(*sys.argv[1:])
