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
Qt-free core for saving and loading usdRig poses and animation as USD.

A pose or animation is written as a small .usda layer of `over` prims.
Each control is stored at its path RELATIVE to its rig root
(a `RigExecRoot` prim), re-rooted under the root's name, so a pose saved
from `/Shot/HeroArm/Rig/Controls/HandIK` lands in the file at
`/HeroArm/Rig/Controls/HandIK` (the root prim being `HeroArm`) and can
be loaded onto any other instance of the same rig, wherever it sits.

Poses store each channel's value as a default opinion. Animation stores
each channel's splines (knots clipped to the saved range) or time
samples, plus the value at the first frame as a default so an animation
file is also a valid pose.

When usdRig's usdview plugin modules are importable (`avarEditorModel`,
`rigExecUndo`), channel discovery, writing and undo go through them, so
a Studio Library load behaves like an Avar Editor edit: same channels,
same keying rules, one entry on the shared undo stack. Without them a
generic fallback is used.
"""

import json
import logging
import os

from pxr import Gf, Sdf, Usd, Vt

try:
    from pxr import Ts
except ImportError:  # USD built without splines
    Ts = None


logger = logging.getLogger(__name__)


RIG_ROOT_TYPE = "RigExecRoot"
METADATA_KEY = "studiolibrary"

ITEM_TYPE_POSE = "pose"
ITEM_TYPE_ANIM = "animation"

WRITE_ANIMATION = "animation"
WRITE_DEFAULT = "default"

# Fallback channel rule, used only when usdRig's avarEditorModel is not
# importable. Mirrors avarEditorModel.RIG_PREFIXES / CONFIG_CHANNELS.
_RIG_PREFIXES = ("avars:", "foot:", "face:", "spaces:")
_CONFIG_CHANNELS = (
    "avars:rotationOrder",
    "avars:rotationSign",
    "avars:unitScaleFactor",
    "avars:defaultSpace",
)


# ---------------------------------------------------------------------------
# Optional usdRig modules
# ---------------------------------------------------------------------------

def _import(name):
    try:
        return __import__(name)
    except ImportError:
        return None
    except Exception as error:  # a module that exists but fails to load
        logger.debug("Cannot import %s: %s", name, error)
        return None


def avarModel():
    """usdRig's avarEditorModel module, or None outside usdRig."""
    return _import("avarEditorModel")


def undoModule():
    """usdRig's rigExecUndo module, or None outside usdRig."""
    return _import("rigExecUndo")


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def isRigRoot(prim):
    return bool(prim) and prim.GetTypeName() == RIG_ROOT_TYPE


def rigRootOf(prim):
    """The nearest RigExecRoot at or above `prim`, or None."""
    while prim and prim.IsValid() and not prim.IsPseudoRoot():
        if isRigRoot(prim):
            return prim
        prim = prim.GetParent()
    return None


def rigRoots(stage):
    """Every RigExecRoot prim on the stage, in path order."""
    if not stage:
        return []
    return sorted(
        (p for p in stage.Traverse() if isRigRoot(p)),
        key=lambda p: str(p.GetPath()),
    )


def poseChannels(prim):
    """
    The attributes on `prim` that carry a pose.

    :type prim: Usd.Prim
    :rtype: list[Usd.Attribute]
    """
    if not prim or not prim.IsValid():
        return []

    model = avarModel()
    if model is not None:
        return list(model.PoseChannels(prim))

    out = []
    for attr in prim.GetAttributes():
        name = attr.GetName()
        if name in _CONFIG_CHANNELS:
            continue
        if any(name.startswith(p) for p in _RIG_PREFIXES):
            out.append(attr)
    return out


def isControl(prim):
    return bool(poseChannels(prim))


def controlsUnder(prim):
    """Every control at or below `prim`."""
    out = []
    for p in Usd.PrimRange(prim):
        if isControl(p):
            out.append(p)
    return out


