"""The boot counter GRUB keeps on the EFI partition (EFI/farstation/bootstate, a 1024-byte GRUB environment
block), read and rewritten in place without mounting the partition.

GRUB marks each boot of a slot as pending and counts boots that never cleared the mark (config/grub.cfg). The
running system clears it once the desktop is up (farstation-bootstate). Both sides overwrite the file's own
bytes and never create, rename or resize it: no FAT table, directory or boot-sector writes (mounting vfat
read-write rewrites the boot sector to mark it dirty). A torn write leaves a garbled block, which GRUB reads as
no variables: a normal boot.

Variables:
  fp_pending  the slot (a, b) whose boot has not reached the desktop yet, or unset
  fp_fails    boots in a row that did not (1-4; unset: none)
  fp_active   the slot to boot instead of active.cfg's, after a fallback slot booted (unset: active.cfg)
"""
import os
import struct

ENV_SIZE = 1024
ENV_HEADER = b'# GRUB Environment Block\n'
PATH = '/EFI/farstation/bootstate'
VARIABLES = ('fp_pending', 'fp_fails', 'fp_active')


def env_block(values):
    """A GRUB environment block holding values (name -> str; None or '' leaves the name out)."""
    body = ENV_HEADER
    for name, value in values.items():
        if value in (None, ''):
            continue
        if not name.isidentifier() or any(c in str(value) for c in '\\\n'):
            raise ValueError(f'unsupported environment entry: {name}={value!r}')
        body += f'{name}={value}\n'.encode()
    if len(body) > ENV_SIZE:
        raise ValueError('environment block overflow')
    return body + b'#' * (ENV_SIZE - len(body))


def parse_env(data):
    """name -> value; {} for anything that is not a GRUB environment block."""
    if len(data) != ENV_SIZE or not data.startswith(ENV_HEADER):
        return {}
    values = {}
    for line in data[len(ENV_HEADER):].split(b'\n'):
        if not line or line.startswith(b'#') or b'=' not in line:
            continue
        name, _, value = line.partition(b'=')
        try:
            values[name.decode()] = value.decode()
        except UnicodeDecodeError:
            return {}
    return values


