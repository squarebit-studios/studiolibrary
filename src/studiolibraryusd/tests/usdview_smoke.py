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
End-to-end check inside usdview, run by usdview's test harness:

    testusdview --testScript usdview_smoke.py ArmShotAnim.usda

with usdRig's environment, studiolibrary/src and the studiolibraryusd
usdview plugin on the paths (see ../README.md). Opens
Studio Library from the RigExec menu, saves a pose through the save panel
(with a viewport thumbnail) and an animation, loads both back onto the
rig and undoes the loads through usdRig's undo stack.
"""

import os
import shutil
import sys
import tempfile

from pxr import Usd

LIBRARY = tempfile.mkdtemp(prefix="studiolibraryusd_smoke_")
os.environ["STUDIO_LIBRARY_USD_PATH"] = LIBRARY

HAND = "/Shot/HeroArm/Rig/Controls/HandIK"
POLE = "/Shot/HeroArm/Rig/Controls/ElbowPole"

_failures = []


def _Check(ok, what):
    print("%s: %s" % ("ok" if ok else "FAIL", what))
    if not ok:
        _failures.append(what)


def _Menus(appController):
    out = {}
    for child in appController._mainWindow.menuBar().children():
        title = getattr(child, "title", None)
        if callable(title):
            out[str(title()).replace("&", "")] = child
    return out


def _Submenu(menu, title):
    for action in menu.actions():
        if action.menu() is not None and action.text() == title:
            return action.menu()
    return None


def _Action(menu, text):
    for action in menu.actions():
        if action.text().replace("&", "") == text:
            return action
    return None


def _Select(appController, paths):
    api = appController._usdviewApi
    selection = api.dataModel.selection
    with selection.batchPrimChanges:
        selection.clearPrims()
        for path in paths:
            selection.addPrim(api.stage.GetPrimAtPath(path))
    appController._processEvents()


def _Run(appController):
    api = appController._usdviewApi
    stage = api.stage
    stage.SetEditTarget(stage.GetSessionLayer())
    pump = appController._processEvents

    # --- the menu item opens the window --------------------------------
    menus = _Menus(appController)
    rigMenu = menus.get("RigExec")
    _Check(rigMenu is not None, "there is a RigExec menu")
    animMenu = _Submenu(rigMenu, "Animation Editors") if rigMenu else None
    action = _Action(animMenu, "Studio Library") if animMenu else None
    _Check(action is not None,
           "RigExec > Animation Editors > Studio Library exists")
    action.trigger()
    pump()

    import studiolibrary
    import studiolibraryusd
    from studiolibraryusd import host, items, rig

    from studiolibrary import librarywindow
    window = librarywindow.LibraryWindow._instances.get(
        studiolibraryusd.WINDOW_NAME)
    _Check(window is not None and window.isVisible(), "the window is open")
    _Check(window.parent() is api.qMainWindow,
           "the window is parented to usdview")
    _Check(os.path.normcase(window.path()) == os.path.normcase(LIBRARY),
           "the library is $STUDIO_LIBRARY_USD_PATH")
    _Check(isinstance(host.current(), host.UsdviewHost),
           "the usdview host is current")
    names = sorted(c.__name__ for c in studiolibrary.registeredItems())
    _Check(names == ["FolderItem", "UsdAnimItem", "UsdPoseItem"],
           "only the USD items are registered: %s" % names)

    # --- save a pose through the save panel ----------------------------
    api.dataModel.currentFrame = Usd.TimeCode(1024)
    pump()
    _Select(appController, [HAND, POLE])
    hand = stage.GetPrimAtPath(HAND)
    expected = hand.GetAttribute("avars:tx").Get(Usd.TimeCode(1024))

    items.UsdPoseItem.showSaveWidget(window)
    pump()
    save = window.previewWidget()
    _Check(isinstance(save, items.UsdSaveWidget),
           "the save panel is shown: %r" % (save,))
    save.formWidget().setValue("name", "reach")
    save.formWidget().validate()
    objects = save.formWidget().value("objects")
    _Check(objects == ["HandIK", "ElbowPole"],
           "the save panel shows the selected controls: %s" % (objects,))
    save.thumbnailCapture()
    pump()
    _Check(save.ui.thumbnailButton.hasFrames(),
           "the viewport was captured as the thumbnail")
    save.accept()
    pump()

    posePath = os.path.join(LIBRARY, "reach.usdpose")
    _Check(os.path.exists(os.path.join(posePath, "pose.usda")),
           "pose.usda was written")
    _Check(os.path.exists(os.path.join(posePath, "thumbnail.jpg")),
           "thumbnail.jpg was written")

    # --- load it at another frame, keyed, then undo ---------------------
    api.dataModel.currentFrame = Usd.TimeCode(1040)
    pump()
    tx = hand.GetAttribute("avars:tx")
    before = tx.Get(Usd.TimeCode(1040))
    item = items.UsdPoseItem(posePath, libraryWindow=window)
    load = items.UsdLoadWidget(item=item)
    load.formWidget().setValue("key", True)
    load.formWidget().validate()
    load.accept()
    pump()
    _Check(abs(tx.Get(Usd.TimeCode(1040)) - expected) < 1e-9,
           "the pose was keyed at frame 1040")

    stack = host.current().undoStack()
    _Check(stack is not None and stack.CanUndo(),
           "the load is on usdRig's undo stack")
    stack.Undo()
    pump()
    _Check(abs(tx.Get(Usd.TimeCode(1040)) - before) < 1e-9,
           "undo restored the channel")
    load.close()

    # --- animation: save 1001-1024, load at 2001 ------------------------
    animItem = items.UsdAnimItem(libraryWindow=window)
    animItem.setPath(os.path.join(LIBRARY, "swing"))
    animItem.safeSave(name="swing", folder=LIBRARY, frameRange=[1001, 1024],
                      comment="")
    pump()
    animPath = os.path.join(LIBRARY, "swing.usdanim", "anim.usda")
    _Check(os.path.exists(animPath), "anim.usda was written")

    result = rig.loadAnim(stage, animPath, startFrame=2001,
                          selection=host.current().selectedPrims(),
                          undoStack=stack)
    pump()
    _Check(result.written > 0, "animation loaded: %s" % result.summary())
    _Check(abs(tx.Get(Usd.TimeCode(2024)) -
               tx.Get(Usd.TimeCode(1024))) < 1e-9,
           "frame 2024 matches the source frame 1024")
    stack.Undo()
    pump()

    window.close()
    pump()


def testUsdviewInputFunction(appController):
    try:
        _Run(appController)
    except Exception:
        import traceback
        traceback.print_exc()
        _failures.append("exception")
    finally:
        shutil.rmtree(LIBRARY, ignore_errors=True)
    if _failures:
        print("FAILED: %d check(s)" % len(_failures))
        sys.stdout.flush()
        os._exit(1)
    print("ALL CHECKS PASSED")
    sys.stdout.flush()
