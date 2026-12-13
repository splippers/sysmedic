#!/bin/bash
# ensure-age.sh COLLECTOR_DIR — make sure age.exe is in the collector folder before a drive is written.
# age.exe is git-ignored (a third-party binary; see tools/windows-collector/fetch-age.sh), so a fresh clone
# lacks it. This fetches the pinned, SHA-256-checked release once, and fails the build if that is impossible
# (offline, bad checksum) rather than writing a drive whose collector cannot run. ALLOW_NO_AGE=1 builds anyway.
set -euo pipefail
DIR=${1:?usage: ensure-age.sh COLLECTOR_DIR}
MARKER=$DIR/AGE-MISSING.txt
[ -s "$DIR/age.exe" ] && { rm -f "$MARKER"; exit 0; }
if [ -x "$DIR/fetch-age.sh" ] && "$DIR/fetch-age.sh" >&2 && [ -s "$DIR/age.exe" ]; then rm -f "$MARKER"; exit 0; fi
if [ "${ALLOW_NO_AGE:-0}" = 1 ]; then
    # Leave a visible marker on the drive: whoever collects evidence later can see the gap, rather than
    # discovering it when the Windows collector refuses to start.
    {
        echo "This drive was built without age.exe (ALLOW_NO_AGE=1)."
        echo "The Windows collector (collect.bat) will refuse to run until age.exe is added:"
        echo "  $DIR/fetch-age.sh   (on a machine with network access)"
        echo "Built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    } > "$MARKER"
    echo "warning: no age.exe in $DIR; the Windows collector on this drive will refuse to run (ALLOW_NO_AGE=1)" >&2
    echo "         recorded in $MARKER" >&2
    exit 0
fi
echo "ERROR: $DIR/age.exe is missing and could not be fetched (offline?). Run $DIR/fetch-age.sh with network access," >&2
echo "       or set ALLOW_NO_AGE=1 to build a drive without it." >&2
exit 1
