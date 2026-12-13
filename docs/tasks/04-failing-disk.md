---
title: Is the disk failing?
summary: Decide whether it's safe to repair, and copy the data first.
when: "The scan says the disk is failing, or it fails silently."
risk: read-only
time: 10 min
---
## Scan the machine

```run
sysmedic-scan
```

This reads the disks, their health and what Windows reports. Read the ✖ lines first — a failing disk is usually one of the first lines on the list.

> Why: a repair on a dying disk can make the loss worse. The scan tells you whether it is safe to repair at all.

## Look at the disk health

The scan shows each disk's health and SMART state. If it says the disk is failing, do not trust whatever is installed on it — continue only in read-only mode, and never start writing.

## Check the hardware properly

Menu **2** runs the hardware tests (memory, disk surface, fans). They take a few minutes and only read. When they finish you can see the result again here:

```run
sysmedic-hwtest report
```

## Copy the data first

Menu **10** backs up the customer's files to SysMedic's own storage before anything else happens. If the disk is failing, this comes before any repair, and it is the only step that cannot be undone.

## Tell the customer

Say what the scan found, what you copied off, and what is left. The customer report (menu **3**) records it.
