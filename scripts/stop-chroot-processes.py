#!/usr/bin/env python3
"""Stop processes rooted in one build chroot, using pidfds to avoid PID reuse."""
import os
from pathlib import Path
import signal
import sys
import time


def belongs_to_chroot(process_root, chroot):
    return process_root == chroot or chroot in process_root.parents


def stop_processes(chroot):
    chroot = Path(chroot).resolve(strict=True)
    if chroot == Path('/'):
        raise ValueError('Refusing to operate on the host root')
    handles = []
    try:
        for process in Path('/proc').iterdir():
            if not process.name.isdecimal() or int(process.name) == os.getpid():
                continue
            descriptor = None
            try:
                descriptor = os.pidfd_open(int(process.name))
                process_root = Path(os.readlink(process / 'root'))
                if not belongs_to_chroot(process_root, chroot):
                    continue
                print(f'Stopping build-chroot process {process.name}', flush=True)
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                handles.append(descriptor)
                descriptor = None
            except (FileNotFoundError, ProcessLookupError):
                pass
            finally:
                if descriptor is not None:
                    os.close(descriptor)
        # Poll pidfds: readable means the process exited, including unreaped zombies.
        import select
        deadline = time.monotonic() + 5
        remaining = list(handles)
        while remaining and time.monotonic() < deadline:
            exited, _, _ = select.select(remaining, [], [], 0.1)
            remaining = [fd for fd in remaining if fd not in exited]
        for descriptor in remaining:
            try:
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 5
        while remaining and time.monotonic() < deadline:
            exited, _, _ = select.select(remaining, [], [], 0.1)
            remaining = [fd for fd in remaining if fd not in exited]
        if remaining:
            raise RuntimeError('Build-chroot processes did not exit; refusing to ignore busy mounts')
    finally:
        for descriptor in handles:
            os.close(descriptor)


if __name__ == '__main__':
    if len(sys.argv) != 2 or os.geteuid() != 0:
        sys.exit('Usage: sudo python3 stop-chroot-processes.py BUILD_ROOT')
    stop_processes(sys.argv[1])
