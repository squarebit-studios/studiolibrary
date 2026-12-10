#!/bin/bash
# usdview with usdRig and Studio Library.
#
# Usage: usdview.sh [stage.usda] [usdRig bin/usdview.sh arguments...]
#
# Wraps usdRig's bin/usdview.sh, adding the Studio Library plugin
# (RigExec > Animation Editors > Studio Library). usdRig is found at
# $USDRIG_ROOT, else beside this studiolibrary checkout.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
SRC="$(cd "$HERE/../.." && pwd)"
USDRIG_ROOT="${USDRIG_ROOT:-$(cd "$SRC/../.." && pwd)/usdRig}"
if [ ! -f "$USDRIG_ROOT/bin/usdview.sh" ]; then
    echo "ERROR: usdRig not found at $USDRIG_ROOT; set USDRIG_ROOT." >&2
    exit 1
fi
# usdRig's _env.sh keeps an inherited PYTHONPATH and PXR_PLUGINPATH_NAME.
export PYTHONPATH="$SRC:$HERE${PYTHONPATH:+:$PYTHONPATH}"
export PXR_PLUGINPATH_NAME="$HERE${PXR_PLUGINPATH_NAME:+:$PXR_PLUGINPATH_NAME}"
exec "$USDRIG_ROOT/bin/usdview.sh" "$@"
