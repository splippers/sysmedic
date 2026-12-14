# Releasing SysMedic

A release is a commit, a signed manifest and evidence. The version is a date plus the hash of `build/staging/shared/`;
there is no separate “release bump” to forget. This page is the gate between “it works on my bench” and “publish it”.

If a gate is red, do not publish. A stick image is a release too: once written, it cannot update itself.

## 1. Pre-flight

```bash
cd ~/sysmedic-repo
git status --short                 # only deliberate untracked data; no half-finished edits
git log -1 --oneline
python3 build/tests/test_secrets.py
git log --all -p | grep -qiE 'ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60}|AGE-SECRET-KEY-1[0-9A-Z]{58}|BEGIN [A-Z ]+PRIVATE KEY-----' && echo 'SECRET IN HISTORY: stop'
```

- The tree must be committed. `--release` refuses dirty trees and untracked files under the release paths.
- A credential in history is a **release blocker**, even if `HEAD` is clean. Rotate it at the source, rewrite history
  (`git filter-repo`/BFG), force-push, and make everyone re-clone. Deleting the file in a later commit is not enough.
- The signing key lives at `~/.config/sysmedic/release-signing-key`, never in the repo or a backup that syncs to a
  public place. Caddies only hold the public half.

## 2. Tests

```bash
python3 -m unittest discover -s build/tests -p 'test_*.py'   # 117+ tests, 1 expected skip
(cd tools/forms && python3 test_formslib.py)
(cd tools/telemetry && python3 test_hub.py)
python3 -m compileall -q build tools auth
```

CI (`.github/workflows/ci.yml`) runs the same tests, the secret scan and shell syntax on every push and pull request.
A green CI run is necessary, not sufficient: it cannot boot a stick or touch a customer disk.

## 3. Build and boot

```bash
~/sysmedic-repo/build/bootstrap.sh kit ~/sysmedic-build
cd ~/sysmedic-build
./bootstrap.sh fetch
./bootstrap.sh stick-base
./sysmedic-deploy --stick-image
python3 qemu-smoke.py --image stick-test.img             # UEFI Secure Boot
python3 qemu-smoke.py --image stick-test.img --bios      # SeaBIOS
```

Both boots must reach the SysMedic startup screen with no kernel panic, no “you need to format this disk”, and no
error text between GRUB and the live system. The automated gate OCRs the screen; it is deliberately shallow. For a
release that changes the kernel, GRUB, the initramfs, the scan or the exchange layout, also boot manually and check:

- the banner version and `Secure Boot on`
- the triage scan completes, with the expected “no internal disks” caveat in QEMU
- the phone dashboard, the rescue menu and the vault prompt
- if the exchange layout changed: `xchg_layout.py check` and the real Windows procedure in
  [HARDWARE-TESTING](HARDWARE-TESTING.md)

For a caddy release, build the bundle first without publishing:

```bash
./sysmedic-deploy --release
# inspect build/release/manifest.json, the signature and the bundle contents
./sysmedic-deploy --release --publish
```

Then on a scratch caddy: `sysmedic-update check`, `apply`, confirm the new version, and `rollback` to prove the
fallback path. Never publish a bundle you have not installed once.

## 4. Real hardware

QEMU proves the image, not the machine. Before a release that changes boot, kernel, storage or Windows visibility,
record at least:

| Gate | Minimum |
|---|---|
| UEFI, Secure Boot on | One real machine boots to the scan |
| Legacy BIOS | One real machine boots to the scan |
| Windows 10 or 11 | Only `SM_EXCHANGE` appears; no format prompt; the collector list appears and stops before collecting |
| Customer-disk safety | Disks are still read-only after boot (`sysmedic-status`/`blockdev --getro`) |

Add every result to [HARDWARE-MATRIX](HARDWARE-MATRIX.md), with the version and the exact failure if it failed. A
release with no new hardware evidence may reuse the previous matrix only if nothing in the boot chain, kernel,
write-protection layer or exchange layout changed.

## 5. Write and verify a stick

```bash
./sysmedic-deploy --stick /dev/sdX
```

The deploy backs up the stick's vault, writes, verifies byte-for-byte against the tested image, checks the Windows
view and restores the sessions. Do not filter its output; read the exit code. After a rewrite, boot the physical
stick once and record it in the matrix.

## 6. Publish and record

- `./sysmedic-deploy --release --publish` — the manifest is signed, the bundle checksum is verified, and an older
  release is never offered.
- Check the public release page: three assets (`sysmedic-bundle.tar.gz`, `manifest.json`, `manifest.json.sig`), the
  expected tag and SHA-256.
- Update [CHANGELOG](CHANGELOG.md), [ROADMAP](../ROADMAP.md) and the README version if they name one.
- Keep the built image and its checksum until the next release is proven in the field.
- If a bad release ships: publish a fixed one; caddies can `sysmedic-update rollback`. Never delete the evidence.

## 7. Rollback

- **Caddy:** `sysmedic-update rollback` reinstalls the previous release. Test it on a scratch caddy before publishing.
- **Stick:** rewrite from the previous known-good image; the stick's vault is backed up and restored by the deploy.
- **Signing key compromise:** stop publishing, rotate the key, ship a new public half in a release installed by hand,
  and treat every release signed by the old key as untrusted.

## What CI cannot do

It cannot run real firmware, a RAID/VMD controller, BitLocker, a flaky USB port, a customer's only disk, or a
non-technical engineer. Those remain field gates. That is why the matrix exists.
