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
