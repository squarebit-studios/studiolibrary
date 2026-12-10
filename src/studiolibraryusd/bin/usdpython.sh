#!/bin/bash
# usdRig's Python, with Studio Library importable.
#
# Usage: usdpython.sh [python arguments...]
#
# Studio Library in Maya runs the USD conversion through this when Maya's
# own USD cannot write usdRig's splines (studiolibraryusd.export).
# usdRig is found at $USDRIG_ROOT, else beside this studiolibrary checkout.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
SRC="$(cd "$HERE/../.." && pwd)"
USDRIG_ROOT="${USDRIG_ROOT:-$(cd "$SRC/../.." && pwd)/usdRig}"
if [ ! -f "$USDRIG_ROOT/bin/_env.sh" ]; then
    echo "ERROR: usdRig not found at $USDRIG_ROOT; set USDRIG_ROOT." >&2
    exit 1
fi
# shellcheck disable=SC1091
source "$USDRIG_ROOT/bin/_env.sh"
export PYTHONPATH="$SRC${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" "$@"
