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
Every setting a user can set, by section, for the Preferences window
(widgets/preferenceswidget.py), laid out like nxt_editor's and the
Squarebit tools' Edit > Preferences.

A preference is either the window's: read and set through `get` and
`set`, which take the library window, and kept in the window's settings
like everything else it remembers. Or it is kept here, in
Preferences.json beside the window settings, for code that has no window
to ask, such as the USD export. Tools add sections of their own::

    from studiolibrary import preferences
    preferences.register(preferences.Preference(
        "usd/targetRig", "USD", "Target Rig", preferences.PATH, "",
        "The usdRig stage exports map controls onto."))
    preferences.value("usd/targetRig")
"""

import os
import json
import logging
from collections import OrderedDict, namedtuple


logger = logging.getLogger(__name__)

BOOL, INT, FLOAT, TEXT, PATH, CHOICE, COLOR, ACTION = (
    "bool", "int", "float", "text", "path", "choice", "color", "action")

#: key: unique, and where a stored preference is kept. section: the page
#: it is on. kind: one of the kinds above. choices: (value, label) pairs
#: for a CHOICE. low, high, step: a number's range. get(window) and
#: set(window, value): a window preference's; None for a stored one. For
#: an ACTION, set(window) runs it and `label` names its button. keywords:
#: more words search finds it by. fileFilter: a PATH's file types; ""
#: picks a folder.
Preference = namedtuple("Preference", (
    "key", "section", "label", "kind", "default", "description",
    "choices", "low", "high", "step", "get", "set", "keywords",
    "fileFilter", "placeholder", "confirm", "validate", "icon",
))
Preference.__new__.__defaults__ = (
    (), 0, 100, 1, None, None, "", None, "", "", None, "")

FILE_NAME = "Preferences.json"

# Kept across a reload of this module, so sections registered as tools
# load are not lost.
try:
    _PREFERENCES  # noqa: B018
except NameError:
    _PREFERENCES = OrderedDict()

_listeners = []


def register(*prefs):
    """Add preferences, or replace those with the same key."""
    for pref in prefs:
        _PREFERENCES[pref.key] = pref


def unregister(*keys):
    for key in keys:
        _PREFERENCES.pop(key, None)


def preferences():
    """Every registered preference, in the order registered."""
    return list(_PREFERENCES.values())


def get(key):
    """The registered preference with this key, or None."""
    return _PREFERENCES.get(key)


def sections():
    """The section names, in the order their first preference came."""
    names = []
    for pref in _PREFERENCES.values():
        if pref.section not in names:
            names.append(pref.section)
    return names


def isStored(pref):
    """True for a preference kept in Preferences.json."""
    return pref.get is None and pref.kind != ACTION


# -- the stored preferences ----------------------------------------------------

def path():
    """Preferences.json, beside the window settings."""
    import studiolibrary
    folder = os.path.dirname(studiolibrary.settingsPath())
    return os.path.join(folder, FILE_NAME)


def _read():
    try:
        with open(path()) as handle:
            return json.load(handle)
    except (IOError, OSError, ValueError):
        return {}


def _write(data):
    filePath = path()
    folder = os.path.dirname(filePath)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(filePath, "w") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)


def default(pref, window=None):
    """The preference's default value."""
    if callable(pref.default):
        return pref.default(window)
    return pref.default


def coerce(pref, value):
    """`value` as the preference's kind, or its default."""
    try:
        if pref.kind == BOOL:
            if isinstance(value, str):
                return value.lower() in ("1", "true", "yes", "on")
            return bool(value)
        if pref.kind == INT:
            return int(value)
        if pref.kind == FLOAT:
            return float(value)
        if pref.kind == CHOICE:
            values = [c[0] for c in pref.choices]
            return value if value in values else default(pref)
        if value is None:
            return default(pref)
        return value
    except (TypeError, ValueError):
        return default(pref)


def value(key, window=None):
    """
    A preference's current value: the window's, for a window preference
    (its default without a window), else the stored value or the default.
    """
    pref = get(key)
    if pref is None:
        raise KeyError("No preference %r" % key)
    if pref.kind == ACTION:
        return None
    if pref.get is not None:
        if window is None:
            return default(pref)
        return pref.get(window)
    data = _read()
    if key in data:
        return coerce(pref, data[key])
    return default(pref)


class InvalidValue(ValueError):
    """A value a preference's validate() refused."""


