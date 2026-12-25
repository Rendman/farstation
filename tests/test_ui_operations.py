import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


class OperationUiTest(unittest.TestCase):
    def test_progress_visible_before_worker_and_until_result(self):
        for success in (True, False):
            with self.subTest(success=success):
                events = []
                gtk, gio, glib = MagicMock(), MagicMock(), MagicMock()
                gi = types.ModuleType('gi')
                gi.require_version = MagicMock()
                repository = types.ModuleType('gi.repository')
                repository.Gtk, repository.Gio, repository.GLib = gtk, gio, glib
                glib.Error = RuntimeError
                tasks = []
                glib.timeout_add.side_effect = lambda delay, callback: tasks.append(callback) or len(tasks)
                gtk.Window.return_value.show_all.side_effect = lambda: events.append('shown')
                gio.Subprocess.new.side_effect = lambda *_: events.append('worker') or process
                process = MagicMock()
                process.get_successful.return_value = success
                process.communicate_utf8_finish.return_value = (True, 'Worker error details', None)
                process.communicate_utf8_async.side_effect = lambda _input, _cancel, callback: callback(process, object())
                gtk.MessageDialog.return_value.run.side_effect = lambda: events.append('result')
                gtk.main.side_effect = lambda: tasks[-1]()
                path = Path(__file__).resolve().parents[1] / 'config/rootfs/usr/local/lib/farstation/ui.py'
                with patch.dict(sys.modules, {'gi': gi, 'gi.repository': repository}):
                    spec = importlib.util.spec_from_file_location('operation_ui', path)
                    ui = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(ui)
                    ui.run_operation('Update', 'Installing', ['worker'], 'Done')
                self.assertEqual(events, ['shown', 'worker', 'result'])
                handler = gtk.Window.return_value.connect.call_args.args[1]
                self.assertTrue(handler())
                gtk.Window.return_value.destroy.assert_called_once()
                gtk.main_quit.assert_called_once()
                if not success:
                    gtk.MessageDialog.return_value.format_secondary_text.assert_called_with('Worker error details')
