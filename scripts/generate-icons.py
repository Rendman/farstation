#!/usr/bin/env python3
"""Generate FarStation's original lilac/gray vector icon set and standard aliases."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1] / 'config/rootfs/usr/share/icons'
THEME = ROOT / 'FarStation'
icons = {
    'cac-diagnostics': '<rect x="4" y="7" width="40" height="30" rx="2" fill="#c0c0c0"/><rect x="10" y="15" width="12" height="12" fill="#A47DAB"/><path d="M14 15v12m4-12v12M10 21h12" stroke="#d6b9dc"/><path d="M29 17h9m-9 6h9"/><path d="m26 34 6 6 12-12" stroke="#53794e" stroke-width="4"/>',
    'settings': '<path d="M6 11h36M6 24h36M6 37h36"/><rect x="13" y="6" width="8" height="10" fill="#A47DAB"/><rect x="29" y="19" width="8" height="10" fill="#A47DAB"/><rect x="17" y="32" width="8" height="10" fill="#A47DAB"/>',
    'keyboard': '<rect x="3" y="12" width="42" height="26" rx="2" fill="#c0c0c0"/><path d="M8 18h4m4 0h4m4 0h4m4 0h4m4 0h2M8 24h4m4 0h4m4 0h4m4 0h4m4 0h2M8 31h4m4 0h20m4 0h2" stroke="#75557d" stroke-width="3"/>',
    'mouse': '<rect x="12" y="5" width="24" height="38" rx="12" fill="#c0c0c0"/><path d="M12 21h24M24 5v16"/><rect x="22" y="10" width="4" height="7" rx="2" fill="#A47DAB"/>',
    'sound': '<path d="M5 18h8L25 8v32L13 30H5z" fill="#c0c0c0"/><path d="M31 16q9 8 0 16m5-23q17 15 0 30" stroke="#A47DAB" stroke-width="3"/>',
    'muted': '<path d="M5 18h8L25 8v32L13 30H5z" fill="#c0c0c0"/><path d="M32 18l11 12m0-12L32 30" stroke="#a33636" stroke-width="3"/>',
    'timezone': '<circle cx="24" cy="24" r="19" fill="#c0c0c0"/><circle cx="24" cy="24" r="15" fill="#f5f3ee"/><path d="M24 13v11l9 5" stroke="#75557d" stroke-width="3"/><circle cx="24" cy="24" r="2" fill="#A47DAB"/>',
    'network': '<rect x="14" y="5" width="20" height="16" fill="#c0c0c0"/><path d="M17 8h14v9H17z" fill="#A47DAB"/><path d="M24 21v11M8 32h32M8 32v5m32-5v5"/><rect x="3" y="37" width="10" height="7" fill="#c0c0c0"/><rect x="35" y="37" width="10" height="7" fill="#c0c0c0"/>',
    'wifi': '<path d="M5 15q19-17 38 0M11 23q13-12 26 0M18 31q6-6 12 0" stroke="#A47DAB" stroke-width="4"/><circle cx="24" cy="39" r="3" fill="#75557d"/>',
    'offline': '<path d="M5 15q19-17 38 0M11 23q13-12 26 0" stroke="#8b8781" stroke-width="4"/><path d="M18 31l12 12m0-12L18 43" stroke="#a33636" stroke-width="3"/>',
    'accessibility': '<circle cx="24" cy="24" r="20" fill="#A47DAB"/><circle cx="24" cy="13" r="4" fill="#f5f3ee" stroke="none"/><path d="M12 21h24M24 21v9m0 0-8 10m8-10 8 10" stroke="#f5f3ee" stroke-width="4"/>',
    'terminal': '<rect x="4" y="7" width="40" height="34" fill="#c0c0c0"/><path d="M8 12h32v25H8z" fill="#302535"/><path d="m13 18 6 6-6 6m10 0h10" stroke="#d6b9dc" stroke-width="3"/>',
    'web-browser': '<rect x="4" y="7" width="40" height="34" fill="#c0c0c0"/><path d="M8 14h32v23H8z" fill="#f5f3ee"/><circle cx="24" cy="25.5" r="9" fill="#A47DAB"/><path d="M15 25.5h18M24 16.5c-5 5-5 13 0 18m0-18c5 5 5 13 0 18" stroke="#f5f3ee" stroke-width="1.5"/><path d="M8 10.5h3m2 0h3" stroke="#75557d"/>',
    'horizon': '<rect x="3" y="8" width="29" height="23" fill="#c0c0c0"/><path d="M7 12h21v15H7z" fill="#A47DAB"/><path d="M13 32v5m-5 0h15"/><rect x="21" y="22" width="24" height="19" fill="#c0c0c0"/><path d="M25 26h16v11H25z" fill="#d6b9dc"/>',
    'power': '<circle cx="24" cy="25" r="17" fill="#c0c0c0"/><path d="M15 16a13 13 0 1 0 18 0M24 7v17" stroke="#75557d" stroke-width="4"/>',
    'restart': '<path d="M36 13a17 17 0 1 0 5 16" stroke="#75557d" stroke-width="4"/><path d="M36 5v14H22" fill="#A47DAB"/>',
    'logout': '<path d="M26 6H7v36h19" fill="#c0c0c0"/><path d="M20 21h15v-8l11 11-11 11v-8H20z" fill="#A47DAB"/>',
    'lock': '<path d="M13 21v-8a11 11 0 0 1 22 0v8" stroke="#8b8781" stroke-width="4"/><rect x="7" y="20" width="34" height="24" fill="#c0c0c0"/><circle cx="24" cy="30" r="4" fill="#A47DAB"/><path d="M24 32v6" stroke="#75557d" stroke-width="3"/>',
    'folder': '<path d="M4 10h16l5 6h19v26H4z" fill="#c0c0c0"/><path d="M4 20h40v22H4z" fill="#d6b9dc"/><path d="M7 23h34" stroke="#f5f3ee"/>',
    'file': '<path d="M10 3h19l10 10v32H10z" fill="#f5f3ee"/><path d="M29 3v10h10" fill="#c0c0c0"/><path d="M16 22h17m-17 7h17m-17 7h12" stroke="#A47DAB"/>',
    'warning': '<path d="M24 4 46 43H2z" fill="#e5c887"/><path d="M24 16v14" stroke-width="4"/><circle cx="24" cy="36" r="2" fill="#514d49"/>',
    'information': '<circle cx="24" cy="24" r="20" fill="#A47DAB"/><path d="M24 21v15" stroke="#ffffff" stroke-width="4"/><circle cx="24" cy="13" r="2" fill="#ffffff" stroke="none"/>',
    'help': '<circle cx="24" cy="24" r="20" fill="#c0c0c0"/><path d="M17 16a7 7 0 1 1 12 5q-5 3-5 8" stroke="#75557d" stroke-width="3"/><circle cx="24" cy="36" r="2" fill="#75557d"/>',
    'error': '<circle cx="24" cy="24" r="20" fill="#c0c0c0"/><path d="m15 15 18 18m0-18L15 33" stroke="#a33636" stroke-width="4"/>',
}
aliases = {
    'settings': ['preferences-desktop','preferences-system','mate-control-center','applications-system','preferences-other'],
    'keyboard':['input-keyboard','preferences-desktop-keyboard','preferences-desktop-keyboard-shortcuts'],
    'mouse':['input-mouse','preferences-desktop-mouse'],
    'sound':['multimedia-volume-control','audio-card','audio-volume-high','audio-volume-medium','audio-volume-low'],
    'muted':['audio-volume-muted'], 'timezone':['preferences-system-time','appointment-soon','clock'],
    'network':['preferences-system-network','network-workgroup','network-wired','network-idle','network-transmit','network-receive','network-transmit-receive'],
    'wifi':['network-wireless','network-wireless-signal-excellent','network-wireless-signal-good','network-wireless-signal-ok','network-wireless-signal-weak'],
    'offline':['network-offline','network-wired-disconnected','network-wireless-disconnected','network-wireless-signal-none'],
    'accessibility':['preferences-desktop-accessibility','preferences-desktop-accessibility-keyboard'],
    'terminal':['utilities-terminal','mate-terminal'], 'horizon':['horizon-client','vmware-view'],
    'power':['system-shutdown'], 'restart':['system-reboot'], 'logout':['system-log-out'], 'lock':['system-lock-screen'],
    'folder':['folder','folder-open','user-home','folder-documents','folder-download','folder-pictures'],
    'file':['text-x-generic','application-x-generic','unknown','image-missing'],
    'warning':['dialog-warning'], 'information':['dialog-information'], 'error':['dialog-error'], 'help':['help-browser','help-about'], 'web-browser':['internet-web-browser'],
    'displays':['video-display','preferences-desktop-display'], 'firmware-update':['system-software-update','software-update-available'],
}
directory = THEME / 'scalable/apps'
directory.mkdir(parents=True, exist_ok=True)
for name,body in icons.items():
    (directory / (name+'.svg')).write_text('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48"><g fill="none" stroke="#514d49" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">'+body+'</g></svg>\n')
for name in ['displays','firmware-update']:
    shutil.copyfile(ROOT/'farstation'/ (name+'.svg'), directory/(name+'.svg'))
for name, names in aliases.items():
    for alias in names:
        if alias != name:
            (directory/(alias+'.svg')).write_bytes((directory/(name+'.svg')).read_bytes())
# Status icons must preserve the information conveyed by signal/volume levels.
for level, count in [('weak', 1), ('ok', 2), ('good', 3), ('excellent', 3)]:
    body = '<circle cx="24" cy="39" r="3" fill="#75557d"/>'
    for arc in ['M18 31q6-6 12 0', 'M11 23q13-12 26 0', 'M5 15q19-17 38 0'][:count]:
        body += f'<path d="{arc}" fill="none" stroke="#A47DAB" stroke-width="4" stroke-linecap="round"/>'
    (directory/f'network-wireless-signal-{level}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'+body+'</svg>\n')
for level, count in [('low', 0), ('medium', 1), ('high', 2)]:
    body = '<path d="M5 18h8L25 8v32L13 30H5z" fill="#c0c0c0" stroke="#514d49" stroke-width="2"/>'
    for arc in ['M31 16q9 8 0 16', 'M36 9q17 15 0 30'][:count]:
        body += f'<path d="{arc}" fill="none" stroke="#A47DAB" stroke-width="3"/>'
    (directory/f'audio-volume-{level}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'+body+'</svg>\n')
# GTK panel applications often request the symbolic variants of status names.
network_aliases = {
    'nm-device-wired': 'network', 'nm-device-wireless': 'wifi',
    'nm-device-wwan': 'network', 'nm-no-connection': 'offline',
    'nm-signal-00': 'offline', 'nm-signal-25': 'network-wireless-signal-weak',
    'nm-signal-50': 'network-wireless-signal-ok',
    'nm-signal-75': 'network-wireless-signal-good',
    'nm-signal-100': 'network-wireless-signal-excellent',
    'nm-secure-lock': 'lock', 'nm-vpn-active-lock': 'lock',
    'nm-insecure-warn': 'warning', 'nm-adhoc': 'network',
    'audio-volume-change': 'sound',
}
for alias, source in network_aliases.items():
    (directory/(alias+'.svg')).write_bytes((directory/(source+'.svg')).read_bytes())
for stage in range(1, 4):
    for frame in range(1, 12):
        # Preserve the connecting animation with alternating accent opacity.
        svg = (directory/'network.svg').read_text().replace('#A47DAB', ['#d6b9dc','#A47DAB','#75557d'][frame % 3])
        (directory/f'nm-stage{stage:02d}-connecting{frame:02d}.svg').write_text(svg)
for frame in range(1, 15):
    svg = (directory/'lock.svg').read_text().replace('#A47DAB', ['#d6b9dc','#A47DAB','#75557d'][frame % 3])
    (directory/f'nm-vpn-connecting{frame:02d}.svg').write_text(svg)
for level in ['low','medium','high','muted']:
    body = '<rect x="17" y="4" width="14" height="25" rx="7" fill="#A47DAB" stroke="#514d49" stroke-width="2"/><path d="M11 20v3a13 13 0 0 0 26 0v-3M24 36v7m-7 0h14" fill="none" stroke="#514d49" stroke-width="2"/>'
    if level == 'muted':
        body += '<path d="M7 7l34 34" stroke="#a33636" stroke-width="3"/>'
    else:
        for y in [12,17,22][:['low','medium','high'].index(level)+1]:
            body += f'<path d="M21 {y}h6" stroke="#f5f3ee" stroke-width="2"/>'
    (directory/f'audio-input-microphone-{level}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'+body+'</svg>\n')
for path in list(directory.glob('*.svg')):
    if path.stem.endswith('-symbolic'):
        continue
    if path.stem.startswith(('audio-volume-', 'audio-input-', 'network-', 'nm-')) or path.stem in ('system-shutdown','system-reboot','system-log-out','system-lock-screen'):
        (directory/(path.stem+'-symbolic.svg')).write_bytes(path.read_bytes())
(THEME/'index.theme').write_text('[Icon Theme]\nName=FarStation\nComment=Lilac and gray appliance icons\nInherits=mate,Adwaita,hicolor\nDirectories=scalable/apps\n\n[scalable/apps]\nSize=48\nType=Scalable\nMinSize=16\nMaxSize=256\nContext=Applications\n')
