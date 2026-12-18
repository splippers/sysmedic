#!/usr/bin/env python3
"""media — camera, microphone, speakers, screen and video checks for CraicKen.com SysMedic.

  sysmedic-media                 menu
  sysmedic-media info            cameras, microphones, speakers, displays and video decode
  sysmedic-media webcam          live camera picture on the laptop's screen; q or Esc stops
  sysmedic-media microphone      record a few seconds, show the level, play it back
  sysmedic-media speakers        the Beethoven speaker programme (left, right, bass, treble, sweep)
  sysmedic-media screen          full-screen colour patterns (delegates to sysmedic-gfx)
  sysmedic-media video           hardware video decode (delegates to sysmedic-gfx)
  sysmedic-media all             the whole multimedia battery, about 4 minutes

The camera uses the standard V4L2 camera interface and draws the picture on the Linux framebuffer,
so it works on the plain rescue console without a desktop. It prefers MJPEG, then YUYV/NV12, and
records a snapshot only when --snapshot is given (the picture is otherwise not written to disk).
The microphone recording is temporary and is deleted after playback unless --save is given.
"""
from __future__ import annotations

import argparse
import array
import glob
import io
import math
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import tty
import wave
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/sysmedic")
try:
    from ui import UI
except ImportError:  # outside SysMedic, e.g. unit tests of the pure functions
    class UI:  # noqa: D401 - tiny fallback, same handful of methods the tests need
        def __init__(self, color=False, width=96):
            self.color, self.width = False, width

        def c(self, _key, text):
            return text

        def banner(self, title, subtitle=""):
            return f"CraicKen.com SysMedic  {title}" + (f"\n  {subtitle}" if subtitle else "")

        def section(self, title):
            return f"\n  {title}"

        def item(self, _sev, text, detail="", nxt=""):
            return "  " + text + ("\n     " + detail if detail else "") + ("\n     → " + nxt if nxt else "")

        def kv(self, key, value, width=14):
            return f"  {(key + ':').ljust(width)} {value}"

try:
    import session
except ImportError:  # unit tests and deploy-time imports
    session = None

try:
    from PIL import Image, ImageDraw, ImageFont, ImageStat
    HAVE_PIL = True
except ImportError:  # the drive needs python3-pil; keep the audio and info commands usable without it
    Image = ImageDraw = ImageFont = ImageStat = None
    HAVE_PIL = False


class MediaError(RuntimeError):
    """A multimedia test could not run; the message is shown to the engineer."""


def run(cmd, timeout=30):
    """Run a command and return (returncode, stdout, stderr); never raises for a missing tool."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)


def _tool(name):
    """Find a companion SysMedic tool on the drive or in the staging tree (for tests)."""
    found = shutil.which(name)
    if found:
        return found
    staged = Path(__file__).resolve().parents[2] / "bin" / name
    return str(staged) if staged.exists() else name


def _read_text(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def parse_virtual_size(text):
    """Parse the kernel framebuffer `virtual_size` field, normally `WIDTH,HEIGHT` (some drivers use x)."""
    m = re.fullmatch(r"\s*(\d+)\s*[,xX]\s*(\d+)\s*", str(text))
    if not m:
        raise ValueError(f"unexpected framebuffer virtual_size: {text!r}")
    return int(m.group(1)), int(m.group(2))


def session_dir():
    try:
        if session is not None:
            return session.session_dir()
    except Exception:  # noqa: BLE001
        pass
    d = Path("/run/sysmedic")
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d


def record(text):
    """Keep a line in the visit's hardware-test log so it appears in the job report."""
    try:
        with open(session_dir() / "hwtest.log", "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} [media] {text}\n")
        if session is not None:
            session.audit("media", text)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- cameras

def _has_video_capture(info):
    """True for a V4L2 node that can capture pictures, false for metadata/output nodes."""
    section = info.split("Device Caps", 1)[-1] if "Device Caps" in info else info
    return "Video Capture" in section and "Metadata Capture" not in section


def _parse_formats(text):
    out = []
    for line in text.splitlines():
        m = re.search(r"\[\d+\]:\s*'([^']+)'\s*\(([^)]*)\)", line)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def parse_v4l2_info(text):
    """The useful fields from `v4l2-ctl --info`."""
    def field(name):
        m = re.search(rf"{re.escape(name)}\s*:\s*(.+?)\s*$", text, re.M)
        return m.group(1) if m else ""
    return {"driver": field("Driver name"), "card": field("Card type"), "bus": field("Bus info")}


def list_cameras():
    """Every V4L2 capture node, with the name and pixel formats the driver reports."""
    if not shutil.which("v4l2-ctl"):
        return []
    paths = sorted(glob.glob("/dev/video*"), key=lambda p: int(re.sub(r"\D", "", p) or 0))
    cameras = []
    for dev in paths:
        rc, info, _err = run(["v4l2-ctl", "-d", dev, "--info"], timeout=8)
        if rc != 0 or not _has_video_capture(info):
            continue
        meta = parse_v4l2_info(info)
        _rc, fmt_text, _err = run(["v4l2-ctl", "-d", dev, "--list-formats"], timeout=8)
        meta.update({"device": dev, "formats": _parse_formats(fmt_text), "info": info})
        cameras.append(meta)
    return cameras


