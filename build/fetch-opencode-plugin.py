#!/usr/bin/env python3
"""fetch-opencode-plugin.py DEST — rebuild the OpenCode plugin library (what `npm ci` would make) without npm.

Reads opencode-plugin/package-lock.json (next to this script), downloads every package it lists from the npm
registry, checks each against the lock's sha512 integrity value, and unpacks it to DEST/node_modules. Packages
for other operating systems or CPUs are skipped. DEST also gets package.json and package-lock.json, which
`sysmedic-deploy` copies onto the drive along with node_modules. The library has no install scripts to run.

Downloads are cached in `DEST.cache/` (sibling of DEST) keyed on the lock's integrity value, so a re-fetch
after a failed build doesn't redownload ~60 MB of packages. The build is atomic: DEST is replaced only after
every package downloads, verifies and unpacks, so a failure never leaves a half-written library behind.
"""
import base64
import hashlib
import io
import json
import shutil
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent / "opencode-plugin"
RETRIES = 3


def wanted(meta):
    return ("linux" in meta.get("os", ["linux"])) and ("x64" in meta.get("cpu", ["x64"]))


def cache_file(cache, integrity):
    return cache / (hashlib.sha256(integrity.encode()).hexdigest()[:24] + ".tgz")


def download(url, timeout=120):
    """One fetch, with a few tries: the registry sometimes answers with a transient error."""
    for attempt in range(1, RETRIES + 1):
        try:
            return urllib.request.urlopen(url, timeout=timeout).read()
        except Exception as e:
            if attempt == RETRIES:
                print(f"  {url}: failed after {RETRIES} tries: {e}", file=sys.stderr)
                raise
            time.sleep(2 * attempt)


def check(data, integrity):
    algo, _, b64 = integrity.partition("-")
    if algo != "sha512":
        sys.exit(f"unexpected integrity type {algo}")
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != b64:
        sys.exit("download does not match the lock's integrity value")


def main():
    dest = Path(sys.argv[1]).resolve()
    lock = json.loads((HERE / "package-lock.json").read_text())
    cache = Path(str(dest) + ".cache")
    cache.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(dest) + ".tmp." + str(__import__("os").getpid()))
    if tmp.exists():
        shutil.rmtree(tmp)
    n = 0
    try:
        for key, meta in lock["packages"].items():
            if not key or not wanted(meta):
                continue
            integrity = meta["integrity"]
            cached = cache_file(cache, integrity)
            if cached.exists():
                data = cached.read_bytes()
                check(data, integrity)
            else:
                print(f"  {key}")
                data = download(meta["resolved"])
                check(data, integrity)
                cached.write_bytes(data)
            target = tmp / key
            with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                for m in tf.getmembers():
                    name = m.name.split("/", 1)[1] if "/" in m.name else ""
                    if not name:
                        continue
                    if m.issym() or m.islnk() or name.startswith("/") or ".." in Path(name).parts:
                        continue                      # packages here are plain files; anything else is not unpacked
                    if m.isdir():
                        (target / name).mkdir(parents=True, exist_ok=True)
                    elif m.isfile():
                        out = target / name
                        out.parent.mkdir(parents=True, exist_ok=True)
                        out.write_bytes(tf.extractfile(m).read())
                        out.chmod(0o755 if m.mode & 0o100 else 0o644)
            n += 1
        for f in ("package.json", "package-lock.json"):
            shutil.copy(HERE / f, tmp / f)
    except Exception:
        # A failure must not leave a half-built library; the cache is kept for the retry
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    # Only move the old library aside on success. If the swap fails, the old library is put back.
    backup = Path(str(dest) + ".old." + str(__import__("os").getpid()))
    if backup.exists():
        shutil.rmtree(backup)
    if dest.exists():
        dest.rename(backup)
    try:
        tmp.rename(dest)      # the library appears only whole: swap in what was just built
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        if backup.exists():
            backup.rename(dest)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    print(f"opencode plugin library: {n} packages in {dest}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"fetch-opencode-plugin.py: {e}", file=sys.stderr)
        raise SystemExit(1)
