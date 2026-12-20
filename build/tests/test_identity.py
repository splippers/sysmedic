#!/usr/bin/env python3
"""The splitters.tech typo stays dead.

sysmedic@splitters.tech was a typo for sysmedic@craicken.com. It lived in
SECURITY.md (fixed) and in the build machine's git author identity (fixed
at source; .mailmap maps the historical commits). This gate stops it
creeping back into any tracked file. .mailmap is the one deliberate
exception, because mapping the old address requires naming it.
"""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# Assembled so this file does not match its own scan.
TYPO = "splitters" + ".tech"
ALLOW_FILES = {".mailmap", "build/tests/test_identity.py"}


class NoSplittersTypo(unittest.TestCase):
    def test_no_tracked_file_contains_the_typo(self) -> None:
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
        ).stdout
        offenders = []
        for name in out.decode().split("\0"):
            if not name or name in ALLOW_FILES:
                continue
            path = REPO / name
            if not path.is_file() or path.is_symlink():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="strict")
            except (UnicodeDecodeError, OSError):
                continue  # binary or unreadable; the secret scan covers text
            if TYPO in text:
                offenders.append(name)
        self.assertEqual(
            offenders,
            [],
            f"{TYPO} is a typo for craicken.com; found in: {offenders}",
        )

    def test_mailmap_maps_the_old_identity(self) -> None:
        mailmap = (REPO / ".mailmap").read_text(encoding="utf-8")
        self.assertIn(f"sysmedic@craicken.com> SysMedic <sysmedic@{TYPO}>", mailmap)


if __name__ == "__main__":
    unittest.main()
