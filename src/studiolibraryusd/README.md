# Studio Library for USD (usdRig)

Save and load usdRig poses and animation from Studio Library inside
usdview. Items are folders holding a `.usda` layer and a thumbnail, not Maya
files:

| Item          | Folder            | Data        |
|---------------|-------------------|-------------|
| USD Pose      | `name.usdpose/`   | `pose.usda` |
| USD Animation | `name.usdanim/`   | `anim.usda` |

## Launching

From this folder's `usdview/` directory:

```
launch_usdview.bat path\to\shot.usda      (Windows)
./usdview.sh path/to/shot.usda            (macOS / Linux)
```

Then use **RigExec > Animation Editors > Studio Library**. usdRig is found
at `%USDRIG_ROOT%`, else beside this studiolibrary checkout. Set
`STUDIO_LIBRARY_USD_PATH` to open a library folder the first time;
otherwise Studio Library asks for one.

To add it to another usdview setup, put `studiolibraryusd/usdview` on
both `PXR_PLUGINPATH_NAME` and `PYTHONPATH`, and `studiolibrary/src` on
`PYTHONPATH`.

## Saving

Select controls (or a `RigExecRoot` prim for every control in the rig),
then click **+** and choose **USD Pose** or **USD Animation**. Click the
thumbnail to capture the viewport.

- A pose stores every pose channel of the selected controls at the
  current frame: the same channels usdRig's Avar Editor treats as pose
  (`avars:`, `foot:`, `face:`, `spaces:`), without configuration channels
  such as `avars:rotationOrder` or channels a mover drives.
- An animation stores each channel's spline (knots clipped to the frame
  range, with breakdown knots at the range ends) or time samples, plus its
  value at the first frame. **Bake** samples every frame instead.

Controls are stored relative to their rig root, so
`/Shot/HeroArm/Rig/Controls/HandIK` is written as `/Rig/Controls/HandIK`.
The file is a plain USD layer you can open, diff or sublayer.

## Loading

Select a control on the target rig and double-click the item, or use
the load button in its panel. The rig is taken from the selection; with nothing
selected, any rig on the stage whose root has the stored name is used (or
the only rig, when there is one).

- **Selection only** loads just the selected controls.
- Pose **Key** keys the channels at the current frame; off, it sets their
  default values.
- Animation **At current frame** starts the animation at the current
  frame; off, at its saved frames. **replace** removes existing keys in
  the loaded range first; **merge** keeps them.

Writes go to the stage's edit target through usdRig's own write path (so
keys in a weaker layer are carried along rather than hidden), and every
load is one entry on usdRig's undo stack: Ctrl+Z undoes it.

## Converting Maya animation

`mayaconvert` turns a Maya Studio Library animation (`.anim`: `pose.json`
and `animation.ma`) into a USD Animation item for a usdRig rig, without
Maya:

```
python -m studiolibraryusd.mayaconvert path/to/walk.anim usdRig/examples/biped/Biped_stack.usda --out path/to/library
```

Curves become splines with Maya's tangents (exact for keys with stored
tangents; AutoEase where Maya stored none). Controls match by name after
the renames in `NAME_RULES` (the TRS masters, the 1-based bend controls)
and attributes by name or `ATTRIBUTE_RULES`. What has no counterpart on
the rig is listed in the item's `conversion.txt`.

## Tests

With usdRig's environment sourced (`usdRig/bin/_env.sh`) and
`studiolibrary/src` on `PYTHONPATH`:

```
python -m unittest discover -s src/studiolibraryusd/tests -t src
```

The end-to-end check runs inside usdview:

```
testusdview --testScript src/studiolibraryusd/tests/usdview_smoke.py usdRig/examples/ArmShotAnim.usda
```

with `studiolibraryusd/usdview` also on `PXR_PLUGINPATH_NAME` and
`PYTHONPATH`.

## Not yet

Mirroring, selection sets, the pose blend slider and image-sequence
thumbnails are Maya-only for now.
