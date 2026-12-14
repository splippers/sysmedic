# Hardware test matrix

Evidence beats a claim. Record every machine SysMedic boots on, especially the ones that fail. Add a row when you test
a release; link to screenshots, logs or a review bundle when they exist.

## Current evidence

| Date | Version | Machine | Firmware / boot | Secure Boot | Storage | Edition | Result | Notes |
|---|---|---|---|---|---|---|---|---|
| 2026-12-13 | 2026.12.13-19c3d4d6 | QEMU q35 + OVMF | UEFI | On | USB (emulated) | Stick | **Pass** | Both freshly written sticks booted to the vault/startup prompt; the encrypted stick reached the full triage scan (version, Secure Boot on, 5 Gbit/s link). No internal disk in QEMU, so “No internal disks found” is expected. |
| not recorded | pre-2026.12 | Dell Latitude 3410 | UEFI | not recorded | internal | Stick | Field use | Named in README as early real-hardware testing; add date/version/result when re-run. |
| not recorded | pre-2026.12 | Dell Pro 13 Plus | UEFI | not recorded | internal | Stick | Field use | Named in README as early real-hardware testing; add date/version/result when re-run. |

“Field use” is not a pass. Replace those rows with a dated test of a named release, or leave them clearly marked as
unverified.

## What a row must contain

| Field | Why |
|---|---|
| Date | Evidence ages; a boot fix can regress. |
| Version | The version shown in the banner/report, not the commit you think you built. |
| Machine | Model and, if useful, CPU/RAM. Serial numbers are customer data: omit them. |
| Firmware / boot | UEFI or BIOS; vendor and version if relevant; RAID/VMD/AHCI mode. |
| Secure Boot | On, off, or setup mode. “On” means the signed shim/GRUB chain actually booted. |
| Storage | Internal SATA/NVMe, RAID/VMD, USB adapter, eMMC, Apple. |
| Edition | Caddy, Stick, or Lite. |
| Result | Pass/fail, with the first failing screen or command. |
| Notes | Link to a screenshot, log or review bundle. Remove customer data first. |

## Minimum matrix for a release

Any release that changes the kernel, GRUB, initramfs, write protection, storage detection or the Windows-visible
exchange layout needs at least:

- one real UEFI machine with Secure Boot **on**
- one real legacy-BIOS machine
- one real Windows 10 or 11 insert (only `SM_EXCHANGE` visible, no format prompt)
- one check that customer disks remain read-only after boot

A docs-only or AI-prompt-only change may reuse the previous matrix. Say so in the release notes.

## Field reports

When a machine fails, record:

- the exact screen or command and its output (redact customer data, keys and serials)
- whether the disk was visible in the firmware, in `lsblk`, and in the scan
- whether a different USB port, cable or enclosure changes it
- the review bundle path (`claude-review.md`) if one exists

Then add a row even if it is red. The failures are the useful part of a compatibility matrix.