def setValue(key, newValue, window=None):
    """
    Set a preference and tell the listeners. Raises InvalidValue, and
    sets nothing, when the preference's validate() refuses the value.
    """
    pref = get(key)
    if pref is None:
        raise KeyError("No preference %r" % key)
    if pref.kind == ACTION:
        pref.set(window)
        return
    newValue = coerce(pref, newValue)
    if pref.validate is not None:
        problem = pref.validate(newValue)
        if problem:
            raise InvalidValue(problem)
    if pref.set is not None:
        if window is not None:
            pref.set(window, newValue)
    else:
        data = _read()
        if newValue == default(pref):
            data.pop(key, None)
        else:
            data[key] = newValue
        _write(data)
    for listener in list(_listeners):
        try:
            listener(key, newValue)
        except Exception:
            logger.exception("Preference listener failed for %s", key)


def isDefault(key, window=None):
    pref = get(key)
    if pref is None or pref.kind == ACTION:
        return True
    current = value(key, window)
    initial = default(pref, window)
    if pref.kind == COLOR and current and initial:
        return _sameColor(current, initial)
    return current == initial


def _sameColor(a, b):
    def rgb(text):
        digits = [int(float(p)) for p in
                  text.replace("rgba", "").replace("rgb", "")
                  .strip("() ").split(",")[:3]]
        return tuple(digits)
    try:
        return rgb(a) == rgb(b)
    except (TypeError, ValueError):
        return a == b


def reset(key, window=None):
    pref = get(key)
    if pref is not None and pref.kind != ACTION:
        setValue(key, default(pref, window), window)


def addListener(callback):
    """callback(key, value) after any preference changes."""
    if callback not in _listeners:
        _listeners.append(callback)


def removeListener(callback):
    if callback in _listeners:
        _listeners.remove(callback)


def matches(pref, words):
    """True if every search word is in the preference's text."""
    text = " ".join((pref.section, pref.label, pref.description,
                     pref.keywords)).lower()
    return all(word in text for word in words)


# -- the library window's own preferences --------------------------------------

LOOK = "Look"
LIBRARY = "Library"
LAYOUT = "Layout"
ITEMS = "Items"
ADVANCED = "Advanced"

_SCALES = (("1.0", "Normal"), ("1.25", "Medium"), ("1.5", "Large"))


def _theme(window):
    return window.theme()


def _lookColor(index):
    def initial(window):
        if window is None:
            return ""
        from studiolibrary.widgets import Theme
        color = Theme.defaultColors(window.theme().look())[index]
        return "rgba(%d, %d, %d, %d)" % color.getRgb()
    return initial


def _setScale(window, text):
    window.setDpi(float(text))


def _scale(window):
    value = "%g" % window.dpi()
    for choice, _ in _SCALES:
        if float(choice) == float(value):
            return choice
    return _SCALES[0][0]


def _labels():
    from studiolibrary.widgets.itemswidget.item import LabelDisplayOption
    return tuple((v, v[0].upper() + v[1:]) for v in LabelDisplayOption.values())


def _existingFolder(value):
    if not value or not os.path.isdir(value):
        return "No such folder: %s" % (value or "(empty)")
    return ""


