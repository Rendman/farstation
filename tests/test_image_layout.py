import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('image_layout', Path(__file__).resolve().parents[1] / 'config/rootfs/usr/local/lib/farstation/image-layout.py')
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


class ImageLayoutTest(unittest.TestCase):
    def table(self):
        return {'label': 'gpt', 'unit': 'sectors', 'sectorsize': 512, 'partitions': [
            {'name': 'FAR_EFI', 'start': 2048, 'size': 524288, 'type': 'C12A7328-F81F-11D2-BA4B-00A0C93EC93B'},
            {'name': 'FAR_A', 'start': 526336, 'size': 4194304},
            {'name': 'FAR_B', 'start': 4720640, 'size': 4194304},
            {'name': 'persistence', 'start': 8914944, 'size': 2093056}]}

    def test_full_image_selects_only_a_payload(self):
        self.assertEqual(layout.payload_region(self.table(), 5637144576), (269484032, 2147483648))

    def test_rejects_truncated_image(self):
        with self.assertRaises(ValueError):
            layout.payload_region(self.table(), 2147483648)

    def test_rejects_overlap(self):
        table = self.table()
        table['partitions'][2]['start'] = 526336
        with self.assertRaises(ValueError):
            layout.payload_region(table, 5637144576)

    def test_rejects_missing_partition(self):
        table = self.table()
        table['partitions'].pop()
        with self.assertRaises(ValueError):
            layout.payload_region(table, 5637144576)

    def test_rejects_wrong_slot_size(self):
        table = self.table()
        table['partitions'][1]['size'] -= 1
        with self.assertRaises(ValueError):
            layout.payload_region(table, 5637144576)

    def test_rejects_malformed_partition_values(self):
        for value in [None, '526336', -1, True]:
            with self.subTest(value=value):
                table = self.table()
                table['partitions'][1]['start'] = value
                with self.assertRaises(ValueError):
                    layout.payload_region(table, 5637144576)

    def test_rejects_non_object_partition(self):
        table = self.table()
        table['partitions'][1] = None
        with self.assertRaises(ValueError):
            layout.payload_region(table, 5637144576)

    def test_bare_slot_is_the_whole_file(self):
        header = bytearray(2048)
        header[1080:1082] = b'\x53\xef'
        self.assertEqual(layout.slot_region(bytes(header), 2147483648), (0, 2147483648))

    def test_bare_slot_needs_slot_size_and_ext4(self):
        header = bytearray(2048)
        header[1080:1082] = b'\x53\xef'
        self.assertIsNone(layout.slot_region(bytes(header), 2147483648 - 4096))
        self.assertIsNone(layout.slot_region(bytes(2048), 2147483648))
        self.assertIsNone(layout.slot_region(bytes(header[:1000]), 2147483648))

    def test_command_reads_a_bare_slot_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'farstation-update.img'
            with image.open('wb') as f:
                f.truncate(2147483648)   # sparse
                f.seek(1080)
                f.write(b'\x53\xef')
            result = subprocess.run([sys.executable, spec.origin, str(image)], capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout), (0, '0 2147483648\n'))
