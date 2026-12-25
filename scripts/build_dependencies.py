"""Host dependency detection and installation for the image builder."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess

TOOLS = 'debootstrap curl wget openssl mksquashfs parted losetup mkfs.ext4 mkfs.vfat e2label tune2fs mount umount mountpoint chroot python3 sha256sum truncate stat dd du realpath mktemp cp mv chmod sync cut tail sort sed grep find tar gzip xz ar'.split()
PACKAGES = {
    'mksquashfs': 'squashfs-tools', 'losetup': 'util-linux', 'mount': 'util-linux',
    'umount': 'util-linux', 'mountpoint': 'util-linux', 'mkfs.ext4': 'e2fsprogs',
    'e2label': 'e2fsprogs', 'tune2fs': 'e2fsprogs', 'mkfs.vfat': 'dosfstools',
    'find': 'findutils', 'xz': 'xz-utils', 'ar': 'binutils',
}


def read_assignments(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, separator, value = line.partition('=')
        if not separator or not key.strip().replace('_', '').isalnum():
            raise ValueError(f'Invalid configuration line in {path}: {line}')
        words = shlex.split(value, comments=True)
        values[key.strip()] = ' '.join(words)
    return values


def install_dependencies(release='/etc/os-release'):
    values = read_assignments(release)
    families = {values.get('ID', ''), *values.get('ID_LIKE', '').split()}
    family = 'debian' if families & {'debian', 'ubuntu'} else 'arch' if families & {'arch', 'cachyos'} else 'unknown'
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    packages = []
    for tool in missing:
        package = PACKAGES.get(tool, tool if tool in {'debootstrap', 'curl', 'wget', 'openssl', 'parted', 'python3', 'sed', 'grep', 'tar', 'gzip'} else 'coreutils')
        if family == 'arch':
            package = {'python3': 'python', 'xz-utils': 'xz'}.get(package, package)
        if package not in packages:
            packages.append(package)
    certificates = Path('/etc/ssl/certs/ca-certificates.crt')
    if not certificates.is_file():
        packages.append('ca-certificates')
    if not packages:
        return
    print('Installing missing build dependencies: ' + ', '.join(packages), flush=True)
    if family == 'debian':
        subprocess.run(['apt-get', 'update'], check=True)
        subprocess.run(['apt-get', 'install', '-y', '--no-install-recommends', *packages], check=True,
                       env={**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'})
    elif family == 'arch':
        try:
            subprocess.run(['pacman', '-S', '--needed', '--noconfirm', *packages], check=True)
        except subprocess.CalledProcessError:
            raise RuntimeError('Dependency installation failed. Perform a full host upgrade (pacman -Syu) if repositories are stale, then retry.') from None
    else:
        raise RuntimeError('Install the listed tools manually; automatic installation supports Debian/Ubuntu and Arch/CachyOS.')
    remaining = [tool for tool in missing if shutil.which(tool) is None]
    if remaining or not certificates.is_file():
        raise RuntimeError('Dependencies still missing after installation: ' + ', '.join(remaining or ['CA certificates']))
