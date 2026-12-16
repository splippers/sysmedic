# Contributing to SysMedic

The most useful contribution right now is a hardware report: build a
stick, boot a real machine, and tell us what happened – especially what
failed. See the hardware report template and
[docs/HARDWARE-MATRIX.md](docs/HARDWARE-MATRIX.md).

Code and docs changes: open an issue first for anything large, keep
changes small, and run the tests before a pull request:

    python3 -m unittest discover -s build/tests -p 'test_*.py'
    (cd tools/forms && python3 test_formslib.py)
    (cd tools/telemetry && python3 test_hub.py)

Safety rules that never bend:

- Customer disks stay read-only until an engineer explicitly unlocks them.
- The AI never unlocks, and never writes without human approval.
- No telemetry, no call-home.
- No secrets in the repo or in issues; rotate first if one leaks
  (see [SECURITY.md](SECURITY.md)).

By contributing you agree your work is licensed under the MIT licence.