def collectControls(prims):
    """
    The controls to save or load for a selection.

    A selected control is used as is. A selected RigExecRoot means
    every control in that rig. Anything else is skipped. Order is kept and
    duplicates are dropped.

    :type prims: list[Usd.Prim]
    :rtype: list[Usd.Prim]
    """
    seen = set()
    out = []
    for prim in prims or []:
        if not prim or not prim.IsValid():
            continue
        if isControl(prim):
            candidates = [prim]
        elif isRigRoot(prim):
            candidates = controlsUnder(prim)
        else:
            candidates = []
        for c in candidates:
            if c.GetPath() not in seen:
                seen.add(c.GetPath())
                out.append(c)
    return out


# ---------------------------------------------------------------------------
# Path mapping
# ---------------------------------------------------------------------------

def filePathFor(prim):
    """
    Where `prim` is stored in a pose file, and the stage path of its root.

    :rtype: (Sdf.Path, Sdf.Path or None)
    """
    root = rigRootOf(prim)
    path = prim.GetPath()
    if root is None:
        return path, None
    rootPath = root.GetPath()
    filePath = Sdf.Path("/" + rootPath.name).AppendPath(
        path.MakeRelativePath(rootPath)
    ) if path != rootPath else Sdf.Path("/" + rootPath.name)
    return filePath, rootPath


def _fileRoot(filePath):
    """The top-level prim path of a path stored in a file."""
    prefixes = filePath.GetPrefixes()
    return prefixes[0] if prefixes else filePath


def resolveTargets(stage, fileRoots, selection=None):
    """
    Map each root stored in a file onto a rig root in `stage`.

    The rig roots of the selected prims are preferred; without a
    selection, every rig root on the stage is a candidate. A file root is
    matched to a candidate by name first; when there is exactly one file
    root and one candidate, they are matched whatever their names.

    :type fileRoots: list[str]
    :type selection: list[Usd.Prim] or None
    :rtype: dict[str, Sdf.Path]
    """
    candidates = []
    for prim in selection or []:
        root = rigRootOf(prim)
        if root is not None and root.GetPath() not in candidates:
            candidates.append(root.GetPath())
    if not candidates:
        candidates = [r.GetPath() for r in rigRoots(stage)]

    mapping = {}
    if len(fileRoots) == 1 and len(candidates) == 1:
        mapping[fileRoots[0]] = candidates[0]
        return mapping

    for fileRoot in fileRoots:
        name = Sdf.Path(fileRoot).name
        for c in candidates:
            if c.name == name:
                mapping[fileRoot] = c
                break
    return mapping


def stagePathFor(filePath, mapping):
    """
    The stage path for a path stored in a file, or None when its root
    has no target in `mapping`.
    """
    root = _fileRoot(filePath)
    target = mapping.get(str(root))
    if target is None:
        return None
    if filePath == root:
        return target
    return target.AppendPath(filePath.MakeRelativePath(root))


# ---------------------------------------------------------------------------
# File metadata
# ---------------------------------------------------------------------------

def _writeMetadata(layer, data):
    """
    Store the item metadata in the layer's customLayerData. Lists of
    strings are typed explicitly; usda cannot hold untyped lists.
    """
    out = {}
    for key, value in data.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            value = Vt.StringArray([str(v) for v in value])
        elif isinstance(value, dict):
            value = json.dumps(value)
        out[key] = value
    custom = dict(layer.customLayerData)
    custom[METADATA_KEY] = out
    layer.customLayerData = custom


def readMetadata(layer):
    """The item metadata stored in a pose or animation layer."""
    data = dict(layer.customLayerData.get(METADATA_KEY, {}))
    for key, value in list(data.items()):
        if isinstance(value, Vt.StringArray):
            data[key] = list(value)
    return data


def openLayer(path):
    layer = Sdf.Layer.FindOrOpen(path)
    if layer is None:
        raise IOError("Cannot open USD layer: %s" % path)
    # A file saved again since it was last opened must be re-read.
    layer.Reload()
    return layer


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------

