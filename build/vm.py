#!/usr/bin/env python3
"""vm.py shot NAME | vm.py type 'text\\n' | vm.py key KEY — drive QEMU via its monitor socket.
Run from the kit folder: QEMU started with -monitor unix:mon.sock,server,nowait there (see docs/BUILDING.md)."""
import os, socket, subprocess, sys, time
from pathlib import Path
from PIL import Image

KIT = os.path.dirname(os.path.abspath(sys.argv[0]))
SOCK = os.path.join(KIT, 'mon.sock')
USAGE = "usage: vm.py shot NAME | vm.py key KEY | vm.py type TEXT"
KEYS = {' ': 'spc', '\n': 'ret', '-': 'minus', '/': 'slash', '.': 'dot', '=': 'equal', ';': 'semicolon',
        ',': 'comma', "'": 'apostrophe', '\\': 'backslash', '[': 'bracket_left', ']': 'bracket_right',
        ':': 'shift-semicolon', '|': 'shift-backslash', '"': 'shift-apostrophe', '_': 'shift-minus',
        '>': 'shift-dot', '<': 'shift-comma', '&': 'shift-7', '$': 'shift-4', '*': 'shift-8', '(': 'shift-9',
        ')': 'shift-0', '~': 'shift-grave_accent', '+': 'shift-equal', '!': 'shift-1', '?': 'shift-slash',
        '{': 'shift-bracket_left', '}': 'shift-bracket_right', '@': 'shift-2', '#': 'shift-3',
        '%': 'shift-5', '^': 'shift-6'}


def cmd(c: str) -> None:
    s = socket.socket(socket.AF_UNIX); s.connect(SOCK); s.recv(4096)
    s.sendall((c + '\n').encode()); time.sleep(0.05); s.close()


def usage() -> int:
    print(USAGE, file=sys.stderr)
    return 2


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ('shot', 'key', 'type'):
        return usage()
    mode = sys.argv[1]
    if len(sys.argv) < 3:
        return usage()

    if mode == 'shot':
        p = Path(KIT) / sys.argv[2]
        cmd(f'screendump {p}.ppm')
        time.sleep(0.7)
        ppm = Path(str(p) + '.ppm')
        if not os.access(ppm, os.R_OK):
            # QEMU may run as another user; sudo -n makes the screendump readable without prompting.
            rc = subprocess.run(['sudo', '-n', 'chmod', '644', str(ppm)]).returncode
            if rc != 0:
                print(f"vm.py: cannot read {ppm}: QEMU wrote it as another user. "
                      f"Run 'sudo chmod 644 {ppm}' or start QEMU as your user.", file=sys.stderr)
                return 1
        try:
            Image.open(ppm).save(str(p) + '.png')
        except OSError as exc:
            print(f"vm.py: cannot read {ppm}: {exc}", file=sys.stderr)
            return 1
        print(f'{p}.png')
    elif mode == 'key':
        cmd(f'sendkey {sys.argv[2]}')
    else:
        for ch in sys.argv[2].encode().decode('unicode_escape'):
            k = KEYS.get(ch) or (f'shift-{ch.lower()}' if ch.isupper() else ch)
            cmd(f'sendkey {k}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
