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
The application Studio Library is running in.

The USD items never talk to usdview directly; they ask the current host
for the stage, the selection, the current frame, and so on. `UsdviewHost`
wraps usdview's plugin API; `StageHost` is a plain stage for scripts and
tests.
"""

import logging

from pxr import Usd


logger = logging.getLogger(__name__)

_current = None


def current():
    """
    The active host.

    :rtype: Host
    """
    if _current is None:
        raise RuntimeError(
            "Studio Library USD has no host. Open it from usdview "
            "(RigExec > Studio Library) or call "
            "studiolibraryusd.host.setCurrent(StageHost(stage))."
        )
    return _current


def setCurrent(host):
    global _current
    _current = host


class Host(object):
    """The interface the USD items use."""

    def stage(self):
        raise NotImplementedError

    def selectedPrims(self):
        return []

    def setSelection(self, paths):
        pass

    def currentTime(self):
        """:rtype: Usd.TimeCode"""
        return Usd.TimeCode.Default()

    def frameRange(self):
        """The playback range as (start, end)."""
        stage = self.stage()
        if stage and stage.HasAuthoredTimeCodeRange():
            return stage.GetStartTimeCode(), stage.GetEndTimeCode()
        return 1.0, 1.0

    def undoStack(self):
        return None

    def mainWindow(self):
        return None

    def grabViewport(self, path):
        """Save a viewport image to `path`. Returns True on success."""
        return False

    def redraw(self):
        pass

    def connectSelectionChanged(self, callback):
        pass

    def disconnectSelectionChanged(self, callback):
        pass


class StageHost(Host):
    """A host over a plain stage, for scripts and tests."""

    def __init__(self, stage, selection=None, time=None):
        self._stage = stage
        self._selection = list(selection or [])
        self._time = time if time is not None else Usd.TimeCode.Default()
        self._callbacks = []

    def stage(self):
        return self._stage

    def selectedPrims(self):
        return [self._stage.GetPrimAtPath(p) for p in self._selection
                if self._stage.GetPrimAtPath(p)]

    def setSelection(self, paths):
        self._selection = list(paths)
        for callback in list(self._callbacks):
            callback()

    def currentTime(self):
        return self._time

    def setCurrentTime(self, time):
        self._time = time

    def connectSelectionChanged(self, callback):
        self._callbacks.append(callback)

    def disconnectSelectionChanged(self, callback):
        if callback in self._callbacks:
            self._callbacks.remove(callback)


class UsdviewHost(Host):
    """A host over usdview's plugin API (pxr.Usdviewq.usdviewApi)."""

    def __init__(self, usdviewApi):
        self._api = usdviewApi

    def api(self):
        return self._api

    def stage(self):
        return self._api.stage

    def selectedPrims(self):
        return [p for p in (self._api.selectedPrims or [])
                if p and p.IsValid() and not p.IsPseudoRoot()]

    def setSelection(self, paths):
        stage = self.stage()
        selection = self._api.dataModel.selection
        with selection.batchPrimChanges:
            selection.clearPrims()
            for path in paths:
                prim = stage.GetPrimAtPath(path)
                if prim:
                    selection.addPrim(prim)

    def currentTime(self):
        frame = self._api.frame
        return frame if isinstance(frame, Usd.TimeCode) else Usd.TimeCode(frame)

    def frameRange(self):
        stage = self.stage()
        if stage and stage.HasAuthoredTimeCodeRange():
            return stage.GetStartTimeCode(), stage.GetEndTimeCode()
        time = self.currentTime()
        frame = 1.0 if time.IsDefault() else time.GetValue()
        return frame, frame

    def _container(self):
        try:
            import rigExecUsdview
        except ImportError:
            return None
        try:
            return rigExecUsdview.ContainerFor(self._api)
        except Exception as error:
            logger.debug("No RigExec container: %s", error)
            return None

    def undoStack(self):
        """usdRig's shared undo stack, so Ctrl+Z undoes a load."""
        container = self._container()
        getter = getattr(container, "_UndoStack", None)
        if getter is None:
            return None
        try:
            return getter()
        except Exception as error:
            logger.debug("No undo stack: %s", error)
            return None

    def mainWindow(self):
        return getattr(self._api, "qMainWindow", None)

    def grabViewport(self, path):
        try:
            image = self._api.GrabViewportShot()
        except Exception as error:
            logger.warning("Cannot grab the viewport: %s", error)
            return False
        if image is None or image.isNull():
            return False
        # Square crop from the middle, the shape Studio Library shows.
        side = min(image.width(), image.height())
        x = (image.width() - side) // 2
        y = (image.height() - side) // 2
        image = image.copy(x, y, side, side)
        return bool(image.save(path))

    def redraw(self):
        update = getattr(self._api, "UpdateViewport", None)
        if update is not None:
            try:
                update()
            except Exception:
                pass

    def connectSelectionChanged(self, callback):
        try:
            self._api.dataModel.selection.signalPrimSelectionChanged.connect(
                callback)
        except Exception as error:
            logger.debug("Cannot watch the selection: %s", error)

    def disconnectSelectionChanged(self, callback):
        try:
            self._api.dataModel.selection.signalPrimSelectionChanged.disconnect(
                callback)
        except Exception:
            pass
