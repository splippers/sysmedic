---
title: Windows password forgotten or account locked
summary: Unlock the disk, then reset a local account password — never the domain or Microsoft account.
when: "The customer cannot log in, or an account is locked and the password is unknown."
risk: changes
time: 15 min
---
## Scan the machine

```run
sysmedic-scan
```

Find the Windows installation and confirm the password is not the only problem. A scan that finds a failing disk or an unreadable volume comes first.

> Why: a wrong reset on the wrong disk, or on the wrong account, can cost the customer the whole job.

## Triage the right account

Menu **7**, then `info`, shows the Windows installation: which users exist, which one is locked or forgotten. Read that before doing anything.

> Why: never reset a Microsoft-account or domain password here. Email-sign-in accounts must be reset at account.live.com/password/reset — that is the customer's own account, and SysMedic does not reset it.

## Confirm the owner authorised it

Say what you are about to do, and get the answer. A local account reset is a real change to Windows — theft of an account the customer cannot get back is far worse than a slow visit.

## Unlock, then reset

Back up first (menu **10**). Only then unlock the partition — on the other console, not here:

```cmd
sysmedic-unlock /dev/sdXN
```

and only after the unlock succeeds, reset the local account:

```cmd
sysmedic-win reset-password /dev/sdXN
```

The hive is copied to the session's backups first and the change is logged and read back. SAM/SECURITY are never refused by this — the safety comes from the confirmation and the backup.

> Why: a password reset that skips the confirmation is an untraceable change to a real machine. The owner must know.

## Tell the customer

Report what was reset and what evidence was copied. The job report (menu **3**) records it.
