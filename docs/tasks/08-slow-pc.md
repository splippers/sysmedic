---
title: Slow computer
summary: Find out what is making Windows slow — hardware, startup or malware — without changing anything.
when: "The PC is slow to boot or to use, and the customer wants to know why."
risk: read-only
time: 15 min
---
## Scan the machine

```run
sysmedic-scan
```

Read the ✖ and ▲ lines first. A failing disk, a full disk or a BitLocker lock explains most slow PCs.

> Why: most visits are decided by one or two findings. The rest is reassurance for the customer.

## Run the hardware tests

Menu **2** runs the hardware tests (memory, disk surface, fans). They take a few minutes and only read. When they finish you can see the result again here:

```run
sysmedic-hwtest report
```

## Look at what starts with Windows

Menu **7**, then `autoruns`, shows everything that starts automatically, with suspicious entries flagged. A legitimate startup entry is not a malware finding — read the explanation before you report anything.

> Why: an "autorun" warning from a scanner is a hypothesis, not a verdict. The tool says what it looked at and why it flagged it.

## Check for malware

Menu **7**, then `malware`, scans the startup items and user/program-data folders with ClamAV. Read-only; it never changes the machine.

## Tell the customer

Report what the tests found (or did not), what starts with Windows, what the malware scan said, and what you recommend. The job report (menu **3**) records it.