def _newLayer(path):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    existing = Sdf.Layer.Find(path)
    if existing is not None:
        existing.Clear()
        return existing
    if os.path.exists(path):
        os.remove(path)
    layer = Sdf.Layer.CreateNew(path)
    if layer is None:
        raise IOError("Cannot create USD layer: %s" % path)
    return layer


def _copyAttrSpec(dstStage, filePath, attr):
    prim = dstStage.OverridePrim(filePath)
    dst = prim.CreateAttribute(
        attr.GetName(), attr.GetTypeName(), custom=attr.IsCustom()
    )
    return dst


def _store(stage, controls, write):
    """
    Lay out one `over` per control in `stage` and call
    write(srcAttr, dstAttr) for every pose channel. Returns
    (roots, channelCount).
    """
    roots = []
    count = 0
    for control in controls:
        filePath, rootPath = filePathFor(control)
        if rootPath is not None and str(rootPath) not in roots:
            roots.append(str(rootPath))
        for attr in poseChannels(control):
            dst = _copyAttrSpec(stage, filePath, attr)
            if write(attr, dst):
                count += 1
    return roots, count


def savePose(path, controls, time, metadata=None):
    """
    Save the pose of `controls` at `time` to a .usda file.

    :type path: str
    :type controls: list[Usd.Prim]
    :type time: Usd.TimeCode
    :type metadata: dict or None
    :rtype: dict  the metadata written
    """
    if not controls:
        raise ValueError("No controls selected. Select controls or a rig.")

    layer = _newLayer(path)
    stage = Usd.Stage.Open(layer)

    def write(src, dst):
        value = src.Get(time)
        if value is None:
            return False
        dst.Set(value)
        return True

    roots, count = _store(stage, controls, write)

    data = dict(metadata or {})
    data.update({
        "type": ITEM_TYPE_POSE,
        "time": time.GetValue() if not time.IsDefault() else None,
        "roots": [Sdf.Path(r).name for r in roots],
        "sourceRoots": roots,
        "controlCount": len(controls),
        "channelCount": count,
    })
    _writeMetadata(layer, data)
    layer.Save()
    return data


def _hasSpline(attr):
    try:
        return bool(attr.HasSpline())
    except AttributeError:
        return False


def _canBreakdown(spline, time):
    ok = spline.CanBreakdown(time)
    return ok[0] if isinstance(ok, tuple) else bool(ok)


def _clippedSpline(spline, start, end):
    """
    A copy of `spline` with only the knots in [start, end]. A range end
    that falls between two knots gets a breakdown knot first, so the
    clipped curve keeps the shape it had there.
    """
    out = Ts.Spline(spline)
    times = list(out.GetKnots())
    if times:
        for t in (start, end):
            if times[0] < t < times[-1] and _canBreakdown(out, t):
                out.Breakdown(t)
    for t in list(out.GetKnots()):
        if t < start or t > end:
            out.RemoveKnot(t)
    return out


