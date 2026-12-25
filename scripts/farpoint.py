"""Farpoint for Farstation, in both firmware images; imported only by the image builder.

The input is the bundle made in the Farpoint repository (deploy/farstation/make-bundle): one tarball,
farpoint/ holding the client, the machine chooser, units, install.sh, packages.txt and
farpoint-bundle.json (format 2: version, build time, SHA-256 of every file). See
docs/farpoint-contract.md.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile

TARGET = 'debian13-amd64'


def bundle_path(config, project):
    path = Path(config.get('FARPOINT_BUNDLE', '') or '')
    if not str(path):
        raise ValueError('FARPOINT_BUNDLE is not set (config/build.conf)')
    path = path if path.is_absolute() else (project / path)
    if not path.is_file():
        raise ValueError(f'Farpoint bundle not found: {path}\n'
                         'Make it in the Farpoint repository: deploy/farstation/make-bundle '
                         '(after building the client in its Debian 13 guest)')
    return path.resolve()


def extract(tar_path, dest):
    """Unpacks the bundle into dest/farpoint after checking it: regular files and directories only,
    all under farpoint/, every file listed in the manifest with its digest. Returns
    {'dir', 'version', 'built', 'packages'}."""
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with tarfile.open(tar_path) as tar:
        members = tar.getmembers()
        for m in members:
            p = PurePosixPath(m.name)
            if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0] != 'farpoint':
                raise ValueError(f'Farpoint bundle: unexpected path {m.name}')
            if not (m.isfile() or m.isdir()):
                raise ValueError(f'Farpoint bundle: {m.name} is not a regular file or directory')
        tar.extractall(dest, members=members, filter='data')
    root = dest / 'farpoint'
    manifest = json.loads((root / 'farpoint-bundle.json').read_text())
    if manifest.get('format') != 2 or manifest.get('target') != TARGET:
        raise ValueError(f'Farpoint bundle: expected format 2 for {TARGET}, got {manifest.get("format")} '
                         f'for {manifest.get("target")}')
    listed = manifest.get('files', {})
    present = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()} - {'farpoint-bundle.json'}
    if set(listed) != present:
        raise ValueError('Farpoint bundle: files differ from its manifest: '
                         + ', '.join(sorted(set(listed) ^ present)))
    for name, digest in listed.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Farpoint bundle: {name} does not match its manifest')
    for required in ('install.sh', 'packages.txt', 'farpoint-client', 'farpoint.desktop'):
        if required not in listed:
            raise ValueError(f'Farpoint bundle: {required} missing')
    packages = [line.strip() for line in (root / 'packages.txt').read_text().splitlines()
                if line.strip() and not line.lstrip().startswith('#')]
    return {'dir': root, 'version': manifest.get('version', '?'), 'built': manifest.get('built', 0),
            'packages': packages}


def install(root, bundle, users, run=subprocess.run):
    """Installs the bundle into the image (chroot at root): install.sh --firmware USER..."""
    staged = Path(root) / 'tmp/farpoint-bundle'
    if staged.exists():
        shutil.rmtree(staged)
    shutil.copytree(bundle['dir'], staged)
    try:
        run(['chroot', str(root), 'sh', '/tmp/farpoint-bundle/install.sh', '--firmware', *users], check=True)
    finally:
        shutil.rmtree(staged, ignore_errors=True)