def _registerWindowPreferences():
    register(
        # Look ------------------------------------------------------------------
        Preference(
            "look", LOOK, "Look", CHOICE, "Modern",
            "Modern: dark greys with one accent color and rounded fields, "
            "like nxt and the Squarebit tools. Classic: Studio Library's "
            "original look, with the accent color across the top bar.",
            choices=(("Modern", "Modern"), ("Classic", "Classic")),
            get=lambda w: _theme(w).look(),
            set=lambda w, v: _theme(w).setLook(v),
            keywords="theme style dark modern classic"),
        Preference(
            "accentColor", LOOK, "Accent Color", COLOR, _lookColor(0),
            "The color of selections, the Apply button and anything active.",
            get=lambda w: _theme(w).accentColor().toString(),
            set=lambda w, v: _theme(w).setAccentColor(v),
            keywords="theme highlight selection"),
        Preference(
            "backgroundColor", LOOK, "Background Color", COLOR,
            _lookColor(1),
            "The color of the window. The Modern look shades its fields, "
            "buttons and borders from it.",
            get=lambda w: _theme(w).backgroundColor().toString(),
            set=lambda w, v: _theme(w).setBackgroundColor(v),
            keywords="theme dark light"),
        Preference(
            "scale", LOOK, "Interface Size", CHOICE, "1.0",
            "How large text, icons and controls are drawn.",
            choices=_SCALES, get=_scale, set=_setScale,
            keywords="dpi scale zoom font"),

        # Library ---------------------------------------------------------------
        Preference(
            "path", LIBRARY, "Library Folder", PATH, "",
            "The folder this library shows.",
            get=lambda w: w.path(), set=lambda w, v: w.setPath(v),
            fileFilter="", keywords="root location directory",
            validate=_existingFolder),
        Preference(
            "recursiveSearch", LIBRARY, "Recursive Search", BOOL, True,
            "Searching looks in every folder under the selected one, not "
            "only the folder itself.",
            get=lambda w: w.isRecursiveSearchEnabled(),
            set=lambda w, v: w.setRecursiveSearchEnabled(v),
            keywords="find subfolders"),
        Preference(
            "trashFolderVisible", LIBRARY, "Show Trash Folder", BOOL, False,
            "List the Trash folder, where deleted items go, in the sidebar.",
            get=lambda w: w.isTrashFolderVisible(),
            set=lambda w, v: w.setTrashFolderVisible(v),
            keywords="deleted"),
        Preference(
            "checkForUpdate", LIBRARY, "Check For Updates", BOOL, False,
            "Ask the Studio Library website whether a newer release is out.",
            get=lambda w: w.isCheckForUpdateEnabled(),
            set=lambda w, v: w.setCheckForUpdateEnabled(v),
            keywords="network version"),

        # Layout ----------------------------------------------------------------
        Preference(
            "menuBarWidgetVisible", LAYOUT, "Show Top Bar", BOOL, True,
            "The bar with the new item button, search and menus.",
            get=lambda w: w.isMenuBarWidgetVisible(),
            set=lambda w, v: w.setMenuBarWidgetVisible(v),
            keywords="menu toolbar search"),
        Preference(
            "sidebarWidgetVisible", LAYOUT, "Show Folders", BOOL, True,
            "The folder tree on the left.",
            get=lambda w: w.isFoldersWidgetVisible(),
            set=lambda w, v: w.setFoldersWidgetVisible(v),
            keywords="sidebar tree"),
        Preference(
            "previewWidgetVisible", LAYOUT, "Show Item Panel", BOOL, True,
            "The panel on the right with the selected item's preview, info "
            "and options.",
            get=lambda w: w.isPreviewWidgetVisible(),
            set=lambda w, v: w.setPreviewWidgetVisible(v),
            keywords="preview inspector"),
        Preference(
            "statusBarWidgetVisible", LAYOUT, "Show Status Bar", BOOL, True,
            "The line along the bottom with messages.",
            get=lambda w: w.isStatusBarWidgetVisible(),
            set=lambda w, v: w.setStatusBarWidgetVisible(v),
            keywords="messages"),

        # Items -----------------------------------------------------------------
        Preference(
            "itemSize", ITEMS, "Thumbnail Size", INT, 80,
            "How large the item thumbnails are.",
            low=10, high=200,
            get=lambda w: int(w.itemsWidget().zoomAmount()),
            set=lambda w, v: w.itemsWidget().setZoomAmount(v),
            keywords="thumbnail zoom icon"),
        Preference(
            "itemBorder", ITEMS, "Border", INT, 6,
            "The space between a thumbnail and the edge of its item.",
            low=0, high=20,
            get=lambda w: int(w.itemsWidget().padding()),
            set=lambda w, v: w.itemsWidget().setPadding(v),
            keywords="padding"),
        Preference(
            "itemSpacing", ITEMS, "Spacing", INT, 2,
            "The space between items.",
            low=0, high=50,
            get=lambda w: int(w.itemsWidget().spacing()),
            set=lambda w, v: w.itemsWidget().setSpacing(v),
            keywords="gap"),
        Preference(
            "itemLabels", ITEMS, "Labels", CHOICE, "label under item",
            "Where each item's name is drawn.",
            choices=_labels(),
            get=lambda w: w.itemsWidget().labelDisplayOption(),
            set=lambda w, v: w.itemsWidget().setLabelDisplayOption(v),
            keywords="names text"),

        # Advanced --------------------------------------------------------------
        Preference(
            "debug", ADVANCED, "Debug Mode", BOOL, False,
            "Log what Studio Library does, for reporting a problem.",
            get=lambda w: w.isDebug(), set=lambda w, v: w.setDebugMode(v),
            keywords="log verbose"),
        Preference(
            "openSettings", ADVANCED, "Show Settings File", ACTION, None,
            "Open the folder that holds your Studio Library settings and "
            "these preferences.",
            set=lambda w: w.openSettings(), keywords="json folder",
            icon="pref_reveal.svg"),
        Preference(
            "resetSettings", ADVANCED, "Reset Window Settings", ACTION, None,
            "Put the window's layout, look and view back as they were when "
            "Studio Library was first opened.",
            set=lambda w: w.resetSettings(), keywords="defaults clear",
            icon="pref_restore.svg",
            confirm="Put the window's layout, look and view back to their "
                    "defaults?"),
    )


_registerWindowPreferences()
