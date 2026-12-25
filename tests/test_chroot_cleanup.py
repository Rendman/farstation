import importlib.util
from pathlib import Path
import unittest

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cleanup', PROJECT / 'scripts/stop-chroot-processes.py')
cleanup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleanup)


class CleanupTest(unittest.TestCase):
    def test_exact_root_and_nested_roots_are_selected(self):
        root = Path('/build/job/root')
        self.assertTrue(cleanup.belongs_to_chroot(root, root))
        self.assertTrue(cleanup.belongs_to_chroot(root / 'nested', root))

    def test_host_and_other_builds_are_excluded(self):
        root = Path('/build/job/root')
        for other in ('/', '/build/other/root', '/build/job/root-other'):
            self.assertFalse(cleanup.belongs_to_chroot(Path(other), root))

    def test_host_root_is_rejected_before_signaling(self):
        with self.assertRaisesRegex(ValueError, 'host root'):
            cleanup.stop_processes('/')
