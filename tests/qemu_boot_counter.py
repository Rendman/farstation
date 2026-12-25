#!/usr/bin/env python3
"""Boots a FarStation disk in QEMU through the boot counter's scenarios (config/grub.cfg): normal boots, a
settings bug that stops every boot (0.1.30's), a broken current slot, and a power cut during boot.

The disk is assembled the way farstation-install lays it out (FAR_EFI, FAR_A, FAR_B, persistence) from a slot
image (farstation-update.img), without root. Each boot's kernel command line (on the serial console) says which
slot and mode GRUB chose; the readiness check (farstation-health) says whether it reached the desktop.

  tests/qemu_boot_counter.py SLOT_IMAGE [--work DIR] [--emulate-confirm] [--only NAME,...]

--emulate-confirm: for a slot built before the boot counter (no farstation-bootstate.service), the harness
plays the service: after a boot reaches the desktop it runs farstation-bootstate against the disk's EFI
partition. Without it, the slot's own service must confirm (the release gate, on new images).
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'config/rootfs/usr/local/lib/farstation'))
import bootstate  # noqa: E402

MIB = 1024 * 1024
ESP_MIB, SLOT_MIB, PERSIST_MIB = 256, 2048, 256
LAYOUT = [('FAR_EFI', 1, ESP_MIB), ('FAR_A', 1 + ESP_MIB, SLOT_MIB), ('FAR_B', 1 + ESP_MIB + SLOT_MIB, SLOT_MIB),
          ('persistence', 1 + ESP_MIB + 2 * SLOT_MIB, PERSIST_MIB)]
DISK_MIB = 1 + ESP_MIB + 2 * SLOT_MIB + PERSIST_MIB + 1
OVMF_CODE = next((p for p in ('/usr/share/edk2/x64/OVMF_CODE.4m.fd', '/usr/share/OVMF/OVMF_CODE_4M.fd',
                              '/usr/share/OVMF/OVMF_CODE.fd') if Path(p).exists()), None)
OVMF_VARS = OVMF_CODE.replace('CODE', 'VARS') if OVMF_CODE else None
BOOT_TIMEOUT = int(os.environ.get('QEMU_BOOT_TIMEOUT', '300'))


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def debugfs_write(image, path, data, work):
    src = Path(work) / 'debugfs-src'
    src.write_bytes(data)
    subprocess.run(['debugfs', '-w', '-R', f'rm {path}', str(image)], capture_output=True)
    run('debugfs', '-w', '-R', f'write {src} {path}', image, capture_output=True)


class Disk:
    def __init__(self, work, slot_image, grub_cfg, persistence_conf, confirms=True, break_slot=None):
        self.work = Path(work)
        self.path = self.work / 'disk.img'
        self.mtools = {**os.environ, 'MTOOLS_SKIP_CHECK': '1'}
        parts = {}
        for label in ('FAR_A', 'FAR_B'):
            img = self.work / f'{label}.img'
            run('cp', '--sparse=always', slot_image, img)
            run('e2label', img, label)
            run('tune2fs', '-U', 'random', img, capture_output=True)
            if confirms:   # what a slot built with the boot counter declares (scripts/build-image)
                version = re.search(rb'slot_version="([^"]*)"',
                                    subprocess.run(['debugfs', '-R', 'cat /farstation.cfg', str(img)],
                                                   capture_output=True).stdout)
                v = version.group(1).decode() if version else 'test'
                debugfs_write(img, '/farstation.cfg', f'set slot_version="{v}"\nset slot_confirms=1\n'.encode(), work)
            if break_slot == label:   # a firmware whose kernel cannot start its initramfs
                debugfs_write(img, '/live/initrd.img', os.urandom(1 << 20), work)
            parts[label] = img
        efi_dir = self.work / 'efi'
        shutil.rmtree(efi_dir, ignore_errors=True)
        efi_dir.mkdir()
        run('debugfs', '-R', f'rdump /efi {efi_dir}', slot_image, capture_output=True)
        esp = self.work / 'esp.img'
        esp.unlink(missing_ok=True)
        run('truncate', '-s', f'{ESP_MIB}M', esp)
        run('mkfs.fat', '-F', '32', '-n', 'FAR_EFI', esp, capture_output=True)
        run('mcopy', '-s', '-i', esp, *sorted((efi_dir / 'efi').iterdir()), '::/', env=self.mtools)
        # Test copy: the kernel's log level raised so its "Command line:" (GRUB's choice) reaches the serial
        # console. Nothing else differs from the device's menu.
        (self.work / 'grub.cfg').write_text(Path(grub_cfg).read_text().replace(' loglevel=3 ', ' loglevel=6 '))
        (self.work / 'active.cfg').write_text('set default=slot-a\n')
        (self.work / 'bootstate').write_bytes(bootstate.env_block({}))
        for name in ('grub.cfg', 'active.cfg', 'bootstate'):
            run('mcopy', '-o', '-i', esp, self.work / name, f'::/EFI/farstation/{name}', env=self.mtools)
        parts['FAR_EFI'] = esp
        pdir = self.work / 'persistence'
        shutil.rmtree(pdir, ignore_errors=True)
        pdir.mkdir()
        (pdir / 'persistence.conf').write_text(persistence_conf)
        pimg = self.work / 'persistence.img'
        pimg.unlink(missing_ok=True)
        run('truncate', '-s', f'{PERSIST_MIB}M', pimg)
        run('mkfs.ext4', '-q', '-F', '-L', 'persistence', '-m', '0', '-d', pdir, pimg)
        parts['persistence'] = pimg
        self.path.unlink(missing_ok=True)
        run('truncate', '-s', f'{DISK_MIB}M', self.path)
        table = 'label: gpt\n' + ''.join(
            f'start={start * 2048}, size={size * 2048}, type={"uefi" if name == "FAR_EFI" else "linux"}, name={name}\n'
            for name, start, size in LAYOUT)
        run('sfdisk', '-q', self.path, input=table.encode())
        for name, start, _ in LAYOUT:
            run('dd', f'if={parts[name]}', f'of={self.path}', 'bs=4M', f'seek={start * MIB}', 'oflag=seek_bytes',
                'conv=notrunc,sparse', 'status=none')
        self.vars = self.work / 'vars.fd'
        shutil.copyfile(OVMF_VARS, self.vars)

    def esp_offset(self):
        return LAYOUT[0][1] * MIB

    def counter(self):
        """The boot counter as the disk holds it now."""
        esp = self.work / 'esp-now.img'
        run('dd', f'if={self.path}', f'of={esp}', 'bs=1M', f'skip={LAYOUT[0][1]}', f'count={ESP_MIB}', 'status=none')
        return {k: v for k, v in bootstate.load(str(esp)).items() if v}

    def confirm_as_service(self, cmdline):
        """Runs the real farstation-bootstate confirm against the disk's EFI partition (a slot without the
        service: --emulate-confirm)."""
        esp = self.work / 'esp-now.img'
        run('dd', f'if={self.path}', f'of={esp}', 'bs=1M', f'skip={LAYOUT[0][1]}', f'count={ESP_MIB}', 'status=none')
        (self.work / 'cmdline').write_text(cmdline + '\n')
        env = {**os.environ, 'FARSTATION_ESP': str(esp), 'FARSTATION_CMDLINE': str(self.work / 'cmdline'),
               'FARSTATION_LOCK': str(self.work / 'lock'), 'FARSTATION_ASSUME_DESKTOP': '1',
               'PYTHONPATH': str(PROJECT / 'config/rootfs/usr/local/lib/farstation')}
        out = subprocess.run([sys.executable, str(PROJECT / 'config/rootfs/usr/local/sbin/farstation-bootstate'),
                              'confirm'], env=env, capture_output=True, text=True, check=True).stdout.strip()
        run('dd', f'if={esp}', f'of={self.path}', 'bs=1M', f'seek={LAYOUT[0][1]}', 'conv=notrunc', 'status=none')
        return out

    def boot(self, n, kill_after=None, wait_confirm=False, old_health=False):
        """One boot. Returns (slot, mode, outcome): outcome 'ready', 'ready-safe', 'stopped' (QEMU exited: a
        panic's restart), 'timeout', or 'killed' (kill_after seconds after the kernel started)."""
        log = self.work / f'serial-{n}.log'
        log.unlink(missing_ok=True)
        args = ['qemu-system-x86_64', '-machine', 'q35', '-m', '3072', '-smp', '2',
                '-drive', f'if=pflash,format=raw,readonly=on,file={OVMF_CODE}',
                '-drive', f'if=pflash,format=raw,file={self.vars}',
                '-drive', f'file={self.path},format=raw,if=virtio',
                '-device', 'qemu-xhci', '-device', 'usb-tablet',   # as ./run (Horizon's USB service needs one)
                '-device', 'virtio-vga', '-netdev', 'user,id=n0', '-device', 'virtio-net-pci,netdev=n0',
                '-no-reboot', '-display', 'none', '-monitor', 'none', '-serial', f'file:{log}']
        args[1:1] = ['-enable-kvm', '-cpu', 'host'] if os.access('/dev/kvm', os.W_OK) else ['-accel', 'tcg', '-cpu', 'max']
        vm = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.monotonic()
        slot = mode = None
        cmdline = ''
        outcome = 'timeout'
        kernel_at = None
        try:
            while time.monotonic() - start < BOOT_TIMEOUT:
                text = log.read_text(errors='replace') if log.exists() else ''
                m = re.search(r'Kernel command line: (.*)', text)
                if m and slot is None:
                    cmdline = m.group(1).strip()
                    s = re.search(r'farstation\.slot=(\S+)', cmdline)
                    b = re.search(r'farstation\.boot=(\S+)', cmdline)
                    slot, mode = (s.group(1) if s else '?'), (b.group(1) if b else '?')
                    kernel_at = time.monotonic()
                if kill_after is not None and kernel_at and time.monotonic() - kernel_at >= kill_after:
                    outcome = 'killed'
                    break
                if 'FARSTATION_READY safe' in text:
                    outcome = 'ready-safe'
                elif old_health and mode == 'safe' and 'FARSTATION_FAILED' in text and 'findmnt -n /home' in text:
                    outcome = 'ready-safe'   # a slot from before safe mode: its check stops at the missing settings
                elif 'FARSTATION_READY' in text:
                    outcome = 'ready'
                if outcome.startswith('ready'):
                    if wait_confirm:   # the slot's own service: wait for its line before switching off
                        for _ in range(60):
                            if 'Boot counter confirm' in log.read_text(errors='replace'):
                                break
                            time.sleep(1)
                    break
                if vm.poll() is not None:
                    outcome = 'stopped'
                    break
                if outcome == 'timeout' and 'FARSTATION_FAILED' in text and mode != 'safe':
                    outcome = 'unhealthy'   # the desktop came up but the readiness check failed: see the log
                    break
                time.sleep(1)
        finally:
            if vm.poll() is None:
                vm.kill()
                vm.wait()
        self.last_cmdline = cmdline
        return slot, mode, outcome


SCENARIOS = {}


def scenario(fn):
    SCENARIOS[fn.__name__] = fn
    return fn


def boots(disk, count, emulate, results, **kw):
    for _ in range(count):
        n = len(results) + 1
        slot, mode, outcome = disk.boot(n, wait_confirm=not emulate, old_health=emulate, **kw)
        if emulate and outcome == 'ready':
            disk.confirm_as_service(disk.last_cmdline)
        results.append((slot, mode, outcome, disk.counter()))
        print(f'  boot {n}: slot {slot} {mode} -> {outcome}; counter {json.dumps(results[-1][3])}', flush=True)
    return results


GOOD_CONF = (PROJECT / 'config/persistence.conf').read_text()
BAD_CONF = GOOD_CONF + '/var/log/not-in-the-image union\n'   # 0.1.30's bug: live-boot panics


@scenario
def normal_boots(work, slot_image, grub_cfg, emulate):
    disk = Disk(work, slot_image, grub_cfg, GOOD_CONF)
    r = boots(disk, 3, emulate, [])
    return [x[:3] for x in r] == [('A', 'normal', 'ready')] * 3 and r[-1][3] == {}


@scenario
def settings_bug_reaches_safe_mode(work, slot_image, grub_cfg, emulate):
    disk = Disk(work, slot_image, grub_cfg, BAD_CONF)
    r = boots(disk, 5, emulate, [])
    want = [('A', 'normal', 'stopped')] * 2 + [('B', 'fallback', 'stopped')] * 2 + [('A', 'safe', 'ready-safe')]
    ok = [x[:3] for x in r] == want and r[-1][3].get('fp_fails') == '4'
    r = boots(disk, 1, emulate, r)   # safe mode stays
    return ok and r[-1][:3] == ('A', 'safe', 'ready-safe')


@scenario
def broken_slot_falls_back_and_stays(work, slot_image, grub_cfg, emulate):
    disk = Disk(work, slot_image, grub_cfg, GOOD_CONF, break_slot='FAR_A')
    r = boots(disk, 4, emulate, [])
    want = [('A', 'normal', 'stopped')] * 2 + [('B', 'fallback', 'ready'), ('B', 'normal', 'ready')]
    return [x[:3] for x in r] == want and r[-1][3] == {'fp_active': 'b'}


@scenario
def power_cuts_during_boot(work, slot_image, grub_cfg, emulate):
    """Two cuts in a row count as failures (documented: the next boot falls back); one cut does not."""
    disk = Disk(work, slot_image, grub_cfg, GOOD_CONF)
    r = boots(disk, 1, emulate, [], kill_after=3)
    r = boots(disk, 1, emulate, r)
    ok1 = r[0][:3] == ('A', 'normal', 'killed') and r[1][:3] == ('A', 'normal', 'ready') and r[1][3] == {}
    r = boots(disk, 2, emulate, r, kill_after=3)
    r = boots(disk, 1, emulate, r)
    return ok1 and r[-1][:3] == ('B', 'fallback', 'ready') and r[-1][3] == {'fp_active': 'b'}


@scenario
def old_slot_without_counter_is_skipped(work, slot_image, grub_cfg, emulate):
    """Slot B from before the boot counter: never chosen as the fallback (it could not confirm)."""
    disk = Disk(work, slot_image, grub_cfg, BAD_CONF, confirms=True)
    b = disk.work / 'FAR_B.img'
    subprocess.run(['debugfs', '-w', '-R', 'rm /farstation.cfg', str(b)], capture_output=True)
    debugfs_write(b, '/farstation.cfg', b'set slot_version="old"\n', work)
    run('dd', f'if={b}', f'of={disk.path}', 'bs=4M', f'seek={LAYOUT[2][1] * MIB}', 'oflag=seek_bytes',
        'conv=notrunc,sparse', 'status=none')
    r = boots(disk, 3, emulate, [])
    want = [('A', 'normal', 'stopped')] * 2 + [('A', 'safe', 'ready-safe')]
    return [x[:3] for x in r] == want


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('slot_image')
    ap.add_argument('--work', default=str(Path.home() / '.cache/farstation-boot-counter'))
    ap.add_argument('--grub-cfg', default=str(PROJECT / 'config/grub.cfg'))
    ap.add_argument('--emulate-confirm', action='store_true')
    ap.add_argument('--only')
    a = ap.parse_args()
    if not OVMF_CODE:
        sys.exit('No OVMF firmware found.')
    names = a.only.split(',') if a.only else list(SCENARIOS)
    failed = []
    for name in names:
        work = Path(a.work) / name
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        print(f'{name}:', flush=True)
        ok = SCENARIOS[name](work, a.slot_image, a.grub_cfg, a.emulate_confirm)
        print(f'  {"PASS" if ok else "FAIL"}', flush=True)
        if ok:
            shutil.rmtree(work, ignore_errors=True)   # keep a failure's disk and serial logs
        else:
            failed.append(name)
    print('ALL PASS' if not failed else 'FAILED: ' + ', '.join(failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
