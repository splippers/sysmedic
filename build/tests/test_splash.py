#!/usr/bin/env python3
"""The boot splash is valid, packed, and cannot repeat the forced-video-mode field failure.

    python3 build/tests/test_splash.py

Secure Boot verifies signed EFI binaries, not theme data. These checks guard the two things that actually broke
before: a Plymouth script that used APIs Plymouth does not have, and GRUB being forced to a video mode the firmware
might not offer. The theme must stay font-free so a minimal initramfs can draw it.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
THEME = REPO / "build/staging/shared/usr/share/plymouth/themes/sysmedic"
SCRIPT = THEME / "sysmedic.script"
PLYMOUTH = THEME / "sysmedic.plymouth"
CONF = REPO / "build/staging/shared/etc/plymouth/plymouthd.conf"
HOOK = REPO / "build/staging/shared/etc/initramfs-tools/hooks/zz-sysmedic-splash-theme"
GRUB = REPO / "build/staging/iso/boot/grub/grub.cfg"
CADDY_GRUB = REPO / "build/staging/editions/caddy/etc/default/grub.d/90-sysmedic.cfg"
DEPLOY = REPO / "build/sysmedic-deploy"

# Plymouth's script plugin has these; the old theme used several that do not exist.
BROKEN = (
    "GetVersion",       # not a Plymouth function
    "Font(",            # Plymouth text is Image.Text, not a Font object
    "Logo.",            # no Logo API
    "String.Length",    # not guaranteed in the script library
    "refresh()",        # no refresh() function; use Plymouth.SetRefreshFunction
    "sleep(",           # no sleep()
    "sprintf(",         # not in the script library
)


class ThemeFiles(unittest.TestCase):
    def test_plymouth_points_at_an_existing_script(self):
        text = PLYMOUTH.read_text()
        self.assertIn("ModuleName=script", text)
        self.assertIn("ImageDir=/usr/share/plymouth/themes/sysmedic", text)
        self.assertIn("ScriptFile=/usr/share/plymouth/themes/sysmedic/sysmedic.script", text)
        self.assertTrue(SCRIPT.is_file())

    def test_every_image_reference_exists(self):
        refs = set(re.findall(r'Image\("([^"]+)"\)', SCRIPT.read_text()))
        self.assertGreaterEqual(refs, {"logo.png", "glow.png", "spinner.png", "dot.png", "bar-bg.png", "bar-fill.png"})
        for ref in refs:
            self.assertTrue((THEME / ref).is_file(), f"missing theme image {ref}")

    def test_required_callbacks_are_registered(self):
        text = SCRIPT.read_text()
        for call in ("Plymouth.SetRefreshFunction", "Plymouth.SetRefreshRate", "Plymouth.SetBootProgressFunction"):
            self.assertIn(call, text)

    def test_no_removed_or_invented_plymouth_api(self):
        text = SCRIPT.read_text()
        for bad in BROKEN:
            self.assertNotIn(bad, text, f"{bad} is not available in Plymouth's script plugin")
        self.assertNotIn("while (", text, "no top-level loop: Plymouth calls refresh callbacks")
        self.assertNotRegex(text, r"\b0x[0-9a-fA-F]+", "keep to decimal numbers the script parser accepts")
        self.assertNotRegex(text, r"\bImage\(\s*[^\"\s]", "Image() takes a filename, not a width/height/colour")
        self.assertNotIn("Image.Text", text, "font-free splash: no Pango/fontconfig in a minimal initramfs")

    def test_assets_are_transparent_pngs(self):
        for name in ("logo.png", "glow.png", "spinner.png", "dot.png"):
            im = Image.open(THEME / name)
            self.assertEqual(im.mode, "RGBA", name)
            alpha = im.getchannel("A")
            self.assertGreater(alpha.getextrema()[1], 0, name)
            self.assertGreater(im.size[0], 16, name)
            self.assertGreater(im.size[1], 16, name)
        for name in ("bar-bg.png", "bar-fill.png"):
            self.assertTrue((THEME / name).is_file(), name)


class PlymouthConfig(unittest.TestCase):
    def test_theme_is_selected_with_valid_keys(self):
        text = CONF.read_text()
        self.assertIn("Theme=sysmedic", text)
        self.assertIn("ShowDelay=0", text)
        # The old file had invented [Daemon.Kernel]/[Daemon.Graphics] sections and keys Plymouth ignores.
        self.assertNotIn("[Daemon.Kernel]", text)
        self.assertNotIn("[Daemon.Graphics]", text)
        self.assertNotIn("UseBackgroundColor", text)


class Grub(unittest.TestCase):
    def test_stick_default_boots_quiet_with_splash(self):
        entries = [l for l in GRUB.read_text().splitlines() if "/casper/vmlinuz" in l]
        self.assertEqual(len(entries), 3)
        self.assertIn("quiet splash", entries[0])
        self.assertNotIn("splash", entries[1], "verbose boot must stay verbose")
        self.assertIn("gfxpayload=keep", GRUB.read_text())

    def test_no_forced_grub_video_mode(self):
        # The 2026-10-12 field failure: gfxmode=1920x1080x32 hung firmware without that GOP mode.
        for path in (GRUB, CADDY_GRUB):
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self.assertNotIn("gfxmode", line.lower(), f"{path}: {line}")

    def test_caddy_boots_quiet_with_splash(self):
        text = CADDY_GRUB.read_text()
        self.assertIn("quiet splash", text)
        self.assertIn("GRUB_TIMEOUT=5", text)


class Initramfs(unittest.TestCase):
    def test_hook_is_executable_and_valid_shell(self):
        self.assertTrue(os.access(HOOK, os.X_OK))
        self.assertEqual(subprocess.run(["sh", "-n", str(HOOK)]).returncode, 0)

    def test_hook_copies_the_theme_and_selects_it(self):
        text = HOOK.read_text()
        self.assertIn('cp -a "$THEME/."', text)
        self.assertIn("default.plymouth", text)
        self.assertIn("script.so", text)

    @unittest.skipUnless(Path("/usr/share/initramfs-tools/hook-functions").exists(), "needs initramfs-tools")
    def test_hook_really_packs_the_theme(self):
        dest = Path(tempfile.mkdtemp())
        try:
            env = {**os.environ, "DESTDIR": str(dest), "verbose": "n",
                   "SYSMEDIC_PLYMOUTH_THEME": str(THEME)}
            r = subprocess.run(["sh", str(HOOK)], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((dest / "usr/share/plymouth/themes/sysmedic/sysmedic.script").is_file())
            self.assertTrue((dest / "usr/share/plymouth/themes/sysmedic/logo.png").is_file())
            link = dest / "usr/share/plymouth/themes/default.plymouth"
            self.assertTrue(link.is_symlink())
            self.assertEqual(os.readlink(link), "/usr/share/plymouth/themes/sysmedic/sysmedic.plymouth")
            initrd_conf = (dest / "etc/plymouth/plymouthd.conf").read_text()
            self.assertIn("Theme=sysmedic", initrd_conf)
            if Path("/usr/lib/x86_64-linux-gnu/plymouth/script.so").exists():
                self.assertTrue(list(dest.rglob("script.so")), "the script plugin must be in the initramfs")
        finally:
            shutil.rmtree(dest, ignore_errors=True)


class Deploy(unittest.TestCase):
    def test_theme_changes_rebuild_the_initrd(self):
        text = DEPLOY.read_text()
        self.assertIn("PLYMOUTH_CHANGED", text)
        self.assertIn("the splash theme changed", text)
        self.assertGreaterEqual(text.count("PLYMOUTH_CHANGED"), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
