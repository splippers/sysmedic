# Build your own SysMedic USB stick

No prebuilt SysMedic image is published. Build one locally from source (this also avoids redistributing bundled third-party software).

> **Warning (destructive):** writing a stick erases the target USB device completely.
> Before writing, confirm the target with:
>
> ```bash
> lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,TYPE,MOUNTPOINT
> ```
>
> Pick the USB stick you intend to erase — **not** your system disk. Writing the wrong device can destroy data.

## What you need

- Ubuntu 24.04 (or newer) build PC
- **80 GB free** disk space
- Internet access
- `sudo`
- A USB stick: **8 GB+** for Stick, **4 GB+** for Stick Lite

## Build and write (Stick)

```bash
# 1) Get source
git clone https://github.com/splippers/sysmedic.git ~/sysmedic-repo

# 2) Create a build kit
~/sysmedic-repo/build/bootstrap.sh kit ~/sysmedic-kit
cd ~/sysmedic-kit

# 3) Install prerequisites
sudo apt install git curl zstd python3 python3-pil squashfs-tools xorriso grub-pc-bin gdisk parted \
  fdisk dosfstools e2fsprogs exfatprogs rsync util-linux qemu-system-x86 ovmf tesseract-ocr

# 4) Download base ISO/models/tools (pinned + verified)
./bootstrap.sh fetch

# 5) Build the stick base system, then the SysMedic image
./bootstrap.sh stick-base
./sysmedic-deploy --stick-image

# 6) Optional but recommended: test in QEMU first
python3 qemu-smoke.py --image stick-test.img

# 7) Confirm the target USB device, then write (DESTRUCTIVE)
lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,TYPE,MOUNTPOINT
./sysmedic-deploy --stick /dev/sdX   # replace /dev/sdX with the confirmed USB stick
```

Expected result:
- `sysmedic-deploy --stick-image` produces `sysmedic-v2.iso` and `stick-test.img`.
- `sysmedic-deploy --stick /dev/sdX` checks the target is a USB disk, writes, verifies byte-for-byte, and ends with `Safe to unplug.`
- On a USB 2.0 stick, writing can take ~20 minutes.

## Boot it

1. Power the target PC off.
2. Plug in the SysMedic USB (USB 3 port preferred).
3. Boot from it (F12 / Esc / Option, depending on machine).
4. You should see the SysMedic boot/startup flow, then the scan/assistant menu.

## Common build/write problems

| Problem | What to do |
|---|---|
| `missing 'xorriso'` (or another tool) | Install prerequisites (step 3). |
| `ISO checksum mismatch` | Delete `downloads/*.iso` and run `./bootstrap.sh fetch` again. |
| `./root already exists` | `stick-base` won’t overwrite an existing build root; move/rename `root/` if you want a clean rebuild. |
| Package install failed during deploy | Usually a temporary mirror issue; rerun the deploy. If it persists, check `sudo chroot root apt-get check`. |
| Stick boots Ubuntu installer | The ISO was built incorrectly; rebuild with the current `build/build-iso.sh` from this repo/kit. |
| QEMU: OpenCode crashes immediately | Use `-cpu host` (OpenCode needs AVX). |
| `No space left on device` during build | Free disk space on the build PC (build needs ~80 GB free). |
| Wrong disk selected for write | Stop and verify with `lsblk` before rerunning. `--stick` is destructive. |
| Wrote stick but boot fails on real hardware | Try a different USB port/cable/stick, check Secure Boot/BIOS mode, and report the result with machine details. |

## Known-tested hardware

See the live evidence table: **[HARDWARE-MATRIX.md](HARDWARE-MATRIX.md)**.

Current named evidence is limited (early real-hardware testing + QEMU boot checks). If you boot SysMedic on real hardware, please report pass/fail — it helps a lot.

## More details

- Full build guide (Stick Lite, caddy, troubleshooting): [BUILDING.md](BUILDING.md)
- Field use: [FIELD-GUIDE.md](FIELD-GUIDE.md)
- Safety/privacy: [SAFETY-AND-PRIVACY.md](SAFETY-AND-PRIVACY.md)
