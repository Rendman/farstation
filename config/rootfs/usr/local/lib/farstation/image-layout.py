#!/usr/bin/python3
"""Locate the firmware slot in a Firmware Update file: prints its byte offset and size.

Accepts farstation-update.img (the bare slot: one ext4 filesystem, exactly a slot's size) and, as before, the
complete disk image farstation.img (its slot A)."""
import json
import os
import subprocess
import sys

SLOT_BYTES = 2147483648
EXT4_MAGIC = 1024 + 56   # the superblock's s_magic, 0xEF53 little-endian


def slot_region(header, image_size):
    """(0, size) for a bare firmware slot, else None."""
    if image_size == SLOT_BYTES and header[EXT4_MAGIC:EXT4_MAGIC + 2] == b'\x53\xef':
        return 0, SLOT_BYTES
    return None


def payload_region(table, image_size):
    if not isinstance(table, dict):
        raise ValueError('Expected a partition table object')
    if table.get('label') != 'gpt' or table.get('unit') != 'sectors' or table.get('sectorsize') != 512:
        raise ValueError('Expected a GPT disk image with 512-byte sectors')
    partitions = table.get('partitions', [])
    if not isinstance(partitions, list) or any(not isinstance(p, dict) for p in partitions):
        raise ValueError('Expected a partition list')
    names = [p.get('name') for p in partitions]
    if len(names) != 4 or set(names) != {'FAR_EFI', 'FAR_A', 'FAR_B', 'persistence'}:
        raise ValueError('Expected the FarStation EFI, A/B, and persistence partitions')
    end = 0
    for partition in partitions:
        if any(type(partition.get(key)) is not int for key in ('start', 'size')):
            raise ValueError('Partition offsets and sizes must be integers')
    for partition in sorted(partitions, key=lambda p: p['start']):
        start, size = partition['start'] * 512, partition['size'] * 512
        if start < max(17408, end) or size <= 0 or start + size > image_size - 16896:
            raise ValueError('Invalid or overlapping image partitions')
        end = start + size
        if partition['name'] in ('FAR_A', 'FAR_B') and size != SLOT_BYTES:
            raise ValueError('Expected 2048 MiB firmware slots')
    esp = next(p for p in partitions if p['name'] == 'FAR_EFI')
    if esp.get('type', '').lower() != 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b':
        raise ValueError('Missing EFI system partition')
    slot = next(p for p in partitions if p['name'] == 'FAR_A')
    return slot['start'] * 512, slot['size'] * 512


if __name__ == '__main__':
    try:
        size = os.stat(sys.argv[1]).st_size
        with open(sys.argv[1], 'rb') as image:
            region = slot_region(image.read(2048), size)
        if region is None:
            table = json.loads(subprocess.check_output(['/usr/sbin/sfdisk', '--json', sys.argv[1]], timeout=20))['partitiontable']
            region = payload_region(table, size)
        print(*region)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        sys.exit('Invalid firmware image: ' + str(error))
