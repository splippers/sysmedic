# Building SysMedic from scratch

How to make any of the three SysMedic builds (**stick**, **Stick Lite** and **caddy**) starting from nothing but a build PC, the internet and this repo. Nothing the build needs lives outside the repo or the downloads below: the stock Ubuntu 24.04 ISO is downloaded, turned into SysMedic's system, and written to a drive. Once a drive exists, keep it current with `sysmedic-deploy` ([EDITIONS-AND-DEPLOY](EDITIONS-AND-DEPLOY.md)).

| | Stick | Stick Lite | Caddy |
|---|---|---|---|
| Result | Live USB (read-only system + persistence partition) | The same, trimmed, cloud AI only ([STICK-LITE](STICK-LITE.md)) | Ubuntu installed on an external SSD (writable) |
| Drive | 8 GB+ USB stick (USB 3 recommended: [why](CAPABILITIES.md)) | 4 GB+ USB stick | 128 GB+ SSD in a USB 3 enclosure |
| Build time | ~45 min (+ ~20 min to write a USB 2.0 stick) | a few minutes on top of the stick build | ~30 min |
| Downloads | ~4 GB ISO, ~7 GB AI models, ~2 GB packages (one kit serves all three) | same kit | same kit |

## 1. Build PC prerequisites

An Ubuntu 24.04 (or newer) PC with **80 GB free** (the kit grows to about 40 GB), internet and `sudo`. Nothing else is needed: the base image is the stock Ubuntu ISO, which `fetch` downloads and verifies.

```bash
sudo apt install git curl zstd python3 python3-pil squashfs-tools xorriso grub-pc-bin gdisk parted \
                 fdisk dosfstools e2fsprogs exfatprogs rsync util-linux qemu-system-x86 ovmf tesseract-ocr
```

`grub-pc-bin` provides the hybrid MBR the stick boots from on BIOS PCs; `qemu-system-x86`, `ovmf` and
`tesseract-ocr` are for testing before you write a drive (`python3-pil` is used by the QEMU helpers). Nothing else is
installed on the PC: Ollama, OpenCode and the models are downloaded into the kit.

## 2. Get the repo and make a kit

```bash
git clone https://github.com/splippers/sysmedic.git ~/sysmedic-repo
~/sysmedic-repo/build/bootstrap.sh kit ~/sysmedic-kit
cd ~/sysmedic-kit
```

A **kit** is a working folder whose scripts link back to the repo (`staging`, `lite`, `sysmedic-deploy`, `build-iso.sh`, `make-stick.sh`, `vm.py`, `bootstrap.sh`). Edit the repo, build from the kit.

## 3. Fetch (both editions)

```bash
./bootstrap.sh fetch
```

Downloads, with the versions pinned at the top of `build/bootstrap.sh`:
- **Ubuntu 24.04.5 live-server ISO**, verified against Ubuntu's `SHA256SUMS`
- **OpenCode 1.18.34** (the latest public release; SysMedic brands it at deploy time)
- **Ollama 0.23.4** (CPU runtime) and the offline models **qwen2.5:3b** and **qwen2.5:7b**, pulled into `./ollama-models` by a temporary Ollama run from the kit
- **OpenCode's plugin library** (about 60 MB of npm packages, `downloads/opencode-plugin`), rebuilt by `build/fetch-opencode-plugin.py` from `build/opencode-plugin/package-lock.json`: every package is checked against the lock's sha512, and no npm or Node is needed. Without it OpenCode tries to download the library at start, which fails offline
- **`age.exe`** for the Windows collector is fetched later, automatically, by the build that writes a drive (`build/ensure-age.sh`)

Run it again any time; finished downloads are kept.

## 4a. Build a stick

```bash
./bootstrap.sh stick-base            # SysMedic's live system: root/, kernel/, efi.img (~15 min)
./sysmedic-deploy --stick-image      # SysMedic itself + packages → sysmedic-v2.iso, stick-test.img
```

What `stick-base` does:
1. Unpacks Ubuntu's server system from the ISO (the `minimal` layer with the `ubuntu-server` layer on top) into `root/`.
2. Installs, in a chroot: the **HWE kernel** (7.0), `linux-firmware`, `casper` (live boot), `memtest86+`, and fetches **ClamAV signatures** into `clamav/`.
3. Copies the kernel and initrd to `kernel/`, extracts the ISO's **UEFI boot image** to `efi.img`, and installs OpenCode.

Then `sysmedic-deploy --stick-image` adds everything SysMedic (scripts, AI instructions, docs, ~120 packages, the Wi-Fi initramfs fix, OpenCode branding) and builds the ISO from the stock Ubuntu ISO's boot files, without its installer layers.

A stick image has five partitions: the ISO, an EFI partition and a small gap (all hidden from Windows), `FOG_AMB_PERSIST` (ext4) and the last 512 MiB (256 MiB on Lite) as the exFAT `SM_EXCHANGE` partition ([EXCHANGE](EXCHANGE.md)). The collector's encryption helper `age.exe` is fetched for you on a fresh clone (`build/ensure-age.sh`, pinned and checksummed; needs network the first time, and the build stops if it cannot be had, unless `ALLOW_NO_AGE=1`). `mkfs.exfat` (package `exfatprogs`) is needed on the build PC.

**Test before writing** (UEFI with Secure Boot, and BIOS):
```bash
python3 qemu-smoke.py --image stick-test.img            # UEFI Secure Boot
python3 qemu-smoke.py --image stick-test.img --bios     # legacy BIOS
```
The script boots the image through a temporary overlay (the file is never written), captures the screen, OCRs it and
passes when the SysMedic live system appears. Screenshots stay in a temporary folder unless `--out` is given. It needs
`qemu-system-x86`, `ovmf`, `tesseract-ocr` and `python3-pil`; KVM needs permission on `/dev/kvm` (add yourself to the
`kvm` group, or run it with `sudo`; without KVM it falls back to slow TCG). `--device /dev/sdX` boots a physical stick
through the same snapshot overlay.

