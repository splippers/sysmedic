# Editions, the build kit and deploying

## The two editions

| | Caddy: the workshop | Stick: the grab-bag |
|---|---|---|
| Medium | Samsung NVMe in a Realtek RTL9210 USB 3 enclosure | 14 GB USB 2.0 stick |
| System | Installed Ubuntu 24.04 (ext4, writable; `apt install` persists) | Live ISO: compressed read-only squashfs, changes in RAM, clean every boot |
| Data | `/srv/sysmedic` (bind-mounted at `/mnt/persist`) | Persistence partition `FOG_AMB_PERSIST`, mounted at `/mnt/persist` |
| Extras | Deep recovery (safecopy, foremost, scalpel, ext4magic…), imaging (partclone, fsarchiver), nwipe, APFS read-only, yara/rkhunter/chkrootkit, comfort tools, **advanced toolkit** (menu 15), **stick-session collector** | Lean on purpose; hands imaging/burn-in/macOS jobs to the caddy |
| Kernel fallback | 6.8 under *Advanced options* | — |

Shared on both: the triage scan, guard, audit, assistants, Windows toolkit, hardware tests, network toolkit, reports, dashboard, transcripts and docs.


**Building a new stick or caddy from nothing** (stock Ubuntu ISO → SysMedic): see [BUILDING](BUILDING.md). This page covers keeping existing drives current.

## Source of truth

```
build/staging/shared/         installed identically on both (root-relative paths)
build/staging/editions/caddy  caddy-only files (sysmedic-collect + udev rule + service)
build/staging/editions/stick  stick-only files (none at present)
build/staging/agent/          AI instructions: core.md + caddy.md / stick.md toolkit section
build/staging/packages/       shared.txt, caddy.txt, stick.txt, mask.txt
build/staging/iso/            the stick's GRUB menu (adds MemTest86+ for UEFI)
docs/, README.md              installed on both at /usr/local/share/doc/sysmedic (sysmedic-help)
```

**Change these, then deploy. Don't edit the drives directly.**

## `build/sysmedic-deploy`

```
./sysmedic-deploy --version          the version the shared core would get
./sysmedic-deploy --caddy [/dev/sdX] update the caddy in place (autodetected)
./sysmedic-deploy --stick-image      rebuild the stick image only (sysmedic-v2.iso + stick-test.img)
./sysmedic-deploy --stick [/dev/sdX] rebuild, back up the stick's data, write, verify, restore
```

Each deploy:
1. Copies `shared/` and the edition's files.
2. Assembles the AI instructions and installs the docs.
3. Installs any missing packages from the lists (in a chroot) and masks the listed services.
4. Writes `/etc/sysmedic/edition` and `/etc/sysmedic/version`.
5. Rebuilds the initramfs if a hook changed.

The stick deploy then builds the ISO and the test image, backs up the persistence partition to `stick-sessions-backup/` (and `INBOX/`, `EXPORT/` and `SYSMEDIC.ID` of the exchange partition, if the stick has one), writes the stick, checks Windows would see only the `SM_EXCHANGE` partition (`xchg_layout.py check`), checks it against the tested image, and restores the data. A rewrite always leaves the stick with a fresh exchange partition ([EXCHANGE](EXCHANGE.md)). Run it and check its exit code; don't filter its output.

**Version** = date + the first 8 hex digits of the SHA-256 of `shared/`. Both drives show the same version when their shared core matches: in the boot banner, the scan header, the menu, reports and review bundles.

## Updating a caddy from GitHub (signed releases)

A caddy can update itself without the build PC: **menu U**, or `sysmedic-update apply`. It checks two minutes after boot and every two hours when online (`sysmedic-update check`, never installs), and the menu shows **Update available: vX · press U**.

| On the caddy | |
|---|---|
| `sysmedic-update check` | Newer release? Lists what changed since the installed one |
| `sysmedic-update apply` | Asks, downloads, verifies, installs (`--yes` to skip the question) |
| `sysmedic-update rollback` | Reinstalls the release that was there before the last update |
| `sysmedic-update status` | Installed version and the last check |

