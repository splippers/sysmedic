---
title: Recover lost files
summary: Get files off a disk that is sick or wiped — safely, into SysMedic's own storage first.
when: "Files vanished, a disk was formatted or deleted, or a PC died with something on it."
risk: changes
time: 15 min
---
## Scan the machine

```run
sysmedic-scan
```

Find which disk and partition the files are on. The scan also tells you whether the disk is even healthy enough to read — a dying disk needs the gentlest possible read.

> Why: a wrong guess on the partition can mean copying the wrong thing. The scan pins down where the files live.

## Back up before anything

Menu **10** backs up the customer's files to SysMedic's own storage. On a sick disk this is the only copy you get — do it before any recovery tool touches the disk.

> Why: every recovery attempt that follows writes into the same disk, or at least stresses it. The backup is the one step you cannot repeat.

## Get a genuine picture first

Menu **15** is the advanced toolkit (stress tests, OS image capture/restore, data carving) and is only on the caddy edition. It is where a real recovery happens: ddrescue-style imaging and file carving, never an in-place repair.

## Unlock only when writing

Recovery tools that write need the partition unlocked. That is deliberate, one-at-a-time, and goes on the record in the job report (menu **3**):

```cmd
sysmedic-unlock /dev/sdXN
```

Replace `/dev/sdXN` with the partition from the scan. Enter the unlock on the other console, not here — SysMedic never runs it for you.

> Why: SysMedic keeps customer disks read-only until you unlock one on purpose. Looking cannot do damage; writing can.

## Tell the customer

Report what the backup contains and what the recovery found. Anything the customer wants back is theirs to decide — say it, don't decide for them.
