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
Tests for studiolibraryusd.rig and the USD items.

Run from a shell where `pxr` imports (for usdRig: after sourcing
usdRig/bin/_env.sh), with studiolibrary/src on PYTHONPATH:

    python -m unittest discover -s src/studiolibraryusd/tests -t src

The rig tests need only pxr. The item tests also need Qt and run
offscreen. When usdRig's usdview modules are on the path, writes and
undo go through them; otherwise the generic fallback is tested.
"""

import os
import shutil
import tempfile
import unittest

from pxr import Sdf, Usd

try:
    from pxr import Ts
except ImportError:
    Ts = None

from studiolibraryusd import rig


RIG_USDA = """#usda 1.0
(
    startTimeCode = 1
    endTimeCode = 20
)

def Xform "Shot"
{
    def RigExecRoot "Hero"
    {
        def Scope "Controls"
        {
            def Xform "Arm"
            {
                double avars:tx = 0
                double avars:rx = 0
                token avars:rotationOrder = "xyz"
                double inputs:notAPose = 3
            }
            def Xform "Hand"
            {
                double avars:tx = 0
                float face:blink = 0
            }
        }
        def Xform "Geo"
        {
        }
    }
    def RigExecRoot "Other"
    {
        def Scope "Controls"
        {
            def Xform "Arm"
            {
                double avars:tx = 0
                double avars:rx = 0
            }
        }
    }
}
"""


def _stage():
    layer = Sdf.Layer.CreateAnonymous(".usda")
    layer.ImportFromString(RIG_USDA)
    stage = Usd.Stage.Open(layer)
    stage.SetEditTarget(stage.GetSessionLayer())
    return stage


class RigTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="studiolibraryusd_")
        self.stage = _stage()
        self.arm = self.stage.GetPrimAtPath("/Shot/Hero/Controls/Arm")
        self.hand = self.stage.GetPrimAtPath("/Shot/Hero/Controls/Hand")
        self.otherArm = self.stage.GetPrimAtPath("/Shot/Other/Controls/Arm")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def test_channels_skip_config_and_non_rig_attributes(self):
        names = [a.GetName() for a in rig.poseChannels(self.arm)]
        self.assertIn("avars:tx", names)
        self.assertIn("avars:rx", names)
        self.assertNotIn("avars:rotationOrder", names)
        self.assertNotIn("inputs:notAPose", names)

    def test_selecting_a_rig_root_means_all_its_controls(self):
        root = self.stage.GetPrimAtPath("/Shot/Hero")
        paths = [str(p.GetPath()) for p in rig.collectControls([root])]
        self.assertEqual(paths, ["/Shot/Hero/Controls/Arm",
                                 "/Shot/Hero/Controls/Hand"])

    def test_paths_are_stored_relative_to_the_rig_root(self):
        filePath, rootPath = rig.filePathFor(self.arm)
        self.assertEqual(str(filePath), "/Hero/Controls/Arm")
        self.assertEqual(str(rootPath), "/Shot/Hero")

    def test_pose_round_trip_onto_another_rig(self):
        self.arm.GetAttribute("avars:tx").Set(4.0)
        self.arm.GetAttribute("avars:rx").Set(30.0)
        path = self.path("a.usdpose/pose.usda")
        meta = rig.savePose(path, [self.arm], Usd.TimeCode.Default(),
                            metadata={"comment": "hi"})
        self.assertEqual(meta["roots"], ["Hero"])
        self.assertEqual(rig.readMetadata(rig.openLayer(path))["comment"],
                         "hi")

        # One stored root, one selected rig: loads by position, not name.
        result = rig.loadPose(self.stage, path, Usd.TimeCode.Default(),
                              selection=[self.otherArm],
                              mode=rig.WRITE_DEFAULT)
        self.assertEqual(result.written, 2)
        self.assertEqual(self.otherArm.GetAttribute("avars:tx").Get(), 4.0)
        self.assertEqual(self.otherArm.GetAttribute("avars:rx").Get(), 30.0)

    def test_pose_keys_at_the_current_frame(self):
        self.arm.GetAttribute("avars:tx").Set(2.0)
        path = self.path("b.usdpose/pose.usda")
        rig.savePose(path, [self.arm], Usd.TimeCode.Default())
        self.arm.GetAttribute("avars:tx").Set(0.0)

        rig.loadPose(self.stage, path, Usd.TimeCode(10),
                     selection=[self.arm], mode=rig.WRITE_ANIMATION)
        tx = self.arm.GetAttribute("avars:tx")
        self.assertEqual(tx.Get(Usd.TimeCode(10)), 2.0)
        self.assertTrue(tx.GetNumTimeSamples() > 0 or
                        (hasattr(tx, "HasSpline") and tx.HasSpline()))

    def test_selection_only(self):
        path = self.path("c.usdpose/pose.usda")
        self.arm.GetAttribute("avars:tx").Set(1.0)
        self.hand.GetAttribute("avars:tx").Set(1.0)
        rig.savePose(path, [self.arm, self.hand], Usd.TimeCode.Default())
        self.arm.GetAttribute("avars:tx").Set(0.0)
        self.hand.GetAttribute("avars:tx").Set(0.0)

        rig.loadPose(self.stage, path, Usd.TimeCode.Default(),
                     selection=[self.hand], selectionOnly=True,
                     mode=rig.WRITE_DEFAULT)
        self.assertEqual(self.arm.GetAttribute("avars:tx").Get(), 0.0)
        self.assertEqual(self.hand.GetAttribute("avars:tx").Get(), 1.0)

    def test_missing_channels_are_reported(self):
        path = self.path("d.usdpose/pose.usda")
        rig.savePose(path, [self.hand], Usd.TimeCode.Default())
        # The other rig has no Hand control.
        result = rig.loadPose(self.stage, path, Usd.TimeCode.Default(),
                              selection=[self.otherArm],
                              mode=rig.WRITE_DEFAULT)
        self.assertEqual(result.written, 0)
        self.assertEqual(len(result.missing), 2)

    def test_time_sample_animation_with_offset(self):
        tx = self.arm.GetAttribute("avars:tx")
        for frame, value in ((1, 0.0), (5, 10.0), (9, 0.0), (15, 7.0)):
            tx.Set(value, Usd.TimeCode(frame))
        path = self.path("e.usdanim/anim.usda")
        rig.saveAnim(path, [self.arm], 1, 9)

        target = self.otherArm.GetAttribute("avars:tx")
        rig.loadAnim(self.stage, path, startFrame=101,
                     selection=[self.otherArm])
        self.assertEqual(target.GetTimeSamples(), [101.0, 105.0, 109.0])
        self.assertEqual(target.Get(Usd.TimeCode(105)), 10.0)

    @unittest.skipIf(Ts is None, "USD built without splines")
    def test_spline_animation_is_clipped_and_shifted(self):
        tx = self.arm.GetAttribute("avars:tx")
        spline = Ts.Spline("double")
        for frame, value in ((1.0, 0.0), (10.0, 10.0), (20.0, 0.0)):
            spline.SetKnot(Ts.Knot("double", time=frame, value=value))
        tx.SetSpline(spline)
        expected = tx.Get(Usd.TimeCode(15))

        path = self.path("f.usdanim/anim.usda")
        rig.saveAnim(path, [self.arm], 5, 15)
        storedStage = Usd.Stage.Open(rig.openLayer(path))
        storedSpline = storedStage.GetAttributeAtPath(
            "/Hero/Controls/Arm.avars:tx").GetSpline()
        # Breakdown knots at both range ends, the outside knots dropped.
        self.assertEqual(list(storedSpline.GetKnots()), [5.0, 10.0, 15.0])

        target = self.otherArm.GetAttribute("avars:tx")
        rig.loadAnim(self.stage, path, startFrame=105,
                     selection=[self.otherArm])
        self.assertTrue(target.HasSpline())
        self.assertAlmostEqual(target.Get(Usd.TimeCode(115)), expected)

    @unittest.skipIf(Ts is None, "USD built without splines")
    def test_replace_removes_keys_in_range_and_merge_keeps_them(self):
        target = self.otherArm.GetAttribute("avars:tx")
        existing = Ts.Spline("double")
        for frame in (100.0, 103.0, 200.0):
            existing.SetKnot(Ts.Knot("double", time=frame, value=1.0))
        target.SetSpline(existing)

        tx = self.arm.GetAttribute("avars:tx")
        spline = Ts.Spline("double")
        spline.SetKnot(Ts.Knot("double", time=1.0, value=5.0))
        spline.SetKnot(Ts.Knot("double", time=5.0, value=6.0))
        tx.SetSpline(spline)
        path = self.path("g.usdanim/anim.usda")
        rig.saveAnim(path, [self.arm], 1, 5)

        rig.loadAnim(self.stage, path, startFrame=101,
                     selection=[self.otherArm], replace=False)
        self.assertEqual(list(target.GetSpline().GetKnots()),
                         [100.0, 101.0, 103.0, 105.0, 200.0])

        target.SetSpline(existing)
        rig.loadAnim(self.stage, path, startFrame=101,
                     selection=[self.otherArm], replace=True)
        self.assertEqual(list(target.GetSpline().GetKnots()),
                         [100.0, 101.0, 105.0, 200.0])

    def test_undo_restores_the_load(self):
        module = rig.undoModule()
        if module is None:
            self.skipTest("usdRig's rigExecUndo is not on the path")
        stack = module.UndoStack()
        tx = self.arm.GetAttribute("avars:tx")
        tx.Set(3.0)
        path = self.path("h.usdpose/pose.usda")
        rig.savePose(path, [self.arm], Usd.TimeCode.Default())
        tx.Set(0.0)

        rig.loadPose(self.stage, path, Usd.TimeCode.Default(),
                     selection=[self.arm], mode=rig.WRITE_DEFAULT,
                     undoStack=stack)
        self.assertEqual(tx.Get(), 3.0)
        stack.Undo()
        self.assertEqual(tx.Get(), 0.0)


class ItemTests(unittest.TestCase):
    """The Studio Library items, driven without a window."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from studiovendor.Qt import QtWidgets
        except Exception as error:
            raise unittest.SkipTest("No Qt: %s" % error)
        cls.app = QtWidgets.QApplication.instance() or \
            QtWidgets.QApplication([])

        import studiolibraryusd
        studiolibraryusd.configure()

    def setUp(self):
        from studiolibraryusd import host
        self.tmp = tempfile.mkdtemp(prefix="studiolibraryusd_items_")
        self.stage = _stage()
        self.host = host.StageHost(
            self.stage, selection=["/Shot/Hero"],
            time=Usd.TimeCode(1))
        host.setCurrent(self.host)

    def tearDown(self):
        from studiolibraryusd import host
        host.setCurrent(None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_registered_items_are_the_usd_ones(self):
        import studiolibrary
        names = sorted(c.__name__ for c in studiolibrary.registeredItems())
        self.assertEqual(names, ["FolderItem", "UsdAnimItem", "UsdPoseItem"])

    def test_pose_item_save_and_load(self):
        from studiolibraryusd import items
        arm = self.stage.GetPrimAtPath("/Shot/Hero/Controls/Arm")
        arm.GetAttribute("avars:tx").Set(6.0)

        item = items.UsdPoseItem()
        item.setPath(os.path.join(self.tmp, "wave"))
        item.safeSave(name="wave", folder=self.tmp, comment="a wave")
        self.assertTrue(item.path().endswith(".usdpose"))
        self.assertTrue(os.path.exists(item.transferPath()))

        loaded = items.UsdPoseItem(item.path())
        self.assertEqual(loaded.info()["comment"], "a wave")
        self.assertEqual(int(loaded.info()["controlCount"]), 2)
        # The load panel's schema builds from the saved file.
        self.assertTrue(loaded.loadSchema())

        arm.GetAttribute("avars:tx").Set(0.0)
        self.host.setSelection(["/Shot/Other/Controls/Arm"])
        result = loaded.load(selectionOnly=False, key=False)
        self.assertEqual(result.written, 2)
        other = self.stage.GetPrimAtPath("/Shot/Other/Controls/Arm")
        self.assertEqual(other.GetAttribute("avars:tx").Get(), 6.0)

    def test_save_validator_needs_a_control(self):
        from studiolibraryusd import items
        self.host.setSelection([])
        fields = items.UsdPoseItem().saveValidator(folder=self.tmp,
                                                   name="x")
        errors = [f for f in fields if f.get("error")]
        self.assertEqual([f["name"] for f in errors], ["objects"])

    def test_widgets_build(self):
        from studiolibraryusd import items
        save = items.UsdSaveWidget(item=items.UsdAnimItem())
        save.close()

        arm = self.stage.GetPrimAtPath("/Shot/Hero/Controls/Arm")
        arm.GetAttribute("avars:tx").Set(1.0, Usd.TimeCode(1))
        item = items.UsdAnimItem()
        item.setPath(os.path.join(self.tmp, "walk"))
        item.safeSave(name="walk", folder=self.tmp, frameRange=[1, 10])
        load = items.UsdLoadWidget(item=items.UsdAnimItem(item.path()))
        load.close()


if __name__ == "__main__":
    unittest.main()
