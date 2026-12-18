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
Studio Library items that save and load usdRig poses and animation as
.usda files.

They reuse the Maya items' save and load panels (studiolibrarymaya's
BaseSaveWidget / BaseLoadWidget), replacing only the Maya-specific hooks:
selection tracking, thumbnail capture and selection sets.
"""

import os
import shutil
import logging

from studiovendor.Qt import QtWidgets

import studiolibrary

from studiolibrarymaya import baseitem
from studiolibrarymaya import basesavewidget
from studiolibrarymaya import baseloadwidget

from pxr import Sdf, Usd

from . import host as hostModule
from . import rig


logger = logging.getLogger(__name__)

_ICONS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "studiolibrarymaya", "icons",
)


def _host():
    return hostModule.current()


class _HostSelectionMixin(object):
    """Track the host's selection instead of a Maya scriptJob."""

    def setScriptJobEnabled(self, enabled):
        try:
            host = _host()
        except RuntimeError:
            return
        if enabled and not getattr(self, "_watchingSelection", False):
            host.connectSelectionChanged(self.selectionChanged)
            self._watchingSelection = True
        elif not enabled and getattr(self, "_watchingSelection", False):
            host.disconnectSelectionChanged(self.selectionChanged)
            self._watchingSelection = False

    def selectionChanged(self, *args):
        form = self.formWidget()
        if form is not None:
            form.validate()

    def showSelectionSetsMenu(self):
        pass

    def _hideSelectionSetButton(self):
        button = getattr(self.ui, "selectionSetButton", None)
        if button is not None:
            button.hide()


class UsdSaveWidget(_HostSelectionMixin, basesavewidget.BaseSaveWidget):

    def __init__(self, item, parent=None):
        basesavewidget.BaseSaveWidget.__init__(self, item, parent=parent)
        self._hideSelectionSetButton()
        self.ui.thumbnailButton.setToolTip(
            "Click to capture a thumbnail from the usdview viewport.")

    def close(self):
        self.setScriptJobEnabled(False)
        return basesavewidget.BaseSaveWidget.close(self)

    def thumbnailCapture(self, show=False):
        """Grab the usdview viewport as the item's thumbnail."""
        path = studiolibrary.tempPath("usdThumbnail", "thumbnail.jpg")
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        try:
            ok = _host().grabViewport(path)
        except Exception as error:
            ok = False
            logger.exception(error)
        if not ok:
            studiolibrary.widgets.MessageBox.critical(
                self.libraryWindow(),
                "Error while capturing thumbnail",
                "Could not grab the viewport.",
            )
            return
        self.setThumbnailPath(path)


class UsdLoadWidget(_HostSelectionMixin, baseloadwidget.BaseLoadWidget):

    def __init__(self, item, parent=None):
        baseloadwidget.BaseLoadWidget.__init__(self, item, parent=parent)
        self._hideSelectionSetButton()

    def close(self):
        self.setScriptJobEnabled(False)
        return baseloadwidget.BaseLoadWidget.close(self)


