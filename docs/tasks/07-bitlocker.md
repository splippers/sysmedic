---
title: BitLocker locked
summary: Open an encrypted volume with the owner's recovery key — read-only, key never recorded.
when: "The scan says Windows is encrypted and SysMedic cannot read it."
risk: read-only
time: 15 min
---
## See the lock in the scan

```run
sysmedic-scan
```

A line that says **BitLocker** means Windows is encrypted and SysMedic cannot read it until you unlock it with the owner's recovery key. Take note of which volume it is — the scan names it.

> Why: a wrong guess on the partition can mean copying the wrong thing. The scan pins down where the files live.

## Ask the owner for the key

The owner's recovery key comes from one of two places: the account they signed in with (in Microsoft account settings or the TPM-bound escrow), or the printed/escrowed recovery key. Never guess it, never copy it into a note, never type it where anyone else can see it.

> Why: the key is the customer's protection. Typing it into the wrong tool is the only way it gets stolen — and it will be used to lock the machine again, not to enter it.

## Unlock it — read-only

Menu **7** has the BitLocker steps: the tool asks for the key at a hidden prompt. The unlock is read-only — the volume mounts read-only, so you cannot damage it by looking at it.

> Why: the same reason as every other step — SysMedic cannot write until the engineer unlocks deliberately, and BitLocker keeps the volume exactly as it found it until you say so.

## Verify and report

Once the volume is open, read it the same way as any other disk. The unlock is recorded in the job report (menu **3**), the key is never recorded, and any finding that needs the disk unlocked for writing goes back to menu **8** with a fresh confirmation.

## Tell the customer

Say what the volume contains, what you read from it, and what remains to be done.
