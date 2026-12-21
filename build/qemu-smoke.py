#!/usr/bin/env python3
"""Boot a SysMedic image in QEMU and prove it reaches the live system.

    python3 build/qemu-smoke.py --image stick-test.img
    python3 build/qemu-smoke.py --image stick-test.img --bios
    sudo python3 build/qemu-smoke.py --device /dev/sda

A temporary overlay is used, so the image or drive is never written. The script captures the screen every few seconds,
OCRs it with tesseract and passes when the expected text appears. It stops early on a kernel panic.

Needs qemu-system-x86, OVMF (UEFI), tesseract-ocr and Pillow. Run under sudo only when the image/drive or /dev/kvm
needs it; a file image and a kvm-group login need no root. This is a boot gate, not a substitute for testing the scan,
the menu or real hardware.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - the error is the point
    Image = None

OVMF = (
    ("/usr/share/OVMF/OVMF_CODE_4M.secboot.fd", "/usr/share/OVMF/OVMF_VARS_4M.ms.fd", True),
    ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd", False),
    ("/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/OVMF/OVMF_VARS.fd", False),
)
BAD = ("kernel panic", "not syncing", "end kernel panic")


def die(message: str) -> int:
    print(f"qemu-smoke: {message}", file=sys.stderr)
    return 2


def find_ovmf() -> tuple[str, str, bool] | None:
    for code, variables, secure in OVMF:
        if Path(code).is_file() and Path(variables).is_file():
            return code, variables, secure
    return None


def monitor(sock: Path, command: str) -> None:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(str(sock))
    try:
        s.recv(4096)                 # QEMU's banner; not needed
    except socket.timeout:
        pass
    s.sendall((command + "\n").encode())
    time.sleep(0.05)
    s.close()


def screenshot(sock: Path, png: Path) -> bool:
    ppm = png.with_suffix(".ppm")
    try:
        monitor(sock, f"screendump {ppm}")
    except OSError:
        return False
    for _ in range(100):
        if ppm.exists() and ppm.stat().st_size:
            break
        time.sleep(0.1)
    if not ppm.exists():
        return False
    try:
        Image.open(ppm).save(png)
        return True
    except OSError:
        return False
    finally:
        ppm.unlink(missing_ok=True)


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "6"],
                       capture_output=True, text=True, timeout=60)
    return r.stdout if r.returncode == 0 else ""


def tail(path: Path, lines: int = 25) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", type=Path, help="disk image produced by --stick-image or --stick-lite-image")
    source.add_argument("--device", type=Path, help="a physical stick, e.g. /dev/sda (booted through a snapshot)")
    parser.add_argument("--bios", action="store_true", help="boot with SeaBIOS instead of UEFI Secure Boot")
    parser.add_argument("--expect", default="starting up|stick edition|caddy edition|lite edition",
                        help="text that proves the live system started (default: 'starting up')")
    parser.add_argument("--timeout", type=int, default=0, help="seconds to wait (default: 300 KVM, 600 TCG)")
    parser.add_argument("--first-wait", type=int, default=20, help="seconds before the first screenshot")
    parser.add_argument("--interval", type=int, default=10, help="seconds between screenshots")
    parser.add_argument("--out", type=Path, help="where to keep the screenshots (default: a new temporary folder)")
    parser.add_argument("--keep", action="store_true", help="keep the overlay, serial log and QEMU log")
    args = parser.parse_args()

    if not shutil.which("qemu-system-x86_64"):
        return die("qemu-system-x86_64 not found (sudo apt install qemu-system-x86)")
    if not shutil.which("tesseract"):
        return die("tesseract not found (sudo apt install tesseract-ocr)")
    if Image is None:
        return die("Pillow not found (sudo apt install python3-pil)")

    image = args.image.resolve() if args.image else args.device
    if image is None or not image.exists():
        return die(f"image/device not found: {image}")
    if not os.access(image, os.R_OK):
        return die(f"cannot read {image}; run with sudo (only for a physical drive)")

    ovmf = None if args.bios else find_ovmf()
    if not args.bios and ovmf is None:
        return die("OVMF not found (sudo apt install ovmf); use --bios to test SeaBIOS instead")

    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    if args.timeout:
        timeout = args.timeout
    else:
        timeout = 300 if kvm else 600
    out = args.out or Path(tempfile.mkdtemp(prefix="sysmedic-boot-"))
    out.mkdir(parents=True, exist_ok=True)
    work = out / ".qemu"
    work.mkdir(exist_ok=True)
    sock = work / "mon.sock"
    vars_copy = work / "vars.fd"
    serial = work / "serial.log"
    log = work / "qemu.log"
    if sock.exists():
        sock.unlink()

    cmd = ["qemu-system-x86_64", "-name", "sysmedic-smoke", "-m", "8G", "-smp", "4",
           "-display", "none", "-vga", "std", "-no-reboot"]
    if kvm:
        cmd += ["-enable-kvm", "-cpu", "host"]
    else:
        cmd += ["-accel", "tcg", "-cpu", "max"]
        print("qemu-smoke: /dev/kvm is not writable; using slow TCG (add yourself to the kvm group for KVM)")
    if args.bios:
        cmd += ["-machine", "q35"]
    else:
        code, variables, secure = ovmf
        shutil.copy2(variables, vars_copy)
        cmd += ["-machine", "q35,smm=on",
                "-global", "driver=cfi.pflash01,property=secure,value=on",
                "-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                "-drive", f"if=pflash,format=raw,file={vars_copy}"]
        print(f"qemu-smoke: UEFI {'Secure Boot' if secure else 'without Secure Boot'}: {Path(code).name}")
    cmd += ["-device", "qemu-xhci",
            "-drive", f"if=none,id=usb,format=raw,file={image},snapshot=on",
            "-device", "usb-storage,drive=usb,bootindex=0",
            "-monitor", f"unix:{sock},server,nowait",
            "-serial", f"file:{serial}"]

    env = {**os.environ, "TMPDIR": str(work)}
    print(f"qemu-smoke: booting {image} ({'BIOS' if args.bios else 'UEFI'}), timeout {timeout}s")
    with log.open("w") as lf:
        proc = subprocess.Popen(cmd, env=env, stdout=lf, stderr=subprocess.STDOUT)
    tag = "bios" if args.bios else "uefi"
    start = time.monotonic()
    n = 0
    last_text = ""
    try:
        time.sleep(max(0, args.first_wait))
        while time.monotonic() - start < timeout:
            if proc.poll() is not None:
                print(f"qemu-smoke: QEMU exited with {proc.returncode}\n{tail(log)}\n{tail(serial)}", file=sys.stderr)
                return 1
            n += 1
            try:   # the boot animation holds for a key ('Press any key to continue'); Space is harmless at every later prompt
                monitor(sock, "sendkey spc")
            except Exception:  # noqa: BLE001  (a missed key only costs one more cycle)
                pass
            png = out / f"{tag}-{n:02d}.png"
            if screenshot(sock, png):
                last_text = " ".join(ocr(png).split())
                low = last_text.lower()
                for bad in BAD:
                    if bad in low:
                        print(f"qemu-smoke: kernel failure on screen ({bad}); see {png}\n{last_text}", file=sys.stderr)
                        return 1
                if any(w.strip() and w.strip().lower() in low for w in args.expect.split("|")):
                    print(f"qemu-smoke: PASS after {int(time.monotonic() - start)}s — found {args.expect!r}")
                    print(f"qemu-smoke: screen: {png}")
                    print(f"qemu-smoke: text: {last_text[:500]}")
                    return 0
                if n % 3 == 0:
                    print(f"qemu-smoke: {int(time.monotonic() - start)}s — {last_text[:100] or '(no OCR text yet)'}")
            else:
                if n % 3 == 0:
                    print(f"qemu-smoke: {int(time.monotonic() - start)}s — waiting for the screen")
            time.sleep(args.interval)
        print(f"qemu-smoke: timed out after {timeout}s without {args.expect!r}", file=sys.stderr)
        for png in sorted(out.glob(f"{tag}-*.png"))[-3:]:
            print(f"  {png}: {' '.join(ocr(png).split())[:300]}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("qemu-smoke: interrupted", file=sys.stderr)
        return 130
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        if args.keep:
            print(f"qemu-smoke: kept {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
        if out != work:
            print(f"qemu-smoke: screenshots in {out}")


if __name__ == "__main__":
    sys.exit(main())
