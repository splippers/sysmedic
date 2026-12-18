#!/usr/bin/env python3
"""Capture a series of SysMedic screenshots in QEMU for docs/GitHub.

Usage:
  python3 build/capture-screenshots.py --image build/stick-test.img --out build/screenshots
  python3 build/capture-screenshots.py --image build/stick-test.img --bios --out build/screenshots/bios

Boots the image with snapshot=on (never writes the image), takes timed screenshots, and sends keys
to reveal major screens. Best-effort: timings depend on machine/KVM speed; adjust --boot-wait/--step-wait.
"""
from __future__ import annotations
import argparse, os, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
try:
    from PIL import Image
except ImportError:
    Image = None

OVMF = [
    ("/usr/share/OVMF/OVMF_CODE_4M.secboot.fd", "/usr/share/OVMF/OVMF_VARS_4M.ms.fd", True),
    ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd", False),
]

def die(msg):
    print(f"capture: {msg}", file=sys.stderr); raise SystemExit(2)

def monitor(sock, cmd):
    s = socket.socket(socket.AF_UNIX); s.settimeout(5); s.connect(str(sock))
    try: s.recv(4096)
    except Exception: pass
    s.sendall((cmd + "\n").encode()); time.sleep(0.2)
    try: s.recv(4096)
    except Exception: pass
    s.close()

def screendump(sock, png: Path):
    ppm = png.with_suffix('.ppm')
    for _ in range(5):
        try:
            monitor(sock, f"screendump {ppm}")
        except OSError:
            time.sleep(1); continue
        for _ in range(100):
            if ppm.exists() and ppm.stat().st_size: break
            time.sleep(0.1)
        if ppm.exists() and ppm.stat().st_size:
            try:
                Image.open(ppm).save(png); return True
            except OSError:
                pass
            finally:
                ppm.unlink(missing_ok=True)
        time.sleep(1)
    return False

def sendkey(sock, keys, delay=0.4):
    for k in keys.split():
        monitor(sock, f"sendkey {k}"); time.sleep(delay)

def capture(sock, out: Path, name: str, n=[0]):
    n[0]+=1
    png = out / f"{n[0]:02d}-{name}.png"
    if screendump(sock, png):
        print(f"captured {png}", flush=True)
    else:
        print(f"missed {png}", flush=True)
    return png

def type_text(sock, text, delay=0.05):
    # minimal typing via sendkey for simple chars/spaces; use for short commands only
    mapping = {' ': 'spc', '-': 'minus', '.': 'dot', '/': 'slash', ':': 'shift-semicolon', '\n': 'ret'}
    for ch in text:
        if ch.isalpha():
            key = ('shift-' + ch.lower()) if ch.isupper() else ch
        elif ch.isdigit():
            key = ch
        else:
            key = mapping.get(ch)
        if key:
            monitor(sock, f"sendkey {key}"); time.sleep(delay)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--out', type=Path, default=Path('build/screenshots'))
    ap.add_argument('--bios', action='store_true', help='boot via BIOS instead of UEFI')
    ap.add_argument('--boot-wait', type=int, default=90, help='seconds to wait for desktop/console to come up')
    ap.add_argument('--step-wait', type=int, default=4, help='seconds between actions')
    args = ap.parse_args()
    if not shutil.which('qemu-system-x86_64'): die('qemu-system-x86_64 not found')
    if Image is None: die('Pillow not found (python3-pil)')
    image=args.image.resolve()
    if not image.exists(): die(f'image not found: {image}')
    out=args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    work=Path(tempfile.mkdtemp(prefix='sysmedic-shots-'))
    sock=work/'mon.sock'; vars_copy=work/'vars.fd'; serial=work/'serial.log'; qlog=work/'qemu.log'
    kvm=os.access('/dev/kvm', os.R_OK|os.W_OK)
    cmd=['qemu-system-x86_64','-name','sysmedic-shots','-m','8G','-smp','4','-display','none','-vga','std','-no-reboot']
    cmd += ['-enable-kvm','-cpu','host'] if kvm else ['-accel','tcg','-cpu','max']
    if args.bios:
        cmd += ['-machine','q35']
    else:
        ovmf=next(((c,v,s) for c,v,s in OVMF if Path(c).is_file() and Path(v).is_file()), None)
        if not ovmf: die('OVMF not found; use --bios')
        code,varsfd,_secure=ovmf; shutil.copy2(varsfd, vars_copy)
        cmd += ['-machine','q35,smm=on','-global','driver=cfi.pflash01,property=secure,value=on',
                '-drive',f'if=pflash,format=raw,readonly=on,file={code}',
                '-drive',f'if=pflash,format=raw,file={vars_copy}']
    cmd += ['-device','virtio-gpu-pci',          # provide /dev/dri so the SysMedic GUI desktop starts in QEMU
            '-device','qemu-xhci','-drive',f'if=none,id=usb,format=raw,file={image},snapshot=on',
            '-device','usb-storage,drive=usb,bootindex=0',
            '-netdev','user,id=net0','-device','e1000,netdev=net0',
            '-monitor',f'unix:{sock},server,nowait','-serial',f'file:{serial}']

    proc=subprocess.Popen(cmd, stdout=qlog.open('w'), stderr=subprocess.STDOUT, env={**os.environ,'TMPDIR':str(work)})
    n=[0]
    def cap(name): capture(sock,out,name,n)
    def wait(s): time.sleep(s)
    def wait_text(text, timeout=180):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if text.lower() in Path(serial).read_text(errors='replace').lower(): return True
            except Exception: pass
            time.sleep(1)
        return False
    try:
        wait(8);  cap('boot-grub')
        wait(15); cap('boot-loading')
        wait(20); cap('startup')
        # Wait for the actual desktop message, not a fixed delay. Sway runs on a VT: wall time includes boot + rain.
        if wait_text('Starting the desktop', args.boot_wait):
            wait(args.step_wait); cap('desktop-or-console')
        else:
            cap('startup-timeout')
        # Console while the desktop runs: alt+f2 (our tty2), GUI returns via alt+f1
        sendkey(sock,'alt-f2'); wait(3); cap('console-tty2')
        sendkey(sock,'alt-f1'); wait(3); cap('desktop-return')

        print(f'screenshots in {out}')
        print(f'serial log: {serial}')
        print(f'qemu log: {qlog}')
    finally:
        proc.terminate()
        try: proc.wait(timeout=10)
        except Exception: proc.kill(); proc.wait(timeout=5)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
