"""The firmware's version, stamped into the image; imported only by the image builder.

    0.2.<commits>   the same numbering as Farpoint's hosts; "-dirty" when built from uncommitted changes

Written to /etc/farstation-release (KEY=value: VERSION, COMMIT, BUILT, VARIANT), which About FarStation reads,
and onto the wallpaper: small text in its lower right corner.
"""
from pathlib import Path
import subprocess
import time
from xml.sax.saxutils import escape

RELEASE = 'etc/farstation-release'
WALLPAPER = 'usr/share/backgrounds/farstation/background.svg'


def git(project, *args):
    # The build runs as root in the user's checkout: git refuses that without safe.directory.
    return subprocess.run(['git', '-c', 'safe.directory=*', '-C', str(project), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def info(project, development=False, now=None):
    """{'version', 'commit', 'built', 'variant'} of this checkout ('unknown' outside git)."""
    try:
        count = git(project, 'rev-list', '--count', 'HEAD')
        commit = git(project, 'rev-parse', '--short', 'HEAD')
        dirty = bool(git(project, 'status', '--porcelain', '--untracked-files=no'))
    except (OSError, subprocess.CalledProcessError):
        count, commit, dirty = '0', 'unknown', False
    return {'version': f'0.2.{count}' + ('-dirty' if dirty else ''), 'commit': commit,
            'built': int(now if now is not None else time.time()),
            'variant': 'development' if development else 'release'}


def write_release(root, release):
    path = Path(root) / RELEASE
    path.write_text(''.join(f'{key.upper()}={value}\n' for key, value in release.items()))
    path.chmod(0o644)


def stamp_wallpaper(root, release):
    """Two small lines in the wallpaper's lower right corner. The wallpaper is 1920x1080 shown zoomed:
    on 16:10 monitors about 100 units of each side fall outside the screen, so the text ends 130 in; it
    sits above the 26-pixel bottom panel (26 units on a 1080-line screen)."""
    path = Path(root) / WALLPAPER
    svg = path.read_text()
    date = time.strftime('%Y-%m-%d', time.localtime(release['built']))
    line2 = f"Build {release['commit']}, {date}" + (' (development)' if release['variant'] == 'development' else '')
    text = ('<g font-family="DejaVu Sans, sans-serif" fill="#ffffff" text-anchor="end">'
            f'<text x="1790" y="1012" font-size="17" fill-opacity=".72">FarStation {escape(release["version"])}</text>'
            f'<text x="1790" y="1034" font-size="13" fill-opacity=".5">{escape(line2)}</text></g>\n')
    if '</svg>' not in svg:
        raise ValueError('wallpaper is not an SVG document: ' + str(path))
    head, _, tail = svg.rpartition('</svg>')
    path.write_text(head + text + '</svg>' + tail)
