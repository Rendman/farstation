"""Compile the appliance's small UTF-8 gettext catalog without build dependencies."""
import struct


def write_catalog(entries, destination):
    pairs = sorted((key.encode('utf-8'), value.encode('utf-8')) for key, value in entries.items())
    count = len(pairs)
    originals = b''.join(key + b'\0' for key, _ in pairs)
    translations = b''.join(value + b'\0' for _, value in pairs)
    original_start = 28 + 16 * count
    translated_start = original_start + len(originals)
    tables = []
    for column, offset in [(0, original_start), (1, translated_start)]:
        for pair in pairs:
            value = pair[column]
            tables.append(struct.pack('<II', len(value), offset))
            offset += len(value) + 1
    header = struct.pack('<7I', 0x950412DE, 0, count, 28, 28 + 8 * count, 0, 0)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(header + b''.join(tables) + originals + translations)
