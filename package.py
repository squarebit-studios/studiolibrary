# -*- coding: utf-8 -*-
# Copyright 2026 by Squarebit Studios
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
The rez package for Squarebit's Studio Library: upstream's version, then
a fourth number for our releases.

With the .dev ephemeral (e.g. rez env project-test pipe_maya .dev) it uses
the checkout at $SB_DEV_ROOT/studiolibrary instead of the released files,
like the other Squarebit packages.
"""

name = "studiolibrary"

version = "2.21.7.1"

requires = ["python-3.11+"]


def commands():
    import os

    dev = expandvars("$SB_DEV_ROOT/{this.name}")
    if "dev" in ephemerals and os.path.exists(dev):
        env.PYTHONPATH.prepend(dev + "/src")
        root = dev
    else:
        env.PYTHONPATH.append("{root}/src")
        root = None

    # USD export from Maya finds usdRig beside the checkout: in a dev
    # environment, that is $SB_DEV_ROOT/usdRig.
    if root and not os.getenv("USDRIG_ROOT"):
        usdrig = expandvars("$SB_DEV_ROOT/usdRig")
        if os.path.exists(usdrig):
            env.USDRIG_ROOT = usdrig
