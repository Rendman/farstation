# FarStation

**Thin-client firmware for small x86 boxes: boot straight into a locked-down desktop
for Omnissa Horizon virtual desktops (with smart-card login) and for
[Farpoint](https://github.com/Rendman/farpoint), which streams your own PCs to the
desk with native-feeling performance.**

FarStation turns an inexpensive thin client into an appliance. It is built from Debian 13
packages into an immutable image with two firmware slots and a separate persistence
partition. An update writes the inactive slot, and a boot counter falls back to the
previous firmware, or to a safe mode, if a new one doesn't start. The person at the desk
sees a simple MATE desktop with only the applications they need, and nothing to
maintain.

> **Status:** early (0.1.x), in daily use on the tested hardware below.

## Features

- **Omnissa Horizon client** (2606), with the USB arbitrator for USB redirection.
- **Smart cards (CAC/PIV):** PC/SC Lite, CCID readers and OpenSC, wired into Horizon's
  PKCS #11 support. The US DoD root certificates are included, and a read-only
  **CAC Diagnostics** tool checks readers, cards, certificates and trust chains.
- **Farpoint client:** multi-monitor sessions with your own Linux and Windows PCs over the
  LAN, with a machine chooser, pairing, Wake-on-LAN and remote shut down. See the
  [Farpoint README](https://github.com/Rendman/farpoint#readme).
- **Appliance desktop:** MATE on X11, logged in automatically with a generic account.
  The menus offer only Horizon, Farpoint, a web browser (Firefox ESR, with telemetry and
  sponsored content off) and a terminal, plus Settings for display, network, Bluetooth,
  sound, keyboard, mouse, accessibility, time zone and firmware updates.
- **Safe updates:** A/B firmware slots, updates from a file on USB or network storage,
  automatic fallback after failed starts, and a safe mode that starts without saved
  settings.
- **Settings that persist:** Wi-Fi and network profiles, Bluetooth pairings, the time
  zone, browser profile and Farpoint's paired machines live on a persistence partition
  shared by both slots, so they survive firmware updates.
- **Quiet console:** the screen shows only kernel errors, so nothing flashes up when
  switching between sessions.

## Hardware

FarStation is developed and tested on a **Dell OptiPlex 3000 Thin Client**. Other UEFI
x86-64 thin clients should work but are untested.

| | Tested hardware |
|---|---|
| Model | Dell OptiPlex 3000 Thin Client (BIOS 1.22.1) |
| Processor | Intel Celeron N5105 (Jasper Lake), 4 cores, 2.0 GHz |
| Graphics | Intel UHD Graphics: H.264 decoding for Farpoint through VA-API |
| Memory | 8 GB DDR4 |
| Storage | 64 GB eMMC |
| Network | Realtek RTL8111 gigabit Ethernet; Intel Wireless-AC 9560 Wi-Fi and Bluetooth |
| Displays | two 2560×1440 monitors on DisplayPort |
| Audio | Intel HD Audio, Bluetooth headsets |

Minimums: UEFI boot with Secure Boot disabled and an internal disk of at least 5.25 GiB
(8 GB or more leaves room for settings and logs). For Farpoint: an Intel GPU with VA-API
H.264 decoding, and wired Ethernet.

## Installing

1. **Get the installer image:** build it (below), giving you `dist/farstation-installer.img`.
2. **Write it** to a USB stick of 4 GB or more with a raw-image writer (balenaEtcher,
   GNOME Disks or `dd`).
3. **Boot the thin client from the stick** in UEFI mode, with Secure Boot disabled.
   **Install FarStation** opens on the stick's desktop.
4. **Choose the internal disk and install**, then remove the stick and restart.

The installer partitions the disk (EFI, firmware slots A and B, and persistence filling
the rest), copies the firmware into both slots and adds a FarStation UEFI boot entry
ahead of the others. On a disk that already holds FarStation it offers to **keep the
device's settings** (networks, Bluetooth pairings, Farpoint machines) and rewrites only
the EFI partition and the slots. That is also the way to recover a device that no longer
boots.

The stick runs the firmware without persistence, so you can try it without touching the
disk.

## Updating

1. Put `farstation-update.img` (the firmware slot alone, 2 GiB) on a USB drive or network
   share.
2. Open **System → Settings → Firmware Update**, select the file and confirm.
3. Keep the power connected until it finishes, then restart.

The update writes only the inactive slot and keeps all settings. Firmware older than
0.1.26 only accepts the full disk image: update those devices from the installer stick.

**Automatic recovery:** a start that doesn't reach the desktop counts as failed (a panic
restarts by itself after 15 seconds).

- After 2 failed starts, the device starts the other slot, which holds the previous
  firmware, and says so once on the desktop.
- After 2 more, it starts **safe mode**: the current firmware without the persistence
  partition. Safe mode asks the person at the device to tell their administrator, and
  lasts until **Restart Normally**, a firmware update, or a normal slot chosen in the boot
  menu reaches the desktop.
- `sudo farstation-bootstate status` shows the counter.

**Manual recovery:** pick the previous slot or safe mode in the boot menu, or reinstall
from the installer stick and keep the settings.

Firmware updates don't verify signatures yet, and don't update the EFI loader or the
partition layout. The installer stick does those.

## Building

Requirements: an x86-64 Linux machine with Python 3.11+, internet access, root, loop
devices and about 15 GB free. Missing build dependencies are installed automatically on
Debian, Ubuntu, Arch and CachyOS.

The image includes the Farpoint client, so build Farpoint's bundle first, with both
repositories checked out side by side:

```sh
git clone https://github.com/Rendman/farpoint.git
git clone https://github.com/Rendman/farstation.git
# in farpoint: build the client, then the bundle (see its README, "Building")
(cd farpoint && sh deploy/farstation/make-bundle)

cd farstation
sudo ./build
```

Output in `dist/`:

| File | |
|---|---|
| `farstation-installer.img` | the installer stick, about 2.1 GiB |
| `farstation-update.img` | the firmware slot for Firmware Update, 2 GiB |
| `farstation.img` | with `sudo ./build --disk-image`: a full 5.25 GiB disk image for QEMU or a direct disk write |

- **Configuration:** build defaults are in `config/build.conf`, including the default time
  zone, the Horizon client download and the Farpoint bundle path (`FARPOINT_BUNDLE`).
  A `config/build.local.conf` (not committed) overrides them for one build machine, and
  environment variables override both. Packages are listed in `config/packages.txt`, and
  the appliance's files are under `config/rootfs/`.
- **Omnissa Horizon** is downloaded from Omnissa during the build and installed under
  Omnissa's licence terms. Check them before redistributing built images.
- **Versions:** the firmware is numbered **0.1.\<number of commits\>** (`-dirty` for
  uncommitted changes), so commit before building. The version appears small in the
  wallpaper's corner and in **System → About FarStation**.
- Farpoint's `tools/release` can build these images together with every Farpoint package.

## Testing

Install QEMU and OVMF (`qemu-system-x86 qemu-utils ovmf` on Debian,
`qemu-system-x86 qemu-img edk2-ovmf` on Arch), then:

```sh
./run                   # graphical boot of dist/farstation.img on a disposable overlay
./run --smoke           # headless boot-readiness checks
./run --persistent      # boot writing changes to dist/farstation.img
./run --installer       # the installer stick next to a blank 16 GB disk
./scripts/check-source  # source checks (ShellCheck, desktop files, dconf) and unit tests
```

`tests/qemu_boot_counter.py dist/farstation-update.img` boots the update image through
the boot counter's scenarios: normal starts, a broken slot falling back, safe mode, and
power cuts during start-up. No root is needed.

QEMU checks don't replace testing on real hardware and in real Horizon sessions.

## Development image (opt-in)

`sudo ./build --development --password-prompt` builds `farstation-dev-installer.img` and
`farstation-dev-update.img`, which add SSH administration (a `farpoint-dev` account; root
SSH stays disabled) and hardware inspection tools. See
[the development image](docs/development-image.md).

## Repository layout

```
build, run          entry points: build the images, boot them in QEMU
config/             build settings, package list, boot menus, persistence list
  rootfs/           files installed into the image (desktop, tools, services, policies)
scripts/            the image builder, version stamp, icon generation, source checks
assets/branding/    logo sources
tests/              unit tests and QEMU boot tests
docs/               the Farpoint bundle contract, development image
```

## License

FarStation's build system and configuration are free software under the
[GNU General Public License v3.0 or later](LICENSE).

Built images contain software under many other licenses: Debian packages under their
own terms, and the proprietary Omnissa Horizon client under Omnissa's. Anyone
distributing images is responsible for meeting those terms.