For manual inspection, the underlying QEMU command is still useful:
```bash
cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd vars.fd
qemu-system-x86_64 -enable-kvm -cpu host -m 8G -smp 4 -machine q35,smm=on \
  -global driver=cfi.pflash01,property=secure,value=on \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd \
  -drive if=pflash,format=raw,file=vars.fd \
  -device qemu-xhci -drive if=none,id=usb,format=raw,file=stick-test.img,snapshot=on \
  -device usb-storage,drive=usb,bootindex=0
```
Between GRUB and the SysMedic screen there should be no error text (earlier builds printed `can't open /dev/sr0`,
`GPT PMBR size mismatch`, `apt-cdrom` errors: see the changelog). You should see the network screen, then the banner
with the version and "Secure Boot on", the scan, and the assistant prompt. `-cpu host` matters: OpenCode needs AVX.
`-enable-kvm` needs permission on `/dev/kvm`.

**Write it (DESTRUCTIVE — erases the target device):**

Before writing, confirm the target is the intended USB stick (not your system disk):

```bash
lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,TYPE,MOUNTPOINT
```

Then write:

```bash
./sysmedic-deploy --stick /dev/sdX   # replace /dev/sdX with the confirmed USB stick
```

`sysmedic-deploy --stick` checks it is a USB disk, writes, and verifies byte-for-byte (~20 min on USB 2.0). A stick that already has SysMedic gets its sessions backed up and restored around the write.

## 4b. Build a caddy

Put the SSD in a USB enclosure and plug it in. **It will be erased.** Check which `/dev/sdX` it is with `lsblk -o NAME,SIZE,MODEL,SERIAL`.

```bash
./bootstrap.sh caddy /dev/sdX        # asks you to type the device name to confirm
```

What it does:
1. Partitions the drive: a 512 MB EFI system partition (`SYSMEDIC`), an ext4 root (`sysmedic-root`) and, last, a 1 GiB exFAT exchange partition (`SM_EXCHANGE`: the only part Windows can see, with the Windows evidence collector on it; see [EXCHANGE](EXCHANGE.md)). `xchg_layout.py check` verifies the result.
2. Unpacks Ubuntu's server system onto it, then sets up `fstab` (with the `/srv/sysmedic` → `/mnt/persist` bind), the hostname `sysmedic`, an empty machine ID (filled at first boot) and new SSH host keys.
3. Installs the HWE kernel, firmware and the **Secure Boot** boot loader (shim + signed GRUB) in the *removable* location, so it boots on any UEFI PC without a boot entry.
4. Copies the offline AI (Ollama + Qwen) and ClamAV signatures to `/srv/sysmedic`, installs OpenCode.
5. Runs `sysmedic-deploy --caddy` on it: SysMedic, the full toolkit in `/opt/sysmedic`, ~150 packages, the SysMedic boot menu.

To try it without a drive first, build into an image file and boot it in QEMU:
```bash
./bootstrap.sh caddy caddy-test.img  # a 40 GB sparse file
# then the QEMU command above with file=caddy-test.img
```

## 4c. Build a Stick Lite

Same kit, same `fetch`, same `stick-base` as the stick; the Lite image is a trimmed copy of the stick's system:

```bash
./sysmedic-deploy --stick-lite-image     # sysmedic-lite.iso + stick-lite-test.img (boot-test in QEMU first)
./sysmedic-deploy --stick-lite /dev/sdX  # write it to a 4 GB+ stick
```

What is trimmed is listed in `build/lite/purge-packages.txt` and `build/lite/purge-firmware.txt` (the kit's `lite` link points there). See [STICK-LITE](STICK-LITE.md).

## 5. After building

- **Keep drives current:** edit the repo, then `./sysmedic-deploy --caddy` / `--stick` (see [EDITIONS-AND-DEPLOY](EDITIONS-AND-DEPLOY.md)). Both drives carry the same version stamp when their core matches (`/etc/sysmedic/version`).
- **Copying a caddy** instead of building one: an existing caddy can be cloned to a new SSD (partition with new IDs, `rsync -aHAXx` the system minus `/srv/sysmedic` customer data, fix `fstab` and the EFI `grub.cfg` UUIDs, `ssh-keygen -A`, empty `/etc/machine-id`, `update-grub`, then `sysmedic-deploy --caddy`). Building from scratch gives the same result.
- **Changing versions:** edit `OPENCODE_VERSION`, `OLLAMA_VERSION`, `UBUNTU_ISO` or `MODELS` at the top of `build/bootstrap.sh`, re-run `fetch`, rebuild, and test in QEMU before writing drives. OpenCode's branding patch (`build/opencode-brand.py`) is matched to the 1.18 and 2.0 layouts and says so if a new version changes them.

## Troubleshooting

| Problem | Fix |
|---|---|
| `missing 'xorriso'` (or another tool) | Install the prerequisites (section 1) |
| `ISO checksum mismatch` | Delete `downloads/*.iso` and run `fetch` again |
| `./root already exists` | `stick-base` won't overwrite a system you've built on; move `root/` away to start over |
| Package install failed during deploy | A temporary mirror problem: run the deploy again. If it persists, `sudo chroot root apt-get check` shows why |
| The stick boots the Ubuntu installer | The ISO was built with the installer layers in; rebuild with the current `build/build-iso.sh` (the repo's builder; the kit holds a symlink to it) |
| QEMU: OpenCode crashes immediately | Use `-cpu host` (it needs AVX) |
