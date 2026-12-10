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
usdview plugin: RigExec > Animation Editors > Studio Library.

Needs this folder on PXR_PLUGINPATH_NAME and PYTHONPATH, and the
studiolibrary `src` folder on PYTHONPATH (bin/usdview_studiolibrary.*
sets all three). Without usdRig's menu helper the command goes into a
top-level "Studio Library" menu instead.
"""

import logging
import os
import sys

from pxr import Tf
from pxr.Usdviewq.plugin import PluginContainer


logger = logging.getLogger(__name__)


def _EnsureSrcOnPath():
    """studiolibrary's src folder, two levels up from this file."""
    src = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if src not in sys.path:
        sys.path.append(src)


def _Show(usdviewApi):
    _EnsureSrcOnPath()
    try:
        import studiolibraryusd
        return studiolibraryusd.show(usdviewApi)
    except Exception:
        logger.exception("Could not open Studio Library")
        raise


class StudioLibraryContainer(PluginContainer):

    def registerPlugins(self, plugRegistry, plugCtx):
        self._show = plugRegistry.registerCommandPlugin(
            "StudioLibraryContainer.show",
            "Studio Library",
            _Show)

    def configureView(self, plugRegistry, plugUIBuilder):
        try:
            from usdRigViewMenu import AddToRigExecMenu
        except ImportError:
            plugUIBuilder.findOrCreateMenu("Studio Library").addItem(
                self._show)
            return
        # Between the Graph Editor (10) and the Control Picker (30).
        AddToRigExecMenu(plugUIBuilder, "Animation Editors", self._show, 20)


Tf.Type.Define(StudioLibraryContainer)
