from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'scripts'))
import version  # noqa: E402


class VersionTest(unittest.TestCase):
    def test_info_from_git(self):
        with tempfile.TemporaryDirectory() as d:
            run = lambda *a: subprocess.run(['git', '-C', d, *a], check=True, capture_output=True)
            run('init', '-q')
            run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'one')
            run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'two')
            rel = version.info(d, now=1000)
            self.assertEqual(rel['version'], '0.2.2')
            self.assertEqual(rel['built'], 1000)
            self.assertEqual(rel['variant'], 'release')
            Path(d, 'f').write_text('x')
            run('add', 'f')
            self.assertEqual(version.info(d, True)['version'], '0.2.2-dirty')
            self.assertEqual(version.info(d, True)['variant'], 'development')

    def test_info_outside_git(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(version.info(d)['commit'], 'unknown')

    def test_release_and_wallpaper(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'etc').mkdir()
            wall = Path(d) / version.WALLPAPER
            wall.parent.mkdir(parents=True)
            wall.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path/></svg>\n')
            rel = {'version': '0.1.9', 'commit': 'abc1234', 'built': 0, 'variant': 'release'}
            version.write_release(d, rel)
            self.assertIn('VERSION=0.1.9\n', (Path(d) / version.RELEASE).read_text())
            version.stamp_wallpaper(d, rel)
            svg = wall.read_text()
            self.assertIn('FarStation 0.1.9', svg)
            self.assertIn('Build abc1234', svg)
            self.assertTrue(svg.rstrip().endswith('</svg>'))
            self.assertLess(svg.index('FarStation 0.1.9'), svg.rindex('</svg>'))


if __name__ == '__main__':
    unittest.main()
