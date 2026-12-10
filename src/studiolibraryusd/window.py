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
"""The Studio Library window, parented to the host application."""

from studiovendor.Qt import QtCore

from studiolibrary import librarywindow

from . import host


class UsdLibraryWindow(librarywindow.LibraryWindow):

    def __init__(self, parent=None, name="", path=""):
        if parent is None:
            try:
                parent = host.current().mainWindow()
            except RuntimeError:
                parent = None
        librarywindow.LibraryWindow.__init__(
            self, parent=parent, name=name, path=path)
        if parent is not None:
            # A child window: stays above usdview and closes with it,
            # without being embedded in its layout.
            self.setWindowFlags(QtCore.Qt.Window)
