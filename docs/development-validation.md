# Development image validation — 2026-10-18

> Superseded for Farpoint itself (2026-11-26): the prototype bundles and launcher described here are
> no longer in the images. See [the bundle contract](farpoint-contract.md).

**Source implementation is ready for a privileged build. No development firmware
image or Debian-native client binary was produced in this session.** The existing
`dist/farstation.img` is an older normal image and must not be represented as the
new development artifact.

The initial key-only SSH requirement was revised to
username/password SSH. Password success is therefore required for that build;
password rejection applies to the retained alternative key-only build. Root SSH
is disabled in both configurations.

## What passed

- Read all of README.md and PLAN.md, checked the parent chain for applicable
  AGENTS.md (none for Farstation), and reviewed builder, dependency setup,
  configure-image, persistence, updater/layout, boot runner/readiness, desktop
  menu and relevant tests. Read Farpoint's AGENTS.md/README and current client,
  native/qmake build, helper, discovery and packaging code. A Farpoint coordination
  agent produced the agreed bundle/launcher contract without modifying Farpoint.
- Recorded architecture decisions before implementation and recorded the
  authentication revision before implementing it.
- `./build --help` exposes the explicit opt-in and mutually exclusive credential
  inputs. Credential validation rejects missing/ambiguous input, plaintext in a
  hash file, private keys and multiline public-key input.
- Verified all 40 explicit development package names against official Debian 13
  trixie/main amd64 Packages metadata, fetched over HTTPS. See
  [names and index versions](debian-runtime-packages.md). This verifies catalog
  availability, not APT installation, dependency closure or runtime loading.
- Full `scripts/check-source`: **51 tests passed**, plus Python syntax, XML/SVG,
  desktop-entry validation, dconf compilation, Bash syntax and ShellCheck.
  ShellCheck was absent on the host; a checksum-verified Debian 0.10.0 package
  was extracted under `/tmp/farstation-validation-tools`, and validation ran with
  that directory prepended to PATH. No host package installation was needed.
- New tests exercised both generated authentication configurations with the host
  OpenSSH `sshd -T`, using temporary keys. Effective settings show root login
  disabled and the correct password/publickey method. This parses configuration;
  no Debian SSH server was started and no login was attempted.
- Generated real Ed25519/RSA host keys in two temporary persistent-storage
  fixtures: repeated initialization preserved key bytes; separate initialization
  produced different keys; private directory/key permissions were 0700/0600.
  Partial key state failed rather than silently rotating keys.
- Installed two executable test bundles in temporary persistent-storage fixtures,
  launched each via its active pointer and rolled back to the previous build.
  Duplicate release IDs, traversal, symlinks and wrong manifest were rejected.
  These were shell fixtures, not compiled Farpoint/Moonlight clients.
- Confirmed no source changes to normal config/packages.txt, persistence.conf,
  config/rootfs, or root build/run wrappers. Development overlay changes the
  Applications menu only in development firmware. No Horizon authentication,
  CAC, certificate, USB or session implementation files were changed.
- `git diff --check` passed. Existing README edits were preserved and a development
  section appended. No physical disk was opened for writing or flashed.

## What remains unverified

| Acceptance item | Current evidence / missing work |
| --- | --- |
| Development firmware builds and fits its slot | Not built; requires working root/chroot/mount/loop access. Existing size checks remain enforced. |
| Development firmware boots | No new image exists to boot; no QEMU or physical development boot claimed. |
| Password/key login and root/wrong-password rejection | Configuration parsed only; actual network/PAM authentication remains untested. |
| No distributed host private keys | Chroot cleanup tested with mocked commands; verify completed squashfs and initial persistence after build. |
| Host identity across actual reboot and A/B update | Initialization logic passed fixtures; live-boot mounts, reboot and real firmware update remain untested. |
| Different independently initialized devices | Cryptographic fixture evidence only; independent booted images/devices remain untested. |
| Debian-native patched Moonlight/helper build | Source/package contract prepared; compilation, ELF dependencies, QML loading and PySide imports untested. |
| Actual Farpoint deployment, GUI and rollback | Fixture bundle workflow passed; real client launch, pairing and streaming untested. |
| Physical GPU / decoder profiles | No endpoint address/access supplied. PCI inventory and post-selection decoder test pending. |
| Physical monitors / network speed | No physical observations; inventory command and collection instructions provided. |
| Disable across reboot/update | Marker/service/launcher behavior implemented; end-to-end SSH shutdown and later update test pending. |
| Horizon coexistence | Security implementation untouched; physical authentication/peripheral/session regression remains untested. |

## Build/access blockers and next commands

Inside the sandbox, sudo is blocked by the no-new-privileges flag. An authorized
outside-sandbox `sudo -n id` was attempted and returned **“a password is required”**.
The firmware builder cannot run without root and this session cannot provide
that host password. This was an environment privilege failure, not an automatic
approval-review rejection. Do not supply sudo or development passwords in chat.

Run locally in a real terminal:

```sh
cd farstation              # this repository
sudo ./build --development --password-prompt --disk-image
./run --image dist/farstation-dev.img --smoke
```

Then follow [installation and device acceptance](development-image.md). Record
actual physical inventory JSON and test outcomes here before declaring the
acceptance criteria complete. Do not flash or overwrite a disk automatically.
