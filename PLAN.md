# FarStation

FarStation is lightweight, Linux-based firmware for a universal remote-access thin client. Development will proceed in phases, with the current scope limited to Phase 1.

## Phase 1: Omnissa Horizon VDI

Provide a dedicated thin-client desktop for accessing Omnissa Horizon virtual desktops.

### Target hardware and usage

- Target the Dell OptiPlex 3000 thin client.
- Support use as a desktop replacement, with each user assigned their own thin client.
- Assume internet access is available and required.

### Platform and image

- Use Debian packages.
- Implement build orchestration, dependency installation, and chroot configuration in Python. Keep the root `build` and `run` entry-point wrappers unchanged.
- Keep the firmware image smaller than 6 GB.
- Use the X Window System for windowing, prioritizing compatibility.
- Download and include the Omnissa Horizon Client 2606 (8.19.0, build 32216036411) x64 Debian package in the image, using the source below.

### Desktop and configuration

- Use the MATE desktop environment.
- Provide a lightweight desktop with a menu bar and a status bar.
- Set the device hostname to `farstation-xxxxxx`, using the last six hexadecimal digits of its physical MAC address. Prefer built-in wired Ethernet, then other physical adapters; derive before networking and the desktop start on every boot.
- The bottom status bar must be a continuous flat gray surface without a raised border around its text, and show only the device hostname and active IP addresses, updating when networking changes. Do not include file-explorer launchers, window lists, or workspace switching controls. Enforce this layout even when persistence contains older panel settings.
- Provide a sleek, consistent, well-integrated graphical configuration experience. GNOME Settings is not required.
- Provide two main menu items:
  - **Applications:** Omnissa Horizon only.
  - **System:** A single Settings entry, the terminal emulator. Place a power icon beside the clock/calendar in the top panel; do not include power in the System menu. Do not expose a Log Off action.
- Limit Settings to display, networking, keyboard, mouse, sound, accessibility, time zone, firmware updates, and CAC diagnostics. Use explicit menu entries rather than including every installed settings application.
- Hide Appearance, theme installation, and Preferred Applications from Settings. Use Win9x gray (`#C0C0C0`) for the top menu and bottom status panels, while retaining lilac window decorations.
- Disable the power dialog countdown to omit account identity and require an explicit power action.
- Exclude local identity/profile and account-management tools, including About Me. The local desktop uses a generic appliance account; user authentication belongs to Horizon and the smart-card infrastructure.
- Keep desktop software to the minimum needed for Horizon, configuration, and a terminal emulator.
- Use a very dark gray (`#202020`) terminal background with light text. Keep removable-media automount enabled, but hide mounted-volume icons on the desktop and suppress automatic folder windows and media autorun prompts.
- Include the network/computer FarStation logo in the desktop background, with no duplicate wordmark.
- Use `#A47DAB` as the desktop's anchor color. Omit the wallpaper tagline. Use square, beveled window decorations and matching warm-gray GTK controls, with purple active title bars.
- Use matching lilac-and-gray icons for settings, application launchers, and common desktop actions. Include MATE/Adwaita fallback icons and SVG support to prevent missing artwork.
- Present FarStation branding in the appliance desktop. Hide the MATE menu logo and About MATE launcher; use generic Settings and Terminal menu labels. Branding inside individual upstream application dialogs may require additional customization.

### Local time and clock synchronization

- Configure the operating system with the thin client's local IANA time zone rather than defaulting to UTC. The build default is configurable (`DEFAULT_TIMEZONE`, UTC unless set).
- Provide a Time Zone setting without requiring a personal local account or administrator password.
- Use a searchable GTK time-zone picker and report apply failures visibly. Keep an animated firmware-update progress window visible from worker launch through completion, including during authorization and disk writes; prevent closing it while an update is running.
- Persist the selected time zone on the separate persistence partition and restore it before starting the desktop, including after firmware slot changes.
- Synchronize the system clock automatically over the network. The hardware clock may remain in UTC; local display time and Horizon's client time-zone information must use the selected local zone and its daylight-saving rules.
- Validate the resulting time zone inside an actual Horizon session. Horizon Agent policies can affect synchronization; restart Horizon and reconnect after changing the local zone.

### Connectivity and authentication

- Support wired Ethernet and Wi-Fi out of the box.
- Run the packaged Horizon USB arbitrator as a supervised root service. Check its libraries at build time and its service/socket at boot; validate USB redirection in a real session.
- Include PC/SC Lite and OpenSC as the Linux smart-card stack, using the Debian packages `pcscd`, `libpcsclite1`, `libccid`, `opensc`, and `opensc-pkcs11`.
- Make the PC/SC daemon available at runtime and include CCID reader support. Validate compatibility with the deployed readers and cards.
- Configure Horizon to load OpenSC's PKCS #11 module during image construction: create `/usr/lib/omnissa/horizon/pkcs11/libopenscpkcs11.so` as a symbolic link to the installed `opensc-pkcs11.so`. Resolve the source path from the Debian package rather than copying the documentation's distribution-specific example path.
- Card detection and Horizon smart-card authentication are confirmed working in testing with the selected 2606 client. Provide read-only CAC diagnostics for software, PC/SC, readers, card detection, PKCS #11, certificate validity, and offline trust-chain checks. The accessible Omnissa configuration reference below is for version 2306; 2606 compatibility still requires validation.
- Fetch the DoD PKCS #7 certificate bundle from the source below, extract the required DoD root certificates, and install them into the image's trust store. Certificate lifetime management is deferred.