def saveAnim(path, controls, start, end, bake=False, step=1.0,
             metadata=None):
    """
    Save the animation of `controls` between `start` and `end`.

    Splines are copied with their knots clipped to the range; time samples
    are copied inside the range. With `bake`, every channel is sampled
    every `step` frames instead, which captures values a constraint or
    expression produced. Every channel also gets its value at `start` as
    a default opinion, so the file can be loaded as a pose too.

    :type path: str
    :type controls: list[Usd.Prim]
    :type start: float
    :type end: float
    :rtype: dict  the metadata written
    """
    if not controls:
        raise ValueError("No controls selected. Select controls or a rig.")
    if end < start:
        raise ValueError("The end frame is before the start frame.")

    start = float(start)
    end = float(end)
    step = float(step) or 1.0

    layer = _newLayer(path)
    stage = Usd.Stage.Open(layer)
    frames = []
    t = start
    while t <= end + 1e-6:
        frames.append(t)
        t += step

    def write(src, dst):
        value = src.Get(Usd.TimeCode(start))
        if value is None:
            return False
        dst.Set(value)

        if bake:
            if src.ValueMightBeTimeVarying():
                for f in frames:
                    dst.Set(src.Get(Usd.TimeCode(f)), Usd.TimeCode(f))
            return True

        if Ts is not None and _hasSpline(src):
            spline = _clippedSpline(src.GetSpline(), start, end)
            if not spline.IsEmpty():
                dst.SetSpline(spline)
            return True

        for f in src.GetTimeSamplesInInterval(Gf.Interval(start, end)):
            dst.Set(src.Get(Usd.TimeCode(f)), Usd.TimeCode(f))
        return True

    roots, count = _store(stage, controls, write)

    data = dict(metadata or {})
    data.update({
        "type": ITEM_TYPE_ANIM,
        "startFrame": start,
        "endFrame": end,
        "baked": bool(bake),
        "roots": [Sdf.Path(r).name for r in roots],
        "sourceRoots": roots,
        "controlCount": len(controls),
        "channelCount": count,
    })
    _writeMetadata(layer, data)
    layer.Save()
    return data


# ---------------------------------------------------------------------------
# Reading a saved layer
# ---------------------------------------------------------------------------

class StoredChannel(object):
    """One channel read back from a pose or animation layer."""

    def __init__(self, filePath, attr):
        self.filePath = filePath          # prim path in the file
        self.name = attr.GetName()
        self.typeName = attr.GetTypeName()
        self.default = attr.Get(Usd.TimeCode.Default())
        self.spline = None
        self.samples = []
        if Ts is not None and _hasSpline(attr):
            self.spline = Ts.Spline(attr.GetSpline())
        else:
            self.samples = [
                (t, attr.Get(Usd.TimeCode(t)))
                for t in attr.GetTimeSamples()
            ]

    @property
    def animated(self):
        return bool(self.spline is not None and not self.spline.IsEmpty()
                    or self.samples)


def readChannels(layer):
    """Every StoredChannel in a pose or animation layer."""
    stage = Usd.Stage.Open(layer)
    out = []
    for prim in stage.TraverseAll():
        for attr in prim.GetAuthoredAttributes():
            out.append(StoredChannel(prim.GetPath(), attr))
    return out


def storedControlPaths(layer):
    """The file paths of the prims that hold channels."""
    paths = []
    for c in readChannels(layer):
        if c.filePath not in paths:
            paths.append(c.filePath)
    return paths


def fileRoots(layer):
    """The top-level prims of a pose or animation layer, as strings."""
    return [str(spec.path) for spec in layer.rootPrims]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

class LoadResult(object):
    def __init__(self):
        self.written = 0
        self.missing = []        # stage paths with no prim or attribute
        self.unmapped = []       # file roots with no rig to load onto
        self.warnings = []

    def summary(self):
        parts = ["%d channel%s" % (self.written,
                                   "" if self.written == 1 else "s")]
        if self.missing:
            parts.append("%d missing" % len(self.missing))
        if self.unmapped:
            parts.append("no rig for %s" % ", ".join(self.unmapped))
        return ", ".join(parts)


def _targets(stage, layer, selection, selectionOnly):
    """
    [(StoredChannel, Usd.Attribute)] for the channels to load, plus the
    LoadResult collecting what could not be mapped.
    """
    result = LoadResult()
    roots = fileRoots(layer)
    mapping = resolveTargets(stage, roots, selection)
    result.unmapped = [r for r in roots if r not in mapping]

    selected = None
    if selectionOnly and selection:
        selected = set(p.GetPath() for p in collectControls(selection))

    pairs = []
    for channel in readChannels(layer):
        root = str(_fileRoot(channel.filePath))
        if root not in mapping:
            continue
        primPath = stagePathFor(channel.filePath, mapping)
        if primPath is None:
            continue
        if selected is not None and primPath not in selected:
            continue
        prim = stage.GetPrimAtPath(primPath)
        attr = prim.GetAttribute(channel.name) if prim else None
        if not (attr and attr.IsValid()):
            result.missing.append(str(primPath.AppendProperty(channel.name)))
            continue
        pairs.append((channel, attr))
    return pairs, result


