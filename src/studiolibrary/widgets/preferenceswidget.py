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
The Preferences window: every setting in studiolibrary.preferences.

Laid out like nxt_editor's and the Squarebit tools' Preferences: the
sections down the left, the chosen section's preferences on the right,
each with what it does and a Reset when it is not at its default, and a
search across all of them. A change is made straight away.
"""

import functools
import html
import logging

from studiovendor.Qt import QtCore, QtGui, QtWidgets

from studiolibrary import preferences


logger = logging.getLogger(__name__)

SEARCH_DELAY_MS = 200
EDITOR_WIDTH = 240


def _marked(text, words):
    """`text` as HTML, with the search words in bold."""
    out = html.escape(text, quote=False)
    for word in sorted(set(words), key=len, reverse=True):
        if not word:
            continue
        lower = out.lower()
        index = lower.find(word)
        parts = []
        start = 0
        while index != -1:
            parts.append(out[start:index])
            parts.append("<b><u>%s</u></b>" % out[index:index + len(word)])
            start = index + len(word)
            index = lower.find(word, start)
        parts.append(out[start:])
        out = "".join(parts)
    return out


class ColorButton(QtWidgets.QPushButton):
    """A swatch that opens a color dialog."""

    colorChanged = QtCore.Signal(str)

    def __init__(self, parent=None):
        QtWidgets.QPushButton.__init__(self, parent)
        self._color = QtGui.QColor()
        self.setFixedSize(56, 24)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.clicked.connect(self._choose)

    def setColor(self, text):
        import studioqt
        self._color = studioqt.Color.fromString(text)
        self.setStyleSheet(
            "ColorButton { background-color: rgb(%d, %d, %d); padding: 0px; "
            "min-width: 56px; max-width: 56px; min-height: 22px; "
            "max-height: 22px; border-radius: 6px; "
            "border: 1px solid rgba(255, 255, 255, 60); }"
            % (self._color.red(), self._color.green(), self._color.blue()))

    def _choose(self):
        dialog = QtWidgets.QColorDialog(self._color, self.window())
        dialog.setWindowTitle("Choose a Color")
        dialog.currentColorChanged.connect(self._preview)
        original = QtGui.QColor(self._color)
        if dialog.exec_():
            self._emit(dialog.selectedColor())
        else:
            self._emit(original)

    def _preview(self, color):
        if color.isValid():
            self._emit(color)

    def _emit(self, color):
        self.colorChanged.emit(
            "rgba(%d, %d, %d, %d)" % (color.red(), color.green(),
                                      color.blue(), 255))


class PathEdit(QtWidgets.QWidget):
    """A path field with a Browse button."""

    pathChanged = QtCore.Signal(str)

    def __init__(self, fileFilter="", parent=None):
        QtWidgets.QWidget.__init__(self, parent)
        self._fileFilter = fileFilter
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.edit = QtWidgets.QLineEdit(self)
        self.edit.editingFinished.connect(
            lambda: self.pathChanged.emit(self.edit.text()))
        browse = QtWidgets.QPushButton("Browse", self)
        browse.setObjectName("browseButton")
        browse.clicked.connect(self._browse)
        layout.addWidget(self.edit, 1)
        layout.addWidget(browse)

    def setPath(self, text):
        self.edit.setText(text or "")
        self.edit.setToolTip(text or "")

    def _browse(self):
        current = self.edit.text()
        if self._fileFilter is None or self._fileFilter == "":
            path = QtWidgets.QFileDialog.getExistingDirectory(
                self.window(), "Choose a Folder", current)
        else:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self.window(), "Choose a File", current, self._fileFilter)
        if path:
            self.setPath(path)
            self.pathChanged.emit(path)


class PreferenceRow(QtWidgets.QFrame):
    """One preference: its name, what it does, its editor and a Reset."""

    def __init__(self, pref, dialog, parent=None):
        QtWidgets.QFrame.__init__(self, parent)
        self.pref = pref
        self._dialog = dialog

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(12)

        text = QtWidgets.QVBoxLayout()
        text.setSpacing(2)
        self.title = QtWidgets.QLabel(self)
        self.title.setObjectName("title")
        self.title.setTextFormat(QtCore.Qt.RichText)
        self.about = QtWidgets.QLabel(self)
        self.about.setObjectName("about")
        self.about.setTextFormat(QtCore.Qt.RichText)
        self.mark([])
        self.about.setWordWrap(True)
        text.addWidget(self.title)
        text.addWidget(self.about)
        layout.addLayout(text, 1)

        self.editor = self._makeEditor()
        holder = QtWidgets.QWidget(self)
        holder.setObjectName("editorHolder")
        holder.setStyleSheet("#editorHolder { background: transparent; }")
        holderLayout = QtWidgets.QHBoxLayout(holder)
        holderLayout.setContentsMargins(0, 0, 0, 0)
        holderLayout.addStretch(1)
        holderLayout.addWidget(self.editor)
        holder.setFixedWidth(EDITOR_WIDTH)
        layout.addWidget(holder, 0, QtCore.Qt.AlignVCenter)

        self.resetButton = QtWidgets.QPushButton("Reset", self)
        self.resetButton.setObjectName("resetButton")
        self.resetButton.setToolTip("Set back to the default")
        self.resetButton.clicked.connect(self._reset)
        self.resetButton.setFixedWidth(64)
        layout.addWidget(self.resetButton, 0, QtCore.Qt.AlignVCenter)
        if pref.kind == preferences.ACTION:
            self.resetButton.setVisible(False)

        self.showValue()

    # -- editors -------------------------------------------------------------

    def _makeEditor(self):
        pref = self.pref
        kind = pref.kind
        if kind == preferences.BOOL:
            editor = QtWidgets.QCheckBox(self)
            editor.toggled.connect(self._changed)
        elif kind == preferences.CHOICE:
            editor = QtWidgets.QComboBox(self)
            for value, label in pref.choices:
                editor.addItem(label, value)
            editor.currentIndexChanged.connect(
                lambda index: self._changed(editor.itemData(index)))
            editor.setMinimumWidth(160)
        elif kind == preferences.INT:
            editor = QtWidgets.QSpinBox(self)
            editor.setRange(int(pref.low), int(pref.high))
            editor.setSingleStep(int(pref.step))
            editor.setKeyboardTracking(False)
            editor.valueChanged.connect(self._changed)
            editor.setMinimumWidth(90)
        elif kind == preferences.FLOAT:
            editor = QtWidgets.QDoubleSpinBox(self)
            editor.setRange(float(pref.low), float(pref.high))
            editor.setSingleStep(float(pref.step))
            editor.setKeyboardTracking(False)
            editor.valueChanged.connect(self._changed)
            editor.setMinimumWidth(90)
        elif kind == preferences.PATH:
            editor = PathEdit(pref.fileFilter, self)
            editor.edit.setPlaceholderText(pref.placeholder or "")
            editor.pathChanged.connect(self._changed)
            editor.setFixedWidth(EDITOR_WIDTH)
        elif kind == preferences.COLOR:
            editor = ColorButton(self)
            editor.colorChanged.connect(self._changed)
        elif kind == preferences.ACTION:
            editor = QtWidgets.QPushButton(pref.label, self)
            editor.clicked.connect(lambda: self._dialog.run(self.pref))
        else:
            editor = QtWidgets.QLineEdit(self)
            editor.setPlaceholderText(pref.placeholder or "")
            editor.editingFinished.connect(
                lambda: self._changed(editor.text()))
            editor.setFixedWidth(EDITOR_WIDTH)
        return editor

    def showValue(self):
        """Show the current value without setting it."""
        pref = self.pref
        if pref.kind == preferences.ACTION:
            return
        value = self._dialog.value(pref)
        editor = self.editor
        blocked = editor.blockSignals(True)
        try:
            if pref.kind == preferences.BOOL:
                editor.setChecked(bool(value))
            elif pref.kind == preferences.CHOICE:
                index = editor.findData(value)
                editor.setCurrentIndex(max(index, 0))
            elif pref.kind in (preferences.INT, preferences.FLOAT):
                editor.setValue(value)
            elif pref.kind == preferences.PATH:
                editor.setPath(value)
            elif pref.kind == preferences.COLOR:
                editor.setColor(value)
            else:
                editor.setText(value or "")
        finally:
            editor.blockSignals(blocked)
        self.resetButton.setVisible(not self._dialog.isDefault(pref))

    def _changed(self, value):
        self._dialog.setValue(self.pref, value)

    def _reset(self):
        self._dialog.reset(self.pref)

    # -- search ------------------------------------------------------------

    def matches(self, words):
        return preferences.matches(self.pref, words)

    def mark(self, words):
        self.title.setText(_marked(self.pref.label, words))
        self.about.setText(_marked(self.pref.description, words))


class PreferencesWidget(QtWidgets.QDialog):
    """Edit > Preferences for Studio Library."""

    def __init__(self, libraryWindow=None, parent=None):
        QtWidgets.QDialog.__init__(self, parent or libraryWindow)
        self._window = libraryWindow
        self._rows = []
        self._sectionWidgets = {}

        self.setObjectName("preferencesWidget")
        self.setWindowTitle("Studio Library Preferences")
        self.resize(860, 600)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(12, 12, 12, 8)
        self.search = QtWidgets.QLineEdit(self)
        self.search.setObjectName("searchEdit")
        self.search.setPlaceholderText("Search preferences")
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search)
        layout.addLayout(top)

        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sections = QtWidgets.QListWidget(self)
        self.sections.setObjectName("sections")
        self.sections.setFixedWidth(180)
        self.sections.setFocusPolicy(QtCore.Qt.NoFocus)
        body.addWidget(self.sections)

        self.scroll = QtWidgets.QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.page = QtWidgets.QWidget()
        self.page.setObjectName("page")
        self.pageLayout = QtWidgets.QVBoxLayout(self.page)
        self.pageLayout.setContentsMargins(18, 8, 18, 18)
        self.pageLayout.setSpacing(8)
        self.scroll.setWidget(self.page)
        body.addWidget(self.scroll, 1)
        layout.addLayout(body, 1)

        bottom = QtWidgets.QHBoxLayout()
        bottom.setContentsMargins(12, 8, 12, 12)
        bottom.addStretch(1)
        close = QtWidgets.QPushButton("Close", self)
        close.setObjectName("acceptButton")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        layout.addLayout(bottom)

        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SEARCH_DELAY_MS)
        self._timer.timeout.connect(self._applyFilter)
        self.search.textChanged.connect(lambda _: self._timer.start())

        self.fill()
        self.sections.currentRowChanged.connect(self._showSection)
        if self.sections.count():
            self.sections.setCurrentRow(0)

        preferences.addListener(self._preferenceChanged)
        if libraryWindow is not None and libraryWindow.theme():
            libraryWindow.theme().updated.connect(self._refresh)

    # -- building ----------------------------------------------------------

    def fill(self):
        """One block per section: a title, then its rows."""
        for name in preferences.sections():
            self.sections.addItem(name)
            block = QtWidgets.QWidget(self.page)
            block.setObjectName("page")
            blockLayout = QtWidgets.QVBoxLayout(block)
            blockLayout.setContentsMargins(0, 8, 0, 8)
            blockLayout.setSpacing(8)
            title = QtWidgets.QLabel(name, block)
            title.setObjectName("sectionTitle")
            blockLayout.addWidget(title)
            for pref in preferences.preferences():
                if pref.section != name:
                    continue
                row = PreferenceRow(pref, self, block)
                self._rows.append(row)
                blockLayout.addWidget(row)
            self.pageLayout.addWidget(block)
            self._sectionWidgets[name] = block

        self.noMatches = QtWidgets.QLabel("No preference matches.", self.page)
        self.noMatches.setObjectName("noMatches")
        self.noMatches.setAlignment(QtCore.Qt.AlignCenter)
        self.noMatches.setVisible(False)
        self.pageLayout.addWidget(self.noMatches)
        self.pageLayout.addStretch(1)

    # -- values ------------------------------------------------------------

    def value(self, pref):
        return preferences.value(pref.key, self._window)

    def isDefault(self, pref):
        return preferences.isDefault(pref.key, self._window)

    def setValue(self, pref, value):
        try:
            preferences.setValue(pref.key, value, self._window)
        except Exception as error:
            logger.exception(error)
            QtWidgets.QMessageBox.warning(self, "Preferences", str(error))
        self._saveWindowSettings(pref)
        self._refresh()

    def reset(self, pref):
        preferences.reset(pref.key, self._window)
        self._saveWindowSettings(pref)
        self._refresh()

    def run(self, pref):
        try:
            preferences.setValue(pref.key, None, self._window)
        except Exception as error:
            logger.exception(error)
            QtWidgets.QMessageBox.warning(self, "Preferences", str(error))
        self._refresh()

    def _saveWindowSettings(self, pref):
        if pref.get is not None and self._window is not None:
            try:
                self._window.saveSettings()
            except Exception:
                logger.exception("Cannot save the window settings")

    def _refresh(self, *args):
        for row in self._rows:
            row.showValue()

    def _preferenceChanged(self, key, value):
        self._refresh()

    # -- sections and search -------------------------------------------------

    def _showSection(self, index):
        if self.search.text().strip():
            return
        name = self.sections.item(index).text() if index >= 0 else None
        for section, widget in self._sectionWidgets.items():
            widget.setVisible(section == name)
        self.scroll.verticalScrollBar().setValue(0)

    def selectSection(self, name):
        for index in range(self.sections.count()):
            if self.sections.item(index).text() == name:
                self.sections.setCurrentRow(index)
                return True
        return False

    def _applyFilter(self):
        text = self.search.text().strip().lower()
        words = text.split()
        if not words:
            for row in self._rows:
                row.setVisible(True)
                row.mark([])
            self.noMatches.setVisible(False)
            self.sections.setEnabled(True)
            self._showSection(self.sections.currentRow())
            return

        self.sections.setEnabled(False)
        shown = 0
        for section, widget in self._sectionWidgets.items():
            count = 0
            for row in self._rows:
                if row.pref.section != section:
                    continue
                visible = row.matches(words)
                row.setVisible(visible)
                row.mark(words if visible else [])
                count += visible
            widget.setVisible(count > 0)
            shown += count
        self.noMatches.setVisible(shown == 0)

    def done(self, result):
        preferences.removeListener(self._preferenceChanged)
        QtWidgets.QDialog.done(self, result)


def showPreferences(libraryWindow=None, section=None):
    """Show the Preferences window, on `section` when given."""
    dialog = PreferencesWidget(libraryWindow=libraryWindow)
    if section:
        dialog.selectSection(section)
    dialog.show()
    dialog.raise_()
    return dialog
