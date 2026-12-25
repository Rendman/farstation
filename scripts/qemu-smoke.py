#!/usr/bin/env python3
"""Bounded UEFI boot smoke test; leave serial output for diagnosis."""
import os
import pathlib
import json
import socket
import subprocess
import sys
import time

log = pathlib.Path(sys.argv[1])
timeout = int(os.environ.get('QEMU_BOOT_TIMEOUT', '240'))
with subprocess.Popen(sys.argv[2:]) as vm:
    try:
        deadline = time.monotonic() + timeout
        print(f'Waiting up to {timeout}s for guest readiness (headless boot)...', flush=True)
        while time.monotonic() < deadline:
            if log.exists() and 'FARSTATION_FAILED:' in log.read_text(errors='replace'):
                sys.exit(f'FAIL: guest readiness check failed. See {log}')
            if log.exists() and 'FARSTATION_READY' in log.read_text(errors='replace'):
                # Save the actual display for visual review when QMP is available.
                qmp = log.parent / 'qmp.sock'
                if qmp.exists():
                    # The panel process can exist before X has painted its first frame.
                    time.sleep(10)
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                        connection.settimeout(10)
                        connection.connect(str(qmp))
                        stream = connection.makefile('rwb')
                        json.loads(stream.readline())
                        for command in (
                            {'execute': 'qmp_capabilities'},
                            {'execute': 'screendump', 'arguments': {'filename': str(log.parent / 'desktop.ppm')}},
                            {'execute': 'system_powerdown'},
                        ):
                            stream.write(json.dumps(command).encode() + b'\n')
                            stream.flush()
                            while True:
                                response = json.loads(stream.readline())
                                if 'error' in response:
                                    sys.exit(f'FAIL: display capture failed: {response["error"]}')
                                if 'return' in response:
                                    break
                    try:
                        vm.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        print('Guest shutdown timed out; stopping the test VM.', file=sys.stderr)
                print('PASS: UEFI boot, MATE panel, networking service, smart-card stack, certificates, and persistence mounts.')
                sys.exit(0)
            if vm.poll() is not None:
                sys.exit(f'FAIL: QEMU exited before readiness. See {log}')
            time.sleep(1)
        sys.exit(f'FAIL: boot timed out after {timeout}s. See {log}')
    except KeyboardInterrupt:
        print(f'Smoke test cancelled. Serial log: {log}', file=sys.stderr)
        sys.exit(130)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=10)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
