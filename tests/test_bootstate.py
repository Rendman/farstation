"""The boot counter's file on the EFI partition (usr/local/lib/farstation/bootstate.py) and the command that
clears it (usr/local/sbin/farstation-bootstate): rewritten in place on real FAT12/16/32 images, nothing else on
the partition touched, and the confirm/clear/reset rules."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
LIB = PROJECT / 'config/rootfs/usr/local/lib/farstation'
sys.path.insert(0, str(LIB))
import bootstate  # noqa: E402

CLI = PROJECT / 'config/rootfs/usr/local/sbin/farstation-bootstate'
TOOLS = all(shutil.which(t) for t in ('mkfs.fat', 'mmd', 'mcopy', 'mtype', 'fsck.fat'))


def make_esp(directory, fat, size_mib, extra_files=0):
    """A FAT image like FAR_EFI: EFI/BOOT, EFI/farstation/{grub.cfg,active.cfg,bootstate} (long names)."""
    image = Path(directory) / f'esp{fat}.img'
    with open(image, 'wb') as f:
        f.truncate(size_mib * 1024 * 1024)
    subprocess.run(['mkfs.fat', '-F', str(fat), '-n', 'FAR_EFI', str(image)], check=True, capture_output=True)
    env = {**os.environ, 'MTOOLS_SKIP_CHECK': '1'}
    for d in ('::/EFI', '::/EFI/BOOT', '::/EFI/farstation'):
        subprocess.run(['mmd', '-i', str(image), d], check=True, env=env)
    src = Path(directory) / 'src'
    src.mkdir(exist_ok=True)
    files = {'grub.cfg': b'set timeout=3\n' * 50, 'active.cfg': b'set default=slot-a\n'}
    for i in range(extra_files):   # earlier files, so bootstate does not start in the first cluster
        files[f'theme-{i}.png'] = os.urandom(3000)
    files['bootstate'] = bootstate.env_block({})
    for name, data in files.items():
        (src / name).write_bytes(data)
        subprocess.run(['mcopy', '-i', str(image), str(src / name), f'::/EFI/farstation/{name}'], check=True, env=env)
    return image, env


@unittest.skipUnless(TOOLS, 'needs dosfstools and mtools')
class FatTest(unittest.TestCase):
    def check(self, fat, size_mib, extra_files=0):
        with tempfile.TemporaryDirectory() as d:
            image, env = make_esp(d, fat, size_mib, extra_files)
            self.assertEqual(bootstate.read_file(str(image)), bootstate.env_block({}))
            self.assertEqual(bootstate.load(str(image)), {})
            before = image.read_bytes()
            bootstate.store(str(image), {'fp_pending': 'a', 'fp_fails': '2', 'fp_active': 'b'})
            after = image.read_bytes()
            # Only the file's own bytes changed: no FAT, directory or boot-sector writes.
            spans = bootstate.Fat(os.open(image, os.O_RDONLY)).locate(bootstate.PATH)
            inside = set()
            for off, n in spans:
                inside.update(range(off, off + n))
            changed = [i for i in range(len(before)) if before[i] != after[i]]
            self.assertTrue(changed)
            self.assertTrue(all(i in inside for i in changed))
            # mtools and fsck agree the partition is intact and the file holds the new block.
            out = subprocess.run(['mtype', '-i', str(image), '::/EFI/farstation/bootstate'], check=True,
                                 capture_output=True, env=env).stdout
            self.assertEqual(out, bootstate.env_block({'fp_pending': 'a', 'fp_fails': '2', 'fp_active': 'b'}))
            fsck = subprocess.run(['fsck.fat', '-n', str(image)], capture_output=True, text=True)
            self.assertEqual(fsck.returncode, 0, fsck.stdout + fsck.stderr)
            self.assertEqual(bootstate.load(str(image)), {'fp_pending': 'a', 'fp_fails': '2', 'fp_active': 'b'})

    def test_fat32(self):
        self.check(32, 64, extra_files=3)

    def test_fat16(self):
        self.check(16, 32, extra_files=3)

    def test_fat12_small_clusters(self):
        """512-byte clusters: the file spans two clusters, found through the FAT chain."""
        self.check(12, 2, extra_files=2)

    def test_missing_file_and_wrong_size(self):
        with tempfile.TemporaryDirectory() as d:
            image, _ = make_esp(d, 32, 64)
            with self.assertRaises(FileNotFoundError):
                bootstate.read_file(str(image), '/EFI/farstation/nothing')
            with self.assertRaises(ValueError):
                bootstate.write_in_place(str(image), b'x' * 10)

    def test_not_fat(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'\0' * 4096)
            f.flush()
            with self.assertRaises(ValueError):
                bootstate.read_file(f.name)


class EnvBlockTest(unittest.TestCase):
    def test_round_trip_and_garbage(self):
        block = bootstate.env_block({'fp_fails': '3', 'fp_pending': '', 'fp_active': None})
        self.assertEqual(len(block), 1024)
        self.assertTrue(block.startswith(b'# GRUB Environment Block\nfp_fails=3\n#'))
        self.assertEqual(bootstate.parse_env(block), {'fp_fails': '3'})
        # GRUB writes empty values as "name=": read back as empty strings (no failures, no slot).
        grub = bootstate.ENV_HEADER + b'fp_pending=\nfp_fails=1\n'
        self.assertEqual(bootstate.parse_env(grub + b'#' * (1024 - len(grub))), {'fp_pending': '', 'fp_fails': '1'})
        for garbage in (b'', b'\0' * 1024, b'X' + block[1:], block[:1000]):   # empty, zeroed, torn header, short
            self.assertEqual(bootstate.parse_env(garbage), {})
        with self.assertRaises(ValueError):
            bootstate.env_block({'fp_fails': 'a\nb'})


@unittest.skipUnless(TOOLS, 'needs dosfstools and mtools')
class CommandTest(unittest.TestCase):
    def run_cli(self, d, image, cmdline, *args):
        (Path(d) / 'cmdline').write_text(cmdline + '\n')
        env = {**os.environ, 'FARSTATION_ESP': str(image), 'FARSTATION_CMDLINE': str(Path(d) / 'cmdline'),
               'FARSTATION_LOCK': str(Path(d) / 'lock'), 'FARSTATION_ASSUME_DESKTOP': '1', 'PYTHONPATH': str(LIB)}
        return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)

    def state(self, image):
        return {k: v for k, v in bootstate.load(str(image)).items() if v}

    def test_rules(self):
        normal = 'boot=live persistence farstation.slot=A farstation.boot=normal panic=15'
        with tempfile.TemporaryDirectory() as d:
            image, _ = make_esp(d, 32, 64)
            pending = {'fp_pending': 'a', 'fp_fails': '1', 'fp_active': 'b'}

            bootstate.store(str(image), pending)
            r = self.run_cli(d, image, normal, 'confirm')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.state(image), {'fp_active': 'b'})   # a normal boot keeps the slot it booted

            bootstate.store(str(image), {'fp_pending': 'b', 'fp_fails': '2'})
            self.run_cli(d, image, normal.replace('slot=A', 'slot=B').replace('boot=normal', 'boot=fallback'), 'confirm')
            self.assertEqual(self.state(image), {'fp_active': 'b'})   # the fallback slot takes over

            bootstate.store(str(image), {'fp_fails': '4'})
            self.run_cli(d, image, 'boot=live farstation.slot=A farstation.boot=safe', 'confirm')
            self.assertEqual(self.state(image), {'fp_fails': '4'})    # safe mode leaves the count alone

            bootstate.store(str(image), pending)
            self.run_cli(d, image, 'boot=live farstation.installer=1', 'confirm')
            self.assertEqual(self.state(image), pending)              # the installer stick never touches it

            self.run_cli(d, image, 'boot=live farstation.slot=A farstation.boot=safe', 'clear')
            self.assertEqual(self.state(image), {'fp_active': 'b'})   # Restart Normally
            self.run_cli(d, image, normal, 'reset')
            self.assertEqual(self.state(image), {})                   # Firmware Update

            bootstate.store(str(image), pending)
            r = self.run_cli(d, image, normal, 'status')
            self.assertEqual(json.loads(r.stdout), {'boot': 'normal', 'slot': 'A', **pending})

    def test_a_disk_without_the_counter_is_fine(self):
        with tempfile.TemporaryDirectory() as d:
            image, env = make_esp(d, 32, 64)
            subprocess.run(['mdel', '-i', str(image), '::/EFI/farstation/bootstate'], check=True, env=env)
            r = self.run_cli(d, image, 'farstation.slot=A farstation.boot=normal', 'confirm')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('no boot counter', r.stdout)

    def test_desktop_never_starting_leaves_the_boot_counted(self):
        with tempfile.TemporaryDirectory() as d:
            image, _ = make_esp(d, 32, 64)
            bootstate.store(str(image), {'fp_pending': 'a'})
            (Path(d) / 'cmdline').write_text('farstation.slot=A farstation.boot=normal\n')
            env = {**os.environ, 'FARSTATION_ESP': str(image), 'FARSTATION_CMDLINE': str(Path(d) / 'cmdline'),
                   'FARSTATION_LOCK': str(Path(d) / 'lock'), 'PATH': str(Path(d)), 'PYTHONPATH': str(LIB)}   # pgrep: never up
            (Path(d) / 'pgrep').write_text('#!/bin/sh\nexit 1\n')
            os.chmod(Path(d) / 'pgrep', 0o755)
            r = subprocess.run([sys.executable, str(CLI), 'confirm', '--wait', '1'], env=env, capture_output=True,
                               text=True)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(self.state(image), {'fp_pending': 'a'})


class BootMenuTest(unittest.TestCase):
    """config/grub.cfg's rules, as text (QEMU boots the real images: tests/qemu_boot_counter.py)."""
    def test_menu(self):
        cfg = (PROJECT / 'config/grub.cfg').read_text()
        entries = cfg.split('menuentry ')[1:]
        normal = [e for e in entries if '--id slot-' in e]
        safe = [e for e in entries if '--id safe' in e]
        self.assertEqual(len(normal), 2)
        self.assertEqual(len(safe), 1)
        for e in normal:
            linux = next(l for l in e.splitlines() if l.strip().startswith('linux '))
            self.assertIn(' persistence ', linux)
            self.assertIn(' panic=15 ', linux)
            self.assertIn('farstation.boot=$fp_mode', linux)
            self.assertIn('save_env --file $fp_state fp_pending fp_fails fp_active', e)
        linux = next(l for l in safe[0].splitlines() if l.strip().startswith('linux '))
        self.assertNotIn('persistence', linux)
        self.assertNotIn('panic=', linux)
        self.assertNotIn('save_env', safe[0])
        self.assertIn('load_env --file $fp_state fp_pending fp_fails fp_active', cfg)
        build = (PROJECT / 'scripts/build-image').read_text()
        self.assertEqual(build.count('configfile loadenv test'), 2)
        self.assertIn("(efi / 'farstation/bootstate').write_bytes(bootstate.env_block({}))", build)
        self.assertIn('farstation-bootstate.service', (PROJECT / 'config/rootfs/tmp/configure-image').read_text())

    def test_notice_wording_is_generic(self):
        notice = (PROJECT / 'config/rootfs/usr/local/bin/farstation-boot-notice').read_text()
        self.assertIn('Please tell your administrator.', notice)
        spec = importlib.util.spec_from_loader('notice', loader=None)
        mod = importlib.util.module_from_spec(spec)
        exec(compile(notice, 'farstation-boot-notice', 'exec'), mod.__dict__)
        self.assertEqual(mod.boot_mode('a farstation.boot=safe b'), 'safe')
        self.assertIsNone(mod.boot_mode('boot=live farstation.installer=1'))


if __name__ == '__main__':
    unittest.main()