def parse_video_format(text):
    """Parse `v4l2-ctl --get-fmt-video` into the fields the frame reader needs."""
    def one(pattern, cast=str, default=None):
        m = re.search(pattern, text, re.M)
        return cast(m.group(1)) if m else default
    return {
        "width": one(r"Width/Height\s*:\s*(\d+)/\d+", int, 0),
        "height": one(r"Width/Height\s*:\s*\d+/(\d+)", int, 0),
        "fourcc": one(r"Pixel Format\s*:\s*'([^']+)'", str, ""),
        "stride": one(r"Bytes per Line\s*:\s*(\d+)", int, 0),
        "sizeimage": one(r"Size Image\s*:\s*(\d+)", int, 0),
    }


def _frame_sizes(device, fourcc):
    """The discrete sizes the camera advertises for a format, biggest first."""
    rc, out, _err = run(["v4l2-ctl", "-d", device, f"--list-framesizes={fourcc}"], timeout=8)
    if rc != 0:
        return []
    sizes = []
    for w, h in re.findall(r"Size:\s*Discrete\s+(\d+)x(\d+)", out):
        pair = (int(w), int(h))
        if pair not in sizes:
            sizes.append(pair)
    return sorted(sizes, reverse=True)


def configure_camera(device, width=0, height=0, fourcc=""):
    """Choose a usable pixel format and size, preferring MJPEG and a sensible preview size."""
    if not shutil.which("v4l2-ctl"):
        raise MediaError("v4l2-ctl is not installed on this drive (v4l-utils)")
    _rc, fmt_text, _err = run(["v4l2-ctl", "-d", device, "--list-formats"], timeout=8)
    supported = [f.upper() for f in _parse_formats(fmt_text)]
    preferred = [fourcc.upper()] if fourcc else ["MJPG", "YUYV", "NV12"]
    if fourcc:
        formats = preferred
    else:
        formats = [f for f in preferred if f in supported]
        formats += [f for f in ("YUYV", "UYVY", "YVYU", "VYUY", "NV12", "RGB3", "BGR3")
                    if f in supported and f not in formats]
        formats = formats or preferred
    preferred_sizes = [(1280, 720), (1024, 768), (960, 540), (800, 600), (640, 480), (320, 240)]
    errors = []
    for fmt in formats:
        if width and height:
            sizes = [(width, height)]
        else:
            sizes = list(preferred_sizes)
            sizes += [s for s in _frame_sizes(device, fmt) if s not in sizes]
            sizes = list(dict.fromkeys(sizes))
        for w, h in sizes:
            rc, _out, err = run(["v4l2-ctl", "-d", device,
                                 f"--set-fmt-video=width={int(w)},height={int(h)},pixelformat={fmt}"], timeout=12)
            if rc != 0:
                errors.append((fmt, w, h, err.strip().splitlines()[-1] if err.strip() else "rejected"))
                continue
            _rc, text, _err = run(["v4l2-ctl", "-d", device, "--get-fmt-video"], timeout=8)
            spec = parse_video_format(text)
            if spec["width"] and spec["height"] and spec["fourcc"].upper() == fmt:
                run(["v4l2-ctl", "-d", device, "--set-parm=30"], timeout=8)
                spec["device"] = device
                spec["requested"] = (w, h)
                return spec
            errors.append((fmt, w, h, "driver returned another format"))
    detail = "; ".join(f"{f} {w}x{h}: {why}" for f, w, h, why in errors[:4])
    raise MediaError(f"no usable camera format on {device}" + (f" ({detail})" if detail else ""))


class FrameSplitter:
    """Turn the byte stream from `v4l2-ctl --stream-to=-` into frames.

    MJPEG frames are delimited by JPEG SOI/EOI markers; uncompressed frames have a fixed size.
    """

    def __init__(self, fourcc, width, height, stride=0, sizeimage=0):
        self.fourcc = fourcc.upper()
        self.jpeg = self.fourcc in ("MJPG", "JPEG")
        self.width, self.height = width, height
        if sizeimage:
            self.frame_size = sizeimage
        elif self.fourcc in ("YUYV", "YVYU", "UYVY", "VYUY"):
            self.frame_size = (stride or width * 2) * height
        elif self.fourcc == "NV12":
            self.frame_size = (stride or width) * height * 3 // 2
        else:
            self.frame_size = (stride or width * 3) * height
        self.buf = bytearray()

    def feed(self, data):
        self.buf.extend(data)
        if self.jpeg:
            while True:
                start = self.buf.find(b"\xff\xd8")
                if start < 0:
                    # Keep one byte in case the next chunk starts with 0xff.
                    if len(self.buf) > 1:
                        del self.buf[:-1]
                    return
                end = self.buf.find(b"\xff\xd9", start + 2)
                if end < 0:
                    if start:
                        del self.buf[:start]
                    return
                frame = bytes(self.buf[start:end + 2])
                del self.buf[:end + 2]
                yield frame
        else:
            if self.frame_size <= 0:
                return
            while len(self.buf) >= self.frame_size:
                frame = bytes(self.buf[:self.frame_size])
                del self.buf[:self.frame_size]
                yield frame


