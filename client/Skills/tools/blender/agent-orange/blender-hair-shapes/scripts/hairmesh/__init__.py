# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""HairMesh for Blender: stylized hair as quad meshes. Born as a port of Stylized HairMesh Creator by catarackta
(https://catarackta.netlify.app/), versions 1.0.0 to 1.0.3; the code is its own since then.

Layout:
  hairmesh.core     Python and numpy, never bpy: the data model, the curve math, walls -> quad topology, the
                    conversion. It works in the space the project files are written in (Y up, the head's units).
  hairmesh.blender  operators, panels and the conversion to / from Blender objects. The axis swap and the scale
                    happen only here.
"""


def register():
    from .blender import register as _register
    _register()


def unregister():
    from .blender import unregister as _unregister
    _unregister()