class UsdBaseItem(baseitem.BaseItem):
    """Shared behaviour of the USD pose and animation items."""

    SAVE_WIDGET_CLASS = UsdSaveWidget
    LOAD_WIDGET_CLASS = UsdLoadWidget

    DATA_FILE = ""

    def __init__(self, *args, **kwargs):
        self._info = None
        baseitem.BaseItem.__init__(self, *args, **kwargs)

    # --- data -----------------------------------------------------------

    def transferPath(self):
        return os.path.join(self.path(), self.DATA_FILE)

    def transferObject(self):
        raise NotImplementedError(
            "USD items have no Maya transfer object.")

    def info(self):
        """The metadata saved in the item's .usda file."""
        if self._info is None:
            self._info = rig.itemInfo(self.transferPath())
        return self._info

    def setPath(self, path):
        self._info = None
        return baseitem.BaseItem.setPath(self, path)

    # --- loading --------------------------------------------------------

    def loadSchema(self):
        info = self.info()
        modified = self.itemData().get("modified")
        if modified:
            modified = studiolibrary.timeAgo(modified)

        count = int(info.get("controlCount", 0) or 0)
        contains = "%d Control%s" % (count, "" if count == 1 else "s")
        roots = info.get("roots") or []

        return [
            {"name": "infoGroup", "title": "Info", "type": "group",
             "order": 1},
            {"name": "name", "value": self.name()},
            {"name": "owner", "value": info.get("owner", "")},
            {"name": "created", "value": modified},
            {"name": "contains", "value": contains},
            {"name": "rig", "value": ", ".join(roots) or "-"},
            {"name": "comment",
             "value": info.get("comment") or "No comment"},
            {"name": "optionsGroup", "title": "Options", "type": "group",
             "order": 2},
            {
                "name": "selectionOnly",
                "title": "Selection only",
                "type": "bool",
                "inline": True,
                "default": False,
                "persistent": True,
                "persistentKey": "UsdBaseItem",
                "label": {"name": ""},
            },
        ]

    def loadValidator(self, **values):
        self._currentLoadValues = values
        return []

    def loadFromCurrentValues(self):
        try:
            result = self.load(**self._currentLoadValues)
        except Exception as error:
            self.showErrorDialog("Item Error", str(error))
            raise
        self._reportLoad(result)

    def doubleClicked(self):
        self.loadFromCurrentValues()

    def _reportLoad(self, result):
        if result is None:
            return
        _host().redraw()
        message = "Loaded %s" % result.summary()
        for warning in result.warnings:
            logger.warning(warning)
        if result.missing:
            logger.warning("Not found on the stage:\n  %s",
                           "\n  ".join(result.missing))
        if result.written == 0:
            if result.unmapped:
                text = ("No rig on the stage matches %s. Select a control "
                        "of the rig to load onto."
                        % ", ".join(Sdf.Path(r).name for r in result.unmapped))
            else:
                text = "Nothing was loaded: no matching controls found."
            self.showErrorDialog("Nothing loaded", text)
            return
        self.showToastMessage(message)

    def _loadArgs(self, values):
        host = _host()
        return dict(
            selection=host.selectedPrims(),
            selectionOnly=bool(values.get("selectionOnly")),
            undoStack=host.undoStack(),
        )

    # --- selecting the item's controls ----------------------------------

    def contextMenu(self, menu, items=None):
        action = QtWidgets.QAction("Select content", menu)
        action.triggered.connect(lambda *a: self.selectContent())
        menu.addAction(action)
        menu.addSeparator()
        studiolibrary.LibraryItem.contextMenu(self, menu, items=items)

    def selectContent(self, *args, **kwargs):
        host = _host()
        stage = host.stage()
        layer = rig.openLayer(self.transferPath())
        mapping = rig.resolveTargets(
            stage, rig.fileRoots(layer), host.selectedPrims())
        paths = []
        for filePath in rig.storedControlPaths(layer):
            path = rig.stagePathFor(filePath, mapping)
            if path is not None and stage.GetPrimAtPath(path):
                paths.append(path)
        host.setSelection(paths)

    # --- saving ---------------------------------------------------------

    @classmethod
    def showSaveWidget(cls, libraryWindow=None, item=None):
        """
        BaseItem.showSaveWidget, saving into the library root when no
        folder is selected rather than refusing to save.
        """
        item = item or cls()
        widget = cls.SAVE_WIDGET_CLASS(item=item, parent=libraryWindow)
        if libraryWindow:
            # Overwriting saves back into the item's own folder.
            if item.path():
                path = os.path.dirname(item.path())
            else:
                path = libraryWindow.selectedFolderPath() or libraryWindow.path()
            widget.setFolderPath(path)
            widget.setLibraryWindow(libraryWindow)
            libraryWindow.setCreateWidget(widget)
            libraryWindow.folderSelectionChanged.connect(widget.setFolderPath)
        return widget

    def saveSchema(self):
        return [
            {"name": "folder", "type": "path", "layout": "vertical",
             "visible": False},
            {"name": "name", "type": "string", "layout": "vertical"},
            {"name": "comment", "type": "text", "layout": "vertical"},
            {"name": "objects", "type": "objects",
             "label": {"visible": False}},
        ]

    def saveValidator(self, **kwargs):
        fields = []
        if not kwargs.get("folder"):
            fields.append({
                "name": "folder",
                "error": "No folder selected. Please select a destination "
                         "folder.",
            })
        if not kwargs.get("name"):
            fields.append({
                "name": "name",
                "error": "No name specified. Please set a name before "
                         "saving.",
            })

        try:
            controls = rig.collectControls(_host().selectedPrims())
        except RuntimeError:
            controls = []
        fields.append({
            "name": "objects",
            "value": [c.GetName() for c in controls],
            "error": "" if controls else
            "No controls selected. Select controls, or a rig root for "
            "the whole rig.",
        })
        return fields

    def save(self, thumbnail="", **kwargs):
        # BaseItem.save copies the thumbnail into the item folder.
        if not os.path.isdir(self.path()):
            os.makedirs(self.path())
        baseitem.BaseItem.save(self, thumbnail=thumbnail, **kwargs)

        controls = rig.collectControls(_host().selectedPrims())
        metadata = {
            "owner": studiolibrary.user(),
            "comment": kwargs.get("comment", "") or "",
        }
        self.saveData(controls, metadata, **kwargs)
        self._info = None

    def saveData(self, controls, metadata, **kwargs):
        raise NotImplementedError