class CameraStream:
    """A live V4L2 stream from `v4l2-ctl`, with clean shutdown and captured diagnostics."""

    def __init__(self, spec):
        self.spec = spec
        self.proc = None
        self.err = None
        self.stderr_text = ""

    def __enter__(self):
        cmd = ["v4l2-ctl", "-d", self.spec["device"],
               f"--set-fmt-video=width={self.spec['width']},height={self.spec['height']},pixelformat={self.spec['fourcc']}",
               "--stream-mmap", "--stream-count=1000000", "--stream-to=-"]
        self.err = tempfile.TemporaryFile(mode="w+b")
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=self.err, stdin=subprocess.DEVNULL, bufsize=0)
        except OSError as e:
            self.err.close()
            self.err = None
            raise MediaError(f"cannot start the camera: {e}") from e
        return self

    def frames(self, deadline=None):
        if not self.proc or not self.proc.stdout:
            return
        splitter = FrameSplitter(self.spec["fourcc"], self.spec["width"], self.spec["height"],
                                 self.spec.get("stride", 0), self.spec.get("sizeimage", 0))
        fd = self.proc.stdout.fileno()
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                return
            if self.proc.poll() is not None:
                # Drain what the driver managed to send before it exited.
                rest = os.read(fd, 1 << 20) if select.select([fd], [], [], 0)[0] else b""
                for frame in splitter.feed(rest):
                    yield frame
                return
            ready, _, _ = select.select([fd], [], [], 0.2)
            if not ready:
                continue
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                return
            for frame in splitter.feed(chunk):
                yield frame

    def close(self):
        if self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=2)
            except OSError:
                pass
            try:
                if self.proc.stdout:
                    self.proc.stdout.close()
            except OSError:
                pass
            self.proc = None
        if self.err is not None:
            try:
                self.err.seek(0)
                self.stderr_text = self.err.read().decode(errors="replace").strip()
            except OSError:
                pass
            try:
                self.err.close()
            except OSError:
                pass
            self.err = None

    def __exit__(self, *_exc):
        self.close()


# --------------------------------------------------------------------------- frames and screen

def _row_data(data, width, height, stride, bytes_per_pixel):
    """Remove framebuffer padding between rows (width and stride in pixels)."""
    row = width * bytes_per_pixel
    stride = stride or row
    if stride == row:
        return bytes(data[:row * height])
    return b"".join(bytes(data[y * stride:y * stride + row]) for y in range(height))


