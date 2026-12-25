import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('farstation_control', str(PROJECT / 'config/rootfs/usr/local/sbin/farstation-control'))
spec = importlib.util.spec_from_loader(loader.name, loader)
control = importlib.util.module_from_spec(spec)
loader.exec_module(control)


def node(ident, media_class, name, description, nick=None, volumes=(1.0, 1.0), mute=False):
    props = {'media.class': media_class, 'node.name': name, 'node.description': description}
    if nick:
        props['node.nick'] = nick
    return {'id': ident, 'type': 'PipeWire:Interface:Node',
            'info': {'props': props, 'params': {'Props': [{'channelVolumes': list(volumes), 'mute': mute}]}}}


DUMP = [
    {'id': 40, 'type': 'PipeWire:Interface:Metadata', 'props': {'metadata.name': 'default'},
     'metadata': [{'subject': 0, 'key': 'default.audio.sink', 'value': {'name': 'bluez_output.44_5E.1'}},
                  {'subject': 0, 'key': 'default.audio.source', 'value': {'name': 'pro-input-0'}}]},
    node(35, 'Audio/Sink', 'pro-output-0', 'Built-in Audio Pro', 'ALC3204 Analog', volumes=(0.125, 0.125)),
    node(46, 'Audio/Sink', 'pro-output-3', 'Built-in Audio Pro 3', 'HDMI 0'),
    node(161, 'Audio/Sink', 'bluez_output.44_5E.1', 'Razer Barracuda X (BT)', mute=True),
    node(60, 'Audio/Sink', 'usb-leviathan', 'Razer Leviathan V2 X Analog Stereo', 'Razer Leviathan V2 X'),
    node(61, 'Audio/Source', 'pro-input-0', 'Built-in Audio Pro', 'ALC3204 Analog'),
    node(62, 'Audio/Source', 'pro-input-2', 'Built-in Audio Pro 2', 'ALC3204 Alt Analog'),
    node(59, 'Audio/Source', 'camera', 'USB 2.0 Camera Mono', 'USB 2.0 Camera', volumes=(8.0,)),
    {'id': 160, 'type': 'PipeWire:Interface:Node', 'info': {'props': {'media.class': 'Stream/Output/Audio'}}},
]


class AudioTest(unittest.TestCase):
    def test_outputs_and_inputs_get_readable_labels_defaults_and_cubic_volume(self):
        items = control.parse_audio(DUMP, hdmi_present=True)
        self.assertEqual(items, [
            ('output', 35, 0, 50, 0, 'Built-in speaker'),
            ('output', 46, 0, 100, 0, 'Monitor audio 1'),
            ('output', 161, 1, 100, 1, 'Razer Barracuda X (BT)'),
            ('output', 60, 0, 100, 0, 'Razer Leviathan V2 X'),
            ('input', 61, 1, 100, 0, 'Built-in microphone'),
            ('input', 62, 0, 100, 0, 'Built-in microphone 2'),
            ('input', 59, 0, 100, 0, 'USB 2.0 Camera'),
        ])

    def test_monitor_audio_is_hidden_without_a_monitor_that_takes_it(self):
        labels = [item[5] for item in control.parse_audio(DUMP, hdmi_present=False)]
        self.assertNotIn('Monitor audio 1', labels)
        self.assertIn('Built-in speaker', labels)

    def test_eld_decides_monitor_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'eld#0.0').write_text('monitor_present\t\t0\neld_valid\t\t0\n')
            self.assertFalse(control.hdmi_monitor_present(directory + '/eld#*'))
            Path(directory, 'eld#0.1').write_text('monitor_present\t\t1\neld_valid\t\t1\n')
            self.assertTrue(control.hdmi_monitor_present(directory + '/eld#*'))

    def test_fields_never_carry_tabs_or_newlines(self):
        dump = [node(7, 'Audio/Sink', 'x', 'Evil\tName\nHere')]
        self.assertEqual(control.parse_audio(dump)[0][5], 'Evil Name Here')


class SeatTest(unittest.TestCase):
    def test_active_user_else_first_seat_user(self):
        with tempfile.TemporaryDirectory() as directory:
            seat = Path(directory, 'seat0')
            seat.write_text('IS_SEAT0=1\nACTIVE_UID=1000\nUIDS=1000\n')
            self.assertEqual(control.desktop_uid(seat), 1000)
            seat.write_text('IS_SEAT0=1\nUIDS=1001 1000\n')   # Farpoint's VT is active: no active session
            self.assertEqual(control.desktop_uid(seat), 1001)
            seat.write_text('IS_SEAT0=1\n')
            with self.assertRaises(control.Failure):
                control.desktop_uid(seat)


class BluetoothTest(unittest.TestCase):
    def test_paired_devices_and_connection_state(self):
        devices = control.parse_devices('Device 44:5E:CD:55:41:C5 Razer Barracuda X (BT)\n'
                                        'Device 40:58:99:3F:A3:62 G735 Gaming Headset\nnoise\n')
        self.assertEqual(devices, [('44:5E:CD:55:41:C5', 'Razer Barracuda X (BT)'),
                                   ('40:58:99:3F:A3:62', 'G735 Gaming Headset')])
        self.assertTrue(control.parse_connected('\tPaired: yes\n\tConnected: yes\n'))
        self.assertFalse(control.parse_connected('\tConnected: no\n'))


class CommandTest(unittest.TestCase):
    def test_arguments_are_checked_before_any_tool_runs(self):
        with patch.object(control.subprocess, 'run') as run:
            for argv in (['volume', '35;rm', '50'], ['volume', '35', '-5'], ['mute', '35', 'yes'],
                         ['default', '../x'], ['bt-connect', 'not-a-mac'], ['format-disk'], ['status', 'extra']):
                with self.assertRaises(control.Failure, msg=argv):
                    control.run(argv)
            run.assert_not_called()

    def test_volume_is_capped_and_runs_as_the_desktop_user(self):
        with patch.object(control, 'as_desktop_user') as user:
            control.run(['volume', '35', '250'])
            user.assert_called_once_with(['/usr/bin/wpctl', 'set-volume', '35', '1.00'])

    def test_bluetooth_address_is_normalised(self):
        with patch.object(control, 'bluetoothctl', return_value=(0, 'Connection successful')) as bt:
            control.run(['bt-connect', '44:5e:cd:55:41:c5'])
            bt.assert_called_once_with('connect', '44:5E:CD:55:41:C5', timeout=20)

    def test_bluetooth_failure_reports_its_last_line(self):
        with patch.object(control, 'bluetoothctl', return_value=(1, 'Attempting to connect\nFailed to connect: org.bluez.Error.Failed\n')):
            with self.assertRaisesRegex(control.Failure, 'Failed to connect'):
                control.run(['bt-connect', '44:5E:CD:55:41:C5'])


if __name__ == '__main__':
    unittest.main()
