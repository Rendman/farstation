# Farpoint bundle contract (format 2)

Farpoint is part of both firmware variants: the normal `farstation-*.img` and the
development `farstation-dev-*.img`. It comes from the Farpoint repository
(checked out next to this one, `../farpoint`) as one bundle, which the image build installs.
Nothing in this repository builds Farpoint itself.

This replaces the earlier format 1 contract, which described the Moonlight-based
prototype (the `farpoint-launch` launcher, the `farpoint-bundle` release manager
and the Qt runtime). The prototype is no longer part of either image.

## Making a bundle

In the Farpoint repository:

1. Build the client in its Debian 13 guest. The result is `build/m2/farpoint-client`.
2. Run `deploy/farstation/make-bundle`. It writes
   `build/farstation-bundle/farpoint-farstation.tar`, plus a copy named by
   version.

`FARPOINT_BUNDLE` in `config/build.conf` points at that file. The path is
relative to this project, and the environment overrides it. The build stops
with instructions if the bundle is missing.

## Contents

The tarball holds a single `farpoint/` directory of regular files only:

| File | Purpose |
| --- | --- |
| `farpoint-bundle.json` | Manifest (below). |
| `farpoint-client` | The client, built for Debian 13 amd64. |
| `farpoint-chooser`, `farpoint-start` | The machine chooser (the "Farpoint" menu entry) and its session launcher. |
| `farpoint-session`, `farpoint-hosts` | The session wrapper, and the chooser's root helper (run through pkexec). |
| `farpoint-client@.service`, `farpoint.desktop`, `farpoint.svg`, `50-farpoint.rules`, `client.conf` | Session service (one instance per machine), menu entry, icon, polkit rule, default settings. |
| `farpoint-release`, `farpoint-release.service` | The boot step that applies a newer bundle installed over SSH. |
| `install.sh`, `uninstall.sh` | Installer (three modes, below) and remover. |
| `packages.txt` | Debian runtime packages, one per line. |

Manifest:

```json
{"format": 2, "target": "debian13-amd64", "version": "0.1.21", "built": 1795699686,
 "commit": "<git commit>", "files": {"install.sh": "<sha256>", "...": "..."}}
```

`files` lists the SHA-256 of every other file in the bundle. `built` (Unix time)
orders bundles; `version` is for people.

## What the image build does

`scripts/farpoint.py` handles the bundle:

1. **Check:** extract only regular files and directories under `farpoint/`, with
   no links or path escapes. Require format 2 for `debian13-amd64`, exactly the
   listed files, and every digest matching.
2. **Packages:** add `packages.txt` to the image's apt install, in both images.
3. **Install:** after the accounts exist, run `install.sh --firmware farstation`
   in the chroot, plus `farpoint-dev` in the development image. This installs
   the files at their standard paths and creates group `farpoint` with those
   users, so the desktop session has the group from boot.
   - It also writes the polkit rule, the tmpfiles entries for
     `/var/log/farpoint` and `/var/lib/farstation/farpoint`, and the baseline
     manifest `/usr/lib/farpoint/bundle/farpoint-bundle.json`.
   - It enables `farpoint-release.service`.

The panel menu (`/usr/local/bin/farstation-menu`) lists Farpoint next to Omnissa
Horizon. Entries whose application isn't installed are left out.

## Updating without new firmware

`install.sh` in its normal mode (over SSH on a running Farstation) installs the
bundle at once. It also keeps a copy in `/var/lib/farstation/farpoint-release`:
persistent, and root's alone, because it runs as root at boot.

At boot, `farpoint-release.service` (from the firmware) applies that copy with
`install.sh --boot` before the desktop starts, but only if the copy is all of
these:

- newer (`built`) than the firmware's own bundle;
- owned by root and writable by nobody else;
- intact: every file matches the manifest.

Otherwise the firmware's Farpoint stays, and the journal says why. A firmware
update with a newer Farpoint therefore takes over from an older SSH install.

## Session controls

During a session, the Farpoint client opens a sidebar (Ctrl+Alt+Shift+Space)
with Farstation's sound, Bluetooth and power controls. Those come from this
repository's helper, `/usr/local/sbin/farstation-control`. The client runs it
as root, without a shell, and reads its standard output. Audio commands run as
the desktop user (seat0's active user, else its first) against that user's
PipeWire.

| Command | Effect |
| --- | --- |
| `status` | Lists the items below, one per line. |
| `default ID` | Makes an audio output or input the default. |
| `volume ID PERCENT` | Sets the volume, 0–100 (larger values are capped). |
| `mute ID 0\|1` | Mutes or unmutes. |
| `bt-connect MAC`, `bt-disconnect MAC` | Connects or disconnects a paired Bluetooth device. |
| `reboot`, `poweroff` | Restarts or powers off Farstation. |

`status` prints tab-separated lines. Fields never contain tabs or newlines.

```text
output     ID   DEFAULT(0|1)  VOLUME(0-100)  MUTED(0|1)  LABEL
input      ID   DEFAULT(0|1)  VOLUME(0-100)  MUTED(0|1)  LABEL
bluetooth  MAC  CONNECTED(0|1)  LABEL
```

- **IDs** are PipeWire node IDs. Volume is cubic, as `wpctl` and the desktop
  show it.
- **Labels:** the built-in card's Pro Audio nodes get readable names
  ("Built-in speaker", "Built-in microphone"). HDMI/DisplayPort audio is
  listed only when a connected monitor takes audio (a valid ELD).
- **Bluetooth** lists only paired devices. Pairing stays in Blueman.
- **Errors:** arguments are checked before any tool runs. A failed command
  exits non-zero with one line on standard error, which the sidebar shows.
- **Line types the client doesn't know are ignored,** so the helper can add
  items without breaking older clients.

## Persistent state

- `/var/lib/farstation/farpoint`, group `farpoint`:
  - this Farstation's key (`client.key`, `client.crt`);
  - its paired machines (`hosts`);
  - optional settings overriding `/etc/farpoint/client.conf` (`client.conf`).
- `/var/lib/farstation/farpoint-release`: the SSH-installed bundle (root only).
- Session logs go to `/var/log/farpoint`, which does not persist.

Pairings survive firmware updates and both firmware slots.