def _yuv422_image(data, width, height, stride, order):
    """YUYV/UYVY/YVYU/VYUY to RGB using Pillow's C decoders (no per-pixel Python loop)."""
    if width < 2 or height < 1:
        raise MediaError("camera returned an invalid frame size")
    raw = _row_data(data, width, height, stride, 2)
    y_off = {"YUYV": 0, "YVYU": 0, "UYVY": 1, "VYUY": 1}[order]
    u_off = {"YUYV": 1, "YVYU": 3, "UYVY": 0, "VYUY": 2}[order]
    v_off = {"YUYV": 3, "YVYU": 1, "UYVY": 2, "VYUY": 0}[order]
    y_bytes = raw[y_off::2]
    u_bytes = raw[u_off::4]
    v_bytes = raw[v_off::4]
    if len(y_bytes) < width * height or len(u_bytes) < (width // 2) * height:
        raise MediaError("short YUV frame from the camera")
    y = Image.frombytes("L", (width, height), y_bytes[:width * height])
    size = (width // 2, height)
    u = Image.frombytes("L", size, u_bytes[:(width // 2) * height]).resize((width, height), Image.Resampling.BILINEAR)
    v = Image.frombytes("L", size, v_bytes[:(width // 2) * height]).resize((width, height), Image.Resampling.BILINEAR)
    return Image.merge("YCbCr", (y, u, v)).convert("RGB")


def _nv12_image(data, width, height, stride):
    if width < 2 or height < 2:
        raise MediaError("camera returned an invalid NV12 frame size")
    stride = stride or width
    y = _row_data(data, width, height, stride, 1)
    uv = _row_data(data[stride * height:], width, height // 2, stride, 1)
    if len(y) < width * height or len(uv) < width * (height // 2):
        raise MediaError("short NV12 frame from the camera")
    yy = Image.frombytes("L", (width, height), y[:width * height])
    size = (width // 2, height // 2)
    u = Image.frombytes("L", size, uv[0::2][:size[0] * size[1]]).resize((width, height), Image.Resampling.BILINEAR)
    v = Image.frombytes("L", size, uv[1::2][:size[0] * size[1]]).resize((width, height), Image.Resampling.BILINEAR)
    return Image.merge("YCbCr", (yy, u, v)).convert("RGB")


def frame_image(data, spec):
    """Decode one frame from the camera into an RGB Pillow image."""
    if not HAVE_PIL:
        raise MediaError("python3-pil (Pillow) is not installed on this drive, so camera pictures cannot be decoded")
    fmt = spec["fourcc"].upper()
    w, h, stride = spec["width"], spec["height"], spec.get("stride", 0)
    if fmt in ("MJPG", "JPEG"):
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
            return im.convert("RGB")
        except Exception as e:  # noqa: BLE001 - Pillow raises several exception classes
            raise MediaError(f"cannot decode the camera's MJPEG frame: {e}") from e
    if fmt in ("YUYV", "YVYU", "UYVY", "VYUY"):
        return _yuv422_image(data, w, h, stride, fmt)
    if fmt == "NV12":
        return _nv12_image(data, w, h, stride)
    if fmt in ("RGB3", "RGB24"):
        return Image.frombytes("RGB", (w, h), bytes(data), "raw", "RGB", stride or w * 3, 1)
    if fmt in ("BGR3", "BGR24"):
        return Image.frombytes("RGB", (w, h), bytes(data), "raw", "BGR", stride or w * 3, 1)
    raise MediaError(f"the camera uses {fmt}, which this preview cannot decode; try --format MJPG or --format YUYV")


def _font():
    try:
        return ImageFont.load_default(size=18)
    except TypeError:
        return ImageFont.load_default()


def compose_preview(image, width, height, label=""):
    """Fit a camera frame onto a framebuffer-sized RGB canvas, with a small status line."""
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    iw, ih = image.size
    scale = min(width / iw, height / ih)
    nw, nh = max(1, round(iw * scale)), max(1, round(ih * scale))
    shown = image if (nw, nh) == (iw, ih) else image.resize((nw, nh), Image.Resampling.BILINEAR)
    canvas.paste(shown, ((width - nw) // 2, (height - nh) // 2))
    if label:
        draw = ImageDraw.Draw(canvas)
        font = _font()
        box = draw.textbbox((0, 0), label, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        x, y = 8, max(4, (height - nh) // 2 - th - 14)
        if y < 4:
            y = height - th - 12
        draw.rectangle((x - 4, y - 3, x + tw + 5, y + th + 4), fill=(0, 0, 0))
        draw.text((x, y), label, font=font, fill=(255, 255, 255))
    return canvas


class Framebuffer:
    """The Linux console framebuffer; enough of it to show a live camera picture."""

    def __init__(self, path="/dev/fb0"):
        self.path = path
        self.width = self.height = self.bpp = self.stride = 0
        base = f"/sys/class/graphics/{Path(path).name}"
        try:
            self.width, self.height = parse_virtual_size(_read_text(f"{base}/virtual_size"))
            self.bpp = int(_read_text(f"{base}/bits_per_pixel", "0"))
            self.stride = int(_read_text(f"{base}/stride", "0"))
        except (ValueError, OSError):
            pass
        if not (self.width and self.height and self.bpp):
            raise MediaError(f"no usable framebuffer at {path} (the console may be on a DRM device without fbdev)")
        if self.bpp not in (24, 32):
            raise MediaError(f"{path} uses {self.bpp}-bit colour; the preview needs 24 or 32 bits")
        self.stride = self.stride or self.width * self.bpp // 8
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        except OSError as e:
            raise MediaError(f"cannot open {path}: {e}") from e

    @classmethod
    def open_default(cls):
        last = None
        for path in sorted(glob.glob("/dev/fb*")):
            try:
                return cls(path)
            except MediaError as e:
                last = e
        raise last or MediaError("no framebuffer (/dev/fb0) on this machine")

    def show(self, image):
        rawmode = "BGRX" if self.bpp == 32 else "BGR"
        bpp = self.bpp // 8
        raw = image.tobytes("raw", rawmode)
        row = self.width * bpp
        if self.stride > row:
            pad = b"\0" * (self.stride - row)
            raw = b"".join(raw[y * row:(y + 1) * row] + pad for y in range(self.height))
        elif self.stride and self.stride < row:
            crate = self.stride
            raw = b"".join(raw[y * row:y * row + crate] for y in range(self.height))
        try:
            os.pwrite(self.fd, raw, 0)
        except OSError as e:
            raise MediaError(f"cannot write to {self.path}: {e}") from e

    def clear(self):
        try:
            self.show(Image.new("RGB", (self.width, self.height), (0, 0, 0)))
        except (MediaError, AttributeError):
            pass

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


def _restore_console():
    """Clear the picture and put the cursor back at the top of the console."""
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


class KeyStop:
    """A non-blocking q/Esc reader for the live preview.

    `sysmedic-tests` starts tests in a new session with no controlling terminal, so /dev/tty is
    unavailable there; the test then simply runs for its time limit. On the console, the keys work.
    """

    def __init__(self):
        self.fd = None
        self.saved = None
        self.owned = False
        try:
            self.fd = os.open("/dev/tty", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            self.owned = True
        except OSError:
            if sys.stdin.isatty():
                self.fd = sys.stdin.fileno()
        if self.fd is not None:
            try:
                self.saved = termios.tcgetattr(self.fd)
                tty.setcbreak(self.fd)
            except (OSError, termios.error):
                self.saved = None

    def stop(self):
        if self.fd is None:
            return False
        try:
            data = os.read(self.fd, 64)
        except (BlockingIOError, OSError):
            return False
        return any(ch in b"qQ\x1b\r\n " for ch in data)

    def close(self):
        if self.fd is not None and self.saved is not None:
            try:
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)
            except (OSError, termios.error):
                pass
        if self.owned and self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
        self.fd = self.saved = None
        self.owned = False


# --------------------------------------------------------------------------- webcam command

def _pick_camera(device):
    cams = list_cameras()
    if device:
        dev = device if device.startswith("/dev/") else f"/dev/video{device}"
        found = next((c for c in cams if c["device"] == dev), None)
        if not found and Path(dev).exists():
            return {"device": dev, "card": dev, "formats": []}
        if not found:
            raise MediaError(f"no capture camera at {dev} (sysmedic-media webcam --list)")
        return found
    if not cams:
        raise MediaError("no V4L2 camera found: check the privacy shutter, `lsusb` and `dmesg | grep -i uvc`")
    return cams[0]


def cmd_webcam(args, out=None, renderer=None, stop_check=None):
    """Run the webcam test.

    `out` receives every line (the desktop window mirrors it); `renderer` receives decoded frames
    instead of writing them to the console framebuffer; `stop_check` lets a window's Close button
    stop the capture early. The CLI path is unchanged when none is given.
    """
    out = out or print
    ui = UI()
    try:
        cams = list_cameras()
        if args.list:
            out(ui.banner("Cameras", "V4L2 capture devices on this machine"))
            if not cams:
                out(ui.item("warning", "No V4L2 capture camera found.",
                              "Check the privacy shutter/switch, then `lsusb` and `dmesg | grep -i uvc`."))
                return 1
            for c in cams:
                out(ui.item("info", f"{c['device']}  {c['card']}",
                              f"{c['driver']} · {c['bus']} · {', '.join(c['formats']) or 'formats not listed'}"))
            return 0
        cam = _pick_camera(args.device)
        spec = configure_camera(cam["device"], args.width, args.height, args.format)
        if not HAVE_PIL:
            raise MediaError("python3-pil (Pillow) is needed to decode the camera picture")
        preview_requested = not getattr(args, "no_preview", False)
        preview = preview_requested
        fb = None
        if preview and renderer is None:
            try:
                fb = Framebuffer.open_default()
            except MediaError as e:
                out(ui.item("warning", "Cannot show the picture on this console.", str(e)))
                out("  The camera will still be captured; use --no-preview on a headless machine.")
                preview = False
        if renderer is not None:
            preview = True                      # the GTK window is this test's screen
        out(ui.banner("Webcam", f"{cam['card']} · {cam['device']} · {spec['fourcc']} {spec['width']}x{spec['height']}"))
        if preview and renderer is not None:
            out(f"  Live picture in the SysMedic window; q/Esc or Close stops it. {args.seconds:g} s maximum.")
        elif preview and fb:
            out(f"  Live picture on the laptop's screen; q or Esc stops it. {args.seconds:g} s maximum.")
        else:
            out(f"  Capturing {args.seconds:g} s (no on-screen preview).")
        seconds = max(1.0, min(float(args.seconds), 300.0))
        started = time.monotonic()
        deadline = started + seconds
        frames = 0
        decode_errors = 0
        dark_frames = 0
        total_brightness = 0.0
        min_brightness, max_brightness = 255, 0
        snapshot = None
        last_render = 0.0
        snapshot_path = None
        if args.snapshot is not None:
            snapshot_path = args.snapshot or str(session_dir() / f"webcam-{time.strftime('%Y%m%d-%H%M%S')}.jpg")
        keys = KeyStop() if preview and renderer is None else None
        stopped_by_key = False
        stream = CameraStream(spec)
        try:
            with stream:
                for data in stream.frames(deadline):
                    now = time.monotonic()
                    if now >= deadline:
                        break
                    if (keys is not None and keys.stop()) or (stop_check is not None and stop_check()):
                        stopped_by_key = True
                        break
                    try:
                        image = frame_image(data, spec)
                    except MediaError as e:
                        decode_errors += 1
                        if decode_errors == 1:
                            out(f"  {e}")
                        continue
                    frames += 1
                    # Brightness on a thumbnail is cheap and catches a covered lens or black frames.
                    try:
                        small = image.convert("L").resize((64, 48), Image.Resampling.BILINEAR)
                        mean = ImageStat.Stat(small).mean[0]
                        lo, hi = ImageStat.Stat(small).extrema[0]
                    except Exception:  # noqa: BLE001 - stats must never stop the test
                        mean, lo, hi = 0, 0, 0
                    total_brightness += mean
                    min_brightness, max_brightness = min(min_brightness, lo), max(max_brightness, hi)
                    if mean < 3 and hi < 10:
                        dark_frames += 1
                    if snapshot is None and snapshot_path:
                        snapshot = image.copy()
                    if preview and now - last_render >= 1.0 / max(1.0, args.preview_fps):
                        label = f"CraicKen.com SysMedic · Live webcam · {spec['width']}x{spec['height']} · {frames} frames"
                        if renderer is not None:
                            renderer.show(image, label)
                        elif fb:
                            fb.show(compose_preview(image, fb.width, fb.height, label + " · q to stop"))
                        last_render = now
        finally:
            stream.close()
            if keys is not None:
                keys.close()
            if renderer is not None:
                renderer.clear()
            elif fb:
                fb.clear()
                fb.close()
                _restore_console()
        elapsed = max(0.001, time.monotonic() - started)
        fps = frames / elapsed if frames else 0.0
        if stopped_by_key:
            out("  Stopped at the keyboard.")
        if frames == 0:
            out(ui.item("fail", "The camera produced no pictures.",
                          (stream.stderr_text.splitlines()[-1] if stream.stderr_text else "v4l2-ctl returned no frames.")))
            record(f"webcam {cam['device']}: no frames")
            return 1
        avg = total_brightness / frames
        out(ui.item("ok" if dark_frames < frames else "warning",
                      f"{frames} frames in {elapsed:.1f} s ({fps:.1f} fps) · average brightness {avg:.0f}/255"))
        if decode_errors:
            out(ui.item("warning", f"{decode_errors} frame(s) could not be decoded."))
        if dark_frames >= frames:
            out(ui.item("warning", "Every frame was black.",
                          "A privacy shutter, a lens cover or a camera driver problem can do this."))
        elif dark_frames > frames * 0.9:
            out(ui.item("warning", f"{dark_frames} of {frames} frames were nearly black."))
        if snapshot_path and snapshot is not None:
            try:
                Path(snapshot_path).parent.mkdir(parents=True, exist_ok=True)
                snapshot.save(snapshot_path, "JPEG", quality=92)
                out(f"  Snapshot: {snapshot_path}")
            except OSError as e:
                out(ui.item("warning", f"Could not save the snapshot: {e}"))
        record(f"webcam {cam['device']} {spec['fourcc']} {spec['width']}x{spec['height']}: "
               f"{frames} frames, {fps:.1f} fps, average brightness {avg:.0f}/255, {dark_frames} dark")
        if not preview:
            if preview_requested:
                out(ui.item("fail", "The camera was captured, but the live picture could not be shown on this console."))
                return 2
            return 0
        if dark_frames >= frames:
            return 2
        return 0
    except MediaError as e:
        out(ui.item("fail", str(e)))
        record(f"webcam failed: {e}")
        return 1


# --------------------------------------------------------------------------- microphone

def _audio_devices(kind):
    tool = "aplay" if kind == "speaker" else "arecord"
    rc, out, _err = run([tool, "-l"], timeout=10)
    return out.strip() if rc == 0 else ""


def audio_stats(raw):
    """Peak, RMS, dBFS and clipping from signed 16-bit little-endian mono samples."""
    usable = len(raw) - (len(raw) % 2)
    samples = array.array("h")
    samples.frombytes(raw[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return {"samples": 0, "peak": 0, "rms": 0.0, "peak_db": -999.0, "rms_db": -999.0, "clipping": 0.0}
    peak = max(abs(min(samples)), abs(max(samples)))
    rms = math.sqrt(sum(x * x for x in samples) / len(samples))
    clipped = sum(1 for x in samples if abs(x) >= 32000) / len(samples)
    return {"samples": len(samples), "peak": peak, "rms": rms,
            "peak_db": 20 * math.log10(peak / 32768) if peak else -999.0,
            "rms_db": 20 * math.log10(rms / 32768) if rms else -999.0,
            "clipping": clipped}


def cmd_microphone(args):
    ui = UI()
    if args.list:
        print(ui.banner("Microphones", "ALSA capture devices"))
        print(_audio_devices("microphone") or "  No capture device found.")
        return 0
    seconds = max(1.0, min(float(args.seconds), 120.0))
    if not shutil.which("arecord"):
        print(ui.item("fail", "arecord is not installed on this drive (alsa-utils)."))
        record("microphone: arecord missing")
        return 1
    devices = _audio_devices("microphone")
    print(ui.banner("Microphone", f"Recording {seconds:g} s; speak normally towards the laptop"))
    print("  " + (devices.replace("\n", "\n  ") if devices else "No ALSA capture device found."))
    if not devices and not args.device:
        print(ui.item("fail", "No microphone was found.",
                      "Check the privacy switch, then `arecord -l` and the input in alsamixer."))
        record("microphone: no capture device")
        return 1
    cmd = ["arecord", "-q", "-d", str(int(math.ceil(seconds))), "-f", "S16_LE", "-r", "48000", "-c", "1", "-t", "raw"]
    if args.device:
        cmd[1:1] = ["-D", args.device]
    raw = bytearray()
    meter = sys.stdout.isatty()
    last_meter = 0.0
    proc = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, bufsize=0)
        start = time.monotonic()
        while True:
            chunk = proc.stdout.read(4096) if proc.stdout else b""
            if not chunk:
                break
            raw.extend(chunk)
            now = time.monotonic()
            if meter and now - last_meter >= 0.2:
                # A short window is enough for a responsive level meter.
                st = audio_stats(bytes(raw[-8192:]))
                pct = min(100, int(100 * st["peak"] / 32768))
                bar = "#" * (pct // 5) + "." * (20 - pct // 5)
                sys.stdout.write(f"\r  level [{bar}] {pct:3d}%")
                sys.stdout.flush()
                last_meter = now
            if now - start > seconds + 5:
                break
        _out, err = proc.communicate(timeout=5)
        if meter:
            print()
        if proc.returncode not in (0, None):
            print(ui.item("fail", "arecord could not record.", err.decode(errors="replace").strip() or f"exit {proc.returncode}"))
            record("microphone: arecord failed")
            return 1
    except (OSError, subprocess.TimeoutExpired) as e:
        if proc and proc.poll() is None:
            proc.kill()
        print(ui.item("fail", f"Microphone test could not run: {e}"))
        record(f"microphone failed: {e}")
        return 1
    finally:
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
    st = audio_stats(bytes(raw))
    if not st["samples"]:
        print(ui.item("fail", "No audio was recorded."))
        record("microphone: no samples")
        return 1
    print(ui.item("info", f"Recorded {st['samples'] / 48000:.1f} s · peak {st['peak_db']:.1f} dBFS · RMS {st['rms_db']:.1f} dBFS"))
    wav = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav = f.name
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(bytes(raw[:len(raw) - len(raw) % 2]))
        if not args.no_play:
            print("  Playing the recording back…")
            rc, _out, err = run(["aplay", "-q", wav], timeout=max(20, int(seconds) + 20))
            if rc != 0:
                print(ui.item("warning", "The recording played, but aplay could not use the speakers.",
                              err.strip() or "no sound output device"))
        if args.save:
            Path(args.save).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(wav, args.save)
            print(f"  Saved: {args.save}")
    except (OSError, wave.Error) as e:
        print(ui.item("warning", f"Could not play/save the recording: {e}"))
    finally:
        if wav:
            try:
                os.unlink(wav)
            except OSError:
                pass
    if st["peak"] < 328:  # about -40 dBFS: essentially silence
        print(ui.item("fail", "The microphone recorded silence.",
                      "Check it is not muted, the privacy switch, and the input in alsamixer."))
        record(f"microphone: silent (peak {st['peak_db']:.1f} dBFS)")
        return 1
    if st["clipping"] > 0.01:
        print(ui.item("warning", f"{st['clipping'] * 100:.0f}% of samples are clipped.",
                      "Too loud, or the input gain is too high; try speaking further away or lower the boost."))
    print(ui.item("ok", "The microphone recorded sound."))
    record(f"microphone: peak {st['peak_db']:.1f} dBFS, RMS {st['rms_db']:.1f} dBFS, clipping {st['clipping'] * 100:.1f}%")
    return 0


# --------------------------------------------------------------------------- speakers and graphics

def cmd_speakers(args):
    cmd = [_tool("sysmedic-hwtest"), "audio-music"]
    if args.track:
        cmd += ["--track", args.track]
    if args.volume is not None:
        cmd += ["--volume", str(args.volume)]
    if args.all or not sys.stdin.isatty():
        cmd.append("--all")
    try:
        return subprocess.call(cmd)
    except OSError as e:
        print(UI().item("fail", f"speaker test could not run: {e}"))
        return 1


def _delegate(tool, *args):
    path = _tool(tool)
    try:
        return subprocess.call([path, *args])
    except OSError as e:
        print(UI().item("fail", f"{tool} could not run: {e}"))
        return 1


def cmd_info(args):
    ui = UI()
    print(ui.banner("Multimedia", "Cameras, microphones, speakers, displays and video decoding"))
    print(ui.section("Cameras"))
    cams = list_cameras()
    if not cams:
        print(ui.item("warning", "No V4L2 capture camera found.",
                      "Check the privacy shutter/switch, then `lsusb` and `dmesg | grep -i uvc`."))
    for c in cams:
        print(ui.item("info", f"{c['device']}  {c['card']}",
                      f"{c['driver']} · {c['bus']} · {', '.join(c['formats']) or 'formats not listed'}"))
    print(ui.section("Audio"))
    for label, kind in (("Speakers / outputs", "speaker"), ("Microphones / inputs", "microphone")):
        text = _audio_devices(kind)
        print(f"  {ui.c('bold', label)}")
        print("  " + (text.replace("\n", "\n  ") if text else "  none found"))
    print(ui.section("Displays and video"))
    _delegate("sysmedic-gfx", "info")
    return 0


def cmd_screen(_args):
    return _delegate("sysmedic-gfx", "display")


def cmd_video(_args):
    return _delegate("sysmedic-gfx", "video")


def cmd_all(args):
    """The whole battery, in an order that leaves the time-consuming screen test last."""
    ui = UI()
    print(ui.banner("Multimedia check", "Camera, microphone, speakers, video decode, then screen patterns"))
    codes = []
    print(ui.section("1/6  Device information"))
    codes.append(cmd_info(argparse.Namespace()))
    print(ui.section("2/6  Camera"))
    cam_args = argparse.Namespace(device="", seconds=args.seconds, width=0, height=0, format="", list=False,
                                  no_preview=False, snapshot=None, preview_fps=15)
    codes.append(cmd_webcam(cam_args))
    print(ui.section("3/6  Microphone"))
    mic_args = argparse.Namespace(seconds=5, device="", no_play=False, save=None, list=False)
    codes.append(cmd_microphone(mic_args))
    print(ui.section("4/6  Speakers"))
    codes.append(cmd_speakers(argparse.Namespace(track="", volume=None, all=True)))
    print(ui.section("5/6  Video decode"))
    codes.append(cmd_video(argparse.Namespace()))
    print(ui.section("6/6  Screen patterns"))
    codes.append(cmd_screen(argparse.Namespace()))
    bad = [c for c in codes if c]
    print()
    if bad:
        print(ui.item("warning", f"{len(bad)} part(s) need attention; see the messages above."))
    else:
        print(ui.item("ok", "All multimedia checks completed."))
    return 0 if not bad else 1


# --------------------------------------------------------------------------- menu

def menu():
    ui = UI()
    while True:
        print(ui.banner("Multimedia tests", "Camera, microphone, speakers, screen and video decoding"))
        print("   1  Camera: live picture on the laptop's screen (30 s)")
        print("   2  Microphone: record 5 s and play it back")
        print("   3  Speakers: left, right, bass, treble, sweep")
        print("   4  Screen: colours, gradients, sharpness, edges")
        print("   5  Video: hardware decode formats")
        print("   6  Device information")
        print("   a  All of the above (about 4 minutes)")
        print("   0  Back")
        try:
            c = input("  Choose: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if c in ("0", "", "q"):
            return
        if c == "1":
            cmd_webcam(argparse.Namespace(device="", seconds=30, width=0, height=0, format="", list=False,
                                          no_preview=False, snapshot=None, preview_fps=15))
        elif c == "2":
            cmd_microphone(argparse.Namespace(seconds=5, device="", no_play=False, save=None, list=False))
        elif c == "3":
            cmd_speakers(argparse.Namespace(track="", volume=None, all=False))
        elif c == "4":
            cmd_screen(argparse.Namespace())
        elif c == "5":
            cmd_video(argparse.Namespace())
        elif c == "6":
            cmd_info(argparse.Namespace())
        elif c == "a":
            cmd_all(argparse.Namespace(seconds=15))
        else:
            continue
        try:
            input("\n  Press Enter to go back…")
        except (EOFError, KeyboardInterrupt):
            print()
            return


# --------------------------------------------------------------------------- command line

def build_parser(cmd):
    p = argparse.ArgumentParser(prog=f"sysmedic-media {cmd}", description=__doc__.splitlines()[0])
    if cmd == "webcam":
        p.add_argument("--device", default="", help="camera device (default: the first capture camera)")
        p.add_argument("--seconds", type=float, default=30, help="how long to stream (default 30)")
        p.add_argument("--width", type=int, default=0)
        p.add_argument("--height", type=int, default=0)
        p.add_argument("--format", default="", help="MJPG, YUYV, NV12 (default: try them in order)")
        p.add_argument("--list", action="store_true", help="list cameras and stop")
        p.add_argument("--no-preview", action="store_true", help="capture without drawing on the console")
        p.add_argument("--snapshot", nargs="?", const="", default=None, metavar="PATH",
                       help="save one JPEG (default: in this visit's session folder); off unless given")
        p.add_argument("--preview-fps", type=float, default=15, help="screen refresh rate (default 15)")
        p.add_argument("--window", action="store_true", help="show the picture and all output in a desktop window")
    elif cmd == "microphone":
        p.add_argument("--seconds", type=float, default=5, help="recording length (default 5)")
        p.add_argument("--device", default="", help="ALSA capture device (default: the system default)")
        p.add_argument("--no-play", action="store_true", help="do not play the recording back")
        p.add_argument("--save", default="", help="keep the WAV here (default: delete it after playback)")
        p.add_argument("--list", action="store_true", help="list capture devices and stop")
    elif cmd == "speakers":
        p.add_argument("--track", default="", help="comma-separated: ode,moonlight,elise,fifth,sweep")
        p.add_argument("--volume", type=int, default=None, help="volume percentage (default 80)")
        p.add_argument("--all", action="store_true", help="play the whole programme without questions")
    elif cmd == "all":
        p.add_argument("--seconds", type=float, default=15, help="webcam time in the battery (default 15)")
    return p


def main(args=None):
    args = list(sys.argv[1:] if args is None else args)
    if not args or args[0] in ("menu",):
        return menu()
    if args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = args[0], args[1:]
    if cmd not in ("info", "webcam", "microphone", "speakers", "screen", "video", "all", "menu"):
        print(f"sysmedic-media: no such command '{cmd}'.\n{__doc__}", file=sys.stderr)
        return 2
    if cmd == "menu":
        return menu()
    if cmd == "webcam" and "--window" in rest:
        helper = _tool("sysmedic-webcam-window")
        if not os.path.exists(helper):
            print("sysmedic-media: sysmedic-webcam-window is missing; rebuild the drive with sysmedic-deploy.", file=sys.stderr)
            return 2
        return subprocess.call([helper] + rest)
    parser = build_parser(cmd)
    ns = parser.parse_args(rest)
    return {"info": cmd_info, "webcam": cmd_webcam, "microphone": cmd_microphone, "speakers": cmd_speakers,
            "screen": cmd_screen, "video": cmd_video, "all": cmd_all}[cmd](ns)


if __name__ == "__main__":
    sys.exit(main())
