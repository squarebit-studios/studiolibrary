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
Tests for the Modern look and the Preferences window. Needs Qt; runs
offscreen:

    QT_QPA_PLATFORM=offscreen python -m unittest discover -s src/studiolibrary/tests -t src
"""

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from studiovendor.Qt import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import studiolibrary  # noqa: E402
from studiolibrary import preferences  # noqa: E402
from studiolibrary import librarywindow  # noqa: E402
from studiolibrary.widgets import Theme, PreferencesWidget  # noqa: E402


class _Temp(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl_prefs_")
        self._settingsPath = studiolibrary.config.get("settingsPath")
        studiolibrary.config.set(
            "settingsPath", os.path.join(self.tmp, "LibraryWidget.json"))

    def tearDown(self):
        studiolibrary.config.set("settingsPath", self._settingsPath)
        shutil.rmtree(self.tmp, ignore_errors=True)


class ThemeTests(unittest.TestCase):

    def test_modern_is_the_default(self):
        theme = Theme()
        self.assertEqual(theme.look(), Theme.LOOK_MODERN)
        self.assertEqual(theme.backgroundColor().rgb(),
                         Theme.MODERN_BACKGROUND_COLOR.rgb())

    def test_classic_is_the_original_look(self):
        import studioqt
        theme = Theme()
        theme.setLook(Theme.LOOK_CLASSIC)
        self.assertEqual(theme.accentColor().getRgb()[:3], (60, 160, 210))
        self.assertEqual(theme.backgroundColor().getRgb()[:3], (50, 50, 60))
        original = studiolibrary.resource.get("css", "default.css")
        expected = studioqt.StyleSheet.format(
            studioqt.StyleSheet.read(original), options=theme.options(),
            dpi=theme.dpi())
        self.assertEqual(theme.styleSheet(), expected)

    def test_each_look_keeps_its_own_colors(self):
        theme = Theme()
        theme.setAccentColor("rgb(200, 50, 50)")
        theme.setLook(Theme.LOOK_CLASSIC)
        self.assertEqual(theme.accentColor().getRgb()[:3], (60, 160, 210))
        theme.setAccentColor("rgb(10, 200, 10)")
        theme.setLook(Theme.LOOK_MODERN)
        self.assertEqual(theme.accentColor().getRgb()[:3], (200, 50, 50))

        copy = Theme()
        copy.setSettings(theme.settings())
        self.assertEqual(copy.accentColor().getRgb()[:3], (200, 50, 50))
        copy.setLook(Theme.LOOK_CLASSIC)
        self.assertEqual(copy.accentColor().getRgb()[:3], (10, 200, 10))

    def test_old_settings_are_the_classic_colors(self):
        theme = Theme()
        theme.setSettings({"accentColor": "rgb(1, 2, 3)",
                           "backgroundColor": "rgb(4, 5, 6)"})
        self.assertEqual(theme.look(), Theme.LOOK_MODERN)
        self.assertEqual(theme.backgroundColor().rgb(),
                         Theme.MODERN_BACKGROUND_COLOR.rgb())
        theme.setLook(Theme.LOOK_CLASSIC)
        self.assertEqual(theme.accentColor().getRgb()[:3], (1, 2, 3))
        self.assertEqual(theme.backgroundColor().getRgb()[:3], (4, 5, 6))

    def test_classic_is_kept(self):
        theme = Theme()
        theme.setSettings({"look": "Classic",
                           "accentColor": "rgb(60, 160, 210)",
                           "backgroundColor": "rgb(50, 50, 60)"})
        self.assertEqual(theme.look(), Theme.LOOK_CLASSIC)
        self.assertEqual(theme.backgroundColor().getRgb()[:3], (50, 50, 60))

    def test_stylesheets_have_no_unfilled_tokens(self):
        for look in Theme.LOOKS:
            theme = Theme()
            theme.setLook(look)
            sheet = theme.styleSheet()
            self.assertNotIn("SL_", sheet, look)
            self.assertEqual("Roboto" in sheet, look == Theme.LOOK_MODERN)


class StoredPreferenceTests(_Temp):

    def setUp(self):
        _Temp.setUp(self)
        preferences.register(
            preferences.Preference("test/count", "Test", "Count",
                                   preferences.INT, 3, "A number."),
            preferences.Preference("test/mode", "Test", "Mode",
                                   preferences.CHOICE, "a", "A choice.",
                                   choices=(("a", "A"), ("b", "B"))),
        )

    def tearDown(self):
        preferences.unregister("test/count", "test/mode")
        _Temp.tearDown(self)

    def test_values_are_kept_and_reset(self):
        self.assertEqual(preferences.value("test/count"), 3)
        heard = []
        preferences.addListener(lambda k, v: heard.append((k, v)))
        try:
            preferences.setValue("test/count", "7")
        finally:
            preferences._listeners[:] = []
        self.assertEqual(preferences.value("test/count"), 7)
        self.assertEqual(heard, [("test/count", 7)])
        self.assertTrue(os.path.exists(preferences.path()))
        self.assertFalse(preferences.isDefault("test/count"))
        preferences.reset("test/count")
        self.assertTrue(preferences.isDefault("test/count"))

    def test_a_choice_outside_its_choices_is_the_default(self):
        preferences.setValue("test/mode", "z")
        self.assertEqual(preferences.value("test/mode"), "a")

    def test_search_matches_every_word(self):
        pref = preferences.get("test/count")
        self.assertTrue(preferences.matches(pref, ["count", "number"]))
        self.assertFalse(preferences.matches(pref, ["count", "color"]))


class WindowTests(_Temp):

    def setUp(self):
        _Temp.setUp(self)
        self.library = os.path.join(self.tmp, "library")
        os.makedirs(self.library)
        self.window = librarywindow.LibraryWindow(
            name="PrefsTest", path=self.library)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        _Temp.tearDown(self)

    def test_window_preferences_set_the_window(self):
        preferences.setValue("look", "Classic", self.window)
        self.assertEqual(self.window.theme().look(), "Classic")
        self.assertTrue(preferences.isDefault("accentColor", self.window))

        preferences.setValue("sidebarWidgetVisible", False, self.window)
        self.assertFalse(self.window.isFoldersWidgetVisible())

        preferences.setValue("itemSize", 120, self.window)
        self.assertEqual(self.window.itemsWidget().zoomAmount(), 120)

    def test_the_dialog_shows_and_searches_every_section(self):
        dialog = PreferencesWidget(libraryWindow=self.window)
        names = [dialog.sections.item(i).text()
                 for i in range(dialog.sections.count())]
        for name in ("Look", "Library", "Layout", "Items", "Advanced"):
            self.assertIn(name, names)

        dialog.search.setText("accent")
        dialog._applyFilter()
        shown = [r.pref.key for r in dialog._rows if not r.isHidden()]
        self.assertIn("accentColor", shown)
        self.assertNotIn("debug", shown)

        dialog.search.setText("no such setting at all")
        dialog._applyFilter()
        self.assertFalse(dialog.noMatches.isHidden())

        row = [r for r in dialog._rows if r.pref.key == "look"][0]
        row.editor.setCurrentIndex(row.editor.findData("Classic"))
        self.assertEqual(self.window.theme().look(), "Classic")
        self.assertFalse(row.resetButton.isHidden())
        row.resetButton.click()
        self.assertEqual(self.window.theme().look(), "Modern")
        dialog.close()

    def test_search_dims_sections_with_nothing_found(self):
        dialog = PreferencesWidget(libraryWindow=self.window)
        dialog.selectSection("Items")
        dialog.search.setText("accent")
        dialog._searchNow()
        enabled = dict(
            (dialog.sections.item(i).text(),
             bool(dialog.sections.item(i).flags() & QtCore.Qt.ItemIsEnabled))
            for i in range(dialog.sections.count()))
        self.assertTrue(enabled["Look"])
        self.assertFalse(enabled["Advanced"])
        dialog.search.setText("")
        dialog._searchNow()
        self.assertEqual(dialog.sections.currentItem().text(), "Items")
        self.assertTrue(all(
            dialog.sections.item(i).flags() & QtCore.Qt.ItemIsEnabled
            for i in range(dialog.sections.count())))
        dialog.close()

    def test_a_missing_library_folder_is_refused_in_its_row(self):
        dialog = PreferencesWidget(libraryWindow=self.window)
        before = self.window.path()
        row = [r for r in dialog._rows if r.pref.key == "path"][0]
        dialog.setValue(row.pref, os.path.join(self.tmp, "nope"))
        self.assertEqual(self.window.path(), before)
        self.assertFalse(row.error.isHidden())
        self.assertIn("No such folder", row.error.text())
        dialog.setValue(row.pref, self.library)
        self.assertTrue(row.error.isHidden())
        dialog.close()

    def test_buttons_are_icons_with_tooltips(self):
        dialog = PreferencesWidget(libraryWindow=self.window)
        buttons = dialog.findChildren(QtWidgets.QAbstractButton)
        for button in buttons:
            if isinstance(button, QtWidgets.QCheckBox):
                continue
            # Qt's own: a line edit's clear button, spin box arrows.
            if isinstance(button.parentWidget(), (
                    QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)):
                continue
            if button.objectName() == "colorButton" or \
                    type(button).__name__ == "ColorButton":
                continue
            self.assertEqual(button.text(), "", button.objectName())
            self.assertTrue(button.toolTip(), button.objectName())
            self.assertFalse(button.icon().isNull(), button.objectName())
        self.assertNotIn("USD", [dialog.sections.item(i).text()
                                 for i in range(dialog.sections.count())])
        dialog.close()

    def test_showing_twice_brings_back_the_same_window(self):
        first = self.window.showPreferences()
        second = self.window.showPreferences("Layout")
        self.assertIs(first, second)
        self.assertEqual(second.sections.currentItem().text(), "Layout")
        second.close()


if __name__ == "__main__":
    unittest.main()
