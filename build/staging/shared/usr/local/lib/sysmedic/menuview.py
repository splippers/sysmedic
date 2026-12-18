#!/usr/bin/env python3
"""menuview — the rescue menu's screen: a machine summary, then the options as grouped cards.

The menu (opt/sysmedic/rescue-menu.sh) keeps the actions; this only draws. Options are numbered in reading order
(card by card); the guides and messages quote these numbers ("menu 2" = tests), so change them together.
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui import UI, MARK  # noqa: E402

EDITION = open("/etc/sysmedic/edition").read().strip() if os.path.exists("/etc/sysmedic/edition") else "dev"
VERSION = open("/etc/sysmedic/version").read().strip() if os.path.exists("/etc/sysmedic/version") else "dev"

CARDS = [
    ("Start here", [("S", "What do you need to do? Guided jobs"), ("T", "Tutorials: step-by-step lessons")]),
    ("Diagnose & test", [("1", "Triage scan (read-only)"), ("2", "Tests: hardware & software"),
                         ("3", "Job report for the customer"), ("4", "Phone dashboard (QR code)")]),
    ("AI", [("5", "AI rescue assistant (OpenCode, cloud)"), ("O", "Offline AI assistant: not on SysMedic Lite" if os.path.exists("/etc/sysmedic/lite") else "Offline AI assistant (no internet)"),
            ("6", "Repair the AI assistant"),
            ("R", "Remote AI in the phone dashboard: " + ("ON (changes confirmed here)" if os.path.exists("/run/sysmedic/remote-ai.on") else "off")),
            ("E", "Remote test session: " + ("ON (expires by itself)" if os.path.exists("/run/sysmedic/remote-test.on") else "off"))]),
    ("Windows & disks", [("7", "Windows tools: BitLocker, crashes…"), ("8", "Unlock a partition for repair"),
                         ("9", "Write-protect all disks again"), ("10", "Back up data"),
                         ("D", "Disk space: what fills each disk")]),
    ("Other systems", [("11", "Fix Linux boot (GRUB/initramfs)"), ("12", "Fix macOS (HFS+/APFS)"),
                       ("L", "Linux RAID & LVM: start read-only")]),
    ("Connect & save", [("13", "Wi-Fi"), ("14", "Save extra logs to this session"),
                        ("N", "Network discovery (listens only)"),
                        ("H", "Private hotspot: " + ("ON" if os.path.exists("/run/sysmedic/hotspot/state.json") else "off")),
                        ("K", "Remote access code: " + ("set (kept in the vault)" if os.path.exists("/run/sysmedic/vault-fs/access-code") else "random each boot")),
                        ("V", "Encrypted vault: " + {"open": "open (this visit is saved)", "ram": "LOCKED: this visit is in memory only",
                                                     "ram-none": "not set up: this visit is in memory only", "none": "not set up"}
                         .get((open("/run/sysmedic/vault.state").read().strip() if os.path.exists("/run/sysmedic/vault.state") else ""),
                              "no data partition"))]
     + ([("U", "Update SysMedic (from GitHub)")] if EDITION == "caddy" else [])),
    ("Desktop & tools", ([("G", "Graphical desktop (windows & mouse)")] if shutil.which("labwc") else [])
     + [("15", "Advanced toolkit"), ("16", "Shell (type exit to return)"), ("17", "Reboot"), ("0", "Shut down")]),
]


def visible_len(s):
    return len(re.sub(r"\033\[[0-9;]*m", "", s))


def pad(s, width):
    return s + " " * max(0, width - visible_len(s))


def summary(ui):
    lines = []
    try:
        scan = json.load(open("/run/sysmedic/latest/scan.json"))
    except (OSError, ValueError):
        scan = None
    net = ""
    try:
        net = subprocess.run(["/usr/local/bin/sysmedic-connect", "--status"], capture_output=True, text=True, timeout=4).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    ai = ""
    try:
        st = json.load(open("/run/sysmedic/ai-device.json"))
        ai = f"AI on {st['device']}" if st.get("mode") == "gpu" else "AI on CPU"
    except (OSError, ValueError, KeyError):
        pass
    if scan:
        s = scan["system"]
        model = f"{s.get('manufacturer', '')} {s.get('model', '')}".replace("Inc. ", "").strip()
        bits = [model] + ([f"network: {net}"] if net else []) + ([ai] if ai else [])
        lines.append("  " + ui.c("dim", " · ".join(b for b in bits if b)))
        counts = {sev: sum(f["severity"] == sev for f in scan["findings"]) for sev in ("critical", "warning", "info", "ok")}
        oses = [f.get("os") for f in scan.get("filesystems", []) if f.get("os")]
        bl = [f["device"] for f in scan.get("filesystems", []) if f.get("fstype") == "BitLocker"]
        extra = []
        if oses:
            extra.append(oses[0][:40])
        for d in bl:
            unlocked = os.path.exists(f"/dev/mapper/bitlocker-{os.path.basename(d)}")
            extra.append(f"BitLocker {os.path.basename(d)}: " + (ui.c("ok", "unlocked (read-only)") if unlocked else ui.c("warning", "locked")))
        lines.append(ui.chips(counts) + ("   " + ui.c("dim", "·") + "   " + "   ".join(extra) if extra else ""))
    else:
        lines.append("  " + ui.c("dim", f"{EDITION} v{VERSION}" + (f" · network: {net}" if net else "") + " · no scan yet: press 1 (or S to be guided)"))
    prot = protection(ui)
    if prot:
        lines.append(prot)
    try:
        up = json.load(open("/run/sysmedic/update.json"))
        if up.get("state") == "available" and EDITION == "caddy":
            lines.append(ui.item("warning", f"Update available: v{up.get('latest')}", "press U to see what changed and install it"))
    except (OSError, ValueError):
        pass
    return lines


def protection(ui):
    """One line: are the customer's disks still read-only? (from sysmedic-guard)"""
    try:
        out = subprocess.run(["/usr/local/sbin/sysmedic-guard", "status"], capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    rows = [l.split() for l in out.splitlines()[1:] if l.strip().startswith("/dev/") or l.strip().startswith("bitlocker-")]
    if not rows:
        return None
    open_ = [r[0] for r in rows if len(r) > 1 and r[1] == "WRITABLE"]
    if open_:
        return ui.item("warning", "Customer disks UNLOCKED for repair: " + ", ".join(open_[:3]) + (" …" if len(open_) > 3 else ""),
                       "", "press 9 to write-protect them again when you are done")
    return ui.item("ok", "Customer disks are write-protected", "", "press 8 to unlock one for repair")


def hud():
    """CPU temperature · memory · load · clock: the live strip under the logo."""
    import glob
    import time
    bits = []
    temps = []
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if open(f"{h}/name").read().strip() in ("coretemp", "k10temp", "zenpower"):
                temps += [int(open(f).read()) / 1000 for f in glob.glob(f"{h}/temp*_input")]
        except (OSError, ValueError):
            pass
    if temps:
        bits.append(f"CPU {max(temps):.0f}°C")
    try:
        mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
        bits.append(f"RAM {(mem['MemTotal'] - mem['MemAvailable']) / 2**20:.1f}/{mem['MemTotal'] / 2**20:.0f} GB")
    except (OSError, KeyError, ValueError):
        pass
    try:
        bits.append("load " + open("/proc/loadavg").read().split()[0])
    except OSError:
        pass
    bits.append(time.strftime("%H:%M"))
    return " · ".join(bits)


def logo(tagline):
    import importlib.util
    spec = importlib.util.spec_from_file_location("logo", os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.render(tagline, color=sys.stdout.isatty() and not os.environ.get("NO_COLOR"))


def card(ui, title, items, width):
    out = [ui.c("bold", title) + " " + ui.c("dim", "─" * max(2, width - len(title) - 2))]
    for key, label in items:
        out.append(ui.c("accent", key.rjust(3)) + "  " + label[: width - 6])
    return out


def clip(line, width):
    """Cut a line to the screen width without breaking colour codes."""
    out, n, i = [], 0, 0
    while i < len(line):
        m = re.match(r"\x1b\[[0-9;]*m", line[i:])
        if m:
            out.append(m.group()); i += m.end(); continue
        if n >= width:
            break
        out.append(line[i]); n += 1; i += 1
    return "".join(out) + ("\x1b[0m" if "\x1b[" in line else "")


def dense_cards(ui, width):
    """Every card squeezed to a heading plus wrapped 'key label' pairs: for short or narrow screens."""
    out = []
    for title, items in CARDS:
        words = [ui.c("accent", k) + " " + l.split(":")[0].split("(")[0].strip() for k, l in items]
        line, plain = "  " + ui.c("bold", title + ": "), len(title) + 4
        for w in words:
            wl = visible_len(w) + 3
            if plain + wl > width and plain > len(title) + 4:
                out.append(line.rstrip())
                line, plain = "      ", 6
            line += w + "   "
            plain += wl
        out.append(line.rstrip())
    return out


def build(ui, level, width):
    """Level 0 = full logo and two-column cards; 1 = one-line header; 2 = dense cards; 3 = dense, shortest summary."""
    lines = [""]
    tag = [ui.c("bold", "CRAICKEN.COM SYSMEDIC"), ui.c("dim", f"{EDITION}{' lite' if os.path.exists('/etc/sysmedic/lite') else ''} edition · v{VERSION}"), ui.c("accent", hud())]
    if level == 0:
        logo_lines = logo(tag)
        lines += logo_lines
        try:
            import power
            indent = " " * (visible_len(logo_lines[0]) - visible_len(tag[0]))
            for b in power.battery()[:2]:
                text, sev = power.summary(b)
                lines.append(indent + ui.c({"ok": "accent", "warning": "warning", "critical": "critical"}[sev], text))
        except Exception:  # noqa: BLE001  (the menu must always draw)
            pass
    else:
        parts = tag if 2 + sum(visible_len(x) + 2 for x in tag) <= width else [tag[0], tag[2]]
        lines.append("  " + "  ".join(parts))
    lines.append(ui.rule())
    summ = summary(ui)
    lines += summ[:1] if level >= 4 else summ[:2] if level == 3 else summ
    if level < 3:
        lines.append("")
    if level >= 4:   # a tiny screen: only the keys, grouped by card
        lines += ["  " + ui.c("bold", title.split()[0]) + " " + " ".join(ui.c("accent", k) for k, _ in items) for title, items in CARDS]
        lines.append("  " + ui.c("dim", "small screen: names hidden"))
        return lines
    if level >= 2:
        lines += dense_cards(ui, width)
        return lines
    cols = 2 if width >= 90 else 1
    colw = (width - 4 - 4 * (cols - 1)) // cols
    blocks = [card(ui, t, items, colw) for t, items in CARDS]
    if cols == 1:
        for b in blocks:
            lines += ["  " + line for line in b] + [""]
        return lines
    # two columns: fill left then right, keeping cards whole and the columns about even
    total = sum(len(b) + 1 for b in blocks)
    left, right, n = [], [], 0
    for b in blocks:
        (left if n + len(b) / 2 < total / 2 else right).append(b)
        n += len(b) + 1
    lrows = [line for b in left for line in b + [""]]
    rrows = [line for b in right for line in b + [""]]
    for k in range(max(len(lrows), len(rrows))):
        l = lrows[k] if k < len(lrows) else ""
        r = rrows[k] if k < len(rrows) else ""
        lines.append("  " + pad(l, colw) + "    " + r)
    return lines


def main():
    ui = UI()
    size = shutil.get_terminal_size((100, 30))
    room = max(8, size.lines - 3)            # keep the prompt (and a blank line) on screen
    lines = []
    for level in range(5):
        lines = build(ui, level, ui.width)
        while lines and not lines[-1].strip():
            lines.pop()
        if len(lines) <= room:
            break
    print("\n".join(clip(l, size.columns - 1) for l in lines))


if __name__ == "__main__":
    main()
