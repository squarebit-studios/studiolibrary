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
Tests for exporting Maya poses and animation as USD items
(studiolibraryusd.mayaconvert and studiolibraryusd.export). No Maya
needed: the tests write the files Studio Library in Maya would.

    python -m unittest discover -s src/studiolibraryusd/tests -t src
"""

import json
import os
import shutil
import tempfile
import unittest

from pxr import Usd

try:
    from pxr import Ts
except ImportError:
    Ts = None

from studiolibraryusd import export, rig

if Ts is not None and hasattr(Ts, "TangentAlgorithmAutoEase"):
    from studiolibraryusd import mayaconvert
else:
    mayaconvert = None


TARGET_USDA = """#usda 1.0
def Xform "Biped"
{
    def RigExecRoot "Rig"
    {
        def RigExecControl "M_Jaw"
        {
            double avars:rx = 0
            double avars:ty = 0
        }
        def RigExecControl "L_Leg"
        {
            float avars:footRoll = 0
        }
        def RigExecControl "L_ArmBend0"
        {
            double avars:tx = 0
        }
    }
}
"""

# Flat tangents on every key: halfway between two keys a Hermite curve
# is halfway in value.
ANIMATION_MA = """//Maya ASCII scene
createNode animCurveTA -n "CURVE1";
\tsetAttr ".tan" 3;
\tsetAttr ".wgt" no;
\tsetAttr -s 3 ".ktv[0:2]"  1 0 5 20 9 -4;
\tsetAttr -s 3 ".kit[0:2]"  3 3 3;
\tsetAttr -s 3 ".kot[0:2]"  3 3 3;
createNode animCurveTU -n "CURVE2";
\tsetAttr ".wgt" no;
\tsetAttr -s 2 ".ktv[0:1]"  1 0 9 8;
\tsetAttr -s 2 ".kit[0:1]"  2 2;
\tsetAttr -s 2 ".kot[0:1]"  2 2;
createNode animCurveTL -n "CURVE3";
\tsetAttr ".wgt" no;
\tsetAttr -s 2 ".ktv[0:1]"  1 2 9 2;
"""


def _poseJson(animation):
    objects = {
        "hero:M_Jaw": {"attrs": {
            "rotateX": {"type": "doubleAngle", "value": 7.0},
            "translateY": {"type": "doubleLinear", "value": 2.0},
            "visibility": {"type": "bool", "value": True},
        }},
        # IK attributes moved to the leg control in usdRig.
        "|hero:grp|hero:L_LegIK": {"attrs": {
            "footRoll": {"type": "double", "value": 3.0},
        }},
        # Maya numbers bends from 1, usdRig from 0.
        "hero:L_ArmBend1": {"attrs": {
            "translateX": {"type": "doubleLinear", "value": 1.5},
        }},
        "hero:L_ToePinkyTip": {"attrs": {
            "rotateZ": {"type": "doubleAngle", "value": 9.0},
        }},
    }
    if animation:
        objects["hero:M_Jaw"]["attrs"]["rotateX"]["curve"] = "CURVE1"
        objects["hero:M_Jaw"]["attrs"]["translateY"]["curve"] = "CURVE3"
        objects["|hero:grp|hero:L_LegIK"]["attrs"]["footRoll"]["curve"] = \
            "CURVE2"
    metadata = {"user": "animator", "description": "from maya"}
    if animation:
        metadata.update({"startFrame": 1, "endFrame": 9,
                         "timeUnit": "film"})
    return {"metadata": metadata, "objects": objects}


@unittest.skipIf(mayaconvert is None, "USD without spline tangent algorithms")
class MayaExportTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl_mayaexport_")
        self.target = os.path.join(self.tmp, "target.usda")
        with open(self.target, "w") as handle:
            handle.write(TARGET_USDA)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _mayaItem(self, name, animation):
        path = os.path.join(self.tmp, name)
        os.makedirs(path)
        with open(os.path.join(path, "pose.json"), "w") as handle:
            json.dump(_poseJson(animation), handle)
        if animation:
            with open(os.path.join(path, "animation.ma"), "w") as handle:
                handle.write(ANIMATION_MA)
        return path

    def _attr(self, layerPath, control, channel):
        stage = Usd.Stage.Open(layerPath)
        self._stages = getattr(self, "_stages", []) + [stage]
        prim = stage.GetPrimAtPath("/Rig/" + control)
        self.assertTrue(prim, control)
        return prim.GetAttribute(channel)

    def test_pose_is_mapped_onto_the_rig(self):
        src = self._mayaItem("smile.pose", animation=False)
        item = os.path.join(self.tmp, "out", "smile.usdpose")
        report = export.convertItem(src, self.target, item, inProcess=True)

        layer = os.path.join(item, "pose.usda")
        self.assertEqual(self._attr(layer, "M_Jaw", "avars:rx").Get(), 7.0)
        self.assertEqual(self._attr(layer, "M_Jaw", "avars:ty").Get(), 2.0)
        self.assertEqual(self._attr(layer, "L_Leg", "avars:footRoll").Get(),
                         3.0)
        self.assertEqual(self._attr(layer, "L_ArmBend0", "avars:tx").Get(),
                         1.5)
        self.assertIn("L_ToePinkyTip", report)
        self.assertIn("4 channels", report)

        data = rig.readMetadata(rig.openLayer(layer))
        self.assertEqual(data["type"], rig.ITEM_TYPE_POSE)
        self.assertEqual(data["roots"], ["Rig"])
        self.assertEqual(data["comment"], "from maya")
        self.assertEqual(data["sourceApplication"], "maya")

    def test_animation_curves_become_splines(self):
        src = self._mayaItem("walk.anim", animation=True)
        item = os.path.join(self.tmp, "walk.usdanim")
        export.convertItem(src, self.target, item, inProcess=True)

        layer = os.path.join(item, "anim.usda")
        rx = self._attr(layer, "M_Jaw", "avars:rx")
        self.assertTrue(rx.HasSpline())
        for frame, value in ((1, 0.0), (3, 10.0), (5, 20.0), (7, 8.0),
                             (9, -4.0)):
            self.assertAlmostEqual(rx.Get(frame), value, places=6)
        # A float channel gets a float spline; linear keys stay linear.
        roll = self._attr(layer, "L_Leg", "avars:footRoll")
        self.assertAlmostEqual(roll.Get(5), 4.0, places=5)
        # A curve that never changes is stored as a value.
        ty = self._attr(layer, "M_Jaw", "avars:ty")
        self.assertFalse(ty.HasSpline())
        self.assertEqual(ty.Get(), 2.0)

        data = rig.readMetadata(rig.openLayer(layer))
        self.assertEqual(data["type"], rig.ITEM_TYPE_ANIM)
        self.assertEqual((data["startFrame"], data["endFrame"]), (1.0, 9.0))

    def test_animation_loads_onto_the_rig(self):
        src = self._mayaItem("walk.anim", animation=True)
        item = os.path.join(self.tmp, "walk.usdanim")
        export.convertItem(src, self.target, item, inProcess=True)

        stage = Usd.Stage.Open(self.target)
        stage.SetEditTarget(stage.GetSessionLayer())
        result = rig.loadAnim(stage, os.path.join(item, "anim.usda"),
                              startFrame=101)
        self.assertFalse(result.missing)
        jaw = stage.GetPrimAtPath("/Biped/Rig/M_Jaw")
        self.assertAlmostEqual(jaw.GetAttribute("avars:rx").Get(105), 20.0,
                               places=6)

    def test_files_already_in_the_item_are_kept(self):
        src = self._mayaItem("walk.anim", animation=True)
        with open(os.path.join(src, "thumbnail.jpg"), "w") as handle:
            handle.write("maya")
        item = os.path.join(self.tmp, "walk.usdanim")
        os.makedirs(item)
        with open(os.path.join(item, "thumbnail.jpg"), "w") as handle:
            handle.write("captured")
        export.convertItem(src, self.target, item,
                           metadata={"comment": "override"}, inProcess=True)
        with open(os.path.join(item, "thumbnail.jpg")) as handle:
            self.assertEqual(handle.read(), "captured")
        data = rig.readMetadata(rig.openLayer(os.path.join(item,
                                                           "anim.usda")))
        self.assertEqual(data["comment"], "override")

    def test_a_missing_target_is_an_error(self):
        src = self._mayaItem("smile.pose", animation=False)
        with self.assertRaises(export.ExportError):
            export.convertItem(src, os.path.join(self.tmp, "nope.usda"),
                               os.path.join(self.tmp, "x.usdpose"),
                               inProcess=True)


class RunnerTests(unittest.TestCase):

    def test_in_process_can_be_turned_off(self):
        old = os.environ.get(export.INPROCESS_ENV)
        os.environ[export.INPROCESS_ENV] = "0"
        try:
            self.assertFalse(export.canConvertInProcess())
        finally:
            if old is None:
                del os.environ[export.INPROCESS_ENV]
            else:
                os.environ[export.INPROCESS_ENV] = old

    def test_clean_environment_drops_host_python_and_usd(self):
        old = dict(os.environ)
        os.environ["PYTHONHOME"] = "x"
        os.environ["PXR_PLUGINPATH_NAME"] = "x"
        os.environ["PATH"] = os.pathsep.join(
            [r"C:\Program Files\Autodesk\Maya2025\bin", "keep"])
        try:
            env = export._cleanEnvironment()
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertNotIn("PYTHONHOME", env)
        self.assertNotIn("PXR_PLUGINPATH_NAME", env)
        self.assertEqual(env["PATH"], "keep")


if __name__ == "__main__":
    unittest.main()
