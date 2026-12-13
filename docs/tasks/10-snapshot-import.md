---
title: Import a snapshot from the customer's Windows
summary: Take evidence collected on a live Windows machine and import it into this visit — read-only, nothing changes on the machine.
when: "A Windows machine was collected earlier and the evidence needs to be read."
risk: changes
time: 15 min
---
## See the machine's state

```run
sysmedic-scan
```

The import is read against what the machine looks like now — the scan shows what you still cannot see, so you know what to ask for.

> Why: a snapshot tells you what the machine looked like when it was collected. The scan tells you what it looks like now. Read both, before you trust either.

## See what is waiting

`sysmedic-snapshot list` shows snapshots waiting in the exchange INBOX and ones already imported this visit. The exchange partition is exFAT on this drive — only Windows can see it — and it carries the evidence, nothing else.

## Import it — read-only evidence

```cmd
sysmedic-snapshot import
```

Import verifies, decrypts and imports the snapshot into this visit's folder, asking for the passphrase at a hidden prompt. The files are kept exactly as collected (raw evidence), with import.json recording how they were checked. Nothing here rewrites or cleans the machine the evidence came from.

> Why: evidence is evidence. It is copied exactly as collected, never edited — anyone can reproduce how it was checked.

## Read it and report

Once the import verifies, the evidence is in the visit folder and you can read it like any other finding. Save a short note (menu **3** records it) saying what was found and what the customer knows.
