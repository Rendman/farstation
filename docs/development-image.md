# Farpoint development firmware

This opt-in image adds remote administration (SSH, the `farpoint-dev` account) and
hardware inspection tools. Farpoint itself is in both images. The design decision is in
[0001](decisions/0001-farpoint-development-image.md); the coordinated client
interface is in [the bundle contract](farpoint-contract.md).

SSH uses a **username and password** by default (the command below). A key-only
alternative is available. Root SSH is prohibited in both modes. No universal development password
is provided.

## Build and credentials

On an amd64 Linux host with working sudo, internet, loop devices and enough space:

```sh
sudo ./build --development --password-prompt
```

Enter sudo's password if required, then a development password of at least 12
characters twice. The development username is **farpoint-dev** (fixed UID 1100).
The builder never writes the plaintext password to source or command arguments.
The hash is necessarily included in `/etc/shadow`; protect the image like an
administration credential. A new password takes effect when new firmware boots.
Do not run this account's `passwd` interactively expecting it to survive reboot:
`/etc/shadow` belongs to immutable firmware.

For unattended builds, prepare a protected file containing one SHA-512 crypt hash
locally, then pass `--password-hash /absolute/path/to/hash` instead of
`--password-prompt`. Do not commit that file.

The desktop account can also get a password and password SSH:
`--farstation-password-hash /absolute/path/to/hash`, password mode only.
- `farstation` then appears in `AllowUsers` next to `farpoint-dev`.
- It keeps automatic desktop login and gets no sudo.
- Make the hash with `openssl passwd -6 -stdin`, typing the password on
  standard input. Original key-only mode:

```sh
sudo ./build --development --authorized-key /absolute/path/to/id_ed25519.pub
```

The key input must be a single public-key line without authorized_keys options.
Private keys are rejected and never required. Exactly one credential mode is
required; password mode rejects public-key and keyboard-interactive login, and
key mode rejects password and keyboard-interactive login.

Outputs are **dist/farstation-dev-installer.img**, **dist/farstation-dev-update.img**
and **dist/farstation-dev.sha256** (with `--disk-image` also the full disk image
**dist/farstation-dev.img**). The normal images and their SHA256SUMS are not
overwritten. Firmware still uses two 2048 MiB slots on a 5376 MiB disk and the
build fails if the new payload cannot fit. Runtime names were checked against official
[Debian metadata](debian-runtime-packages.md); the actual installed versions are
recorded in `/etc/farstation-packages.txt`. Builds are not snapshot-pinned.
No hardware-specific decoder driver is selected in this change.

## Install or update manually

No supplied command flashes a physical disk automatically.

- Initial installation: write **farstation-dev-installer.img** to a USB stick, boot
  the device from it and use Install FarStation (or restore the full
  **farstation-dev.img** from `--disk-image` onto the target disk yourself; that
  erases the disk). Boot in UEFI mode with Secure Boot off, following the normal
  README's boot-loader guidance.
- Existing Farstation: transfer **farstation-dev-update.img** to USB/network storage,
  open System → Settings → Firmware Update, select it and confirm. It writes the
  inactive firmware slot; reboot to activate. Do not stage the 2 GiB image in
  the default approximately 1 GiB persistence partition.
- The updater preserves the installed persistence partition and its configuration;
  no new persistence.conf paths are needed by this development image. Boot the
  previous slot from GRUB to recover firmware. A normal image disables SSH by
  containing no development service, while retaining stored builds/keys on disk.

On first boot, SSH waits for mounted `/var/lib/farstation` and generates unique
Ed25519 and RSA keys under its root-only `dev-ssh` directory. No SSH host private
keys are included in the firmware squashfs or initial persistence. Keys survive
reboots and A/B updates because that directory is on existing persistence.
Never clone initialized persistence to another device: that clones its identity.
Corrupt/partial keys stop SSH startup rather than silently changing its identity.

## Find, connect, administer and deploy

Read the address in the desktop's bottom status bar, run `ip -br address` in its
Terminal, or inspect the router/DHCP lease table. The hostname is
farstation-xxxxxx, derived from the MAC; DNS resolution depends on your LAN. No
mDNS service is added. Prefer the numeric IP. Verify the initial server key
fingerprint locally on the physical device:

```sh
cat /run/farpoint-dev-hostkey.txt
```

Compare that fingerprint with the first SSH connection prompt. Do not disable
SSH host-key checking. The public fingerprint is readable by the local desktop;
private host keys stay root-only in persistence.

