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
USD Pose and USD Animation items for Maya.

They save like the Maya Pose and Animation items, then convert what was
saved into a USD Pose (.usdpose) or USD Animation (.usdanim) for a usdRig
rig, the same items usdRig's Studio Library loads. The Maya data is kept
in the item's `maya` folder, so Maya can load the item back.

Controls are matched by name onto the target rig chosen in the save
panel (default: usdRig's biped, or $STUDIO_LIBRARY_USD_TARGET). See
studiolibraryusd.export for where the conversion runs.
"""

import os
import shutil
import logging

from studiolibrarymaya import animitem
from studiolibrarymaya import poseitem
from studiolibrarymaya import baseloadwidget

from studiolibraryusd import export
from studiolibraryusd import usdpreferences  # noqa: F401  Preferences > USD


logger = logging.getLogger(__name__)

MAYA_FOLDER = "maya"


class _UsdExportMixin(object):
    """What the Maya USD items share."""

    def mayaPath(self):
        """The folder that holds the Maya data inside the item."""
        return os.path.join(self.path(), MAYA_FOLDER)

    def hasMayaData(self):
        return os.path.exists(self.transferPath())

    def _usdOnlyMessage(self):
        return ("This item was saved in usdRig and has no Maya data. "
                "Load it in usdRig.")

    def _targetField(self):
        return {
            "name": "targetRig",
            "title": "Target rig",
            "type": "path",
            "layout": "vertical",
            "default": export.defaultTarget(),
            "persistent": True,
        }

    def _withTargetField(self, schema):
        """The save schema with the target rig field before the comment."""
        schema = list(schema)
        names = [field.get("name") for field in schema]
        index = names.index("comment") if "comment" in names else len(schema)
        schema.insert(index, self._targetField())
        return schema

    def _targetErrors(self, **kwargs):
        target = kwargs.get("targetRig")
        if not target:
            return [{"name": "targetRig",
                     "error": "No target rig. Choose the usdRig stage "
                              "whose controls this is for."}]
        if not os.path.exists(target):
            return [{"name": "targetRig",
                     "error": "Target rig not found: %s" % target}]
        return [{"name": "targetRig", "error": ""}]

    def _usdOnlySchema(self):
        return [
            {"name": "infoGroup", "title": "Info", "type": "group",
             "order": 1},
            {"name": "name", "value": self.name()},
            {"name": "comment", "value": self._usdOnlyMessage()},
        ]

    def _convert(self, **kwargs):
        """Write the USD data from the Maya data in mayaPath()."""
        import maya.cmds
        metadata = {
            "comment": kwargs.get("comment") or "",
            "source": maya.cmds.file(query=True, sceneName=True) or "",
        }
        report = export.convertItem(
            self.mayaPath(), kwargs.get("targetRig"), self.path(),
            metadata=metadata)
        # The converter copied the preview frames into the item.
        sequence = os.path.join(self.mayaPath(), "sequence")
        if os.path.isdir(sequence):
            shutil.rmtree(sequence)
        logger.info("USD export %s\n%s", self.path(), report)
        return report

    def loadValidator(self, **values):
        if not self.hasMayaData():
            return []
        return super(_UsdExportMixin, self).loadValidator(**values)

    def load(self, **kwargs):
        if not self.hasMayaData():
            raise IOError(self._usdOnlyMessage())
        return super(_UsdExportMixin, self).load(**kwargs)

    def selectContent(self, namespaces=None, **kwargs):
        if not self.hasMayaData():
            raise IOError(self._usdOnlyMessage())
        return super(_UsdExportMixin, self).selectContent(
            namespaces=namespaces, **kwargs)


class UsdPoseItem(_UsdExportMixin, poseitem.PoseItem):

    NAME = "USD Pose"
    TYPE = NAME
    EXTENSION = ".usdpose"
    ICON_PATH = poseitem.PoseItem.ICON_PATH

    def transferPath(self):
        return os.path.join(self.mayaPath(), self.TRANSFER_BASENAME)

    def createLoadWidget(self, parent=None):
        if not self.hasMayaData():
            return baseloadwidget.BaseLoadWidget(item=self, parent=parent)
        return super(UsdPoseItem, self).createLoadWidget(parent)

    def loadSchema(self):
        if not self.hasMayaData():
            return self._usdOnlySchema()
        return super(UsdPoseItem, self).loadSchema()

    def saveSchema(self):
        return self._withTargetField(super(UsdPoseItem, self).saveSchema())

    def saveValidator(self, **kwargs):
        fields = super(UsdPoseItem, self).saveValidator(**kwargs)
        return fields + self._targetErrors(**kwargs)

    def save(self, objects, **kwargs):
        if not os.path.isdir(self.mayaPath()):
            os.makedirs(self.mayaPath())
        super(UsdPoseItem, self).save(objects, **kwargs)
        self._convert(**kwargs)


class UsdAnimItem(_UsdExportMixin, animitem.AnimItem):

    NAME = "USD Animation"
    TYPE = NAME
    EXTENSION = ".usdanim"
    ICON_PATH = animitem.AnimItem.ICON_PATH

    def transferPath(self):
        return self.mayaPath()

    def loadSchema(self):
        if not self.hasMayaData():
            return self._usdOnlySchema()
        return super(UsdAnimItem, self).loadSchema()

    def saveSchema(self):
        schema = super(UsdAnimItem, self).saveSchema()
        # The converter reads Maya ASCII.
        schema = [field for field in schema
                  if field.get("name") != "fileType"]
        return self._withTargetField(schema)

    def saveValidator(self, **kwargs):
        fields = super(UsdAnimItem, self).saveValidator(**kwargs)
        return fields + self._targetErrors(**kwargs)

    def save(self, objects, sequencePath="", **kwargs):
        if not os.path.isdir(self.mayaPath()):
            os.makedirs(self.mayaPath())
        kwargs["fileType"] = "mayaAscii"
        super(UsdAnimItem, self).save(
            objects, sequencePath=sequencePath, **kwargs)
        self._convert(**kwargs)