### Storage, persistence, and updates

- Keep the firmware image immutable during use.
- Organize storage into firmware slot A, firmware slot B, and a separate persistence partition.
- Use the persistence partition for the writable overlay.
- Apply updates only to the inactive firmware slot. Provide a Firmware Update setting for the active local session, accepting the same complete `farstation.img` used by disk-restoration tools, without SHA-256 verification or general administrator access. Extract only its firmware partition for appliance updates; preserve the installed partition table, active slot, and persistence. Reboot separately to activate; retain manual GRUB recovery.
- Persist user desktop settings, network profiles/state, and the device time-zone selection. Keep firmware-owned binaries and general system configuration outside the persistent overlay.

### Download sources and technical references

- [Omnissa Horizon Client 2606 x64 Debian package](https://download3.omnissa.com/software/CART27FQ2_LIN64_DEBPKG_2606/Omnissa-Horizon-Client-2606-8.19.0-32216036411.x64.deb)
- [DoD PKCS #7 certificate bundle](https://dl.dod.cyber.mil/wp-content/uploads/pki-pke/zip/unclass-certificates_pkcs7_DoD.zip)
- [Omnissa: Configure Horizon Client for Smart Card Authentication (2306)](https://docs.omnissa.com/HorizonClientLinuxGuide-V2306/ConfigureHorizonClientforSmartCardAuthentication)
- [Debian: PC/SC daemon package](https://packages.debian.org/pcscd)
- [Debian: OpenSC PKCS #11 module package](https://packages.debian.org/trixie/opensc-pkcs11)
- [Omnissa: Remote Desktop Features, client time-zone information and synchronization policy (2106, pages 164 and 192)](https://docs-be.omnissa.com/bundle/Horizon_2106_Configuring-Remote-Desktop-Features-in-Horizon/raw/resource/enus/Horizon_2106_Configuring_Remote_Desktop_Features_in_Horizon.pdf?save_local=true)

### Implementation and acceptance status

- The image builder and QEMU launcher implement the Debian/X11/MATE platform, bundled Horizon client, root certificates, smart-card stack, immutable firmware slots, and separate persistence partition.
- Previous image checks confirmed an image below 6 GB, matching artifact checksums, clean slot/persistence filesystems, and successful QEMU boots from both slots. The desktop was visually reviewed.
- Current source checks cover the reduced Settings menu configuration, GTK dialogs, icons, local time-zone persistence, and full-image update layout. Source validation does not replace a rebuilt-image boot or physical-device acceptance.
- USB audio playback is confirmed working after adding `libcanberra-pulse`.
- Physical-hardware review confirmed the flat panel styling, notification icons without a visible drag handle, and MAC-derived hostname on October 10, 2026.
- USB redirection remains unresolved on the physical client: the arbitrator is running, while Horizon displays “USB initializing”. Socket access and client USB logs are the next diagnostic steps.
- OptiPlex 3000 wired networking is in daily use; Wi-Fi is accepted without a separate test (2026-11-27). An inactive-slot update through Firmware Update (slot A to B) kept network, Bluetooth pairing and Farpoint pairing state on November 27, 2026.
- Remaining acceptance checks: OptiPlex 3000 peripherals; Horizon time-zone forwarding; and manual recovery to the previous slot from the boot menu.
- Updates omit SHA-256 verification and use manual boot-menu recovery. Signed updates, Secure Boot, and automatic rollback are not implemented or required by this Phase 1 plan.

## Long-term direction

Add a streaming experience for multiple desktops and LAN gaming. Farpoint, developed in its own repository, now provides it (see below).

The wallpaper logo sits directly on the lilac background with light lettering and silver artwork for contrast, without a backing panel. Its transparent source is `assets/branding/farstation-logo-network-light.png`.

The notification area is locked in place, with no visible drag grip or raised applet border; network and audio icons sit directly on the gray panel.


## Opt-in Farpoint development preparation (2026-10-18)

Separate development firmware adds SSH administration, Debian 13 client runtimes,
per-device persistent host keys, and independently deployed client bundles with
rollback. The requested SSH mode was revised from key-only to password
login; both explicit build modes exist and root SSH is disabled. The normal
Horizon image behavior remains the default. See
[decisions](docs/decisions/0001-farpoint-development-image.md),
[operating instructions](docs/development-image.md), and
[tested versus unverified status](docs/development-validation.md).
This preparation does not close physical boot, decoding, streaming, Horizon
coexistence or A/B-update acceptance. Existing Horizon security and USB behavior
are outside the change.

## Farpoint in both images (2026-11-26)

Farpoint (native virtual monitors on your own workstations, streamed to
Farstation) replaces the Moonlight-based prototype, and becomes part of both
the normal and the development image. The build installs the bundle from the
Farpoint repository, adds its runtime packages, and lists it in the
Applications menu. Newer bundles installed over SSH persist and take over at boot
while they are newer than the firmware's. The prototype's launcher, release
manager and Qt runtime are removed. See
[the decision](docs/decisions/0002-farpoint-in-firmware.md) and
[the bundle contract](docs/farpoint-contract.md).