class UsdPoseItem(UsdBaseItem):

    NAME = "USD Pose"
    TYPE = NAME
    EXTENSION = ".usdpose"
    ICON_PATH = os.path.join(_ICONS, "pose.png")
    DATA_FILE = "pose.usda"

    def loadSchema(self):
        schema = UsdBaseItem.loadSchema(self)
        schema.extend([
            {
                "name": "key",
                "title": "Key",
                "type": "bool",
                "inline": True,
                "default": True,
                "persistent": True,
                "label": {"name": ""},
            },
        ])
        return schema

    def load(self, **values):
        host = _host()
        mode = rig.WRITE_ANIMATION if values.get("key", True) \
            else rig.WRITE_DEFAULT
        return rig.loadPose(
            host.stage(),
            self.transferPath(),
            host.currentTime(),
            mode=mode,
            **self._loadArgs(values)
        )

    def saveData(self, controls, metadata, **kwargs):
        rig.savePose(self.transferPath(), controls, _host().currentTime(),
                     metadata=metadata)


class UsdAnimItem(UsdBaseItem):

    NAME = "USD Animation"
    TYPE = NAME
    EXTENSION = ".usdanim"
    ICON_PATH = os.path.join(_ICONS, "animation.png")
    DATA_FILE = "anim.usda"

    def imageSequencePath(self):
        """The preview frames, as Maya animation items keep them."""
        return self.path() + "/sequence"

    def loadSchema(self):
        schema = UsdBaseItem.loadSchema(self)
        info = self.info()
        start = info.get("startFrame", 0)
        end = info.get("endFrame", 0)
        schema.insert(5, {"name": "range",
                          "value": "%g - %g" % (start, end)})
        schema.extend([
            {
                "name": "currentTime",
                "title": "At current frame",
                "type": "bool",
                "inline": True,
                "default": True,
                "persistent": True,
                "label": {"name": ""},
            },
            {
                "name": "option",
                "type": "enum",
                "default": "replace",
                "items": ["replace", "merge"],
                "persistent": True,
            },
        ])
        return schema

    def load(self, **values):
        host = _host()
        startFrame = None
        if values.get("currentTime", True):
            time = host.currentTime()
            if not time.IsDefault():
                startFrame = time.GetValue()
        return rig.loadAnim(
            host.stage(),
            self.transferPath(),
            startFrame=startFrame,
            replace=values.get("option", "replace") == "replace",
            **self._loadArgs(values)
        )

    def saveSchema(self):
        try:
            start, end = _host().frameRange()
        except RuntimeError:
            start, end = 1, 1
        schema = UsdBaseItem.saveSchema(self)
        schema[3:3] = [
            {
                "name": "frameRange",
                "type": "range",
                "layout": "vertical",
                "default": [start, end],
                "actions": [
                    {
                        "name": "From playback range",
                        "callback": self._playbackRange,
                    },
                ],
            },
            {
                "name": "bake",
                "type": "bool",
                "default": False,
                "persistent": True,
                "inline": True,
                "label": {"name": ""},
            },
        ]
        return schema

    def _playbackRange(self):
        start, end = _host().frameRange()
        return [start, end]

    def saveValidator(self, **kwargs):
        fields = UsdBaseItem.saveValidator(self, **kwargs)
        start, end = kwargs.get("frameRange") or [None, None]
        if start is None or end is None or float(end) < float(start):
            fields.append({
                "name": "frameRange",
                "error": "Set a valid frame range.",
            })
        return fields

    def saveData(self, controls, metadata, **kwargs):
        start, end = kwargs.get("frameRange")
        rig.saveAnim(self.transferPath(), controls, float(start), float(end),
                     bake=bool(kwargs.get("bake")), metadata=metadata)
