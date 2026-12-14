# Security policy

SysMedic is rescue software: it runs with root, touches disks that may hold the only copy of someone's data, and
holds a signed update key. Security reports are welcome and taken seriously.

## Supported versions

| Version | Supported |
|---|---|
| The latest signed release (`sysmedic-update status`) | Yes |
| The latest `main` commit, for fixes not yet released | Yes, for testing |
| Older releases and stick images | No; rebuild or update |

Stick images cannot update themselves. A fix reaches a stick when the stick is rewritten from a current build. Caddy
editions can roll back with `sysmedic-update rollback`, so a bad update is recoverable.

## Reporting a vulnerability

**Do not open a public issue for a security problem.** Use one of these private channels:

1. GitHub private security advisory: <https://github.com/splippers/sysmedic/security/advisories/new>
2. Email: **sysmedic@splitters.tech** (put `SECURITY` in the subject)

Include the SysMedic version and edition (caddy, stick, or Lite), the build commit if shown, what you did, what
happened, and the smallest reproduction you can manage. A screenshot or transcript is useful, but **remove customer
data, BitLocker recovery keys, passphrases, tokens and serial numbers first**. Never send a live credential.

I aim to acknowledge within 3 business days and to give a first assessment within 7. This is a small project, not a
24/7 vendor; if a report is urgent and the email is unanswered, send a short follow-up.

## In scope

- Bypassing the kernel write protection or the engineer-only unlock/audit path
- Reading or changing customer data without the vault passphrase or an explicit unlock
- Escaping the AI's permission boundary, or making it perform an unapproved write
- Exposing session transcripts, BitLocker keys, Wi-Fi credentials or pairing tokens
- Forging a release, bypassing signature/checksum verification, or making an older release look newer
- Authentication bypass in the phone dashboard, the update check, or the Windows evidence collector
- A secret committed to the repository or shipped in a release bundle

## Out of scope

- An attacker who already has root, the vault passphrase, or physical control of the drive
- A deliberately modified SysMedic image (verify the checksum and signature first)
- Vulnerabilities in Ubuntu, the kernel, OpenCode, Ollama or other upstream packages that are already public; report
  those upstream, but tell me if SysMedic's configuration makes them worse
- Social engineering, or a model giving a wrong answer without crossing a permission boundary (that is a quality
  bug: use `sysmedic-note --feedback`)

## Secrets in the repository

The repository is private, but releases are public and history is not a safe place for credentials.

- `auth/auth.token`, `opencode.json`, `build/root*`, `sessions/`, `training/` and `build/tests/fixtures/` are ignored or
  deliberately untracked.
- `build/tests/test_secrets.py` scans every tracked file for common credential formats. CI runs it on every push and
  pull request.
- `sysmedic-deploy --release` refuses to build a public bundle if a secret pattern appears in the bundle.
- A leak is not fixed by deleting it from `HEAD`. **Rotate the credential at its source first**, then remove it from
  history before publishing. Until that is done, the old value must be treated as compromised.
- If you find a secret in this repository, report it privately as above; do not paste the value into an issue, a
  transcript or a commit message.

## No telemetry

SysMedic does not call home, collect telemetry or upload sessions. The cloud assistant is opt-in, consent-gated and
documented in [docs/SAFETY-AND-PRIVACY.md](docs/SAFETY-AND-PRIVACY.md). The Windows collector runs only when a person
starts it and confirms the evidence list.

## Safe harbour

Good-faith research that follows this policy will not be pursued or reported. Test on your own hardware and your own
data, keep customer data out of reports, and give me a chance to fix the issue before publishing details.