class _UndoScope(object):
    """
    Records every attribute a load writes as ONE undo entry on usdRig's
    shared undo stack. Does nothing when usdRig's undo module or a stack
    is not available.
    """

    def __init__(self, stage, attrs, undoStack, label):
        self._recorder = None
        self._undo = undoStack
        self._label = label
        module = undoModule()
        if module is not None and undoStack is not None and attrs:
            self._recorder = module.EditRecorder(
                stage, [a.GetPath() for a in attrs]
            )

    def __enter__(self):
        if self._recorder is not None:
            self._recorder.Begin()
        return self

    def __exit__(self, excType, exc, tb):
        if self._recorder is None:
            return False
        if excType is not None:
            self._recorder.Abort()
            return False
        edit = self._recorder.Commit(self._label)
        if edit is not None:
            self._undo.Push(edit)
        return False


def _lerp(a, b, t):
    try:
        return a + (b - a) * t
    except TypeError:
        return b if t >= 0.5 else a


def loadPose(stage, path, time, selection=None, selectionOnly=False,
             mode=WRITE_ANIMATION, blend=1.0, undoStack=None):
    """
    Apply a saved pose (or the first frame of a saved animation).

    `mode` WRITE_ANIMATION keys the channels at `time`;
    WRITE_DEFAULT authors their default values. `blend` mixes from the
    current value (0) to the stored one (1).

    :rtype: LoadResult
    """
    layer = openLayer(path)
    pairs, result = _targets(stage, layer, selection, selectionOnly)
    pairs = [(c, a) for c, a in pairs if c.default is not None]
    if not pairs:
        return result

    if time is None or mode == WRITE_DEFAULT:
        time = Usd.TimeCode.Default()

    values = []
    for channel, attr in pairs:
        value = channel.default
        if blend < 1.0:
            current = attr.Get(time)
            if current is not None:
                value = _lerp(current, value, blend)
        values.append((attr, value))

    model = avarModel()
    with _UndoScope(stage, [a for a, _ in values], undoStack,
                    "Load Pose"), Sdf.ChangeBlock():
        if model is not None:
            plans = []
            for attr, value in values:
                channel = model.Channel(attr.GetPrim(), attr, stage)
                if not channel.editable:
                    continue
                plans.append(model.PlanWrite(channel, value, time, mode))
            model.ApplyPlanWrites(plans)
            result.written = len(plans)
        else:
            for attr, value in values:
                attr.Set(value, time)
            result.written = len(values)

    if model is not None:
        result.warnings = [w for w in (
            model.PlanWarning(p) for p in plans) if w]
    return result


def _shiftedSpline(spline, offset):
    out = Ts.Spline(spline.GetValueTypeName())
    out.SetPreExtrapolation(spline.GetPreExtrapolation())
    out.SetPostExtrapolation(spline.GetPostExtrapolation())
    knots = spline.GetKnots()
    for t in knots:
        knot = knots[t]
        knot.SetTime(t + offset)
        out.SetKnot(knot)
    return out