**How it stays safe.** The main repo is private, and caddies hold no GitHub credential. Each release is a bundle published to the public repo `splippers/sysmedic-releases` (GitHub Releases). Its manifest (version, commit, SHA-256 of the bundle, change list) is **signed** with SysMedic's release key, which never leaves the build PC (`~/.config/sysmedic/release-signing-key`). Caddies hold only the public half (`/etc/sysmedic/release-signers`). Nothing is installed unless the signature and the checksum verify, and an older release is never offered. The bundle contains only what a caddy installs (no build tooling, notes or logs), and `--release` refuses to build if anything in it looks like a secret. The AIs may check for updates but can't apply them.

**What an update covers.** Everything `sysmedic-deploy --caddy` installs from `staging/` (scripts, tests, AI instructions and permissions, packages, docs, boot settings), run on the caddy itself as `sysmedic-deploy --self`. The OpenCode program, Ollama and the AI models are not in updates: the build PC's deploy updates those. The stick can't update itself (its system is a read-only image): update it from the build PC.

**Publishing a release (build PC):** commit, then `build/sysmedic-deploy --release --publish`. Without `--publish` it only builds and signs into `build/release/`. The full gate — tests, QEMU boot, real hardware, signing and rollback — is [RELEASING](RELEASING.md).

## The build directory

A build folder (a "kit"; `~/sysmedic-build` on the main build PC) holds the large artifacts and links its sources to this repo. Everything in it can be rebuilt from a clean clone: [BUILDING](BUILDING.md) (`bootstrap.sh kit`, `fetch`, `stick-base`).
- `downloads/` (the Ubuntu ISO, OpenCode, Ollama, OpenCode's plugin library; made by `bootstrap.sh fetch`) and `ollama-models/`
- `root/` (the stick's live root filesystem; `stick-base`, then kept current by deploys), `root-lite/` (its trimmed copy for Lite)
- `iso/` (the base image, mounted read-only by `build-iso.sh`: the stock Ubuntu ISO, or an older `sysmedic-v1-hybrid.iso` if one sits in the kit)
- `kernel/` (the stick's vmlinuz + initrd), `efi.img`, `clamav/` (signatures)
- `sysmedic-v2.iso`, `sysmedic-lite.iso`, `stick-test.img`, `stick-lite-test.img` (made by `--stick-image` / `--stick-lite-image`)
- `stick-sessions-backup/` (made by a stick deploy: the stick's sessions and exchange data, kept so a rewrite can restore them)
- `tests/` (patient disk images; optional, for the tests that need them)

**Stick size:** a 16 GB or larger stick gets both qwen2.5 models; an **8 GB stick works too** and gets the 3B alone (the stick only ever runs the 3B), about 3.8 GB used with roughly 3 GB left for the vault and sessions. `make-stick.sh` chooses by drive size (under 14 GB = 3B only; override with `SYSMEDIC_MODELS="…"`). On such a stick `sysmedic-ask --model qwen2.5:7b` isn't available.

Offline AI models (Ollama runtime + qwen2.5 3b/7b) are copied by `make-stick.sh` (stick) from the kit's `ollama-models/` (or, if the kit has none, this PC's own Ollama store), or once onto the caddy's `/srv/sysmedic/ollama`.

## Testing (QEMU)

- **Stick:** boot `stick-test.img` as a USB disk (`-device usb-storage`), with `snapshot=on`.
- **Caddy:** boot the real drive read-only via `sudo qemu … file=/dev/sdX,snapshot=on`.
- **Secure Boot:** `OVMF_CODE_4M.secboot.fd` + `OVMF_VARS_4M.ms.fd`, `-machine q35,smm=on`. **BIOS:** `-machine pc`.
- **Use `-cpu host`:** OpenCode (Bun) crashes without AVX.
- **Patient disks:** `tests/make-windows-tree.sh` + `make-windows-fixture.py`, from fixtures fetched by `tests/fetch-fixtures.sh` (cryptsetup BitLocker volumes, a hivex minimal hive, python-evtx event logs). A "writable patient disk unchanged" hash check proves the scan is read-only.
- **`build/vm.py`** drives QEMU's monitor (screenshots, typing). The caddy uses a UK keymap, so avoid `|` and `"` in typed text.

## Collecting stick sessions on the caddy

Plug the stick into a running caddy. A udev rule starts `sysmedic-collect`, which checks it's a SysMedic stick (persistence label plus SysMedic ISO on the same disk), mounts it read-only, and copies across only new sessions, transcripts, review bundles and private files into `/srv/sysmedic`. It reports on console 2. Manual: `sysmedic-collect`.
