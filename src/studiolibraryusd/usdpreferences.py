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
The USD section of Studio Library's Preferences, in usdRig and in Maya.

The environment variables in studiolibraryusd.export still win, so a
pipeline can set these for everyone.
"""

from studiolibrary import preferences

from . import export

SECTION = "USD"

TARGET_RIG = "usd/targetRig"
PYTHON = "usd/python"
IN_PROCESS = "usd/inProcess"


def register():
    preferences.register(
        preferences.Preference(
            TARGET_RIG, SECTION, "Target Rig", preferences.PATH, "",
            "The usdRig stage that USD Poses and USD Animation saved in "
            "Maya map their controls onto. Empty: usdRig's biped. "
            "$%s overrides it." % export.TARGET_ENV,
            fileFilter="USD (*.usd *.usda *.usdc)",
            keywords="biped maya export", placeholder="usdRig's biped"),
        preferences.Preference(
            PYTHON, SECTION, "usdRig Python", preferences.PATH, "",
            "The Python, or launcher, that converts what Maya saves into "
            "USD. Empty: usdRig's, through studiolibraryusd/bin/usdpython. "
            "$%s overrides it." % export.PYTHON_ENV,
            fileFilter="Programs (*.exe *.bat *.sh *.cmd);;All files (*)",
            keywords="interpreter subprocess convert",
            placeholder="usdRig's Python"),
        preferences.Preference(
            IN_PROCESS, SECTION, "Convert In This Application", preferences.BOOL,
            True,
            "Convert inside the application when its USD can, which needs "
            "splines and usdRig's RigExec schemas. Off: always use the "
            "usdRig Python above. $%s=0 turns it off." % export.INPROCESS_ENV,
            keywords="in-process subprocess"),
    )


register()
