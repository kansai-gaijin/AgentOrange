# SPDX-License-Identifier: GPL-3.0-or-later
"""Gather into Project (1.2.148): a file made before the one-project model (1.2.129) keeps its HairShapes collection
at the top of the scene and its hair objects loose in the Scene Collection, outside the Hair Shapes project. The
Project panel says so, and one click (one undo step) gathers them; nothing moves by itself when a file opens.

- The HairShapes collection moves under the project's collection, whole, with its sections inside it, as
  hs._collection() makes it in a file with a project since 1.2.129. Every hs.*(collection="HairShapes") call finds
  it by name as before, and its eyes in the Outliner stay as they were.
- The hair objects that grow from the project (from HairShapes or a section in it, from a Hair Shapes group's
  strands section, or a bake of such hair) move into the project's Hair collection (grow.hair_collection()).

Only collections and links change: every hair object reads its section by pointer (its Shapes input), and a bake
finds its source by name (hs_source), so the hair and the bakes stay the same."""
import sys

import bpy

from . import grow
from . import hair_shapes as hs

addon = sys.modules[__package__]
SECTION_KEY = "hs_hairmesh_group"                                   # shape_tools.SECTION_KEY: "<root name>/<group id>"


def _tree(coll):
    return {coll, *coll.children_recursive} if coll is not None else set()


def _source(ob):
    """The live hair a bake (or a bake of a bake) was made from, by its hs_source name; the object itself if none."""
    seen = set()
    while ob is not None and ob.get("hs_source") and ob.name not in seen:
        seen.add(ob.name)
        nxt = bpy.data.objects.get(ob["hs_source"])
        if nxt is None:
            break
        ob = nxt
    return ob


def _of_project(ob, colls, root):
    """Hair that grows from these collections or from a strands section of this project's groups."""
    for c in hs._shape_collections(_source(ob)):
        if c in colls or (c.get(SECTION_KEY) or "").startswith(root.name + "/"):
            return True
    return False


def outside(context):
    """What sits outside the active project and belongs in it: (project collection, the loose HairShapes collection
    or None, [hair objects]); None without a project."""
    scene = context.scene
    shapes = scene.hs_shapes
    root = addon._project_root(shapes)
    if root is None or shapes not in scene.collection.children_recursive:
        return None
    inside = _tree(shapes)
    loose = bpy.data.collections.get(hs.SHAPES)
    if loose is not None and (loose in inside or loose not in scene.collection.children_recursive):
        loose = None
    colls = inside | _tree(loose)
    hair = [o for o in scene.objects if o.type == "CURVES" and not any(c in inside for c in o.users_collection)
            and _of_project(o, colls, root)]
    return shapes, loose, hair


def notice(found):
    """The notice's words: "HairShapes (3 sections), 5 hair objects", or None when nothing is outside."""
    if found is None:
        return None
    _shapes, loose, hair = found
    parts = []
    if loose is not None:
        n = len(loose.children)
        parts.append(f"{loose.name} ({n} section{'' if n == 1 else 's'})" if n else loose.name)
    if hair:
        parts.append(f"{len(hair)} hair object{'' if len(hair) == 1 else 's'}")
    return ", ".join(parts) or None


def _parents(scene, coll):
    """The collections of this scene that hold coll as a child."""
    return [c for c in (scene.collection, *scene.collection.children_recursive) if coll.name in c.children]


def _layer_states(context, colls):
    """Each collection's switches in every view layer of the scene (its eye, exclude, holdout, indirect only)."""
    out = {}

    def walk(vl, lc):
        if lc.collection in colls:
            out[(vl.name, lc.collection.name)] = (lc.exclude, lc.hide_viewport, lc.holdout, lc.indirect_only)
        for ch in lc.children:
            walk(vl, ch)
    for vl in context.scene.view_layers:
        walk(vl, vl.layer_collection)
    return out


def _put_back(context, states):
    def walk(vl, lc):
        st = states.get((vl.name, lc.collection.name))
        if st is not None:
            lc.exclude, lc.hide_viewport, lc.holdout, lc.indirect_only = st
        for ch in lc.children:
            walk(vl, ch)
    for vl in context.scene.view_layers:
        walk(vl, vl.layer_collection)


def gather(context):
    """Gather into Project's work: returns (the HairShapes collection moved or None, [hair objects moved])."""
    found = outside(context)
    if found is None:
        return None, []
    shapes, loose, hair = found
    if loose is not None:
        states = _layer_states(context, _tree(loose))
        hidden = {o.name: o.hide_get() for o in loose.all_objects if o.name in context.view_layer.objects}
        for p in _parents(context.scene, loose):
            p.children.unlink(loose)
        shapes.children.link(loose)
        _put_back(context, states)
        for o in loose.all_objects:
            if o.name in hidden and o.hide_get() != hidden[o.name]:
                o.hide_set(hidden[o.name])
    if hair:
        grow.move_to(grow.hair_collection(shapes), hair)
    return loose, hair


class HS_OT_gather(bpy.types.Operator):
    """Move what this file made before one project (Hair from Shapes 1.2.129) into the project: the HairShapes
    collection, with its sections, under the project's collection, and the hair objects grown from them or from the
    project's drawn sections into its Hair collection. Only places change: the hair and its settings stay as they
    are. One undo (Ctrl+Z) puts everything back"""
    bl_idname = "hair_shapes.gather"
    bl_label = "Gather into Project"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if notice(outside(context)) is None:
            cls.poll_message_set("Nothing outside the project")
            return False
        return True

    def execute(self, context):
        what = notice(outside(context))
        if what is None:
            self.report({"INFO"}, "Nothing outside the project")
            return {"CANCELLED"}
        gather(context)
        self.report({"INFO"}, f"Gathered into {addon._project_label(context)}: {what}. Ctrl+Z puts them back")
        return {"FINISHED"}


def draw_notice(context, lay):
    """The Project panel's notice, with the button, when something sits outside the project."""
    what = notice(outside(context))
    if what is None:
        return
    box = lay.box()
    col = box.column(align=True)
    col.label(text="Outside this project:", icon="INFO")
    col.label(text=what)
    box.operator("hair_shapes.gather", icon="COLLECTION_NEW")


CLASSES = (HS_OT_gather,)
