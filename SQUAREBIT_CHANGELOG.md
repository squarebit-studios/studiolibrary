# Squarebit Studios changes

This is a modified version of [Studio Library](https://github.com/krathjen/studiolibrary)
by Kurt Rathjen, licensed under the GNU Lesser General Public License v3.0
([LICENSE.md](LICENSE.md)). The changes are under the same license.

This file lists every change Squarebit Studios has made to the original,
newest first. Merges of the original project's own releases are not
listed. Files changed from the original carry a "Modified by Squarebit
Studios" line in their header. Files Squarebit Studios wrote carry its
copyright.

Add an entry here with every change.

## 2026-12-18

Released as rez package **2.21.7.2**.

### Fixed
- **Overwrite saves back into the item's own folder.** It used the folder
  selected in the sidebar, so with none selected (after a search, or with
  the item shown from a parent folder) saving failed with "No folder
  selected". A new item still goes into the selected folder, and Maya items
  now fall back to the library root as USD items already did
  (`studiolibrarymaya/baseitem.py`, `studiolibraryusd/items.py`).
- **Maya crash after capturing a thumbnail:** closing the Capture window
  only hid it, so its Maya model panel stayed alive, often with focus.
  Maya then crashed (in `T3dPort::disableLight`) the next time it redrew
  or tore down that hidden view: at quit, or straight after the capture
  when another tool processes events from a log callback, as nxt does.
  The Capture window now gives focus back to a visible model panel and
  deletes its own when it is accepted or closed
  (`mutils/gui/modelpanelwidget.py`, `mutils/gui/thumbnailcapturedialog.py`).

## 2026-12-13

### Changed
- **Classic is exactly the original look:** the original stylesheet and
  the original colors (accent rgb(60, 160, 210), background
  rgb(50, 50, 60)). Each look keeps its own accent and background colors,
  so switching back gives a look's colors as they were. Saved settings
  from before there were looks are the Classic colors. The window's
  default theme settings are the original ones again.
- After an art and UX review of the Modern look and Preferences:
  - Modern: the selected item uses the quieter accent; check boxes have a
    visible box, filled with the accent when on; top bar icons are 20px; the
    search field has a stronger border; number fields have chevron arrows
    (new `resource/icons/chevron_up.svg`, `chevron_down.svg`).
  - Preferences: a line saying changes apply straight away and where they
    are kept; Close is a plain button; while searching, sections with
    nothing found are dimmed and clicking a section scrolls to its results,
    Enter searches at once, and clearing the search returns to the section
    shown before; a library folder that does not exist is refused in its
    row instead of being set; Reset Window Settings asks first; opening
    Preferences again brings the open window to the front; values are
    re-read when the window comes back to the front; the two "Size"
    settings are now "Interface Size" and "Thumbnail Size".
  - `src/studiolibrary/preferences.py`: preferences can have `confirm`
    and `validate`.
- From a check in Maya 2027 with its interface:
  - Modern: the save and load forms' fields use the Modern input colors
    instead of default.css's pale yellow, and unchecked boxes are empty
    boxes instead of default.css's faint tick.
  - `src/studiolibrary/widgets/fieldwidgets.py`: a check box whose label
    name is empty keeps its title as its own text, so the Animation item's
    "Connect" option is labelled.
  - `src/studiolibrarymaya/animitem.py`: the `overwrite` save option is
    labelled "Overwrite without asking".
- Preferences buttons have no text: each is an icon with a tooltip. The
  icons are new, drawn for this fork (`resource/icons/pref_browse.svg`,
  `pref_reset.svg`, `pref_reveal.svg`, `pref_restore.svg`), and an ACTION
  preference names its icon with `icon`. There is no Close button:
  changes are made straight away, and the window closes from its title
  bar or with Esc. Every row keeps room for its reset button, so the
  editors line up.
- New: `package.py`, the rez package, released as **2.21.7.1** (upstream
  2.21.7, then a fourth number for our releases) to the Dropbox rez
  packages. With the `.dev` ephemeral it uses the checkout at
  `$SB_DEV_ROOT/studiolibrary`, like the other Squarebit packages, and
  sets `USDRIG_ROOT` to `$SB_DEV_ROOT/usdRig` when that exists. Before
  this, a `.dev` launch still loaded the released 2.20.2.
- Removed the USD section of Preferences and
  `src/studiolibraryusd/usdpreferences.py`. The save form's Target rig
  field already sets, and remembers, the rig; the conversion Python and
  in-process switch are only `STUDIO_LIBRARY_USD_PYTHON` and
  `STUDIO_LIBRARY_USD_INPROCESS` now.

### Added
- **Modern look**, now the default, after nxt_editor's and the Squarebit
  tools': dark greys with one accent color, Roboto, rounded fields and
  buttons, slim scroll bars, and a top bar in the window's color instead of
  a band of accent. **Look > Classic** in Preferences brings back the
  original look.
  - New: `src/studiolibrary/resource/css/modern.css`, a layer read after
    `default.css`.
  - New: the Roboto fonts in `src/studiolibrary/resource/fonts/`, under
    the Apache License 2.0 (`Roboto-LICENSE.txt`).
  - `src/studiolibrary/widgets/themesmenu.py`: `Theme` has a look
    (`look()`, `setLook()`) and shades the Modern look's fields, buttons and
    borders from the background color. Colors still at one look's defaults
    change with the look; colors the user chose are kept. Settings saved
    before there were looks open in the Modern look.
  - `src/studiolibrary/librarywindow.py`: the default theme settings are
    the Modern look's.
- **Preferences window** (**Settings menu > Preferences...**, Ctrl+,),
  laid out like nxt_editor's: sections on the left, each setting with what
  it does and a Reset, and a search across all of them. Changes apply
  straight away. It has sections for Look, Library, Layout, Items,
  Advanced and USD. It replaces the Settings menu's old **Settings**
  dialog, whose method (`showSettingDialog`) is kept.
  - New: `src/studiolibrary/preferences.py`, the registry. Tools add
    sections with `preferences.register()`. Settings a window owns are read
    and set through it; others are kept in `Preferences.json` beside the
    window settings.
  - New: `src/studiolibrary/widgets/preferenceswidget.py`, the window.
  - New: `src/studiolibraryusd/usdpreferences.py`, the USD section: Target
    Rig, usdRig Python, and Convert In This Application. The environment
    variables still win over them (`src/studiolibraryusd/export.py`).
  - New: `src/studiolibrary/tests/test_preferences.py`.
  - `src/studiolibrary/widgets/__init__.py`: exports the new window.

## 2026-12-10

### Added
- **USD export from Maya.** New **USD Pose** and **USD Animation** items in
  Studio Library's **+** menu in Maya. They save the Maya data, then convert
  it into a `.usdpose` / `.usdanim` item for a usdRig rig, mapped onto the
  target rig chosen in the save panel. The Maya data stays in the item's
  `maya/` folder, so Maya can load the item back.
  - New: `src/studiolibrarymaya/usditems.py`,
    `src/studiolibraryusd/export.py`,
    `src/studiolibraryusd/bin/usdpython.bat`,
    `src/studiolibraryusd/bin/usdpython.sh`,
    `src/studiolibraryusd/tests/test_mayaconvert.py`.
  - `src/studiolibrary/config/default.json`: registers the two items.
  - `src/studiolibrarymaya/animitem.py`: reads and writes its data through
    `transferPath()` instead of `path()`. This makes no difference for the
    Maya Animation item, whose `transferPath()` is its `path()`. The USD
    Animation item uses it to keep the Maya data in `maya/`.
- **Maya poses convert too.** `studiolibraryusd.mayaconvert` now converts
  `.pose` items as well as `.anim` items. It can also write into an
  existing item folder (`--item`, `convertItem()`) and take metadata
  overrides (`--metadata`). It strips DAG paths as well as namespaces from
  control names.
- **Maya animation to USD** (`src/studiolibraryusd/mayaconvert.py`):
  converts a Maya Studio Library `.anim` into a USD Animation for a usdRig
  rig, without Maya. Maya curves become Ts splines with Maya's tangents.
- **Studio Library for USD** (`src/studiolibraryusd/`): saves and loads
  usdRig poses and animation as `.usda` from usdview (**RigExec >
  Animation Editors > Studio Library**), with undo, thumbnails from the
  viewport and usdRig's channel rules.
- **License notice.** Added this changelog and a note in `README.md`.
  Added copyright and "modified" headers.

### Changed
- `src/studiolibrarymaya/baseitem.py`, `basesavewidget.py`,
  `baseloadwidget.py`: Maya imports are tried first and failures are
  printed instead of raised, so these widgets also load outside Maya
  (used by the USD items). `BaseSaveWidget` subclasses load its `.ui` file
  through `loadUi()`.
- `src/studiolibrary/libraryitem.py`: kept the `overwrite` save option
  below when merging the original's 2.21 release, alongside the original's
  version check.
- `src/mutils/animation.py`: took the original's 2.21 proxy-attribute
  handling in place of the earlier `isProxy()` skip.

## 2023-10-30

### Changed
- `src/mutils/animation.py`: the temporary `dstNode` curve nodes made
  while saving animation are always added to the clean-up list
  (`deleteObjects`), not only when keys were copied.

## 2022-12-20

### Changed
- `src/mutils/animation.py`: temporary nodes are deleted through their
  parent, so shapes that end up with the same name are still removed.

## 2022-11-15

### Added
- `src/studiolibrarymaya/animitem.py`: an `overwrite` save option, to
  replace an existing item from a script without the "already exists"
  dialog.

### Changed
- `src/studiolibrary/libraryitem.py`: `safeSave()` honours `overwrite`,
  replacing the existing item folder (deleting it even if read-only)
  instead of asking.
