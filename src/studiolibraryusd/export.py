# Copyright 2026 by Squarebit Studios. All Rights Reserved.
#
# This library is free software: you can redistribute it and/or modify it
# under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. This library is distributed in the
# hope that it will be useful, but WITHOUT ANY WARRANTY; without even the
# implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the GNU Lesser General Public License for more details.
# You should have received a copy of the GNU Lesser General Public
# License along with this library. If not, see <http://www.gnu.org/licenses/>.
"""
Export a pose or animation saved in another application as a USD item
for a usdRig rig.

Any application that can write a Studio Library .pose or .anim folder
(Maya today) hands it to `convertItem`, which writes the USD Pose or
USD Animation next to it. The conversion needs USD with splines and
tangent algorithms (USD 25.11 or later, e.g. Maya 2027's). When the
running application's USD is older, or has none, the conversion runs in
usdRig's Python instead, through bin/usdpython.bat (or .sh).

This module imports nothing from pxr at load time, so it is safe to
import anywhere.

Environment (each wins over its Preferences setting, see
usdpreferences.py):
    STUDIO_LIBRARY_USD_TARGET     the rig stage to map controls onto
                                  (default: usdRig's biped)
    STUDIO_LIBRARY_USD_PYTHON     a python, or a launcher like
                                  bin/usdpython.bat, that can import pxr
                                  with splines
    STUDIO_LIBRARY_USD_INPROCESS  0 to always use that python
    USDRIG_ROOT                   the usdRig checkout (default: beside
                                  this studiolibrary checkout)
"""

import json
import logging
import os
import subprocess
import sys


logger = logging.getLogger(__name__)

TARGET_ENV = "STUDIO_LIBRARY_USD_TARGET"
PYTHON_ENV = "STUDIO_LIBRARY_USD_PYTHON"
INPROCESS_ENV = "STUDIO_LIBRARY_USD_INPROCESS"

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)

DEFAULT_TARGET = os.path.join("examples", "biped", "Biped_stack.usda")


class ExportError(Exception):
    pass


def _preference(key):
    """A USD preference from Studio Library's Preferences, or None."""
    try:
        from studiolibrary import preferences
        from . import usdpreferences  # noqa: F401  registers the keys
        return preferences.value(key)
    except Exception:
        return None


def usdrigRoot():
    """The usdRig checkout: $USDRIG_ROOT, else beside this checkout."""
    root = os.environ.get("USDRIG_ROOT")
    if root:
        return root
    return os.path.normpath(os.path.join(_SRC, "..", "..", "usdRig"))


def defaultTarget():
    """The rig stage exports map onto, or "" when none is found."""
    target = os.environ.get(TARGET_ENV) or _preference("usd/targetRig")
    if target:
        return target
    path = os.path.join(usdrigRoot(), DEFAULT_TARGET)
    return path if os.path.exists(path) else ""


def canConvertInProcess():
    """
    True when this application's USD can write the splines and knows
    usdRig's RigExec schemas. Without the schemas a rig's channels, which
    the schemas define, do not exist on the target stage.
    """
    if os.environ.get(INPROCESS_ENV, "1") == "0":
        return False
    if _preference("usd/inProcess") is False:
        return False
    try:
        from pxr import Ts, Usd
    except ImportError:
        return False
    if not (hasattr(Ts, "Spline") and
            hasattr(Ts, "TangentAlgorithmAutoEase") and
            hasattr(Usd.Attribute, "SetSpline")):
        return False
    registry = Usd.SchemaRegistry()
    return registry.FindConcretePrimDefinition("RigExecControl") is not None


def pythonCommand():
    """The command that runs usdRig's Python with this package importable."""
    command = os.environ.get(PYTHON_ENV) or _preference("usd/python")
    if command:
        return [command]
    if sys.platform == "win32":
        return [os.path.join(_HERE, "bin", "usdpython.bat")]
    return ["bash", os.path.join(_HERE, "bin", "usdpython.sh")]


def _cleanEnvironment():
    """
    The environment for usdRig's Python: this application's own Python
    and USD settings removed, so neither leaks into another USD build.
    """
    env = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper.startswith(("PYTHON", "PXR_", "MAYA_USD", "MAYAUSD")):
            continue
        env[key] = value
    paths = env.get("PATH", "").split(os.pathsep)
    env["PATH"] = os.pathsep.join(
        p for p in paths if "autodesk" not in p.lower())
    return env


def convertItem(src, target, itemPath, metadata=None, inProcess=None):
    """
    Write the USD Pose or USD Animation for the Studio Library .pose or
    .anim folder `src` into the item folder `itemPath`.

    :type src: str
    :type target: str  the rig stage to map controls onto
    :type itemPath: str
    :type metadata: dict or None  overrides for the item metadata
    :type inProcess: bool or None  None: in-process when possible
    :rtype: str  the conversion report
    """
    if not target or not os.path.exists(target):
        raise ExportError("Target rig not found: %s" % (target or "(none)"))
    if inProcess is None:
        inProcess = canConvertInProcess()

    if inProcess:
        from pxr import Usd
        from . import mayaconvert
        stage = Usd.Stage.Open(target)
        if stage is None:
            raise ExportError("Cannot open the target rig: %s" % target)
        report = mayaconvert.convertItem(src, stage, itemPath,
                                         metadata=metadata)
        return report.text()

    command = pythonCommand() + [
        "-m", "studiolibraryusd.mayaconvert", src, target, "--item",
        itemPath]
    if metadata:
        metadataPath = os.path.join(src, "usdmetadata.json")
        with open(metadataPath, "w") as handle:
            json.dump(metadata, handle)
        command += ["--metadata", metadataPath]

    logger.info("Converting in usdRig's Python: %s", " ".join(command))
    try:
        process = subprocess.run(
            command, env=_cleanEnvironment(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, universal_newlines=True)
    finally:
        if metadata and os.path.exists(metadataPath):
            os.remove(metadataPath)
    if process.returncode != 0:
        detail = (process.stderr or process.stdout).strip().splitlines()
        raise ExportError(
            "The USD conversion failed (%s):\n%s"
            % (" ".join(command), "\n".join(detail[-15:])))
    lines = process.stdout.strip().splitlines()
    # The CLI prints the item path, then the report.
    return "\n".join(lines[1:])
