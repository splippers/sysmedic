# SysMedic

[![CI](https://github.com/splippers/sysmedic/actions/workflows/ci.yml/badge.svg)](https://github.com/splippers/sysmedic/actions/workflows/ci.yml)

*A CraicKen Studio project, part of CraicKen / Hyperiteration.*

**An AI-assisted rescue system for field engineers.** Boot a broken PC from SysMedic. In about a minute it tells you, in plain English, what's wrong with the machine. An AI assistant then helps you fix it, while the customer's disks stay protected against any write you haven't explicitly allowed.

SysMedic runs on Ubuntu 24.04 with the 7.0 HWE kernel. It boots on UEFI (with Secure Boot on) and legacy BIOS machines.

---

## Get SysMedic

**There is no downloadable image yet.** Today you build SysMedic yourself from this repo; a downloadable Stick Lite image is planned once more real-hardware evidence is in (see the [hardware matrix](docs/HARDWARE-MATRIX.md)).

You need an Ubuntu 24.04 (or newer) PC with **80 GB free**, internet and `sudo`. The build downloads about 13 GB (Ubuntu ISO, AI models, packages) and takes roughly **45 minutes** for a stick, 30 for a caddy.

| Edition | Drive | Best first try? |
|---|---|---|
| **Stick Lite** | 4 GB+ USB stick | Yes – smallest build, cloud AI only |
| **Stick** | 8 GB+ USB stick (USB 3 recommended) | Full offline AI |
| **Caddy** | 128 GB+ SSD in a USB 3 enclosure | The workshop edition |

> **Warning:** writing a stick or caddy **erases the target drive completely**. Before writing, confirm the target with `lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,TYPE,MOUNTPOINT` and pick the USB drive you intend to erase — not your system disk. Writing the wrong device can destroy data.

Building locally from source is also the safest way to avoid redistributing bundled third-party software. To build a stick:

```bash
# 1) Get the source
git clone https://github.com/splippers/sysmedic.git ~/sysmedic-repo

# 2) Create a build kit (keeps build files separate from the repo)
~/sysmedic-repo/build/bootstrap.sh kit ~/sysmedic-kit
cd ~/sysmedic-kit

# 3) Install build prerequisites
sudo apt install git curl zstd python3 python3-pil squashfs-tools xorriso grub-pc-bin gdisk parted \
  fdisk dosfstools e2fsprogs exfatprogs rsync util-linux qemu-system-x86 ovmf tesseract-ocr

# 4) Download the base Ubuntu ISO / models / tools (pinned + verified)
./bootstrap.sh fetch

# 5) Build the stick base system, then the SysMedic stick image
./bootstrap.sh stick-base
./sysmedic-deploy --stick-image

# 6) Test in QEMU before writing a drive
python3 qemu-smoke.py --image stick-test.img

# 7) Confirm the target USB device (see warning above), then write it
lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,TYPE,MOUNTPOINT
./sysmedic-deploy --stick /dev/sdX   # replace /dev/sdX with the confirmed USB stick
```

`sysmedic-deploy --stick` checks it is a USB disk, writes, and verifies byte-for-byte; it can take ~20 minutes on USB 2.0. One-page guide: **[docs/BUILD-YOUR-OWN-STICK.md](docs/BUILD-YOUR-OWN-STICK.md)**. Full details (Stick Lite/caddy/troubleshooting): **[docs/BUILDING.md](docs/BUILDING.md)**.

New here and just want to help? Booting SysMedic on a real machine and reporting the result – pass or fail – is the most useful thing you can do. See [Reporting hardware results](#reporting-hardware-results).

---

## Two editions, one core

| | **Caddy edition**: the workshop | **Stick edition**: the grab-bag |
|---|---|---|
| Medium | NVMe SSD in a USB 3 enclosure, installed Ubuntu (writable) | USB stick, live image (read-only squashfs, clean every boot) |
| Toolkit | Everything, plus deep recovery, imaging, burn-in suite, macOS repair | Triage, network, Windows/BitLocker, hardware tests, basic recovery |
| Offline AI | qwen2.5 7B on machines with 12 GB+ RAM, otherwise 3B | 3B (loads fast over USB 2.0; 7B on request) |
| Storage | ~200 GB free for disk images and sessions | persistence partition for sessions, backups and models |
| Best for | Bench jobs, long repairs, data recovery | Quick diagnosis, the bag, machines you'd rather not plug the caddy into |

Both editions share the same core: scan, safety layer, assistants, Windows toolkit, hardware tests, reports, dashboard and transcripts. They're built from this repo by `build/sysmedic-deploy`, which stamps both with the same version (e.g. `2026.10.02-42668268`) when their core matches. The version shows in the boot banner and the menu.

---

## What it does

- **Triage scan at boot** (read-only): disk health (SMART/NVMe), filesystems, installed OSes, boot setup (EFI/BCD/GRUB/fstab/initramfs), BitLocker/LUKS, Windows crashes, event-log errors and suspicious autostarts, network and DNS, missing firmware, and SysMedic's own USB link speed. Every finding comes with a next step.
- **Kernel write protection.** Every disk except SysMedic's own is read-only from the moment it appears. Writes need `sysmedic-unlock` on a console, which asks for a reason, takes backups first and is audited. The AI can't unlock.
- **AI assistants:**
  - **Cloud** (OpenCode with the free Big Pickle model, no login), running as SysMedic: its own agent, logo and console theme, with full command output (no mouse needed). Used only after the customer consents.
  - **Offline** (`sysmedic-ask`, local qwen2.5 via Ollama). Read-only checks run straight away with full output on screen; anything else is shown to you first.
- **Windows toolkit** (`sysmedic-win`): version and state, blue-screen stop codes decoded, event-log analysis, autoruns with suspicious entries flagged, a ClamAV malware scan, **deep troubleshooting** (every event log, registry evidence, CBS/DISM/Windows Update logs, one-command check-up report), and **BitLocker unlock with the recovery key**, on the console or typed on a phone/laptop over a secure link. It can also roll back a stuck update, clear Fast Startup hibernation, and reset a local password.
- **Hardware testing** (`sysmedic-hwtest`): health report, CPU/cooling stress, RAM (memtester, and MemTest86+ from the boot menu), disk self-tests and read-only speed/surface scans, GPU, keyboard/touchpad, audio, battery wear and inventory.
- **Network toolkit:** ~60 tools, from ping/dig/mtr to tcpdump/tshark, iperf3, SMB/NFS, SNMP and Wi-Fi survey. Wi-Fi is offered on the first screen at boot (`nmtui`); passwords stay in RAM.
- **Windows exchange partition + evidence collector:** a small exFAT partition (`SM_EXCHANGE`) is the only part of a SysMedic drive a running Windows machine can see; the rest is hidden, so Windows never offers to format it. A read-only collector on it gathers diagnostic evidence from the running Windows *when an engineer starts it and confirms the list*, encrypts it (age) to the drive's key, and SysMedic imports it later as raw evidence. Offline, no call-home. See **[docs/EXCHANGE.md](docs/EXCHANGE.md)**.
- **Job reports:** a plain-English report per visit (found → fixed → still to do, work performed, backups, notes, sign-off), printable to PDF.
- **Phone dashboard:** live findings, write-protection state, job notes and the report, on your phone via QR code. View and notes only; no repairs from the phone.
- **Session transcripts:** every console and AI conversation is recorded and bundled into `claude-review.md` for improving SysMedic later.

Full list: **[docs/CAPABILITIES.md](docs/CAPABILITIES.md)**

---

## Quick start (field)

1. **Power off** the machine. Plug in SysMedic (the caddy into a **USB 3 / SS port**). Boot from it (F12 / Esc / Option).
2. With the graphical desktop, the **Rescue Menu fills the screen**—it is the first window, not a plain terminal. Panel buttons and Super-key shortcuts open the vault, QR, Control Centre and tools. `Ctrl+Alt+F2` remains the engineer console; add `sysmedic.nogui` to the kernel command line (or create `/etc/sysmedic/nogui`) to boot straight to the console.
3. Read the **triage scan**. Answer the cloud-AI consent question. Press Enter to start the assistant.
4. **Console 2** (`Ctrl+Alt+F2`) is your engineer console. Unlock partitions, BitLocker and repairs happen here. Its banner lists the BitLocker volumes found, with the exact command to type.
5. `menu` opens the rescue menu: Wi-Fi (2), triage (4), Windows tools (6), unlock/lock (11/12), job report (13), phone dashboard (14), hardware tests (16).
6. Finish with `sysmedic-lock`, the **job report** (menu 3), and a clean shutdown.

Step by step: **[docs/FIELD-GUIDE.md](docs/FIELD-GUIDE.md)**. On the drive itself: `sysmedic-help`. New to SysMedic? Run `sysmedic-learn` (menu **T**) for short guided lessons.

---

## Documentation

| | |
|---|---|
| [CAPABILITIES](docs/CAPABILITIES.md) | Everything SysMedic can do, by area, with commands |
| [FIELD-GUIDE](docs/FIELD-GUIDE.md) | A visit from boot to sign-off; consoles, menu, troubleshooting |
| [SAFETY-AND-PRIVACY](docs/SAFETY-AND-PRIVACY.md) | Write protection, unlock, audit trail, AI permissions, consent, what's stored where |
| [WINDOWS-AND-BITLOCKER](docs/WINDOWS-AND-BITLOCKER.md) | `sysmedic-win`: diagnosis, BitLocker, repairs |
| [HARDWARE-TESTING](docs/HARDWARE-TESTING.md) | `sysmedic-hwtest` and the tools behind it; reading results |
| [NETWORK](docs/NETWORK.md) | Network toolkit, Wi-Fi, DNS fallback |
| [AI-ASSISTANTS](docs/AI-ASSISTANTS.md) | Cloud and offline AI, approvals, models, limits |
| [REMOTE-TESTING](docs/REMOTE-TESTING.md) | Short, opt-in remote test sessions; on-device enable, private links, VNC and webcam window |
| [STICK-LITE](docs/STICK-LITE.md) | **Stick Lite**: a cloud-AI-only edition for 4 GB sticks (about 1 GB image) |
| [EXCHANGE](docs/EXCHANGE.md) | The Windows-readable exchange partition, the evidence collector, encrypted portable snapshots |
| [BUILD YOUR OWN STICK](docs/BUILD-YOUR-OWN-STICK.md) | One-page guide: build locally and write to USB safely (with wipe warnings) |
| [BUILDING](docs/BUILDING.md) | **Build a stick, Stick Lite or caddy from scratch** (Ubuntu ISO → SysMedic), test in QEMU |
| [RELEASING](docs/RELEASING.md) | The release gates: tests, boot checks, real hardware, signing, publishing, rollback |
| [HARDWARE-MATRIX](docs/HARDWARE-MATRIX.md) | What has actually been tested, on which firmware and storage, and what failed |
| [EDITIONS-AND-DEPLOY](docs/EDITIONS-AND-DEPLOY.md) | Caddy vs stick, the build kit, `sysmedic-deploy`, versions, testing |
| [SECURITY](SECURITY.md) | Reporting a vulnerability, supported versions and the secret-handling policy |
| [GUI-AND-TUTORIALS-ROADMAP](docs/GUI-AND-TUTORIALS-ROADMAP.md) | **Proposal:** an easier SysMedic with a full GUI and tutorials throughout (phases, decisions, risks) |
| [IMPROVING-SYSMEDIC](docs/IMPROVING-SYSMEDIC.md) | Transcripts, `claude-review.md`, feedback, collecting sessions |
| [CHANGELOG](docs/CHANGELOG.md) · [ROADMAP](ROADMAP.md) | History and what's next |

---

## Repository layout

```
build/                      the build kit: the source of truth for both editions
  sysmedic-deploy           install onto the caddy, or build and write the stick
  build-iso.sh, make-stick.sh, vm.py, qemu-smoke.py  (plus sysmedic-deploy, bootstrap.sh, fetch-opencode-plugin.py, ensure-age.sh, xchg_layout.py)
  staging/shared/           files installed identically on both editions (root-relative paths)
  staging/editions/         per-edition files (caddy: stick-session collector)
  staging/agent/            AI instructions: core + per-edition toolkit section
  staging/packages/         package lists (shared, caddy, stick) and services kept off
  staging/iso/              the stick's boot menu (GRUB)
  xchg_layout.py            the exchange partition: hide the others from Windows, check, populate
  tests/                    fixture generators for the QEMU tests, and test_exchange.py / test_discoverlib.py
tools/windows-collector/    the read-only Windows evidence collector (copied onto the exchange partition)
docs/                       documentation (also installed on both drives)
menu.sh, scripts/, ...      the caddy's advanced toolkit (option 15): stress/burn-in, imaging, macOS, extra Windows repairs
```

## Status and known limits

- Tested extensively in QEMU, including Secure Boot, BIOS, simulated faults and real BitLocker/registry/event-log fixtures. **Early real-hardware testing so far** (Dell Latitude 3410, Dell Pro 13 Plus). CI runs the build, forms and telemetry tests plus a secret scan; the release gates and the honest hardware evidence are in [RELEASING](docs/RELEASING.md) and [HARDWARE-MATRIX](docs/HARDWARE-MATRIX.md).
- The offline 3B model makes factual slips. Tool output is always on screen; trust it over the summary. The cloud model and the 7B model are better.
- APFS is read-only (the read-write driver doesn't build on kernel 7.0). WPS isn't supported (use `nmtui`). Building a BCD from Linux isn't attempted (use WinRE).
- Customer data (sessions, backups, transcripts) is kept in an encrypted vault (`sysmedic-vault`) once you set it up; until then a visit is held in memory only. Snapshot encryption for the Windows exchange partition is a separate mechanism (age), see [docs/EXCHANGE.md](docs/EXCHANGE.md).
- The exchange partition and collector have been tested on synthetic images, in QEMU (UEFI Secure Boot and BIOS boot) and by text checks; they have **not yet been run on real Windows or on real hardware** (procedure in docs/HARDWARE-TESTING.md). Existing drives only get the partition when a stick is rewritten or a caddy rebuilt.

## Reporting hardware results

SysMedic is tested extensively in QEMU; real-hardware evidence is still early. Every machine it boots on makes it better, and failures are the most useful reports of all.

Boot it on something real, then open a [hardware report](https://github.com/splippers/sysmedic/issues/new?template=hardware-report.yml) with the machine model, firmware (UEFI/BIOS, Secure Boot on or off), edition, version from the banner, and what happened. Screenshots welcome. **Remove customer data, BitLocker keys, passphrases and serial numbers first.** Results are recorded in the [hardware matrix](docs/HARDWARE-MATRIX.md).

Bugs and ideas: [GitHub issues](https://github.com/splippers/sysmedic/issues). Security problems: please don't open a public issue – see [SECURITY.md](SECURITY.md).

## License

MIT. Use freely, fork wildly, save machines. See [LICENSE](LICENSE).