```sh
ssh farpoint-dev@DEVICE_IP
sudo -n id
sudo -i
```

The development account has passwordless sudo for full device administration.
It is separate from the automatic farstation desktop account. SSH forwarding,
agent forwarding, tunnels and root login are disabled. Administration changes to
firmware-owned files are temporary; make durable configuration changes in the
image source. The development home and client releases persist.

## Farpoint

Both images include Farpoint: the machine chooser is Applications → Farpoint.
How it gets into the firmware, and how updates work, is in
[the bundle contract](farpoint-contract.md).

For development, update Farpoint without new firmware. From the Farpoint
repository on the workstation:

```sh
bench/farstation.sh install-deploy        # makes the bundle, copies it over SSH
ssh farpoint-dev@DEVICE_IP 'sudo -n sh ~/farpoint-install/install.sh farstation farpoint-dev'
```

That installs it at once. It also keeps the bundle in
`/var/lib/farstation/farpoint-release`, so it survives reboots for as long as it
is newer than the firmware's Farpoint. To go back to the firmware's version,
remove that directory and reboot. Pairings in `/var/lib/farstation/farpoint`
stay either way.

## Hardware evidence and decoder selection

After booting the physical device, run in its local desktop Terminal:

```sh
farpoint-device-inventory > "$HOME/farpoint-device-inventory.json"
```

This records PCI IDs/kernel drivers, VA-API capabilities or errors, renderer,
monitor layout/resolution/refresh, addresses/routes, and Ethernet link
speed/duplex. Copy the resulting JSON out via the development account's sudo path
or removable storage. Do not substitute workstation or QEMU measurements.
`vainfo` can fail before a matching GPU driver is installed: preserve that result,
identify the PCI GPU, then choose the appropriate Debian 13 VA-API driver after
review. Add that chosen runtime package to the opt-in list and rebuild firmware;
ordinary apt installation on the live root will not survive reboot.
On the physical Farstation (Celeron N5105, Jasper Lake), `intel-media-va-driver`
decodes Farpoint's H.264 streams; it is in Farpoint's runtime packages.

## Disable development access

```sh
# SSH as farpoint-dev; this stops SSH and may terminate the connection
sudo farpoint-dev-disable
```

The persistent `development-disabled` marker stops this SSH service on future
boots and development updates. (Farpoint itself stays: it is part of both images.) For removal
of development software/account, install a normal firmware image via the normal
updater. Stored home data/keys remain until intentionally removed; do not delete
all persistence if you need network/desktop settings. Do not boot an older
development slot expecting account removal in a newer slot to apply there.

To reenable deliberately, use a trusted maintenance console/media to remove
`/var/lib/farstation/development-disabled` from the mounted persistence union,
then boot development firmware (or restart its service). The generic desktop
account cannot reenable administrative access itself.

## Acceptance procedure still to run on built firmware

1. Verify checksums with `cd dist && sha256sum -c farstation-dev.sha256`.
   Build with `--disk-image` and boot a disposable QEMU overlay with
   `./run --image dist/farstation-dev.img --smoke`.
2. Boot it with a user-network port forward (see the SSH acceptance notes below),
   authenticate as farpoint-dev, verify `sudo -n id`, reject root and a wrong
   password. In key mode, also prove password-only auth fails and the designated
   public key works. In password mode, password success is the revised criterion.
3. Save host public-key fingerprints, reboot the same overlay and compare; apply
   an actual inactive-slot firmware update and compare again. Boot a second clean
   overlay and verify different fingerprints. Do not treat unit-test temp
   directories as a reboot/update test.
4. Open Farpoint from the menu, pair a machine and stream from it. Install a newer
   bundle over SSH, reboot, and check that it is still active
   (`journalctl -u farpoint-release`). Check Horizon separately with the
   authorized peripherals and session workflow.
5. Boot the physical device manually, collect the hardware evidence above, select
   and verify decoder support, and repeat SSH/persistence/launch/update checks.
6. Disable development access, reboot, verify port 22 is closed, install a later
   development image and confirm it remains disabled.

For SSH QEMU acceptance, the unchanged `run` wrapper has no port-forward option.
Use its printed workspace/OVMF setup as a reference for a manual QEMU invocation,
with a disposable qcow2 overlay and
`-netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22`, and connect using
`ssh -p 2222 farpoint-dev@127.0.0.1`. Keep that overlay for reboot testing and
use a new overlay for independent-device initialization. Never use `--persistent`
on a distributable master image; it would embed initialized device keys into it.
