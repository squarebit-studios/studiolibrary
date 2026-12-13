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
Studio Library for USD: save and load usdRig poses and animation as .usda.

From usdview (with the plugin in studiolibraryusd/usdview on
PXR_PLUGINPATH_NAME) use RigExec > Studio Library. From a script:

    import studiolibraryusd
    studiolibraryusd.show(usdviewApi)
"""

import os

ITEM_REGISTRY = [
    "studiolibraryusd.items.UsdPoseItem",
    "studiolibraryusd.items.UsdAnimItem",
    "studiolibrary.folderitem.FolderItem",
]

# Set this to a folder to open that library the first time.
LIBRARY_PATH_ENV = "STUDIO_LIBRARY_USD_PATH"

WINDOW_NAME = "USD"


def configure():
    """
    Point Studio Library at the USD items instead of the Maya ones, and
    turn off the update check (no network calls from inside usdview).
    """
    import studiolibrary
    from studiolibrary import utils
    studiolibrary.config.set("itemRegistry", list(ITEM_REGISTRY))
    studiolibrary.config.set("checkForUpdatesEnabled", False)
    utils.clearRegisteredItems()
    studiolibrary.registerItems()

    from . import usdpreferences  # noqa: F401  the USD Preferences section


def show(usdviewApi=None, path=None):
    """
    Show the Studio Library window for USD.

    :param usdviewApi: usdview's plugin API; None keeps the current host.
    :param path: library folder; defaults to $STUDIO_LIBRARY_USD_PATH or
        the last library used.
    :rtype: studiolibrary.LibraryWindow
    """
    from . import host
    if usdviewApi is not None:
        host.setCurrent(host.UsdviewHost(usdviewApi))

    configure()

    from . import window
    path = path or os.environ.get(LIBRARY_PATH_ENV, "")
    return window.UsdLibraryWindow.instance(
        name=WINDOW_NAME, path=path, show=True)