def loadAnim(stage, path, startFrame=None, selection=None,
             selectionOnly=False, replace=True, undoStack=None):
    """
    Apply saved animation.

    The animation starts at `startFrame` (the saved start when None).
    With `replace`, existing keys inside the loaded range are removed
    first; otherwise the loaded keys are merged in. Channels that were
    not animated when saved are keyed at the start frame when the target
    is animated, and set as defaults otherwise.

    :rtype: LoadResult
    """
    layer = openLayer(path)
    meta = readMetadata(layer)
    srcStart = float(meta.get("startFrame", 0.0))
    srcEnd = float(meta.get("endFrame", srcStart))
    dstStart = srcStart if startFrame is None else float(startFrame)
    offset = dstStart - srcStart
    dstEnd = srcEnd + offset

    pairs, result = _targets(stage, layer, selection, selectionOnly)
    if not pairs:
        return result

    # Every read first, then every write in one change block: one notice
    # for the whole load, so a live rig re-evaluates once, not once per
    # channel. Each plan starts from the channel's COMPOSED animation, so
    # keys in a weaker layer are carried into the edit target rather than
    # hidden by the new ones.
    plans = [_planAnimChannel(channel, attr, offset, dstStart, dstEnd,
                              replace)
             for channel, attr in pairs]
    attrs = [a for _, a in pairs]
    with _UndoScope(stage, attrs, undoStack, "Load Animation"), \
            Sdf.ChangeBlock():
        for writes in plans:
            for write in writes:
                write()
            if writes:
                result.written += 1
    return result


def _composedSamples(attr):
    return dict((t, attr.Get(Usd.TimeCode(t)))
                for t in attr.GetTimeSamples())


def _planAnimChannel(channel, attr, offset, dstStart, dstEnd, replace):
    """The writes that load one channel, with all reads done now."""
    canSpline = (
        Ts is not None
        and attr.GetVariability() != Sdf.VariabilityUniform
        and Ts.Spline.IsSupportedValueType(attr.GetTypeName().type)
        and attr.GetNumTimeSamples() == 0
    )

    def clipped(spline):
        if replace:
            for t in list(spline.GetKnots()):
                if dstStart <= t <= dstEnd:
                    spline.RemoveKnot(t)
        return spline

    def sampleWrites(new):
        existing = _composedSamples(attr)
        cleared = []
        if replace:
            cleared = [t for t in existing if dstStart <= t <= dstEnd]
            for t in cleared:
                del existing[t]
        existing.update(new)
        writes = [lambda t=t: attr.ClearAtTime(Usd.TimeCode(t))
                  for t in cleared]
        writes += [lambda t=t, v=v: attr.Set(v, Usd.TimeCode(t))
                   for t, v in sorted(existing.items()) if v is not None]
        return writes

    if not channel.animated:
        value = channel.default
        if value is None:
            return []
        if canSpline and _hasSpline(attr):
            spline = clipped(Ts.Spline(attr.GetSpline()))
            spline.SetKnot(Ts.Knot(
                spline.GetValueTypeName(), time=dstStart, value=value))
            return [lambda: attr.SetSpline(spline)]
        if attr.GetNumTimeSamples():
            return sampleWrites({dstStart: value})
        return [lambda: attr.Set(value)]

    if channel.spline is not None and canSpline:
        spline = _shiftedSpline(channel.spline, offset)
        if _hasSpline(attr):
            merged = clipped(Ts.Spline(attr.GetSpline()))
            knots = spline.GetKnots()
            for t in knots:
                merged.SetKnot(knots[t])
            spline = merged
        return [lambda: attr.SetSpline(spline)]

    # Time samples: from the file, or sampled from a stored spline when
    # the target cannot hold one.
    if channel.spline is not None:
        times = sorted(set(
            [float(t) for t in channel.spline.GetKnots()] +
            [float(f) for f in range(int(dstStart - offset),
                                     int(dstEnd - offset) + 1)]))
        samples = [(t, channel.spline.Eval(t)) for t in times]
    else:
        samples = channel.samples
    return sampleWrites(dict((t + offset, v) for t, v in samples))


# ---------------------------------------------------------------------------
# Item info
# ---------------------------------------------------------------------------

def itemInfo(path):
    """
    Summary of a saved layer for the load panel.

    :rtype: dict
    """
    try:
        layer = openLayer(path)
    except IOError:
        return {}
    info = readMetadata(layer)
    info.setdefault("controlCount", len(storedControlPaths(layer)))
    return info
