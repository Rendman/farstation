import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_dependencies', PROJECT / 'scripts/build_dependencies.py')
dependencies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dependencies)


class DependenciesTest(unittest.TestCase):
    def install(self, distribution, missing, success=True):
        calls = []
        installed = False

        def which(tool):
            return '/usr/bin/' + tool if installed or tool not in missing else None

        def run(args, **kwargs):
            nonlocal installed
            calls.append(args)
            if not success:
                raise subprocess.CalledProcessError(1, args)
            if args[0] == 'pacman' or 'install' in args:
                installed = True

        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory) / 'os-release'
            release.write_text('ID=' + distribution + '\n')
            with patch.object(dependencies.shutil, 'which', side_effect=which), patch.object(dependencies.subprocess, 'run', side_effect=run):
                dependencies.install_dependencies(release)
        return calls

    def test_debian_installs_mapped_packages(self):
        calls = self.install('debian', {'mksquashfs', 'python3', 'xz'})
        self.assertEqual(calls, [['apt-get', 'update'], ['apt-get', 'install', '-y', '--no-install-recommends', 'squashfs-tools', 'python3', 'xz-utils']])

    def test_arch_installs_mapped_packages_without_repository_refresh(self):
        calls = self.install('cachyos', {'mksquashfs', 'python3', 'xz'})
        self.assertEqual(calls, [['pacman', '-S', '--needed', '--noconfirm', 'squashfs-tools', 'python', 'xz']])

    def test_complete_host_does_not_install(self):
        self.assertEqual(self.install('debian', set()), [])

    def test_failed_installation_stops(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.install('debian', {'mksquashfs'}, success=False)

    def test_unsupported_host_reports_missing_tools(self):
        with self.assertRaisesRegex(RuntimeError, 'manually'):
            self.install('fedora', {'mksquashfs'})

    def test_config_is_data_and_preserves_quoted_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config'
            path.write_text('# comment\nSUITE=trixie\nVALUE="two words"\nURL=https://example.test/file\n')
            self.assertEqual(dependencies.read_assignments(path), {'SUITE':'trixie', 'VALUE':'two words', 'URL':'https://example.test/file'})

    def test_project_defaults_have_optional_checksums_disabled(self):
        values = dependencies.read_assignments(PROJECT / 'config/build.conf')
        self.assertEqual(values['HORIZON_SHA256'], '')
        self.assertEqual(values['DOD_SHA256'], '')
        self.assertFalse(any('${' in value for value in values.values()))
