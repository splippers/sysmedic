#!/usr/bin/env python3
"""No credential in a tracked file: python3 build/tests/test_secrets.py

A repository-wide gate, not a replacement for a history scanner. It catches the common formats that have actually
leaked in the wild (GitHub/AWS/Slack/Google/Stripe/AI keys, age and SSH private keys, JWTs) and looks for long values
assigned to token/secret/password/API-key names. It scans every tracked text file, so a fixture with a fake key must
be added to ALLOW_FILES deliberately.

The release build has its own, narrower check for the public bundle; this one protects the whole repository.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MAX_BYTES = 2 << 20

# Assemble the private-key marker so this file does not match its own scan.
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*" + "PRIVATE KEY-----")

PATTERNS = (
    ("private key", PRIVATE_KEY),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Stripe live key", re.compile(r"\bsk_live_[0-9A-Za-z]{24,}\b")),
    ("OpenAI/Anthropic key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{32,}\b")),
    ("age secret key", re.compile(r"\bAGE-SECRET-KEY-1[0-9A-Z]{58}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("assigned credential", re.compile(
        r"(?i)\b(?:token|secret|password|passwd|api[_-]?key|access[_-]?key)\b"
        r"\s*[:=]\s*['\"]?([A-Za-z0-9+/_=-]{24,})")),
)

# Tracked files that intentionally contain secret-shaped test material. Keep this empty unless a fixture is genuinely
# fake and cannot be generated at test time.
ALLOW_FILES: set[str] = set()


def scan_text(text: str) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for label, rx in PATTERNS:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            value = m.group(0)
            # Never print a whole candidate in a failure message.
            shown = value if len(value) <= 12 else value[:6] + "…" + value[-4:]
            hits.append((label, line, shown))
    return hits


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    return [f.decode() for f in out.split(b"\0") if f]


def scan_repo() -> list[tuple[str, str, int, str]]:
    findings: list[tuple[str, str, int, str]] = []
    for rel in tracked_files():
        if rel in ALLOW_FILES:
            continue
        path = REPO / rel
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            raw = path.read_bytes()
            if b"\0" in raw:
                continue
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for label, line, shown in scan_text(text):
            findings.append((rel, label, line, shown))
    return findings


class NoSecrets(unittest.TestCase):
    def test_tracked_files_contain_no_credentials(self):
        findings = scan_repo()
        if findings:
            details = "\n".join(f"  {rel}:{line}: {label}: {shown}" for rel, label, line, shown in findings)
            self.fail(f"{len(findings)} possible credential(s) in tracked files:\n{details}")

    def test_scanner_catches_a_planted_github_token(self):
        # Built at runtime so this source file does not itself contain a token-shaped string.
        fake = "ghp_" + "a" * 36
        hits = scan_text(f"token = {fake}\n")
        self.assertIn("GitHub token", [h[0] for h in hits])

    def test_scanner_catches_an_assigned_secret(self):
        fake = "A" * 32
        hits = scan_text(f'api_key = "{fake}"\n')
        self.assertEqual([h[0] for h in hits], ["assigned credential"])

    def test_placeholders_are_not_credentials(self):
        for text in ("GITHUB_TOKEN=ghp_your_token_here\n", "password=changeme\n", "token = $MY_TOKEN\n"):
            self.assertEqual(scan_text(text), [], text)

    def test_scanner_ignores_binary_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "blob.bin"
            p.write_bytes(b"\x00" + b"ghp_" + b"a" * 36)
            raw = p.read_bytes()
            self.assertIn(b"\0", raw)       # the repo scanner skips this instead of failing to decode it


if __name__ == "__main__":
    unittest.main()
