import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

PROJECT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('image_builder', str(PROJECT / 'scripts/build-image'))
spec = importlib.util.spec_from_loader(loader.name, loader)
builder = importlib.util.module_from_spec(spec)
with patch.object(sys, 'path', [str(PROJECT / 'scripts'), *sys.path]):
    loader.exec_module(builder)


class BuilderTest(unittest.TestCase):
    def test_failed_unmount_retains_mount_for_cleanup(self):
        work = builder.Workspace.__new__(builder.Workspace)
        work.mounts = ['/test/proc', '/test/dev']
        with patch.object(builder, 'run', side_effect=OSError('busy')):
            with self.assertRaises(OSError):
                work.unmount()
        self.assertEqual(work.mounts, ['/test/proc', '/test/dev'])

    def test_cleanup_stops_chroot_before_unmount_and_detach(self):
        with tempfile.TemporaryDirectory() as directory:
            work = builder.Workspace.__new__(builder.Workspace)
            work.path = Path(directory)
            work.root = work.path / 'root'
            work.root.mkdir()
            work.mounts = ['/test/proc', '/test/dev']
            work.loop = '/dev/loop-test'
            with patch.object(builder.subprocess, 'run') as run:
                run.return_value.returncode = 0
                work.cleanup()
            args = [call.args[0] for call in run.call_args_list]
            self.assertEqual(args[0][0], 'python3')
            self.assertEqual(args[2], ['umount', '-R', '/test/dev'])
            self.assertEqual(args[4], ['umount', '-R', '/test/proc'])
            self.assertEqual(args[-1], ['losetup', '-d', '/dev/loop-test'])

    def test_chroot_never_gets_the_host_dev(self):
        """Debian's package scripts re-owned the build host's /dev/kvm when the host's /dev was bound in."""
        source = (PROJECT / 'scripts/build-image').read_text()
        self.assertNotIn("'/dev', root", source)
        work = builder.Workspace.__new__(builder.Workspace)
        with tempfile.TemporaryDirectory() as directory, patch.object(builder, 'run'), \
                patch.object(builder.os, 'mknod') as mknod, patch.object(builder.os, 'chmod'):
            work.mounts = []
            dev = Path(directory)
            builder.private_dev(work, dev)
            self.assertEqual(work.mounts, [str(dev), str(dev / 'pts'), str(dev / 'shm')])
            self.assertEqual({call.args[0].name for call in mknod.call_args_list},
                             {'null', 'zero', 'full', 'random', 'urandom', 'tty'})
            self.assertEqual(str((dev / 'ptmx').readlink()), 'pts/ptmx')

    def test_persisted_directories_stay_in_the_image(self):
        """live-boot panics at boot on a persistence.conf path the squashfs lacks: the var/log cleanup deleted
        /var/log/farpoint and FarStation 0.1.30 hung on every boot after the first."""
        persisted = builder.persisted_paths(PROJECT / 'config/persistence.conf')
        self.assertIn('/var/log/farpoint', persisted)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for d in ('tmp/x', 'var/log/apt', 'var/log/farpoint', 'home/farstation'):
                (root / d).mkdir(parents=True)
            (root / 'var/log/farpoint/build.jsonl').write_text('{}')
            (root / 'var/log/dpkg.log').write_text('')
            builder.tidy_tree(root, ['tmp', 'var/log'], ['/var/log/farpoint', '/home'])
            self.assertEqual(sorted(p.name for p in (root / 'var/log').iterdir()), ['farpoint'])
            self.assertEqual(list((root / 'var/log/farpoint').iterdir()), [])
            self.assertEqual(list((root / 'tmp').iterdir()), [])
            with self.assertRaisesRegex(RuntimeError, '/var/lib/bluetooth'):
                builder.tidy_tree(root, ['tmp'], ['/home', '/var/lib/bluetooth'])
        self.assertIn('tidy_tree(root,', (PROJECT / 'scripts/build-image').read_text())

    def test_invalid_slot_capacity_fails_before_download(self):
        config = {'SUITE': 'trixie', 'MIRROR': 'https://example.test',
                  'DISK_MIB': '5376', 'ESP_MIB': '256', 'SLOT_MIB': '1024'}
        work = builder.Workspace.__new__(builder.Workspace)
        work.root, work.path = Path('/test/root'), Path('/test')
        with patch.object(builder, 'download') as download:
            with self.assertRaises(ValueError):
                builder.build(work, config)
            download.assert_not_called()
