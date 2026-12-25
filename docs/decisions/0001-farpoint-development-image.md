# Opt-in Farpoint development image

Decision recorded 2026-10-18 before implementation.

Reviewed README.md, PLAN.md, builder, chroot configuration, persistence, updater,
health checks, menu implementation and tests; no Farstation AGENTS.md exists in
this checkout or its parent chain. Read sibling Farpoint AGENTS.md and README,
its native builder, prototype and discovery/packaging documentation.

- Default build/packages/rootfs/persistence and root build/run wrappers retain
  normal behavior. Explicit `--development --authorized-key FILE` adds a separate
  overlay/packages and emits `farstation-dev.img` with its own checksum.
- Use a dedicated `farpoint-dev` SSH account, public-key authentication only,
  no root SSH, no forwarding, and a documented passwordless sudo admin path.
  This image intentionally grants the key holder full device administration.
  Desktop Farpoint runs as the existing unprivileged desktop user, never root.
- Store SSH host keys in root-only `/var/lib/farstation/dev-ssh`, covered by
  existing persistence. Generate at first boot after persistence is mounted;
  remove package-generated keys before squashfs. Preserve across A/B updates.
  Refuse startup without the persistence mount. A persistent disable marker
  prevents development SSH returning on a later development firmware update.
- Deploy trusted, unpacked versioned bundles under the desktop user's persistent
  home; atomic current/previous symlinks permit rollback without firmware changes.
  No arbitrary archive extraction as root. Runtime stays outside Horizon paths.
- Obtain exact runtime package names from Debian trixie metadata and Farpoint
  source. Debian-built artifacts only; current CachyOS native binaries/prefix
  are ineligible. Record the complete installed package manifest in the image.
- No decoder driver selected before physical PCI GPU and VA-API evidence.
  Inventory tooling may be present without asserting hardware acceleration works.
- Separate launcher; no automatic launch or changes to Horizon authentication,
  CAC/PKCS#11, trust store, arbitrator, USB authorization or session management.

Acceptance: source/security/deploy tests, full build and QEMU development SSH
positive/negative tests, host-key reboot/independent-device tests; physical boot,
GPU/VA-API, monitors/link speed, A/B update and actual streaming remain distinct
acceptance gates. Never write a physical disk automatically. Missing user public
key or physical access must be reported, not replaced by invented evidence.

## User revision before implementation

Key-only SSH was replaced with username/password SSH as the default. Support `--password-prompt` (local getpass, SHA-512 crypt hash via OpenSSL)
or `--password-hash FILE`; also retain the original key mode as an alternative.
Exactly one credential input is required. Password SSH is enabled only for the
password variant; root login and keyboard-interactive authentication stay disabled.
The password hash necessarily lives in the image's shadow file; treat development
images as sensitive. Never store the plaintext password in source, arguments or logs.

The host sandbox denies sudo, and outside-sandbox `sudo -n id` requires a password.
Full image construction therefore needs a local privileged build environment.

Development-only GPU access: add the desktop user to Debian's `render` group so
future VA-API clients can open render nodes without running as root. This grants
no Horizon credentials or USB access. Driver selection still requires physical
GPU evidence. Expose only the host's public-key fingerprint in `/run` for local
verification before first remote login.
