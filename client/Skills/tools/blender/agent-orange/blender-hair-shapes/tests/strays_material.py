# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/strays_material.py.

A group's strays get the material of its hair (1.2.158): without one they render white-grey over the hair.
- Grow Hair with no material for new hair, then New Hair Material with only the hair selected: the strays get the
  same material; Grow Hair again keeps it on both, also with other settings (Children Clumps, Spread), as the redo
  panel grows it (a drawn group and a lock section).
- Strays given a material on their own (New Hair Material with the strays picked) keep it when the hair's material
  changes and when the hair grows again; picked with their hair, they follow it again.
- Pick Hair Material (the panel's field) puts the material on the strays too.
- The Check panel's Give Strays Their Hair's Material fixes strays with none (hs.strays_bare finds them), also strays
  from an older file (named "Strays ...", no tag)."""
import importlib
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
shapes = importlib.import_module("scripts.shape_tools")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
SMALL = dict(layer1=2, layer2=2, density=0, points=8, guides=3, children=2)  # few strands: a weak machine


def ball(name, radius):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius, matrix=Matrix.Translation(CENTRE))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def pick(*obs):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    vl.objects.active = obs[0]


def ob(name):
    return bpy.data.objects[name]


def mat(name):
    return hs.hair_material_of(ob(name))


def rendered_materials(name):
    """the material each evaluated strand has (what Cycles renders), as one set"""
    ev = ob(name).evaluated_get(bpy.context.evaluated_depsgraph_get())
    return {m.name if m else None for m in ev.data.materials} if len(ev.data.curves) else {"(no strands)"}


def setup():
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.materials):
        for d in list(kind):
            kind.remove(d)
    sc = bpy.context.scene
    sc.hs_shapes = sc.hs_surface = sc.hs_material = None
    head = ball("Head", HEAD)
    pick(head)
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    assert sc.hs_material is None


def drawn_group(name, around):
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, [at(HEAD + .004, math.radians(70 - 8 * k), around + d) for k in range(9)])
               for d in (-.25, 0., .25)]
        shapes.walls(ids, segs=2, bulge=0.)


def lock_section(name, around):
    coll = bpy.data.collections.new(name)
    bpy.data.collections["Hair Shapes: hair"].children.link(coll)
    for k, d in enumerate((-.12, .12)):
        hs.lock(f"{name} {k}", [at(HEAD + .003, math.radians(20 - 12 * j), around + d) for j in range(6)],
                radii=(.006, .003), collection=name)


def test_new_material_follows(section):
    hair, strays = f"Hair {section}", f"Strays {section}"
    assert bpy.ops.hair_shapes.grow_hair(section=section, **SMALL) == {"FINISHED"}
    assert mat(hair) is None and mat(strays) is None, "no material for new hair: none on either"
    assert hs.is_strays(ob(strays)) and not hs.is_strays(ob(hair))
    assert hs.strays_of(ob(hair)) == [ob(strays)] and hs.hair_of(ob(strays)) == [ob(hair)]
    pick(ob(hair))                                                  # only the hair selected, as in the window
    assert bpy.ops.hair_shapes.new_material() == {"FINISHED"}
    m = mat(hair)
    assert m is not None and mat(strays) == m, (m, mat(strays))
    assert rendered_materials(strays) == {m.name}, rendered_materials(strays)
    assert hs.strays_bare() == []
    assert bpy.ops.hair_shapes.grow_hair(section=section, **SMALL) == {"FINISHED"}   # grown again
    assert mat(hair) == m and mat(strays) == m, (mat(hair), mat(strays))
    assert rendered_materials(hair) == {m.name} and rendered_materials(strays) == {m.name}
    # grown again with other settings (as the redo panel does: Children Clumps, Spread), the scene's material for
    # new hair still empty: both keep it, and the material keeps its users (it had none left before 1.2.158)
    assert bpy.ops.hair_shapes.grow_hair(section=section, style="CLUMPS", spread=0.004, **SMALL) == {"FINISHED"}
    assert bpy.context.scene.hs_material is None
    assert mat(hair) == m and mat(strays) == m, (mat(hair), mat(strays))
    assert rendered_materials(hair) == {m.name} and rendered_materials(strays) == {m.name}
    assert m.users >= 2, m.users
    print(f"{section}: New Hair Material on the hair alone -> {m.name} on hair and strays, kept when grown again "
          "(also with other settings)")
    return m


def test_own_and_pick(section, m):
    hair, strays = f"Hair {section}", f"Strays {section}"
    pick(ob(strays))                                                # the strays on their own: a material of their own
    assert bpy.ops.hair_shapes.new_material() == {"FINISHED"}
    own = mat(strays)
    assert own is not None and own != m and mat(hair) == m and hs.own_material(ob(strays)) == own
    other = hs.hair_material("Blonde")
    pick(ob(hair))
    assert bpy.ops.hair_shapes.pick_material(material=other.name) == {"FINISHED"}
    assert mat(hair) == other and mat(strays) == own, "strays given their own material keep it"
    assert bpy.ops.hair_shapes.grow_hair(section=section, **SMALL) == {"FINISHED"}
    assert mat(hair) == other and mat(strays) == own, ("grown again", mat(hair), mat(strays))
    pick(ob(hair), ob(strays))                                      # picked with their hair: they follow it again
    assert bpy.ops.hair_shapes.new_material() == {"FINISHED"}
    both = mat(hair)
    assert mat(strays) == both and hs.own_material(ob(strays)) is None
    pick(ob(hair))
    assert bpy.ops.hair_shapes.pick_material(material=m.name) == {"FINISHED"}
    assert mat(hair) == m and mat(strays) == m, "Pick Hair Material: the strays get it too"
    print(f"{section}: strays' own material kept through a pick and a regrow; picked with the hair, they follow again")


def test_check_fix(section):
    hair, strays = f"Hair {section}", f"Strays {section}"
    s = ob(strays)
    hs.use_material(s, None)                                        # as a file from before 1.2.158 may have it
    del s[hs.STRAYS_TAG]                                            # (an older file's strays: by their name)
    assert hs.strays_bare() == [(ob(hair), s)], hs.strays_bare()
    assert bpy.ops.hair_shapes.strays_material() == {"FINISHED"}
    assert mat(strays) == mat(hair) and hs.strays_bare() == []
    print(f"{section}: Give Strays Their Hair's Material fixed strays with none")


def test_strands_button(m):
    """the older Strands button, made again on one group, keeps the group's materials"""
    assert bpy.ops.hair_shapes.shape_strands(group="Bangs", **{k: v for k, v in SMALL.items()
                                                                if k not in ("guides", "children")}) == {"FINISHED"}
    assert mat("Hair Bangs") == m and mat("Strays Bangs") == m, (mat("Hair Bangs"), mat("Strays Bangs"))
    print("Strands button: made again, the group keeps its material")


setup()
drawn_group("Bangs", 0.)
m = test_new_material_follows("Bangs")
test_own_and_pick("Bangs", m)
test_check_fix("Bangs")
test_strands_button(m)
lock_section("Side", math.pi / 2)
m2 = test_new_material_follows("Side")
test_own_and_pick("Side", m2)
test_check_fix("Side")
print("OK")
