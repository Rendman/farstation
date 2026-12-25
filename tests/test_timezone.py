import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from datetime import datetime

PROJECT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('timezone_helper', str(PROJECT / 'config/rootfs/usr/local/sbin/farstation-set-timezone'))
spec = importlib.util.spec_from_loader(loader.name, loader)
timezone = importlib.util.module_from_spec(spec)
loader.exec_module(timezone)


class TimezoneTest(unittest.TestCase):
    def test_restore_uses_persisted_zone_instead_of_new_firmware_default(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'timezone'
            default = Path(directory) / 'default'
            state.write_text('America/New_York\n')
            default.write_text('America/Chicago\n')
            with patch.object(timezone, 'STATE', state), patch.object(timezone, 'DEFAULT', default), patch.object(timezone.os, 'geteuid', return_value=0), patch.object(timezone.sys, 'argv', ['helper', '--restore']), patch.object(timezone, 'apply_timezone') as apply:
                timezone.main()
                apply.assert_called_once_with('America/New_York')

    def test_first_boot_restores_firmware_default(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'timezone'
            default = Path(directory) / 'default'
            default.write_text('America/Chicago\n')
            with patch.object(timezone, 'STATE', state), patch.object(timezone, 'DEFAULT', default), patch.object(timezone.os, 'geteuid', return_value=0), patch.object(timezone.sys, 'argv', ['helper', '--restore']), patch.object(timezone, 'apply_timezone') as apply:
                timezone.main()
                apply.assert_called_once_with('America/Chicago')

    def test_invalid_zone_never_calls_system_tool(self):
        with patch.object(timezone.subprocess, 'run') as run:
            with self.assertRaises(ValueError):
                timezone.apply_timezone('../../etc/passwd')
            run.assert_not_called()

    def test_selection_saved_after_system_update(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'timezone'
            with patch.object(timezone.subprocess, 'run') as run:
                timezone.apply_timezone('America/Chicago', state)
                run.assert_called_once_with(['/usr/bin/timedatectl', 'set-timezone', 'America/Chicago'], check=True, timeout=20)
            self.assertEqual(state.read_text(), 'America/Chicago\n')
            self.assertEqual(state.stat().st_mode & 0o777, 0o600)

    def test_failed_system_update_preserves_saved_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'timezone'
            state.write_text('America/New_York\n')
            with patch.object(timezone.subprocess, 'run', side_effect=OSError('Failed')):
                with self.assertRaises(OSError):
                    timezone.apply_timezone('America/Chicago', state)
            self.assertEqual(state.read_text(), 'America/New_York\n')

    def test_default_zone_observes_daylight_saving(self):
        zone = ZoneInfo('America/Chicago')
        self.assertNotEqual(datetime(2026, 1, 1, tzinfo=zone).utcoffset(), datetime(2026, 7, 1, tzinfo=zone).utcoffset())
