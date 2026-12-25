# Farpoint in both firmware images

Date: 2026-11-26. Supersedes the client-bundle parts of
[0001](0001-farpoint-development-image.md); its development SSH decisions stand.

## Decision

- **Both images include Farpoint.** It is a standard appliance feature next to
  Omnissa Horizon, not a development add-on. The development image adds only
  SSH and hardware tools.
- **The firmware installs a bundle built in the Farpoint repository** (format 2:
  a manifest with a build time and file digests). The image build checks the
  bundle, installs its runtime packages, and runs its installer in firmware mode.
- **Updates go through firmware plus a persistent override.** A bundle installed
  over SSH is kept in root-only persistent storage and applied at boot while it
  is newer than the firmware's and passes its checks. A firmware update with a
  newer Farpoint takes over automatically.
- **The Moonlight-based prototype is removed:** `farpoint-launch`,
  `farpoint-bundle`, the "Farpoint Development" menu entry and the Qt/SDL
  runtime.

## Why

Before this, the client lived only on the live root, so every Farstation reboot
lost it. Farpoint needed to be available from the first login, with
client changes still possible without rebuilding firmware each time.
