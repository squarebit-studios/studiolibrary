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
Convert a Maya Studio Library pose or animation into a USD item for a
usdRig rig: a .pose folder (pose.json) becomes a USD Pose, an .anim
folder (pose.json + animation.ma) a USD Animation.

No Maya needed: the anim curves are read straight from the Maya ASCII
file and written as Ts splines. Unweighted Maya curves are Hermite
curves; each key becomes a knot with Maya's stored tangent slopes and
handles a third of the way to each neighbour, which is the same curve.
Keys with no stored tangent use Ts AutoEase (the usdRig graph editor's
default), and step keys hold.

Controls are matched by name onto the target rig's RigExecControl prims,
after the renames in NAME_RULES; attributes onto the control's pose
channels (see ATTRIBUTE_RULES). Whatever cannot be matched is listed in
the report rather than guessed.

    python -m studiolibraryusd.mayaconvert SRC TARGET_STAGE.usda
        [--out LIBRARY_FOLDER] [--name NAME] [--item ITEM_FOLDER]

Studio Library in Maya runs this when it saves a USD Pose or USD
Animation (studiolibrarymaya.usditems, via studiolibraryusd.export).
"""

import argparse
import json
import logging
import math
import os
import re
import shutil

from pxr import Sdf, Usd, Ts

from . import rig


logger = logging.getLogger(__name__)

FPS = {"film": 24.0, "game": 15.0, "pal": 25.0, "ntsc": 30.0,
       "show": 48.0, "palf": 50.0, "ntscf": 60.0}

# Maya animCurve tangent types, as stored in .ma (kit / kot).
TAN_FIXED = 1
TAN_LINEAR = 2
TAN_FLAT = 3
TAN_STEP = 5
TAN_STEP_NEXT = 10

TRS = {
    "translateX": "avars:tx", "translateY": "avars:ty",
    "translateZ": "avars:tz",
    "rotateX": "avars:rx", "rotateY": "avars:ry", "rotateZ": "avars:rz",
    "scaleX": "avars:sx", "scaleY": "avars:sy", "scaleZ": "avars:sz",
}

# Maya control name -> target control name. Applied in order; the first
# rule whose pattern matches wins. Names that no rule matches are kept.
NAME_RULES = [
    # The TRS masters.
    (r"^shot_trs$", "Shot"),
    (r"^master_trs$", "Main"),
    (r"^aux_trs$", "Aux"),
    # The delivered Maya rig numbers its bend controls from 1, the usdRig
    # port from 0 (usdRig/tools/biped/publish_names.py).
    (r"^([LR])_(Arm|Leg)Bend(\d)$",
     lambda m: "%s_%sBend%d" % (m.group(1), m.group(2), int(m.group(3)) - 1)),
]

# (Maya control pattern, Maya attribute) -> (target control, channel).
# For attributes the port moved or renamed. The control may use \1 etc.
ATTRIBUTE_RULES = [
    (r"^([LR])_LegIK$", "footRoll", r"\1_Leg", "avars:footRoll"),
    (r"^([LR])_LegIK$", "footRock", r"\1_Leg", "avars:footRock"),
    (r"^([LR])_LegIK$", "toePlantAngle", r"\1_Leg", "avars:toePlantAngle"),
    (r"^([LR])_Sneer$", "flare", r"\1_Sneer", "avars:nostrilFlare"),
    (r"^M_Chest$", "Chest", "M_ChestTop", "avars:breathing:chest"),
    (r"^M_Chest$", "Belly", "M_ChestTop", "avars:breathing:belly"),
    (r"^M_Chest$", "Shoulders", "M_ChestTop",
     "avars:breathing:shoulders"),
]

# Maya attributes that are never animation.
IGNORED_ATTRIBUTES = {"visibility"}


# ---------------------------------------------------------------------------
# Maya ASCII anim curves
# ---------------------------------------------------------------------------

class MayaKey(object):
    __slots__ = ("time", "value", "inType", "outType", "inSlope",
                 "outSlope")

    def __init__(self, time, value):
        self.time = time
        self.value = value
        self.inType = None
        self.outType = None
        self.inSlope = None      # value per frame, or None = not stored
        self.outSlope = None


class MayaCurve(object):
    def __init__(self, name, kind):
        self.name = name
        self.kind = kind         # "TL", "TA", "TU", ...
        self.keys = []
        self.weighted = False
        self.preInfinity = 0
        self.postInfinity = 0

    @property
    def animated(self):
        values = set(k.value for k in self.keys)
        return len(values) > 1


_NODE = re.compile(r'^createNode (animCurve\w+) -n "([^"]+)"', re.M)
_ARRAY = re.compile(
    r'setAttr(?: -s \d+)? "\.(\w+)\[(\d+)(?::(\d+))?\]"\s+([^;]*);')
_SCALAR = re.compile(r'setAttr "\.(\w+)"\s+([^;\[]*);')


def _parseValues(text):
    out = []
    for token in text.split():
        if token in ("yes", "no"):
            out.append(token == "yes")
        else:
            out.append(float(token))
    return out


def readMayaCurves(path, fps):
    """{curve name: MayaCurve} from a Maya ASCII file."""
    with open(path, "r", errors="replace") as handle:
        text = handle.read()

    curves = {}
    nodes = list(_NODE.finditer(text))
    for i, match in enumerate(nodes):
        body = text[match.end():
                    nodes[i + 1].start() if i + 1 < len(nodes) else len(text)]
        # Stop at the next node of any type.
        nextNode = re.search(r"^createNode ", body, re.M)
        if nextNode:
            body = body[:nextNode.start()]

        curve = MayaCurve(match.group(2), match.group(1)[len("animCurve"):])
        arrays = {}
        for a in _ARRAY.finditer(body):
            name, start = a.group(1), int(a.group(2))
            values = _parseValues(a.group(4))
            target = arrays.setdefault(name, {})
            for offset, value in enumerate(values):
                target[start + offset] = value
        for s in _SCALAR.finditer(body):
            name, value = s.group(1), s.group(2).strip()
            if name == "wgt":
                curve.weighted = value == "yes"
            elif name == "pre":
                curve.preInfinity = int(float(value))
            elif name == "pst":
                curve.postInfinity = int(float(value))

        ktv = arrays.get("ktv", {})
        count = len(ktv) // 2
        # Tangent y is in internal units: radians for angular curves.
        yScale = math.degrees(1.0) if curve.kind.endswith("A") else 1.0
        for k in range(count):
            key = MayaKey(ktv[2 * k], ktv[2 * k + 1])
            key.inType = arrays.get("kit", {}).get(k)
            key.outType = arrays.get("kot", {}).get(k)
            for side, xs, ys in (("in", "kix", "kiy"), ("out", "kox", "koy")):
                x = arrays.get(xs, {}).get(k)
                y = arrays.get(ys, {}).get(k)
                if x is None or y is None:
                    continue
                if abs(x) < 1e-12:
                    slope = None        # vertical: let AutoEase decide
                else:
                    # x is in seconds; slope per frame.
                    slope = (y * yScale) / (x * fps)
                setattr(key, side + "Slope", slope)
            curve.keys.append(key)
        curve.keys.sort(key=lambda k: k.time)
        curves[curve.name] = curve
    return curves


def splineFromMaya(curve, valueType="double", valueScale=1.0):
    """A Ts spline of `valueType` that reproduces a Maya anim curve."""
    spline = Ts.Spline(valueType)
    keys = curve.keys
    for i, key in enumerate(keys):
        prev = keys[i - 1] if i > 0 else None
        nxt = keys[i + 1] if i + 1 < len(keys) else None

        interp = Ts.InterpCurve
        if key.outType in (TAN_STEP, TAN_STEP_NEXT):
            interp = Ts.InterpHeld
        elif key.outType == TAN_LINEAR and nxt is not None and \
                nxt.inType == TAN_LINEAR:
            interp = Ts.InterpLinear

        knot = Ts.Knot(valueType, time=float(key.time),
                       value=float(key.value) * valueScale,
                       nextInterp=interp)

        for side, slope, kind, other in (
                ("Pre", key.inSlope, key.inType, prev),
                ("Post", key.outSlope, key.outType, nxt)):
            if other is None:
                continue
            width = abs(other.time - key.time) / 3.0
            if kind == TAN_FLAT:
                slope = 0.0
            elif kind == TAN_LINEAR:
                slope = (other.value - key.value) / (other.time - key.time)
            if slope is None:
                getattr(knot, "Set%sTanAlgorithm" % side)(
                    Ts.TangentAlgorithmAutoEase)
                continue
            getattr(knot, "Set%sTanAlgorithm" % side)(
                Ts.TangentAlgorithmCustom)
            getattr(knot, "Set%sTanSlope" % side)(slope * valueScale)
            getattr(knot, "Set%sTanWidth" % side)(width)
        spline.SetKnot(knot)

    # Fill in the AutoEase tangents.
    knots = spline.GetKnots()
    times = list(knots)
    for i, t in enumerate(times):
        knot = knots[t]
        if (knot.GetPreTanAlgorithm() == Ts.TangentAlgorithmAutoEase or
                knot.GetPostTanAlgorithm() == Ts.TangentAlgorithmAutoEase):
            prev = knots[times[i - 1]] if i > 0 else None
            nxt = knots[times[i + 1]] if i + 1 < len(times) else None
            try:
                knot.UpdateTangents(prev, nxt, spline.GetCurveType())
            except Exception as error:
                logger.debug("UpdateTangents %s: %s", t, error)
            spline.SetKnot(knot)
    return spline


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------

def _normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def mapControlName(name):
    for pattern, replacement in NAME_RULES:
        match = re.match(pattern, name)
        if match:
            if callable(replacement):
                return replacement(match)
            return match.expand(replacement)
    return name


class Target(object):
    """The controls of the rig the animation is converted for."""

    def __init__(self, stage):
        self.stage = stage
        roots = rig.rigRoots(stage)
        if len(roots) != 1:
            raise ValueError("Expected one RigExecRoot in the target stage, "
                             "found %d." % len(roots))
        self.root = roots[0]
        self.controls = {}
        for prim in Usd.PrimRange(self.root):
            if prim.GetTypeName() == "RigExecControl":
                self.controls.setdefault(prim.GetName(), prim)
        self._channels = {}

    def control(self, name):
        return self.controls.get(name)

    def channels(self, prim):
        """{normalized short name: channel name} for a control."""
        key = prim.GetPath()
        if key not in self._channels:
            out = {}
            for attr in rig.poseChannels(prim):
                full = attr.GetName()
                out.setdefault(_normalize(full.split(":", 1)[1]), full)
                out.setdefault(_normalize(full.rsplit(":", 1)[1]), full)
            self._channels[key] = out
        return self._channels[key]

    def resolve(self, mayaControl, mayaAttr):
        """(control prim, channel name) for a Maya attribute, or None."""
        for pattern, attr, control, channel in ATTRIBUTE_RULES:
            match = re.match(pattern, mayaControl)
            if match and attr == mayaAttr:
                prim = self.control(match.expand(control))
                if prim and prim.GetAttribute(channel):
                    return prim, channel
                return None

        prim = self.control(mapControlName(mayaControl))
        if prim is None:
            return None
        if mayaAttr in TRS:
            channel = TRS[mayaAttr]
            return (prim, channel) if prim.GetAttribute(channel) else None
        channel = self.channels(prim).get(_normalize(mayaAttr))
        return (prim, channel) if channel else None


# ---------------------------------------------------------------------------
# Conversion
# ---------------------------------------------------------------------------

class Report(object):
    def __init__(self):
        self.channels = 0
        self.animatedChannels = 0
        self.controls = set()
        self.missingControls = {}     # maya control -> animated attr count
        self.missingAttributes = []   # (control, attr, animated)

    def text(self):
        lines = [
            "Converted %d channels (%d animated) on %d controls."
            % (self.channels, self.animatedChannels, len(self.controls)),
        ]
        dropped = sorted(n for n, c in self.missingControls.items() if c)
        idle = sorted(n for n, c in self.missingControls.items() if not c)
        if dropped:
            lines.append("No such control on the rig, animation dropped "
                         "(%d): %s" % (len(dropped), ", ".join(dropped)))
        if idle:
            lines.append("No such control on the rig, not animated "
                         "(%d): %s" % (len(idle), ", ".join(idle)))
        animatedAttrs = ["%s.%s" % (c, a) for c, a, anim
                         in self.missingAttributes if anim]
        if animatedAttrs:
            lines.append("No matching channel, animation dropped (%d): %s"
                         % (len(animatedAttrs), ", ".join(animatedAttrs)))
        idleAttrs = [a for a in self.missingAttributes if not a[2]]
        if idleAttrs:
            lines.append("No matching channel, not animated: %d"
                         % len(idleAttrs))
        return "\n".join(lines)


def controlName(objectName):
    """The bare control name of a Maya object: no DAG path, no namespace."""
    return objectName.split("|")[-1].split(":")[-1]


def isAnimation(src):
    return os.path.exists(os.path.join(src, "animation.ma"))


def convert(src, targetStage, libraryFolder, name=None):
    """
    Convert the Maya .pose or .anim folder `src` into `libraryFolder`
    as NAME.usdpose or NAME.usdanim, replacing any item of that name.

    :rtype: (str, Report)  the item path and what was converted
    """
    name = name or os.path.splitext(os.path.basename(src.rstrip("/\\")))[0]
    ext = ".usdanim" if isAnimation(src) else ".usdpose"
    itemPath = os.path.join(libraryFolder, name + ext)
    if os.path.isdir(itemPath):
        shutil.rmtree(itemPath)
    return itemPath, convertItem(src, targetStage, itemPath)


def convertItem(src, targetStage, itemPath, metadata=None):
    """
    Write the USD data for the Maya .pose or .anim folder `src` into the
    item folder `itemPath` (created if needed). Files already in the item
    folder, such as a thumbnail, are kept.

    :type metadata: dict or None  overrides for the stored item metadata
    :rtype: Report
    """
    with open(os.path.join(src, "pose.json")) as handle:
        data = json.load(handle)
    meta = data.get("metadata", {})
    animation = isAnimation(src)

    curves = {}
    if animation:
        fps = FPS.get(meta.get("timeUnit", "film"), 24.0)
        curves = readMayaCurves(os.path.join(src, "animation.ma"), fps)

    target = Target(targetStage)
    report = Report()

    if not os.path.isdir(itemPath):
        os.makedirs(itemPath)
    layerPath = os.path.join(itemPath,
                             "anim.usda" if animation else "pose.usda")
    if os.path.exists(layerPath):
        os.remove(layerPath)
    layer = Sdf.Layer.CreateNew(layerPath)
    stage = Usd.Stage.Open(layer)

    for objectName, objectData in sorted(data.get("objects", {}).items()):
        control = controlName(objectName)
        for attrName, attrData in sorted(objectData.get("attrs", {}).items()):
            if attrName in IGNORED_ATTRIBUTES:
                continue
            curve = curves.get(attrData.get("curve"))
            animated = bool(curve and curve.animated)
            resolved = target.resolve(control, attrName)
            if resolved is None:
                if target.control(mapControlName(control)) is None:
                    report.missingControls.setdefault(control, 0)
                    if animated:
                        report.missingControls[control] += 1
                else:
                    report.missingAttributes.append(
                        (control, attrName, animated))
                continue

            prim, channel = resolved
            srcAttr = prim.GetAttribute(channel)
            filePath, _ = rig.filePathFor(prim)
            dst = stage.OverridePrim(filePath).CreateAttribute(
                channel, srcAttr.GetTypeName(), custom=srcAttr.IsCustom())

            pyType = type(srcAttr.Get()) if srcAttr.Get() is not None \
                else float
            if pyType not in (float, int, bool):
                pyType = float
            if curve and curve.keys:
                dst.Set(pyType(curve.keys[0].value))
                if animated:
                    _writeAnimation(dst, curve, pyType)
                    report.animatedChannels += 1
            else:
                value = attrData.get("value")
                if value is None or isinstance(value, (list, dict)):
                    continue
                dst.Set(pyType(value))
            report.channels += 1
            report.controls.add(prim.GetName())

    source = os.path.basename(src.rstrip("/\\"))
    info = {
        "roots": [target.root.GetName()],
        "sourceRoots": [str(target.root.GetPath())],
        "controlCount": len(report.controls),
        "channelCount": report.channels,
        "owner": meta.get("user", ""),
        "comment": meta.get("description") or
        "Converted from Maya: %s" % source,
        "source": os.path.abspath(src),
        "sourceApplication": "maya",
    }
    if animation:
        start = float(meta.get("startFrame", 0))
        info.update({
            "type": rig.ITEM_TYPE_ANIM,
            "startFrame": start,
            "endFrame": float(meta.get("endFrame", start)),
            "baked": False,
        })
    else:
        info.update({"type": rig.ITEM_TYPE_POSE})
    info.update(metadata or {})
    rig._writeMetadata(layer, info)
    layer.Save()

    for extra in ("thumbnail.jpg", "thumbnail.png"):
        srcFile = os.path.join(src, extra)
        if os.path.exists(srcFile) and not os.path.exists(
                os.path.join(itemPath, extra)):
            shutil.copyfile(srcFile, os.path.join(itemPath, extra))
            break
    sequence = os.path.join(src, "sequence")
    if os.path.isdir(sequence) and not os.path.isdir(
            os.path.join(itemPath, "sequence")):
        shutil.copytree(sequence, os.path.join(itemPath, "sequence"))

    with open(os.path.join(itemPath, "conversion.txt"), "w") as handle:
        handle.write(report.text() + "\n")
    return report


def _writeAnimation(attr, curve, pyType):
    """The curve as a spline, or as held time samples when the channel's
    type cannot hold a spline."""
    typeName = attr.GetTypeName()
    if Ts.Spline.IsSupportedValueType(typeName.type):
        attr.SetSpline(splineFromMaya(curve, str(typeName)))
        return
    for key in curve.keys:
        attr.Set(pyType(key.value), Usd.TimeCode(key.time))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("src",
                        help="the Maya Studio Library .pose or .anim folder")
    parser.add_argument("target", help="a stage with the usdRig rig")
    parser.add_argument("--out", default=".",
                        help="the Studio Library folder to write into")
    parser.add_argument("--name", help="item name (default: the source's)")
    parser.add_argument("--item",
                        help="write into this item folder instead of "
                             "--out/NAME, keeping files already there")
    parser.add_argument("--metadata",
                        help="a JSON file of item metadata overrides")
    args = parser.parse_args(argv)

    stage = Usd.Stage.Open(args.target)
    if stage is None:
        parser.error("cannot open the target stage: %s" % args.target)
    metadata = None
    if args.metadata:
        with open(args.metadata) as handle:
            metadata = json.load(handle)
    if args.item:
        path = args.item
        report = convertItem(args.src, stage, path, metadata=metadata)
    else:
        path, report = convert(args.src, stage, args.out, name=args.name)
    print(path)
    print(report.text())


if __name__ == "__main__":
    main()