class Fat:
    """Enough of FAT12/16/32 to find a file's bytes on the partition (reading only)."""

    def __init__(self, f):
        self.f = f
        b = self.read(0, 512)
        if b[510:512] != b'\x55\xaa':
            raise ValueError('not a FAT boot sector')
        self.bps, = struct.unpack_from('<H', b, 11)
        self.spc = b[13]
        rsvd, = struct.unpack_from('<H', b, 14)
        nfats = b[16]
        self.root_entries, = struct.unpack_from('<H', b, 17)
        tot16, fat16 = struct.unpack_from('<H', b, 19)[0], struct.unpack_from('<H', b, 22)[0]
        tot32, fat32 = struct.unpack_from('<I', b, 32)[0], struct.unpack_from('<I', b, 36)[0]
        if self.bps not in (512, 1024, 2048, 4096) or self.spc == 0 or nfats == 0:
            raise ValueError('implausible FAT geometry')
        fatsz = fat16 or fat32
        total = tot16 or tot32
        self.fat_start = rsvd * self.bps
        root_sectors = (self.root_entries * 32 + self.bps - 1) // self.bps
        self.root_start = (rsvd + nfats * fatsz) * self.bps
        self.data_sector = rsvd + nfats * fatsz + root_sectors
        clusters = (total - self.data_sector) // self.spc
        self.kind = 12 if clusters < 4085 else 16 if clusters < 65525 else 32
        self.root_cluster = struct.unpack_from('<I', b, 44)[0] if self.kind == 32 else None
        self.cluster_size = self.bps * self.spc
        self.max_cluster = clusters + 1

    def read(self, offset, size):
        return os.pread(self.f, size, offset)

    def cluster_offset(self, c):
        return (self.data_sector + (c - 2) * self.spc) * self.bps

    def next_cluster(self, c):
        if self.kind == 32:
            v = struct.unpack('<I', self.read(self.fat_start + c * 4, 4))[0] & 0x0FFFFFFF
            return None if v >= 0x0FFFFFF8 else v
        if self.kind == 16:
            v = struct.unpack('<H', self.read(self.fat_start + c * 2, 2))[0]
            return None if v >= 0xFFF8 else v
        pair = struct.unpack('<H', self.read(self.fat_start + c * 3 // 2, 2))[0]
        v = pair >> 4 if c & 1 else pair & 0xFFF
        return None if v >= 0xFF8 else v

    def chain(self, first):
        c, seen = first, []
        while c is not None:
            if c < 2 or c > self.max_cluster or len(seen) > self.max_cluster:
                raise ValueError('broken cluster chain')
            seen.append(c)
            c = self.next_cluster(c)
        return seen

    def entries(self, first_cluster):
        """(name, attributes, first cluster, size) of a directory (first_cluster None: FAT12/16 root)."""
        if first_cluster is None:
            regions = [(self.root_start, self.root_entries * 32)]
        else:
            regions = [(self.cluster_offset(c), self.cluster_size) for c in self.chain(first_cluster)]
        lfn = {}
        for offset, size in regions:
            data = self.read(offset, size)
            for i in range(0, size, 32):
                e = data[i:i + 32]
                if e[0] == 0:
                    return
                if e[0] == 0xE5:
                    lfn = {}
                    continue
                attr = e[11]
                if attr == 0x0F:
                    part = e[1:11] + e[14:26] + e[28:32]
                    lfn[e[0] & 0x1F] = part.decode('utf-16-le', 'replace').split('\x00')[0].rstrip('￿')
                    continue
                if attr & 0x08:   # volume label
                    lfn = {}
                    continue
                base, ext = e[0:8].decode('ascii', 'replace').rstrip(), e[8:11].decode('ascii', 'replace').rstrip()
                short = base + ('.' + ext if ext else '')
                name = ''.join(lfn[k] for k in sorted(lfn)) if lfn else short
                lfn = {}
                hi, lo = struct.unpack_from('<H', e, 20)[0], struct.unpack_from('<H', e, 26)[0]
                yield name, short, attr, (hi << 16) | lo, struct.unpack_from('<I', e, 28)[0]

    def locate(self, path):
        """[(offset, length)] of the file's bytes, in order."""
        cluster = self.root_cluster
        parts = [p for p in path.split('/') if p]
        for depth, part in enumerate(parts):
            last = depth == len(parts) - 1
            for name, short, attr, first, size in self.entries(cluster):
                if part.lower() in (name.lower(), short.lower()):
                    break
            else:
                raise FileNotFoundError(path)
            if not last:
                if not attr & 0x10:
                    raise NotADirectoryError(path)
                cluster = first
                continue
            if attr & 0x10:
                raise IsADirectoryError(path)
            spans, left = [], size
            for c in self.chain(first) if size else []:
                n = min(left, self.cluster_size)
                spans.append((self.cluster_offset(c), n))
                left -= n
                if not left:
                    break
            if left:
                raise ValueError('file shorter than its size')
            return spans


def read_file(device, path=PATH):
    fd = os.open(device, os.O_RDONLY)
    try:
        return b''.join(os.pread(fd, n, off) for off, n in Fat(fd).locate(path))
    finally:
        os.close(fd)


def write_in_place(device, data, path=PATH):
    """Overwrites the file's bytes with data, which must be exactly as long as the file. The partition must
    not be mounted read-write meanwhile."""
    fd = os.open(device, os.O_RDWR)
    try:
        spans = Fat(fd).locate(path)
        if sum(n for _, n in spans) != len(data):
            raise ValueError('size differs from the file on the partition')
        pos = 0
        for off, n in spans:
            if os.pwrite(fd, data[pos:pos + n], off) != n:
                raise OSError('short write')
            pos += n
        os.fsync(fd)
    finally:
        os.close(fd)


def load(device, path=PATH):
    return {k: v for k, v in parse_env(read_file(device, path)).items() if k in VARIABLES}


def store(device, values, path=PATH):
    write_in_place(device, env_block({k: values.get(k) for k in VARIABLES}), path)
