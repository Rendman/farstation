# Debian 13 runtime package evidence

Verified against the official trixie/main binary-amd64 Packages index on
2026-10-18: https://deb.debian.org/debian/dists/trixie/main/binary-amd64/Packages.xz.
These are index versions, not an installed-image manifest. Security/updates can
supply newer versions; the completed build records dpkg-query in
`/etc/farstation-packages.txt`. APT resolves transitive dependencies.

Development image only (`config/development/packages.txt`):

| Package | Purpose |
| --- | --- |
| `openssh-server`, `openssh-client` | development SSH |
| `pciutils`, `vainfo`, `mesa-utils`, `ethtool` | hardware inspection (`farpoint-device-inventory`) |

Both images also get Farpoint's runtime packages, which come from its bundle
(`packages.txt`; see [the bundle contract](farpoint-contract.md)): FFmpeg's
`libavcodec61`, `libavutil59` and `libswscale8`; `libva2`, `libva-drm2`,
`libdrm2` and `intel-media-va-driver` for VAAPI decode; `libopus0`, `libssl3t64`
and `libpipewire-0.3-0t64`; and `python3-gi`, `gir1.2-gtk-3.0` and `pkexec` for
the machine chooser.

The Qt 6, PySide 6, SDL and X11 packages listed here before belonged to the
Moonlight-based Farpoint prototype. They are no longer installed.
