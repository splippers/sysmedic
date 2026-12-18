# Remote test sessions

A remote test session lets an engineer you trust **drive this laptop from another machine** for the length of one short visit: a web terminal for read-only tests, and (when the desktop is running) a live view of the desktop. It is for testing SysMedic on real hardware, not for routine support and not for customer data.

This is an opt-in feature of the source tree. SysMedic is distributed as **source only**: build it yourself with [BUILD-YOUR-OWN-STICK](BUILD-YOUR-OWN-STICK.md) or [BUILDING](BUILDING.md). No prebuilt SysMedic image is published. Whatever you share with an engineer is a short-lived session link, never a permanent account or an image of the customer's machine.

## What the engineer at the laptop does

1. Open the **full-screen Rescue Menu** (it is the first window on a graphical boot) and press **E**, or run:

   ```sh
   sysmedic-remote-test on --minutes 30
   ```

   The default is 30 minutes; the maximum is 240. The command prints the terminal link, its QR code, the desktop VNC address and the VNC password. The password is shown **on the laptop screen only**; it is never placed in the dashboard, the API or a QR code.

2. Give the link, the certificate fingerprint and (if needed) the VNC password to the engineer **through a private channel you choose**. Do not paste them into chat, tickets, screenshots or public logs. Confirm the fingerprint in the remote browser before typing anything.

3. The remote engineer gets:
   - an HTTPS terminal on port `8445` with a random path, running a restricted test shell;
   - a Wayland VNC view on port `5900` (user `sysmedic`) while the desktop is running.

4. When finished, stop it **at the laptop**: press **E** again and answer `y`, or run:

   ```sh
   sysmedic-remote-test off
   ```

   It also expires by itself at the time limit. `sysmedic-remote-test status` shows what is on and when it ends.

## What the remote side cannot do

- It cannot turn the session on, extend it, or stop it. `on` and `off` refuse to run when `SYSMEDIC_REMOTE` or `SYSMEDIC_AI` is set.
- Neither the cloud AI nor the offline AI can toggle it: `sysmedic-ask` refuses every form of `sysmedic-remote-test` except `status` and `url`.
- Read-only diagnostics (`sysmedic-tests`, `sysmedic-scan`, hardware information and the webcam window) run straight away. Anything that would change the machine waits for a keypress on **this laptop's own confirmation console** (`Ctrl+Alt+F12`, `sysmedic-confirm`). A stolen link can ask for a change; it cannot approve one.
- The VNC password is never sent to the phone dashboard. The dashboard's "Remote test session" card shows only state, time left, links, certificate fingerprint and VNC address.

## Webcam tests during a remote session

Run `sysmedic-media webcam --window --seconds 30` (menu 2 → `webcam`, or `Super+W`). The live picture and every result line appear together in a window on the laptop's primary desktop; the remote engineer sees the same result text in the terminal and the desktop in VNC. Nobody needs to switch to a hidden console or a second VT to watch the test.

## Safety notes

- Keep customer disks write-protected. If a repair needs writing, the engineer does it on console 2 (`Alt+F2`) with `sysmedic-unlock`, as everywhere else in SysMedic.
- Every command is audited in the visit's `audit.log`; the session start/stop and expiry are recorded too.
- Use this only on a network you control (the private hotspot, `sysmedic-hotspot`, is a good default). The TLS certificate is made for the visit and is valid for one day.
- If the link or password may have leaked, stop the session at the laptop immediately. A new session gets a new random path, certificate and password.
- Never type a password into chat. Share credentials only in the private channel you and the engineer agreed on.
