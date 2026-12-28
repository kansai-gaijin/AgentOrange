"""Hair from Shapes (GPL-3.0-or-later), as a Blender add-on: the same library agents call (hair_shapes.py), as buttons in
the 3D view's sidebar (N), Hair tab, for a person to finish the hair by hand. Since 1.2.146 the tab's panels (the
Hair Shapes ones too) run in stages: 1 Setup, 2 References, 3 Draw, 4 Grow Hair, 5 Style, 6 Check, 7 Bake & Export;
Open Hair Studio (studio.py) adds a workspace laid out for them. What they hold, in the order before 1.2.146:

  Project    the Hair Shapes project (+ makes one) and its Head: the Project dropdown and the Hair Shapes tab's
             project are one, braids, buns and cards go in its collection
  Reference Views  pictures of the style from cameras round the head (front, 45, left, back), on those cameras
             over the view, lined up with the head: draw against them, check from the same spots
  Hair cap   the scalp the hair roots on, never rendered: + (Make Hair Cap) finds a hairline from the ears;
             Fit Hair Cap (shrinkwrap icon) puts a cap made for another head (a MetaHuman groom scalp) on this one
  Hair Shapes  draw locks on the head (curves, walls, crowns: HairMesh by Riel, a port of Stylized HairMesh
             Creator by catarackta), or on a mesh of the hairstyle (Freehand, Project On Reference)
  Braids and Buns  a three-strand braid along a drawn curve, or a braided bun where the 3D cursor is, each a
             section with live strands; Add Bun: a bun as a shape to model (a preset or your mesh), its hair by
             Grow Hair in its Bun Shape panel (a Covering: Smooth, or a Rope or Braid wound round it; a gather
             point on the scalp); Live Braid: a braid that stays on your curve (its Braid panel),
             Light while editing: guides only while you drag
  Shapes     tubes on or off, stack the sections (the collection's children, the first nearest the scalp)
  Grow Hair  hair from a section of either kind (grow.py): a drawn one has its meshes built first when its curves
             or walls changed; the hair goes in the project's Hair collection, settings in the redo panel
  Hair Cards  Cards to Hair: imported hair cards, a section and hair each (a re-import keeps the hair)
  Bake       guides (comb them, the children stay live), strands (everything real), unbake
  Use        follow the head (cut-scenes in Blender), export a groom (.abc) for a game engine
  Hair Material  the active hair's material (or the one new hair gets): strand colours each strand or clump picks
             from, a root-to-tip gradient over them, gloss; New makes one (hs.hair_material); the hair's strays
             get it too (1.2.158)
"""
import sys

# Installed again over an older version (or Reload Scripts), Blender runs this file again in the same module and keeps
# the modules it imported before, in sys.modules and as names here (from . import x finds those first): without this
# the buttons would be new and the code behind them old until a restart
for _k in [k for k in sys.modules if k.startswith(__name__ + ".")]:
    del sys.modules[_k]
for _n in [n for n, v in globals().items() if isinstance(v, type(sys)) and v.__name__.startswith(__name__ + ".")]:
    del globals()[_n]

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty,
                       StringProperty)
from bpy_extras.io_utils import ExportHelper

from . import hair_shapes as hs
from . import ref_views
from . import studio
from . import check

# The ends (Convert Section, Strands from Hair Shapes): Trim cuts each strand by a random 0..Trim; Thin Tips
# (hs.thin_tips) by a random share of its length, most of them a little, and each clump by its own share; Tip Fade
# (hs.tip_fade) eases each strand to a point over its last share. Without them every lock ends on one line, full to the
# tip, and reads as a block of clay. The defaults keep a blunt cut blunt but not machine-cut (a hime fringe, 2026-12-09:
# its hem stays straight, its ends go soft); hanging locks with natural ends: 0.3 / 1.3 / 0.12, fade 0.2 (SKILL.md)
TRIM = 0.02
THIN = {"amount": 0.1, "bias": 1.8, "clump_amount": 0.02}
TRIM_TIP = "Each strand is shortened by a random 0 to this much (keep it under the shortest lock's length)"
THIN_TIP = ("Point-cut ends: each strand is cut by a random share of its length up to this, most of them only a little, "
            "so a lock's end fades out instead of stopping on one line. 0: off")
BIAS_TIP = "How many strands Thin tips leaves near full length: 1 cuts them by any amount evenly, higher keeps more long"
CLUMP_LENGTHS_TIP = ("Each clump is cut by its own random share of its length up to this, so the clumps end at "
                     "different lengths instead of on one hem. 0: off")
FADE = 0.15
FADE_TIP = ("Each strand eases to a point over this last share of its length and stays full above it, so the ends fade "
            "out without thinning the whole lock (Tip taper thins all of it). 0: off")


def _thin(amount, bias, clump_amount):
    """hair()'s thin= from the panel: None when both cuts are off."""
    return {"amount": amount, "bias": bias, "clump_amount": clump_amount} if amount > 0 or clump_amount > 0 else None


# The Strands button's Looks: whole sets of its settings, as a hime wig took them (2026-12-09) on a life-size head.
# Combed: hair combed smooth to where it's gathered (its ends are hidden there); Fringe: a blunt cut; Hanging Lock:
# a lock that hangs free; Curled Lock; Pointed Fringe: big points at the hem. Picking one fills the settings, which can
# then be changed one by one.
# Combed had 6 x 14 copies a guide: on sides combed into a bun (hair2, 2026-12-10) the scalp showed between the
# streaks in Cycles, 10 x 20 still let it through in places, 12 x 24 (the Fringe's) covers it. Its strands kept 1.2 mm
# around each copy and its clumps pulled from the root (shape 0.5): seen at a grazing angle (45, side views) the sides
# split into cords with skin between them; 5 mm and clumps only near the hidden ends (0.8) read as one smooth sheet.
_LOOK_BASE = dict(root_fade=0.012, root_share=0.6, tip_spread=0.0004, strand_radius=0.00005, smoothness=0, taper=0.1)
LOOKS = {
    "COMBED": dict(_LOOK_BASE, layer1=12, wander1=0.004, layer2=24, wander2=0.005, wave=0.06, density=3, points=28,
                   trim=0.0, clump_size=0.009, clumping=0.45, clump_shape=0.8, frizz=0.0004, noise=0.0008, thin=0.0,
                   thin_bias=1.8, clump_lengths=0.0, fade=0.0, volume=1.0),
    "FRINGE": dict(_LOOK_BASE, layer1=12, wander1=0.0025, layer2=24, wander2=0.0012, wave=0.06, density=4, points=28,
                   trim=0.002, clump_size=0.006, clumping=0.7, clump_shape=0.8, frizz=0.0008, noise=0.0015, thin=0.1,
                   thin_bias=1.8, clump_lengths=0.02, fade=0.15, volume=0.5),
    "LOCK": dict(_LOOK_BASE, layer1=12, wander1=0.004, layer2=24, wander2=0.0015, wave=0.07, density=3, points=40,
                 trim=0.004, clump_size=0.006, clumping=0.7, clump_shape=0.8, frizz=0.0008, noise=0.0015, thin=0.3,
                 thin_bias=1.3, clump_lengths=0.12, fade=0.2, volume=0.0),
    # Curled Lock (hair2's side locks, 2026-12-10): Hanging Lock's cut ends thinned a curl at the end of a lock to a few
    # wisps (the curl is its last third, where most strands stop); here the ends stay full to the tip, and 60 points
    # follow a turn of 2 cm smoothly
    "CURL": dict(_LOOK_BASE, layer1=12, wander1=0.004, layer2=24, wander2=0.0015, wave=0.07, density=3, points=60,
                 trim=0.002, clump_size=0.006, clumping=0.7, clump_shape=0.8, frizz=0.0008, noise=0.0015, thin=0.05,
                 thin_bias=1.8, clump_lengths=0.03, fade=0.1, volume=0.0),
    # Pointed Fringe (hair2's swept bangs, 2026-12-10, 1.2.28): the fringe stays whole and its last 30% gathers into a
    # few big points (30 mm clumps nearly all the way in), cut short only a little so the points keep their length.
    # Fringe's 6 mm clumps gave a blunt hem; 14 mm with the old clump curve opened slits from the part down. Volume 1
    # (1.2.34): drawn on a reference, with Volume 0 every strand lay in the shape's outer skin and from the side a
    # dark hollow showed between the fringe and the brow; from the front it looks the same either way
    "POINTED": dict(_LOOK_BASE, layer1=12, wander1=0.0025, layer2=24, wander2=0.0012, wave=0.06, density=4, points=28,
                    trim=0.0, clump_size=0.03, clumping=0.95, clump_shape=0.85, frizz=0.0003, noise=0.0008, thin=0.05,
                    thin_bias=1.8, clump_lengths=0.03, fade=0.1, volume=1.0),
}


# (1.2.182) Grow Hair's own viewport share, off by default: the operators' settings and the panel's (Scene)
OWN_VIEWPORT = dict(name="Own Viewport Share", default=False,
                    description="Hair grown now shows its own share of its strands in the viewport from its first "
                                "evaluation, in place of the scene's Viewport share. Other hair and the scene's share "
                                "are not touched; renders are unchanged")
OWN_SHARE = dict(name="Share", default=0.02, min=0.0, max=1.0, subtype="FACTOR", precision=3,
                 description="Own Viewport Share: the share of its strands the hair grown now shows. Moving the "
                             "scene's Viewport slider later sets every hair, this one too")


def _grow_share(context, op):
    """The viewport share new hair is made with: the operator's own when it is on, else the scene's."""
    return op.viewport if getattr(op, "own_viewport", False) else context.scene.hs_viewport


def _apply_look(self, _context):
    for k, v in LOOKS.get(self.look, {}).items():
        setattr(self, k, v)


ALL_GROUPS = "__ALL__"
_GROUP_ITEMS = []  # Blender keeps only pointers into a dynamic enum's strings: the list must outlive the callback


def _strand_groups(_self, context):
    """The Strands button's choices: every group with converted meshes in the scene, in the order they were made."""
    names = dict.fromkeys(o.get("hairmesh_group") or "Hair" for o in context.scene.objects
                          if o.get("hairmesh_type") == "mesh")
    _GROUP_ITEMS[:] = [(ALL_GROUPS, "All groups", "Every converted group that has no strands yet gets them")] + [
        (n, n, f"Strands on {n} alone, made again with these settings if it has them") for n in names]
    return _GROUP_ITEMS


def _group_hair(gname):
    """A group's strands and strays objects (Hair <group>, Strays <group>) that exist."""
    return [o for n in (f"Hair {gname}", f"Strays {gname}") if (o := bpy.data.objects.get(n)) is not None]


def _group_materials(gname):
    """(the strands' material, the strays' own) of a group, before _drop_strands(): made again, they keep them."""
    return hs.kept_materials(_group_hair(gname))


def _drop_strands(gname):
    """A group's strands and strays, so the Strands button can make them again with other settings."""
    for name in (f"Hair {gname}", f"Strays {gname}"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        data = ob.data
        bpy.data.objects.remove(ob)
        if data is not None and data.users == 0 and isinstance(data, bpy.types.Curves):
            bpy.data.hair_curves.remove(data)


def _shapes(context):
    return context.scene.hs_shapes or bpy.data.collections.get(hs.SHAPES)


def _is_root(ob):
    """A Hair Shapes project's root Empty (the shape tools' own test when they are on)."""
    if ob is None:
        return False
    if _tools_on:
        from .hairmesh.blender import session
        return session.is_root(ob)
    return bool(ob.get("hairmesh_text"))


def _project_root(coll):
    """The root Empty of the Hair Shapes project whose collection this is ("Hair Shapes: <name>"), else None."""
    if coll is None or not coll.get("hairmesh_root"):
        return None
    ob = bpy.data.objects.get(coll["hairmesh_root"])
    if _is_root(ob):
        return ob
    return next((o for o in coll.objects if _is_root(o)), None)  # (a root renamed since keeps the old stamp)


def _projects(scene):
    """[(the project's collection, its root)] in this scene, in the Outliner's order."""
    out = []
    for c in scene.collection.children_recursive:
        root = _project_root(c)
        if root is not None and root.name in scene.objects:
            out.append((c, root))
    return out


def _project_name(root):
    return root.get("hairmesh_project") or root.name


_PROJECT_ITEMS = []  # as _GROUP_ITEMS: the strings must outlive the callback


def _project_choices(_self, context):
    """The Project dropdown's choices: every Hair Shapes project in the scene, then a HairShapes collection that sits
    outside them (a file from before 1.2.129, or made from code without a project)."""
    items = [(c.name, _project_name(r), f"Work on the Hair Shapes project {_project_name(r)}: its head, its sections")
             for c, r in _projects(context.scene)]
    loose = bpy.data.collections.get(hs.SHAPES)
    if loose is not None and loose.name in context.scene.collection.children:
        items.append((loose.name, f"{hs.SHAPES} (lock sections)", "The HairShapes collection at the top of the scene: "
                      "braids, buns, cards and locks made from code, outside any Hair Shapes project"))
    _PROJECT_ITEMS[:] = items or [("NONE", "No project", "Make one with New (+)")]
    return _PROJECT_ITEMS


def _project_label(context):
    """What the Project dropdown shows: the project or collection the Hair tab works on."""
    coll = context.scene.hs_shapes
    root = _project_root(coll)
    if root is not None:
        return _project_name(root)
    if coll is not None:
        return coll.name
    loose = bpy.data.collections.get(hs.SHAPES)
    return f"{hs.SHAPES} (lock sections)" if loose is not None else "No project"


def _drawn(coll):
    """A drawn section: a Hair Shapes group's collection (tagged by the shape tools). The project builds what is in it
    from its curves and walls, so the Hair tab's section tools leave it to the Hair Shapes tools."""
    return coll is not None and coll.get("hairmesh_id") is not None


def _lock_sections(shapes):
    """(the lock sections under the shapes collection, the drawn ones), each in the Outliner's order (never the
    project's Hair collection, where Grow Hair puts the hair)."""
    kids = [c for c in shapes.children if not c.get("hs_hair_collection")] if shapes is not None else []
    return [c for c in kids if not _drawn(c)], [c for c in kids if _drawn(c)]


class HS_OT_use_project(bpy.types.Operator):
    """Work on this project in the Hair tab: its collection holds the sections (braids, buns and cards go in it) and
    its head becomes the Head. The Hair Shapes tool works on it too"""
    bl_idname = "hair_shapes.use_project"
    bl_label = "Project"
    bl_options = {"UNDO"}  # no redo panel: its list would only offer the same choices again
    project: EnumProperty(name="Project", items=_project_choices)

    def execute(self, context):
        coll = bpy.data.collections.get(self.project)
        if coll is None:
            self.report({"ERROR"}, "No project: make one with New (+)")
            return {"CANCELLED"}
        sc = context.scene
        sc.hs_shapes = coll
        root = _project_root(coll)
        if root is not None:
            if _tools_on:
                from .hairmesh.blender import project_ops, session
                project_ops.hair_tab_follows(context, root)
                if session.find_root(context) != root:  # the Hair Shapes tool picks its project by the active object
                    context.view_layer.objects.active = root
                    session.find_root(context)
            self.report({"INFO"}, f"Project {_project_name(root)}")
        return {"FINISHED"}


def _head_changed(scene, context):
    """The Head field is the active project's head: a mesh set there becomes the project's head, as Set Head does."""
    ob, root = scene.hs_surface, _project_root(scene.hs_shapes)
    if ob is None or root is None or not _tools_on:
        return
    from .hairmesh.blender import project_ops, session
    if session.head_object(root) == ob:
        return
    try:
        project_ops.use_as_head(context, root, ob)
    except ValueError as e:
        print(f"Hair from Shapes: {ob.name} is the Head, but not the project's head: {e}")


def _head_poll(_scene, ob):
    """The Head field lists meshes that can be a head (1.2.141: no hair cap, no mesh the add-on made)."""
    if ob.type != "MESH":
        return False
    try:
        from .hairmesh.blender import heads
    except ImportError:
        return True
    return not heads.made(ob)


def _grow_on(context, ob=None):
    """What hair is attached to when baked: the hair cap when there is one, else the head."""
    return context.scene.hs_cap or _surface(context, ob)


def _surface(context, ob=None):
    if context.scene.hs_surface:
        return context.scene.hs_surface
    if ob is not None and ob.parent and ob.parent.type == "MESH":
        return ob.parent
    return None


def _viewport_share(scene, _context=None):
    """Sets how many of the children every live hair object shows in the viewport (renders get all)."""
    for ob in bpy.data.objects:
        for md in ob.modifiers:
            if md.type == "NODES" and md.node_group and md.node_group.name.startswith(("Duplicate Hair Curves", hs.LAYERS)):
                for i in md.node_group.interface.items_tree:
                    if getattr(i, "in_out", "") == "INPUT" and i.name in ("Viewport Amount", "Viewport"):
                        getattr(md.properties.inputs, i.identifier).value = scene.hs_viewport
        if ob.type == "CURVES" and ob.modifiers:
            ob.update_tag()


def _hair_selected(context):
    return [o for o in context.selected_objects if o.type == "CURVES"]


class HS_OT_tubes(bpy.types.Operator):
    """Show the locks as tubes of their radius, or as bare curves and wireframe slabs (always bare before converting)"""
    bl_idname = "hair_shapes.tubes"
    bl_label = "Tubes"
    bl_options = {"REGISTER", "UNDO"}
    on: BoolProperty(name="On", default=True)

    def execute(self, context):
        coll = _shapes(context)
        if coll is None:
            self.report({"ERROR"}, "No shapes collection")
            return {"CANCELLED"}
        if _project_root(coll) is None:
            for c in [coll, *coll.children_recursive]:
                hs.preview(c.name, on=self.on)
            _shapes_visible(context, coll, True)  # either way the person wants to see the shapes
            return {"FINISHED"}
        # a Hair Shapes project: its lock sections only (a drawn section's walls and meshes are the project's)
        locks, drawn = _lock_sections(coll)
        for c in locks:
            hs.preview(c.name, on=self.on)
            _shapes_visible(context, c, True)
        _shapes_visible(context, coll, True)
        self.report({"INFO"}, f"Tubes {'on' if self.on else 'off'}: {', '.join(c.name for c in locks) or 'no lock sections'}"
                              + (f"; tubes do not apply to drawn sections ({', '.join(c.name for c in drawn)}): the "
                                 "Hair Shapes tool builds them" if drawn else ""))
        return {"FINISHED"}


def _layer_collection(root, coll):
    if root.collection == coll:
        return root
    for ch in root.children:
        found = _layer_collection(ch, coll)
        if found:
            return found
    return None


def _shapes_visible(context, coll, show):
    """Shows or hides the shapes collection (its eye in the outliner); the hair still reads hidden shapes."""
    lc = _layer_collection(context.view_layer.layer_collection, coll)
    if lc is not None:
        lc.hide_viewport = not show
        if show:
            lc.exclude = False


class HS_OT_hide_shapes(bpy.types.Operator):
    """Hide the shapes so only the hair shows (the hair still reads them)"""
    bl_idname = "hair_shapes.hide_shapes"
    bl_label = "Hide Shapes"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        coll = _shapes(context)
        if coll is None:
            self.report({"ERROR"}, "No shapes collection")
            return {"CANCELLED"}
        if _project_root(coll) is None:
            _shapes_visible(context, coll, False)
            return {"FINISHED"}
        # a Hair Shapes project: hiding its collection would hide the tool's curves too; its lock sections go
        locks, drawn = _lock_sections(coll)
        for c in locks:
            _shapes_visible(context, c, False)
        self.report({"INFO"}, f"Hidden: {', '.join(c.name for c in locks) or 'no lock sections'}"
                              + (f"; Hide does not apply to drawn sections ({', '.join(c.name for c in drawn)}): "
                                 "turn their eye off in the Hair Shapes Outliner" if drawn else ""))
        return {"FINISHED"}


class HS_OT_stack(bpy.types.Operator):
    """Layer the sections like shingles: each child collection of the shapes collection is lifted over the
    ones listed before it (the first is nearest the scalp). Deep crossings are listed in the info log. Drawn
    sections (Hair Shapes groups) are never lifted: the project builds them from their curves, so the lock
    sections after them are lifted over them instead"""
    bl_idname = "hair_shapes.stack"
    bl_label = "Stack Sections"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        coll = _shapes(context)
        surf = _surface(context)
        if coll is None or surf is None:
            self.report({"ERROR"}, "Set the shapes collection and the head (surface) first")
            return {"CANCELLED"}
        locks, drawn = _lock_sections(coll)
        order = [c.name for c in coll.children if c in locks or c in drawn]
        if drawn and not locks:
            self.report({"ERROR"}, "Stack lifts lock sections (braids, buns, cards, tube locks); drawn sections are "
                                   "built from their curves: edit those in the Hair Shapes tool")
            return {"CANCELLED"}
        res = hs.stack(order, surf, keep=[c.name for c in drawn])
        self.report({"INFO"}, "; ".join(f"{k}: {v[0]} points, up to {v[1] * 1000:.0f} mm" for k, v in res.items()
                                        if k not in {c.name for c in drawn})
                    + (f"; drawn sections ({', '.join(c.name for c in drawn)}) are not moved (the Hair Shapes tool "
                       "builds them): the sections after them are lifted over them" if drawn else ""))
        return {"FINISHED"}


_SECTION_ITEMS = []  # as _GROUP_ITEMS: the strings must outlive the callback


def _section_choices(_self, context):
    """Delete Section's choices: the sections under the shapes collection, in the Outliner's order."""
    shapes = _shapes(context)
    _SECTION_ITEMS[:] = [(c.name, f"{c.name} (drawn)", f"{c.name}: a Hair Shapes group, with its curves, walls, "
                          "meshes and the hair that grows from them") if _drawn(c) else
                         (c.name, c.name, f"{c.name}: its shapes and the hair that grows from them")
                         for c in (shapes.children if shapes is not None else ())
                         if not c.get("hs_hair_collection")] or [
        ("NONE", "No sections", "Nothing under the shapes collection")]
    return _SECTION_ITEMS


class HS_OT_delete_section(bpy.types.Operator):
    """Delete a section with its shapes and the hair that grows from it (Hair and Strays): a bun or a braid to make
    again, without finding its collection and its hair in the Outliner. A bake of its hair stays. A drawn section
    (a Hair Shapes group) goes as Delete Group does: its curves and walls leave the project too, so it does not
    come back"""
    bl_idname = "hair_shapes.delete_section"
    bl_label = "Delete Section"
    bl_options = {"UNDO"}  # no redo panel: its Section list would offer the sections left
    section: EnumProperty(name="Section", items=_section_choices)

    def _section(self, context):
        shapes = _shapes(context)
        coll = bpy.data.collections.get(self.section)
        if shapes is None or coll is None or coll.name not in shapes.children:
            self.report({"ERROR"}, "No such section under the shapes collection")
            return None
        return coll

    def invoke(self, context, event):
        coll = self._section(context)
        if coll is None:
            return {"CANCELLED"}
        if _drawn(coll):
            from .hairmesh.blender import roots
            root = _project_root(_shapes(context))
            gids = [c["hairmesh_id"] for c in (coll, *coll.children_recursive) if _drawn(c)]
            hair = [o.name for o in roots.strands_of(root, gids)] if root is not None else []
            return context.window_manager.invoke_confirm(
                self, event, title=f'Delete the drawn section "{coll.name}"?', confirm_text="Delete", icon="WARNING",
                message="Its curves, walls and meshes" + (f" and {', '.join(hair)}" if hair else "") + " go too")
        n = len(coll.all_objects)
        hair = [o.name for c in (coll, *coll.children_recursive) for o in hs.grown_from(c)]
        return context.window_manager.invoke_confirm(
            self, event, title=f'Delete the section "{coll.name}"?', confirm_text="Delete", icon="WARNING",
            message=f"Its {n} shape{'' if n == 1 else 's'}" + (f" and {', '.join(hair)}" if hair else "") + " go too")

    def execute(self, context):
        coll = self._section(context)
        if coll is None:
            return {"CANCELLED"}
        name = coll.name
        if _drawn(coll):
            return self._delete_group(context, coll)
        colls = [coll, *coll.children_recursive]
        hair = list(dict.fromkeys(o for c in colls for o in hs.grown_from(c)))
        own = [o for o in coll.all_objects if all(u in colls for u in o.users_collection)]  # not linked elsewhere
        data = list(dict.fromkeys(o.data for o in hair + own if o.data is not None))
        gone = [o.name for o in hair]
        bpy.data.batch_remove(list(dict.fromkeys(hair + own)))
        bpy.data.batch_remove(colls)
        bpy.data.batch_remove([d for d in data if d.users == 0])
        self.report({"INFO"}, f"{name} deleted" + (f", with {', '.join(gone)}" if gone else ""))
        return {"FINISHED"}

    def _delete_group(self, context, coll):
        """A drawn section: its group leaves the project (shape_tools.delete), which takes its collection, meshes,
        strands section and hair along. Removing only the collection would leave the group in the project's saved
        data, and the next change would build it again."""
        from . import shape_tools
        from .hairmesh.blender import roots, session
        name, gid = coll.name, coll["hairmesh_id"]
        root = _project_root(_shapes(context))
        if root is None or not _tools_on:
            self.report({"ERROR"}, f"{name} is a Hair Shapes group, and its project is not here: delete it in the "
                                   "Hair Shapes Outliner")
            return {"CANCELLED"}
        P = session.get_project(root)
        if gid not in P.items or P.items[gid].type != "group":
            self.report({"ERROR"}, f"{name}: no such group in the project")
            return {"CANCELLED"}
        gids = [c["hairmesh_id"] for c in (coll, *coll.children_recursive) if _drawn(c)]
        gone = [o.name for o in roots.strands_of(root, gids)]
        shape_tools._delete(root, P, [gid])
        self.report({"INFO"}, f"{name} deleted from the project" + (f", with {', '.join(gone)}" if gone else ""))
        return {"FINISHED"}


class HS_OT_convert(bpy.types.Operator):
    """Turn a section into live strand hair: the one picked from the menu (without one, the Outliner's active
    collection). Edit the locks afterwards and the hair follows; tune it in the redo panel or on its modifiers"""
    bl_idname = "hair_shapes.convert"
    bl_label = "Convert Section"
    bl_options = {"REGISTER", "UNDO"}
    section: StringProperty(name="Section", default="", options={"HIDDEN"},
                            description="The section's collection; empty: the Outliner's active collection")
    guides: IntProperty(name="Guides per lock", default=10, min=1, max=64)
    smoothness: IntProperty(name="Smoothness", default=2, min=0, max=4,
                            description="Mesh shapes: smoothing levels before the guides (a low-poly shape turns round)")
    density: IntProperty(name="Density", default=1, min=0, max=4,
                         description="Mesh shapes: each level doubles the guides across the shape")
    style: EnumProperty(name="Children", default="AUTO", items=(
        ("AUTO", "Auto", "Layers when the section has mesh shapes, Clumps for curve locks only"),
        ("LAYERS", "Layers", "Copies of copies, each wandering on its own: big shapes break up like a groom"),
        ("CLUMPS", "Clumps", "Children spread round each guide and clumped to it: thin locks stay thin")))
    wander1: FloatProperty(name="Wander (clumps)", default=0.012, min=0.0, unit="LENGTH", precision=4,
                           description="Layers: how far each clump wanders off its guide")
    wander2: FloatProperty(name="Wander (strands)", default=0.004, min=0.0, unit="LENGTH", precision=4,
                           description="Layers: how far each strand wanders off its clump")
    wave: FloatProperty(name="Wave length", default=0.07, min=0.001, unit="LENGTH", precision=3,
                        description="Layers: about how long one wave of the wander is")
    children: IntProperty(name="Children per guide", default=60, min=0, max=400)
    spread: FloatProperty(name="Spread", default=0.0025, min=0.0, unit="LENGTH", precision=4)
    clump: FloatProperty(name="Clump", default=0.55, min=0.0, max=1.0,
                         description="How far strands pull together towards the tip (Clumps: round each guide; "
                                     "Layers: into clumps Clump size across)")
    clump_size: FloatProperty(name="Clump size", default=0.006, min=0.0, unit="LENGTH", precision=4,
                              description="Layers: how wide the clumps are, strands about this far apart part way "
                                          "down gather into one. 0: none (a mesh shape's dense guides then read "
                                          "as one smooth, plastic sheet)")
    trim: FloatProperty(name="Trim", default=TRIM, min=0.0, unit="LENGTH", precision=4, description=TRIM_TIP)
    thin: FloatProperty(name="Thin tips", default=THIN["amount"], min=0.0, max=1.0, subtype="FACTOR", description=THIN_TIP)
    thin_bias: FloatProperty(name="Thin bias", default=THIN["bias"], min=1.0, max=10.0, description=BIAS_TIP)
    clump_lengths: FloatProperty(name="Clump lengths", default=THIN["clump_amount"], min=0.0, max=1.0, subtype="FACTOR",
                                 description=CLUMP_LENGTHS_TIP + " (Layers with a Clump size)")
    frizz: FloatProperty(name="Frizz", default=0.0006, min=0.0, unit="LENGTH", precision=4)
    noise: FloatProperty(name="Noise", default=0.0012, min=0.0, unit="LENGTH", precision=4)
    curl: FloatProperty(name="Curl", default=0.0, min=0.0, unit="LENGTH", precision=4)
    strand_radius: FloatProperty(name="Strand radius", default=0.00006, min=0.0, unit="LENGTH", precision=5)
    taper: FloatProperty(name="Tip taper", default=0.1, min=0.0, max=1.0,
                         description="How early each strand thins towards its tip: 0.1 stays full almost to the end "
                                     "(blunt, solid ends); 0.5 thins evenly from the root (the lower half reads "
                                     "see-through); 0 never thins")
    fade: FloatProperty(name="Tip fade", default=FADE, min=0.0, max=1.0, subtype="FACTOR", description=FADE_TIP)
    strays: BoolProperty(name="Add strays", default=True)

    def execute(self, context):
        if self.section:
            coll = bpy.data.collections.get(self.section)
            if coll is None:
                self.report({"ERROR"}, f"No section {self.section}")
                return {"CANCELLED"}
        else:
            coll = context.view_layer.active_layer_collection.collection
        if coll is not None and _drawn(coll):
            self.report({"ERROR"}, f"{coll.name} is drawn with Hair Shapes: grow its hair with Grow Hair")
            return {"CANCELLED"}
        if coll is not None and _project_root(coll) is not None:
            self.report({"ERROR"}, f"{coll.name} is a whole Hair Shapes project: pick one of its sections")
            return {"CANCELLED"}
        if coll is None or not coll.all_objects:
            self.report({"ERROR"}, "Pick a section with shapes in it (Convert Section's menu)")
            return {"CANCELLED"}
        surf = _surface(context)
        hs.preview(coll.name, on=False)
        had, own = hs.kept_materials(hs.grown_from(coll))           # (1.2.158) its hair's material, else new hair's
        mat = had or context.scene.hs_material
        style = self.style
        if style == "AUTO":
            style = "LAYERS" if any(o.type == "MESH" for o in coll.all_objects) else "CLUMPS"
        layers = {"wander1": self.wander1, "wander2": self.wander2, "wave": self.wave} if style == "LAYERS" else None
        clumps = {"size": self.clump_size, "factor": self.clump} if layers and self.clump_size > 0 and self.clump > 0 else None
        ob = hs.hair(f"Hair {coll.name}", coll.name, guides=self.guides, smoothness=self.smoothness, density=self.density,
                     layers=layers, children=self.children, spread=self.spread,
                     clump=self.clump, trim=self.trim, frizz=self.frizz, noise=self.noise, curl=self.curl,
                     strand_radius=self.strand_radius, material=mat, parent=surf, viewport=context.scene.hs_viewport,
                     light=context.scene.hs_light_preview,
                     cap=context.scene.hs_cap, taper=self.taper, clumps=clumps, fade=self.fade,
                     thin=_thin(self.thin, self.thin_bias, self.clump_lengths if clumps else 0.0))
        if self.strays:  # they curl like the section, or a little (straight hair's flyaways)
            st = hs.strays(f"Strays {coll.name}", coll.name, material=mat, parent=surf, cap=context.scene.hs_cap,
                           curl=max(self.curl, 0.0015))
            if own is not None:
                hs.set_own_material(st, own)
        coll.hide_render = True
        context.view_layer.objects.active = ob
        return {"FINISHED"}


class HS_MT_convert_section(bpy.types.Menu):
    """Convert Section's choices: the lock sections of the project (or of the shapes collection)."""
    bl_idname = "HS_MT_convert_section"
    bl_label = "Convert Section"

    def draw(self, context):
        lay, shapes = self.layout, _shapes(context)
        locks, drawn = _lock_sections(shapes)
        if shapes is not None and _project_root(shapes) is None and any(o.type in ("CURVE", "MESH")
                                                                        for o in shapes.objects):
            lay.operator("hair_shapes.convert", text=f"{shapes.name} (its own locks)").section = shapes.name
        for c in locks:
            lay.operator("hair_shapes.convert", text=c.name).section = c.name
        if drawn:
            lay.separator()
            lay.label(text="Drawn sections: Grow Hair", icon="INFO")
        elif not locks and shapes is None:
            lay.label(text="No sections yet", icon="INFO")


class HS_OT_cards(bpy.types.Operator):
    """Hair cards from a card app (select the imported card objects): creases each card's root, gives each
    object its own section and converts it. An object you bring in again (same name or name.001) replaces
    the old cards' mesh instead, so its hair, and every setting you changed on it, stays"""
    bl_idname = "hair_shapes.cards"
    bl_label = "Cards to Hair"
    bl_options = {"REGISTER", "UNDO"}
    children: IntProperty(name="Children per guide", default=20, min=0, max=400,
                          description="For new sections (a card already gives a guide per lengthwise edge)")
    trim: FloatProperty(name="Trim", default=TRIM, min=0.0, unit="LENGTH", precision=4, description=TRIM_TIP)
    thin: FloatProperty(name="Thin tips", default=THIN["amount"], min=0.0, max=1.0, subtype="FACTOR", description=THIN_TIP)
    thin_bias: FloatProperty(name="Thin bias", default=THIN["bias"], min=1.0, max=10.0, description=BIAS_TIP)
    fade: FloatProperty(name="Tip fade", default=FADE, min=0.0, max=1.0, subtype="FACTOR", description=FADE_TIP)
    strays: BoolProperty(name="Add strays", default=True)

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        coll = _shapes(context)
        res = hs.cards_to_sections(context.selected_objects, shapes=coll.name if coll else hs.SHAPES)
        surf, mat = _surface(context), context.scene.hs_material
        made = []
        for section, how, points in res:
            if how != "new":
                continue
            ob = hs.hair(f"Hair {section}", section, points=points, children=self.children, material=mat,
                         parent=surf, viewport=context.scene.hs_viewport, cap=context.scene.hs_cap, trim=self.trim,
                         thin=_thin(self.thin, self.thin_bias, 0.0), fade=self.fade)
            if self.strays:
                hs.strays(f"Strays {section}", section, material=mat, parent=surf, cap=context.scene.hs_cap)
            bpy.data.collections[section].hide_render = True
            made.append(ob.name)
        upd = [s for s, how, _ in res if how == "updated"]
        self.report({"INFO"}, f"New: {', '.join(made) or 'none'}; updated: {', '.join(upd) or 'none'}")
        return {"FINISHED"}


class HS_OT_flip_roots(bpy.types.Operator):
    """Hair growing from the wrong end of some cards? Select their card objects: every card in them swaps
    its root and tip (the hair follows)"""
    bl_idname = "hair_shapes.flip_roots"
    bl_label = "Flip Roots"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        n = sum(hs.flip_card_roots(o) for o in context.selected_objects if o.type == "MESH")
        self.report({"INFO"}, f"{n} cards flipped")
        return {"FINISHED"}


class _Bake:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(_hair_selected(context))


class HS_OT_bake_guides(_Bake, bpy.types.Operator):
    """Make the selected live hair's guides real curves to comb in Curves Sculpt mode; the children, clumps
    and frizz stay live on top. The live object is kept, hidden"""
    bl_idname = "hair_shapes.bake_guides"
    bl_label = "Bake Guides"

    def execute(self, context):
        done = []
        for ob in _hair_selected(context):
            if ob.modifiers and ob.modifiers[0].name == "Shapes to Hair":
                done.append(hs.bake_guides(ob, _grow_on(context, ob)))
        if not done:
            self.report({"ERROR"}, "Select live hair (made by Convert Section)")
            return {"CANCELLED"}
        for o in context.selected_objects:
            o.select_set(False)
        for o in done:
            o.select_set(True)
        context.view_layer.objects.active = done[0]
        return {"FINISHED"}


class HS_OT_bake(_Bake, bpy.types.Operator):
    """Bake the selected hair (live, or brushed guides) into plain strands to brush, render or export. The
    source is kept, hidden: Unbake brings it back"""
    bl_idname = "hair_shapes.bake"
    bl_label = "Bake Strands"

    def execute(self, context):
        done = [hs.bake(ob, _grow_on(context, ob)) for ob in _hair_selected(context) if ob.modifiers]
        for o in context.selected_objects:
            o.select_set(False)
        for o in done:
            o.select_set(True)
        if done:
            context.view_layer.objects.active = done[0]
        return {"FINISHED"}


class HS_OT_unbake(_Bake, bpy.types.Operator):
    """Remove the selected bakes and show what they were baked from"""
    bl_idname = "hair_shapes.unbake"
    bl_label = "Unbake"

    def execute(self, context):
        for ob in [o for o in _hair_selected(context) if "hs_source" in o]:
            src = hs.unbake(ob)
            src.select_set(True)
            context.view_layer.objects.active = src
        return {"FINISHED"}


class HS_OT_follow(_Bake, bpy.types.Operator):
    """Make the selected baked hair follow the head as it moves and deforms (for cut-scenes in Blender)"""
    bl_idname = "hair_shapes.follow"
    bl_label = "Follow Head"

    def execute(self, context):
        for ob in _hair_selected(context):
            if "surface_uv_coordinate" not in ob.data.attributes:
                surf = _grow_on(context, ob)
                if surf is None:
                    self.report({"ERROR"}, f"{ob.name}: set the head (surface) first")
                    return {"CANCELLED"}
                hs.attach(ob, surf)
            hs.follow(ob)
        return {"FINISHED"}


class HS_OT_strand_counts(bpy.types.Operator):
    """Count the strands the selected hair renders: its guides times the children each one gets, without evaluating
    the children. Viewports show only the viewport share of them. Hair that Keep Share, Clear Of or a custom
    modifier filters is not counted. The count of each object is printed to the system console"""
    bl_idname = "hair_shapes.strand_counts"
    bl_label = "Count Strands"

    @classmethod
    def poll(cls, context):
        return bool(_hair_selected(context))

    def execute(self, context):
        r = hs.strand_counts(_hair_selected(context))
        check.LAST["counts"] = r
        check.popup(context, "Count Strands", check.count_lines(r), icon="LINENUMBERS_ON")
        left = f"; {len(r['uncounted'])} object(s) not counted (see the console)" if r["uncounted"] else ""
        self.report({"INFO"}, f"{r['strands']:,} strands render, viewports show {r['shown']:,} of them{left}")
        return {"FINISHED"}


class HS_OT_game_budget(_Bake, bpy.types.Operator):
    """Fit the selected live hair to a game's strand budget: fewer, slightly wider strands, still editable"""
    bl_idname = "hair_shapes.game_budget"
    bl_label = "Game Budget"
    strands: IntProperty(name="Strands", default=hs.GAME_STRANDS, min=1000, max=1000000,
                         description="All the selected hair together. Epic's MetaHuman head hair: 50,000 at LOD0, 25,000 at LOD1")
    widen: BoolProperty(name="Widen strands", default=True, description="Keep the hair's cover with fewer strands")

    def execute(self, context):
        before, after = hs.game_budget(_hair_selected(context), self.strands, self.widen)
        check.LAST["budget"] = (before, after)
        self.report({"INFO"}, f"{before} strands -> {after}")
        return {"FINISHED"}


class HS_OT_export_groom(_Bake, bpy.types.Operator, ExportHelper):
    """Export the selected hair as an Alembic groom for a game engine: one group per object, in centimetres"""
    bl_idname = "hair_shapes.export_groom"
    bl_label = "Export Groom (.abc)"
    filename_ext = ".abc"
    filter_glob: StringProperty(default="*.abc", options={"HIDDEN"})

    def execute(self, context):
        r = hs.export_groom(_hair_selected(context), self.filepath)
        self.report({"INFO"}, f"{r['groups']} groups, {r['strands']} strands, {r['points']} points")
        return {"FINISHED"}


class HS_OT_shape_strands(bpy.types.Operator):
    """Grow strands on the groups of the Hair Shapes project that have converted meshes (one hair object per group,
    live: it follows every conversion). All groups: the ones without strands get them. One group: its strands are made
    again with these settings, so each section can have its own (a fringe's blunt ends, a lock's soft ones). Look fills
    the settings for a kind of hair (Combed, Fringe, Hanging Lock, Curled Lock, Pointed Fringe)"""
    bl_idname = "hair_shapes.shape_strands"
    bl_label = "Strands from Hair Shapes"
    bl_options = {"REGISTER", "UNDO"}
    group: EnumProperty(name="Group", items=_strand_groups, default=0, options={"SKIP_SAVE"},
                        description="The group to grow strands on")
    look: EnumProperty(name="Look", default="KEEP", options={"SKIP_SAVE"}, update=_apply_look, items=(
        ("KEEP", "As Set", "The settings below as they are"),
        ("COMBED", "Combed", "Hair combed smooth to where it's gathered (a back, the sides into a bun, the layers under "
                             "the hair): wide, soft clumps and no cut ends"),
        ("FRINGE", "Fringe", "A blunt-cut fringe: dense hair, pointed clumps at the hem, ends that stay full and go soft"),
        ("LOCK", "Hanging Lock", "A lock that hangs free (a side lock): long strands, pointed clumps, ends that thin out "
                                 "at different lengths and fade"),
        ("CURL", "Curled Lock", "A lock whose end curls (a ringlet, a J): Hanging Lock with ends that stay full to the "
                                "tip, so the curl keeps its shape, and more points along each strand for the turn"),
        ("POINTED", "Pointed Fringe", "A fringe that stays whole and breaks into a few big pointed clumps over its "
                                      "last third (swept or anime bangs): wide clumps that meet in points, full ends")),
        description="Fill the settings below for a kind of hair, then change them one by one if needed")
    smoothness: IntProperty(name="Smoothness", default=0, min=0, max=4,
                            description="Smoothing levels before the guides (converted meshes are smooth already)")
    density: IntProperty(name="Density", default=1, min=0, max=4, description="Each level doubles the guides across a lock")
    even_roots: BoolProperty(name="Even roots", default=True,
                             description="Guides in between where two neighbouring guides lie much farther apart "
                                         "than the average two (a wall between strokes drawn far apart), so the hair is "
                                         "as thick there and no stripes of scalp show")
    points: IntProperty(name="Points", default=24, min=4, max=100,
                        description="Points along each strand: more for long or curving hair (40 on a lock to the chin)")
    volume: FloatProperty(name="Volume", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                          description="How deep the strands go into the hair's thickness: 0 all on the shape; 1 some of "
                                      "them down to the head, most near the shape. A shape drawn on the outside of the "
                                      "hair (on a reference sculpt) needs it, or the hair reads as a hollow shell: the "
                                      "scalp shows between the streaks and its edges float off the head")
    layer1: IntProperty(name="Copies (clumps)", default=7, min=1, max=100,
                        description="Copies of every guide, each wandering on its own: the clumps")
    wander1: FloatProperty(name="Wander (clumps)", default=0.012, min=0.0, unit="LENGTH", precision=4)
    layer2: IntProperty(name="Copies (strands)", default=10, min=1, max=200,
                        description="Copies of every clump copy: the strands. A render gets guides x clumps x strands "
                                    "(skin shows through thin hair in Cycles: 14-24 on a full head); the viewport "
                                    "shows the Viewport share of them")
    wander2: FloatProperty(name="Wander (strands)", default=0.004, min=0.0, unit="LENGTH", precision=4)
    flyaways: FloatProperty(name="Flyaways", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                            description="Share of strands that stray from each clump within the same hair object")
    flyaway_wander: FloatProperty(name="Flyaway wander", default=0.008, min=0.0, max=1.0, unit="LENGTH", precision=4,
                                  description="Extra wander on those strands, growing from zero over a quarter wave")
    wave: FloatProperty(name="Wave length", default=0.07, min=0.001, unit="LENGTH", precision=3)
    root_fade: FloatProperty(name="Root fade", default=0.03, min=0.0, max=1.0, unit="LENGTH", precision=3,
                             description="The wander grows to full over this far from the root")
    root_share: FloatProperty(name="Root share", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                              description="The share of the wander at the root itself: higher spreads the roots, so "
                                          "no lines of scalp show between guides at a part")
    root_taper: FloatProperty(name="Root taper", default=0., min=0., max=1., unit="LENGTH", precision=4,
                              description="Soften a sharp hairline by thinning each strand over this distance "
                                          "from its root, with some variation in length. Zero keeps the full radius")
    strand_radius: FloatProperty(name="Strand radius", default=0.00006, min=0.0, unit="LENGTH", precision=5)
    taper: FloatProperty(name="Tip taper", default=0.1, min=0.0, max=1.0,
                         description="How early each strand thins towards its tip: 0.1 stays full almost to the end "
                                     "(blunt, solid ends); 0.5 thins evenly from the root (the lower half reads "
                                     "see-through); 0 never thins")
    fade: FloatProperty(name="Tip fade", default=FADE, min=0.0, max=1.0, subtype="FACTOR", description=FADE_TIP)
    clump_size: FloatProperty(name="Clump size", default=0.006, min=0.0, unit="LENGTH", precision=4,
                              description="How wide the clumps are: strands about this far apart part way down "
                                          "gather into one clump. 0: no clumps")
    clumping: FloatProperty(name="Clumping", default=0.7, min=0.0, max=1.0,
                            description="How far each clump's strands pull together at the tip: 0 keeps them apart "
                                        "(a smooth, combed sheet that reads as plastic); 0.7 pointed tips with small "
                                        "gaps between them; 1 each clump ends in one point")
    clump_shape: FloatProperty(name="Clump shape", default=0.8, min=0.0, max=1.0,
                               description="Where along the strands the clumps gather. Up to 0.5 from the root on "
                                           "(0.5 growing evenly to the tip, lower sooner): grooves down the hair, and "
                                           "gaps that can run its whole length. Over 0.5 the hair stays whole and only "
                                           "its last part gathers: 0.8 the last 40%, 0.85 the last 30% (a fringe's hem "
                                           "breaks into points)")
    tip_spread: FloatProperty(name="Tip spread", default=0.0, min=0.0, unit="LENGTH", precision=4,
                              description="How far each clump's tips fan apart (a few tenths of a millimetre keeps the "
                                          "points from ending as one needle). 0: off")
    frizz: FloatProperty(name="Frizz", default=0.0006, min=0.0, unit="LENGTH", precision=4,
                         description="A small random kink along every strand")
    noise: FloatProperty(name="Noise", default=0.0012, min=0.0, unit="LENGTH", precision=4,
                         description="A slow random drift along every strand")
    trim: FloatProperty(name="Trim", default=TRIM, min=0.0, unit="LENGTH", precision=4, description=TRIM_TIP)
    thin: FloatProperty(name="Thin tips", default=THIN["amount"], min=0.0, max=1.0, subtype="FACTOR", description=THIN_TIP)
    thin_bias: FloatProperty(name="Thin bias", default=THIN["bias"], min=1.0, max=10.0, description=BIAS_TIP)
    clump_lengths: FloatProperty(name="Clump lengths", default=THIN["clump_amount"], min=0.0, max=1.0, subtype="FACTOR",
                                 description=CLUMP_LENGTHS_TIP)
    strays: BoolProperty(name="Add strays", default=True,
                         description="A sparse layer of loose hairs per group that leave the flow and end early "
                                     "(without them the hair reads clean and CG)")

    @classmethod
    def poll(cls, context):
        return any(o.get("hairmesh_type") == "mesh" for o in context.scene.objects)

    def execute(self, context):
        from . import shape_tools
        groups, kept = None, None
        if self.group and self.group != ALL_GROUPS:
            groups = [self.group]
            kept = _group_materials(self.group)
            _drop_strands(self.group)
        clumps = None
        if self.clump_size > 0 and self.clumping > 0:
            clumps = {"size": self.clump_size, "factor": self.clumping, "shape": self.clump_shape}
            if self.tip_spread > 0:
                clumps["tip_spread"] = self.tip_spread
        try:
            made = shape_tools.strands(groups=groups, material=context.scene.hs_material, parent=_surface(context),
                                       cap=context.scene.hs_cap,
                                       layers={"layer1": self.layer1, "wander1": self.wander1, "layer2": self.layer2,
                                               "wander2": self.wander2, "wave": self.wave, "root_fade": self.root_fade,
                                               "root_share": self.root_share, "flyaways": self.flyaways,
                                               "flyaway_wander": self.flyaway_wander},
                                       points=self.points,
                                       clumps=clumps,
                                       smoothness=self.smoothness, density=self.density, strand_radius=self.strand_radius,
                                       viewport=context.scene.hs_viewport, light=context.scene.hs_light_preview,
                                       taper=self.taper, frizz=self.frizz,
                                       noise=self.noise, strays=self.strays, trim=self.trim, fade=self.fade,
                                       volume=self.volume, even_roots=self.even_roots, root_taper=self.root_taper,
                                       thin=_thin(self.thin, self.thin_bias,
                                                  self.clump_lengths if self.clump_size > 0 and self.clumping > 0 else 0.0))
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if kept is not None:
            hs.give_materials(_group_hair(self.group), *kept)
        self.report({"INFO"}, f"Strands on {len(made)} group(s): " + ", ".join(made))
        return {"FINISHED"}


def _replaced_cap(sc, head, new=None):
    """The scene's Hair cap that Make Hair Cap deletes and Fit Hair Cap hides as old, or None: only a cap the add-on
    made for this head by both tests, its tag naming the head and nothing tying it to another mesh: every mesh it is
    parented or bound to (heads.cap_ties) is the head, or there is none (1.2.160). A cap tied to the head and to
    another mesh too is not replaced, though heads.cap_of counts it the head's for roots: deleting is kept to the
    plain case. Never `new` (the mesh being fitted). Up to 1.2.159 the tag alone: a cap of another head that has
    this head's old name was taken too. A cap whose tag names another (its head renamed) is left as it is, as
    before: the person's own scalp may be one, and a rename is no reason to delete it"""
    from .hairmesh.blender import heads
    old = sc.hs_cap
    if old is None or old == new or head is None or old.get("hs_cap_of") != head.name:
        return None
    if any(t != head for t in heads.cap_ties(old)):
        return None
    return old if heads.cap_of(old, head) else None


def _kept_note(kept):
    """Make and Fit Hair Cap's report on a Hair cap they did not replace (_replaced_cap)"""
    return f"; {kept.name}, the Hair cap before, was left as it was" if kept else ""


class HS_OT_make_cap(bpy.types.Operator):
    """The hair cap: the Head's scalp inside a hairline found from its ears, as its own mesh just over the head. It's
    never rendered (no engine shows a cap), so the strands must cover the scalp themselves. It becomes the Hair cap and
    the Head's hair roots on it. Made again, it replaces the cap this button made. A cap with a real hairline (a
    MetaHuman groom scalp) is better: Fit Hair Cap"""
    bl_idname = "hair_shapes.make_cap"
    bl_label = "Make Hair Cap"
    bl_options = {"REGISTER", "UNDO"}
    front: FloatProperty(name="Forehead", default=0.45, min=0.0, max=1.0, subtype="FACTOR",
                         description="The hairline over the forehead: how far up from the ears' tops to the top of the head")
    sideburn: FloatProperty(name="Sideburns", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                            description="How far down in front of each ear the hairline comes, as a share of the ear")
    nape: FloatProperty(name="Nape", default=0.012, min=0.0, max=0.05, unit="LENGTH", precision=3,
                        description="How far below the earlobes the hairline is at the back of the neck")
    fade: FloatProperty(name="Soft edge", default=0.006, min=0.0, max=0.03, unit="LENGTH", precision=3,
                        description="How wide the cap's edge fades out across the hairline")

    @classmethod
    def poll(cls, context):
        return context.scene.hs_surface is not None

    def execute(self, context):
        sc = context.scene
        head = sc.hs_surface
        try:
            line = hs.hairline(head, front=self.front, nape=self.nape, sideburn=self.sideburn)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        old = _replaced_cap(sc, head)
        kept = sc.hs_cap if sc.hs_cap is not None and old is None else None
        cap = hs.hair_cap(head, line, fade=self.fade)
        sc.hs_cap = cap
        hair = hs.use_cap(cap, head)
        if old is not None:
            me = old.data
            bpy.data.objects.remove(old)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
            cap.name = cap.data.name = "HairCap"
        self.report({"INFO"}, f"{cap.name}: {len(cap.data.polygons)} faces on {head.name}; "
                              f"{len(hair)} hair object(s) root on it{_kept_note(kept)}")
        return {"FINISHED"}


class HS_OT_fit_cap(bpy.types.Operator):
    """Fit the active mesh onto the Head as the hair cap: a scalp made for another head (a MetaHuman groom's
    SKM_MH_Groom_Scalp), with its real hairline. Append the scalp and the head it was made for, select that head, then the
    scalp (active), and click: the scalp moves the way its head lines up with this Head, is subdivided so it follows the
    head's curve, and shrinkwrapped on. With only the scalp selected, place it by hand first. Never rendered"""
    bl_idname = "hair_shapes.fit_cap"
    bl_label = "Fit Hair Cap"
    bl_options = {"REGISTER", "UNDO"}
    offset: FloatProperty(name="Offset", default=0.0003, min=0.0, max=0.005, unit="LENGTH", precision=4,
                          description="How far over the head the cap sits")
    subdivide: IntProperty(name="Subdivide", default=2, min=0, max=4,
                           description="Simple subdivision levels before the shrinkwrap, so big faces don't cut into the head")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return (context.scene.hs_surface is not None and ob is not None and ob.type == "MESH"
                and ob != context.scene.hs_surface)

    def execute(self, context):
        sc = context.scene
        head, cap = sc.hs_surface, context.active_object
        src = next((o for o in context.selected_objects if o.type == "MESH" and o not in (cap, head)), None)
        old = _replaced_cap(sc, head, cap)
        kept = sc.hs_cap if sc.hs_cap is not None and sc.hs_cap != cap and old is None else None
        cap, info = hs.fit_cap(cap, head, from_head=src, offset=self.offset, subdivide=self.subdivide,
                               name="HairCap" if old is None else cap.name)
        if src is not None:
            src.hide_set(True)
        if old is not None:
            old.hide_set(True)
            old.name = old.name + " (old)"
            cap.name = cap.data.name = "HairCap"
        sc.hs_cap = cap
        hair = hs.use_cap(cap, head)
        fit = f"lined up from {src.name} (mean {info['mean_mm']} mm, scale {info['scale']}); " if info else ""
        self.report({"INFO"}, f"{cap.name}: {fit}{len(cap.data.polygons)} faces on {head.name}; {len(hair)} hair object(s) root "
                              f"on it{_kept_note(kept)}")
        return {"FINISHED"}


def _section_collection(context, name):
    """A new section collection under the shapes collection (named name, name.001 ...)."""
    shapes = _shapes(context) or hs._collection(hs.SHAPES)
    coll = bpy.data.collections.new(name)
    shapes.children.link(coll)
    return coll


def _braid_hair(context, coll, obs, op, length=None):
    """Live strands on a braid's strand locks with the operator's _BraidProps: points enough for their length (the
    longest strand's, or `length`), roots on the cap; noise twice the frizz. Layers: the strands wander a third as far
    as their clumps, in waves 3 cm long (a bun's loops)."""
    if length is None:
        length = max(sum((q.co - p.co).length for p, q in zip(sp.points, sp.points[1:]))
                     for o in obs for sp in o.data.splines)
    layers = clumps = None
    if op.children_by == "LAYERS":
        layers = {"wander1": op.wander, "wander2": op.wander / 3, "wave": 0.03}
        if op.clump_size > 0 and op.clump > 0:
            clumps = {"size": op.clump_size, "factor": op.clump, "shape": 0.5}
    ob = hs.hair(f"Hair {coll.name}", coll.name, guides=op.guides, points=max(24, min(400, int(length / 0.0025))),
                 children=op.children, spread=op.spread, clump=op.clump, trim=0.004, frizz=op.frizz,
                 noise=2 * op.frizz, layers=layers, clumps=clumps,
                 strand_radius=0.00005, material=context.scene.hs_material, parent=_surface(context),
                 viewport=_grow_share(context, op), light=context.scene.hs_light_preview, cap=context.scene.hs_cap)
    coll.hide_render = True
    shapes = _shapes(context)  # (1.2.149) with a project, into its Hair collection, as Grow Hair puts hair
    hc = grow.hair_collection(shapes) if shapes is not None else None
    if hc is not None:
        grow.move_to(hc, [ob])
    return ob


class _BraidProps:
    width_top: FloatProperty(name="Width at the top", default=0.014, min=0.002, unit="LENGTH", precision=4,
                             description="The strands' swing where the braid starts: the braid is about 1.8 x this across")
    width_end: FloatProperty(name="Width at the end", default=0.010, min=0.002, unit="LENGTH", precision=4,
                             description="The same at its end (real braids narrow)")
    # the strands are fat (0.4 of the width): many guides round each, so the hair lies in fine grooves along the
    # plaits. 16 guides with clump 0.6 came out stringy (yarn); clump 0.3 with a 2 mm spread blurred the creases
    guides: IntProperty(name="Guides per strand", default=28, min=3, max=64)
    # 45 children left the plaits' edges see-through in Cycles: the backdrop showed between the strands on each
    # plait's rim, so the buns read as glass from behind. 90 closes them (tested on a braided bun, Cycles)
    children: IntProperty(name="Children per guide", default=90, min=0, max=400)
    spread: FloatProperty(name="Spread", default=0.0012, min=0.0, unit="LENGTH", precision=4,
                          description="How far each guide's children lie round it. More blurs the creases "
                                      "between the plaits")
    clump: FloatProperty(name="Clump", default=0.5, min=0.0, max=1.0)
    frizz: FloatProperty(name="Frizz", default=0.0003, min=0.0, soft_max=0.003, unit="LENGTH", precision=4,
                         description="How far each strand strays from its neighbours, and the noise along it twice "
                                     "that: more for a soft, messy look")
    # a soft, messy twisted bun matched to a reference's (Cycles): Layers, wander 6 mm, clumps 7 mm at 0.5, frizz 0.8 mm;
    # on the head that read as far too frizzy (user, 2026-12-11): wander 3 mm, frizz 0.2 mm.
    # With Clumps (spread 2 mm, clump 0.3) its rope read as neat combed cords
    children_by: EnumProperty(name="Children", default="CLUMPS", items=(
        ("CLUMPS", "Clumps", "Children spread round each guide and clumped to it: crisp plaits, neat hair"),
        ("LAYERS", "Layers", "Copies of copies, each wandering on its own, gathered into clumps: soft, messy hair, "
                             "a bun's loose loops")))
    wander: FloatProperty(name="Wander", default=0.006, min=0.0, unit="LENGTH", precision=4,
                          description="Layers: how far each clump wanders off its guide (each strand a third of that "
                                      "off its clump)")
    clump_size: FloatProperty(name="Clump size", default=0.007, min=0.0, unit="LENGTH", precision=4,
                              description="Layers: how wide the clumps are (Clump: how far they pull together); 0: "
                                          "none")


def _scalp_tree(context):
    """(the hair cap, or the Head without one; a BVH tree of it in world space, as the viewport shows it)."""
    from mathutils.bvhtree import BVHTree
    sc = context.scene
    on = sc.hs_cap or sc.hs_surface
    dg = context.evaluated_depsgraph_get()
    try:
        ev = on.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        tree = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices for p in me.polygons])
        ev.to_mesh_clear()
    except RuntimeError:  # not evaluated (hidden from the viewport): its mesh as it is
        mw, me = on.matrix_world, on.data
        tree = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices for p in me.polygons])
    return on, tree


def _bun_place(tree, eye, look, middle, out, axis=None):
    """Where a bun goes for a click: (its base, the way it stands out), or None.
    middle: the click was on the bun's middle in a picture: its centre, `out` off the scalp, is the first point along
    the line of sight that far from the scalp (stepped as a distance field: never past it), and it stands out from the
    scalp's nearest point. Otherwise the click was on the scalp: there, straight out from it.
    axis: stands out that way instead; a centre on the line of sight keeps its place (the base is `out` back from it)."""
    look = look.normalized()
    if not middle:
        loc, nor, _i, _d = tree.ray_cast(eye, look)
        if loc is None:
            return None
        return loc, axis if axis is not None else (nor.normalized() if nor.dot(look) < 0 else -nor.normalized())
    t = 0.0
    for _k in range(400):
        p = eye + look * t
        q = tree.find_nearest(p)[0]
        if q is None:
            return None
        gap = (p - q).length - out
        if gap < 1e-5:
            return (q, (p - q).normalized()) if axis is None else (p - axis * out, axis)
        t += gap
        if t > 1e4:
            break
    return None


def _view_region_at(context, x, y):
    """The 3D view's main region under the window coordinates x, y; None over its sidebar, toolbar, headers or the
    Adjust Last Operation panel (they lie over the main region when regions overlap) and outside a 3D view."""
    for area in context.window.screen.areas:
        if area.type != "VIEW_3D" or not (area.x <= x < area.x + area.width and area.y <= y < area.y + area.height):
            continue
        main = None
        for r in area.regions:
            if r.x <= x < r.x + r.width and r.y <= y < r.y + r.height:
                if r.type == "WINDOW":
                    main = r
                elif r.width > 1 and r.height > 1:
                    return None
        return main
    return None


class HS_OT_fit_reference(bpy.types.Operator):
    """Click the same landmark on Reference, then Head. Repeat at least three times and press Enter to trace on a fitted copy"""
    bl_idname = "hair_shapes.fit_reference"
    bl_label = "Fit Reference"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        head = context.scene.hs_surface
        ref = getattr(getattr(context.scene, "hairmesh", None), "draw_reference", None)
        if not head or not ref or head == ref or head.type != "MESH" or ref.type != "MESH":
            cls.poll_message_set("Choose two different meshes for Reference and Head")
            return False
        return context.area is not None and context.area.type == "VIEW_3D"

    def _prompt(self, context):
        n = len(self.points)
        obj = self.head if n % 2 else self.ref
        which = "Head" if n % 2 else "Reference"
        context.workspace.status_text_set(f"Pair {1 + n // 2}   Click {which} ({obj.name})   "
                                          "Enter to fit 3+ pairs   Backspace to undo a click   Esc to cancel")

    def invoke(self, context, event):
        self.ref, self.head = context.scene.hairmesh.draw_reference, context.scene.hs_surface
        self.points = []
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set("CROSSHAIR")
        self._prompt(context)
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        context.workspace.status_text_set(None)
        context.window.cursor_modal_restore()

    def modal(self, context, event):
        if event.type in {"ESC", "RIGHTMOUSE"}:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type == "BACK_SPACE" and event.value == "PRESS":
            if self.points:
                self.points.pop()
            self._prompt(context)
            return {"RUNNING_MODAL"}
        if event.type in {"RET", "NUMPAD_ENTER"} and event.value == "PRESS":
            try:
                copy, fit = hs.shapes.fit_reference(self.ref, self.points[::2], self.points[1::2])
            except ValueError as e:
                self.report({"WARNING"}, str(e))
                return {"RUNNING_MODAL"}
            self.cancel(context)
            hm = context.scene.hairmesh
            hm.draw_reference, hm.draw_project, hm.draw_mode = copy, "REFERENCE", "FREEHAND"
            self.report({"INFO"}, f"Project On {copy.name} (hidden), scale {fit['scale']:.4g}, "
                                   f"landmark error {fit['rms_mm']:.1f} mm RMS")
            return {"FINISHED"}
        if event.type != "LEFTMOUSE":
            return {"PASS_THROUGH"}
        if event.value != "RELEASE":
            return {"RUNNING_MODAL"}
        region = _view_region_at(context, event.mouse_x, event.mouse_y)
        if region is None:
            return {"RUNNING_MODAL"}
        from bpy_extras import view3d_utils
        ob = self.head if len(self.points) % 2 else self.ref
        xy = (event.mouse_x - region.x, event.mouse_y - region.y)
        eye = view3d_utils.region_2d_to_origin_3d(region, region.data, xy)
        look = view3d_utils.region_2d_to_vector_3d(region, region.data, xy)
        inv = ob.matrix_world.inverted_safe()
        hit, p, _normal, _face = ob.ray_cast(inv @ eye, inv.to_3x3() @ look)
        if hit:
            self.points.append(ob.matrix_world @ p)
            self._prompt(context)
        else:
            self.report({"WARNING"}, f"Missed {ob.name}, click it again")
        return {"RUNNING_MODAL"}


class _ClickPlace:
    """A click in a reference picture (or on the scalp) that places a bun: invoke waits for it, then runs execute
    with eye and look (the click's line of sight) and placed set. Without a 3D view (a script) execute runs at once,
    at the 3D cursor."""
    _status = "Bun: click the middle of the bun in a reference picture from the side (or, Click: Its base, the scalp " \
              "where it sits)   Esc or right-click: cancel"

    def invoke(self, context, event):
        if context.area is None or context.area.type != "VIEW_3D" or self.placed:
            return self.execute(context)
        context.window_manager.modal_handler_add(self)
        context.workspace.status_text_set(self._status)
        context.window.cursor_modal_set("CROSSHAIR")
        return {"RUNNING_MODAL"}

    def _done(self, context):
        context.workspace.status_text_set(None)
        context.window.cursor_modal_restore()

    def modal(self, context, event):
        if event.type in {"ESC", "RIGHTMOUSE"} and event.value == "PRESS":
            self._done(context)
            return {"CANCELLED"}
        if event.type != "LEFTMOUSE":
            return {"PASS_THROUGH"}  # the view still turns and zooms
        region = _view_region_at(context, event.mouse_x, event.mouse_y)
        if region is None:  # a click on a panel or elsewhere ends it, and does what it does there
            self._done(context)
            return {"CANCELLED", "PASS_THROUGH"}
        if event.value != "RELEASE":  # the press is kept too, so the tool under it doesn't get half a click
            return {"RUNNING_MODAL"}
        from bpy_extras import view3d_utils
        xy = (event.mouse_x - region.x, event.mouse_y - region.y)
        self.eye = view3d_utils.region_2d_to_origin_3d(region, region.data, xy)
        self.look = view3d_utils.region_2d_to_vector_3d(region, region.data, xy)
        self.placed = True
        self._done(context)
        return self.execute(context)

    def _where(self, context, out):
        """(the scalp object, (base, axis)) for the click (or the 3D cursor), out: the bun's middle off the scalp;
        (scalp, an error) when it missed."""
        from mathutils import Vector
        sc = context.scene
        on, tree = _scalp_tree(context)
        cursor_z = sc.cursor.matrix.to_3x3() @ Vector((0.0, 0.0, 1.0))
        if self.placed:
            axis = {"VIEW": -Vector(self.look).normalized(), "CURSOR": cursor_z.normalized()}.get(self.axis_from)
            at = _bun_place(tree, Vector(self.eye), Vector(self.look), self.place == "MIDDLE", out, axis)
            if at is None:
                return on, ("That line passes nowhere near the scalp: click the middle of a bun the picture shows from "
                            "the side" if self.place == "MIDDLE" else f"Click on the scalp ({on.name}), where the bun sits")
            base, axis = at
        else:
            base, nor, _i, _d = tree.find_nearest(sc.cursor.location)
            if base is None:
                return on, f"No point on {on.name} near the 3D cursor"
            axis = cursor_z if self.axis_from == "CURSOR" else nor  # no view to face: from the scalp
        return on, (base, axis.normalized())

    def _mirror(self, context, base, axis, out):
        """The mirror image of a bun across the head's middle: (base, axis), its centre mirrored, standing out the
        same way."""
        from mathutils import Vector
        _on, tree = _scalp_tree(context)
        head = context.scene.hs_surface
        centre = head.matrix_world @ (sum((Vector(b) for b in head.bound_box), Vector()) / 8)
        mid = base + axis * out
        mid.x = 2 * centre.x - mid.x
        ax = Vector((-axis.x, axis.y, axis.z))
        q = tree.find_nearest(mid)[0] if self.axis_from == "SCALP" else None
        return (q, (mid - q).normalized()) if q is not None and (mid - q).length > 1e-4 else (mid - ax * out, ax)


class HS_OT_bun(_BraidProps, _ClickPlace, bpy.types.Operator):
    """A bun: click this, then the middle of the bun in a reference picture that shows it from the side (or, with
    Click: Its base, the scalp where it sits). A braid or a twisted rope wound into a ball, rooted on the hair cap under
    it, as a new section with live strands; Both sides adds its mirror image. Comb the hair it gathers to the bun's
    footprint, under the ball. From a script: at the 3D cursor"""
    bl_idname = "hair_shapes.bun"
    bl_label = "Bun"
    bl_options = {"REGISTER", "UNDO"}
    style: EnumProperty(name="Style", default="BRAID", items=(
        ("BRAID", "Braided", "A three-strand braid wound into a ball, its plaits facing out"),
        ("TWIST", "Twisted", "A rope of strands twisted round each other wound into a ball: the hair runs round the "
                             "coil on the slant and swirls into the bun's middle")))
    strands: IntProperty(name="Strands", default=4, min=2, max=6,
                         description="How many strands the rope is twisted from: 4 read as one twisted rope; 2 as "
                                     "cords knotted round each other, 3 as plump segments, 5 or more as a plain swirl")
    width_top: FloatProperty(name="Width at the top", default=0.022, min=0.002, unit="LENGTH", precision=4,
                             description="The strands' swing where the braid starts: the braid is about 1.8 x this "
                                         "across (a rope about 2 x). A fat braid wound about twice round reads like a "
                                         "real bun")
    width_end: FloatProperty(name="Width at the end", default=0.0165, min=0.002, unit="LENGTH", precision=4,
                             description="The same at its end (real braids narrow)")
    radius: FloatProperty(name="Radius", default=0.030, min=0.005, unit="LENGTH", precision=4,
                          description="Of the ball the braid winds round (the bun is about 0.8 x the braid's width "
                                      "bigger all round, a twisted one 1 x)")
    squash: FloatProperty(name="Depth", default=0.75, min=0.2, max=1.5, subtype="FACTOR",
                          description="The ball's depth along the way it stands out, as a share of its radius "
                                      "(buns are wider than deep)")
    turns: FloatProperty(name="Turns", default=0.0, min=0.0, max=8.0,
                         description="Turns of braid round the ball; 0: as many as fit, the coils pressed together")
    plait: FloatProperty(name="Plait length", default=0.0, min=0.0, max=20.0,
                         description="How long each plait (a twist, twisted) is along the coil, in the braid's "
                                     "widths; 0: 6.5 braided, 6 twisted. Longer plaits stretch a braid into a rope; "
                                     "a longer twist runs the hair more along the coil")
    lift: FloatProperty(name="Lift", default=0.0085, min=0.0, unit="LENGTH", precision=4,
                        description="From the scalp to the ball (the gathered hair under it)")
    place: EnumProperty(name="Click", default="MIDDLE", items=(
        ("MIDDLE", "Its middle", "Click the middle of the bun in a reference picture that shows it from the side: its "
                                 "centre lands on that line, as far off the scalp as the ball needs"),
        ("BASE", "Its base", "Click the scalp where the bun sits")))
    axis_from: EnumProperty(name="Stands out", default="SCALP", items=(
        ("SCALP", "From the scalp", "Straight out from the scalp under it"),
        ("VIEW", "Towards you", "Towards the view you clicked in: for a bun the picture shows face-on, its swirl's "
                                "middle in the middle of the bun"),
        ("CURSOR", "Along the cursor", "Along the 3D cursor's Z (rotate the cursor to tilt the bun)")))
    start: FloatProperty(name="Start", default=0.0, min=-180.0, max=180.0,
                         description="Where the braid starts round the ball, in degrees from its lowest side")
    under: FloatProperty(name="Underside", default=160.0, min=90.0, max=175.0,
                         description="How far the coil winds round under the ball, in degrees off the way it stands "
                                     "out (180: right under it). The coils against the head are pressed onto it, so "
                                     "the bun sits flush; less leaves its inside open to see from the side")
    gather_reach: FloatProperty(name="Gathered hair", default=0.0, min=0.0, unit="LENGTH", precision=3,
                                description="Hair gathered into the bun, growing from the scalp this far from the "
                                            "bun's base (towards Gathered from) and lying on it up under the ball; 0: "
                                            "none (comb another section's hair to the bun instead)")
    gather_angle: FloatProperty(name="Gathered from", default=0.0, min=-180.0, max=180.0,
                                description="Which side the gathered hair comes from, in degrees round the bun from "
                                            "its lowest side (as Start)")
    gather_width: FloatProperty(name="Gathered width", default=0.0, min=0.0, unit="LENGTH", precision=3,
                                description="How wide the gathered hair is where it grows; 0: the rope's width")
    flip: BoolProperty(name="Wind the other way", default=False,
                       description="Buns on the head's left and right wind opposite ways (mirror images); this swaps it")
    pair: BoolProperty(name="Both sides", default=False,
                       description="A mirror-image bun on the other side of the head too, as its own section")
    eye: FloatVectorProperty(name="Eye", size=3, options={"HIDDEN", "SKIP_SAVE"},
                             description="The click's line of sight: where it starts")
    look: FloatVectorProperty(name="Look", size=3, options={"HIDDEN", "SKIP_SAVE"},
                              description="The click's line of sight: its way")
    placed: BoolProperty(name="Placed", default=False, options={"HIDDEN", "SKIP_SAVE"},
                         description="Eye and Look hold a click; otherwise the bun goes to the 3D cursor")

    @classmethod
    def poll(cls, context):
        return context.scene.hs_surface is not None

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.use_property_decorate = False
        if self.placed:
            lay.prop(self, "place")
        lay.prop(self, "axis_from")
        lay.prop(self, "style")
        if self.style == "TWIST":
            lay.prop(self, "strands")
        for name in ("radius", "squash", "lift", "turns"):
            lay.prop(self, name)
        lay.prop(self, "plait", text="Twist length" if self.style == "TWIST" else "Plait length")
        for name in ("width_top", "width_end", "start", "under", "gather_reach"):
            lay.prop(self, name)
        if self.gather_reach > 0:
            lay.prop(self, "gather_angle")
            lay.prop(self, "gather_width")
        for name in ("flip", "pair", "guides", "children_by"):
            lay.prop(self, name)
        for name in (("wander", "clump_size", "clump") if self.children_by == "LAYERS" else ("children", "spread", "clump")):
            lay.prop(self, name)
        lay.prop(self, "frizz")

    def _one(self, context, name, base, axis, clockwise):
        sc = context.scene
        coll = _section_collection(context, name)
        gather = None
        if self.gather_reach > 0:  # round the axis as bun_path() measures Start, so a pair's comes from mirrored sides
            import math
            from mathutils import Vector
            a = axis.normalized()
            u = Vector((0.0, 0.0, -1.0)) - a * -a.z
            u = u.normalized() if u.length > 1e-4 else a.orthogonal().normalized()
            v = a.cross(u).normalized() * (-1 if clockwise else 1)
            t = math.radians(self.gather_angle)
            gather = base + (u * math.cos(t) + v * math.sin(t)) * self.gather_reach
        obs = hs.bun(coll.name, base, axis, radius=self.radius, turns=self.turns or None,
                     width=(self.width_top, self.width_end), lift=self.lift, start=self.start, squash=self.squash,
                     low=self.under, clockwise=clockwise, collection=coll.name, root=sc.hs_cap,
                     rope=self.strands if self.style == "TWIST" else 0, plait=self.plait or None,
                     gather=gather, gather_width=self.gather_width or None, head=sc.hs_surface)
        ob = _braid_hair(context, coll, obs, self)
        _shapes_visible(context, coll, False)
        return ob

    def execute(self, context):
        from mathutils import Vector
        sc = context.scene
        out = self.lift + self.radius * self.squash  # from the scalp to the ball's centre
        on, at = self._where(context, out)
        if isinstance(at, str):
            self.report({"ERROR"}, at)
            return {"CANCELLED"}
        base, axis = at
        head = sc.hs_surface
        centre = head.matrix_world @ (sum((Vector(b) for b in head.bound_box), Vector()) / 8)
        clockwise = (base.x < centre.x) != self.flip
        made = [self._one(context, "Bun", base, axis, clockwise)]
        if self.pair:  # the mirror image across the head's middle: its centre mirrored, standing out the same way
            other = self._mirror(context, base, axis, out)
            made.append(self._one(context, made[0].name.removeprefix("Hair ") + " mirror", *other, not clockwise))
        for ob in made:
            ob.select_set(True)
        context.view_layer.objects.active = made[0]
        kind = "twisted" if self.style == "TWIST" else "braided"
        self.report({"INFO"}, f"{', '.join(o.name for o in made)}: {kind} on {on.name}")
        return {"FINISHED"}


BUN_SHAPES = (("BALL", "Ball", "Today's bun: a ball on a short neck, open at the head"),
              ("FUNNEL", "Funnel", "A narrow neck flaring to a fat cap"),
              ("DONUT", "Donut", "A ring standing on the head, cut open where it meets it: the hair runs from one cut end "
                                 "round to the other"),
              ("CHIGNON", "Chignon", "A wide flat disc lying low (on the nape)"),
              ("TOPKNOT", "Top knot", "A tall cylinder, rounded on top"),
              ("MINE", "Use My Mesh", "The selected mesh becomes the bun's shape (it keeps its place; the mesh itself is "
                                      "never changed: the root, the opening and the swirl are a modifier on it)"))


def _bun_scalp(context):
    return context.scene.hs_cap or context.scene.hs_surface


class HS_OT_add_bun(_ClickPlace, bpy.types.Operator):
    """A bun as a shape to model: a preset mesh (or your own) placed by a click like Bun, its own section. Edit it in
    Edit Mode like any mesh and the hair follows. The root is the open edge nearest the scalp (Flip, Mark Root); a
    closed mesh gets an Opening. Grow its hair with Grow Hair in its panel (Convert Section)"""
    bl_idname = "hair_shapes.add_bun"
    bl_label = "Add Bun"
    bl_options = {"REGISTER", "UNDO"}
    _status = "Add Bun: click the middle of the bun in a reference picture from the side (or, Click: Its base, the " \
              "scalp where it sits)   Esc or right-click: cancel"
    shape: EnumProperty(name="Shape", default="BALL", items=BUN_SHAPES)
    radius: FloatProperty(name="Radius", default=0.030, min=0.005, unit="LENGTH", precision=4,
                          description="The preset's size across (a ball's radius)")
    squash: FloatProperty(name="Depth", default=0.75, min=0.2, max=1.5, subtype="FACTOR",
                          description="The preset's depth along the way it stands out, as a share of its radius")
    lift: FloatProperty(name="Lift", default=0.0085, min=0.0, unit="LENGTH", precision=4,
                        description="Ball and Chignon: from the scalp to the ball (its neck)")
    swirl: FloatProperty(name="Swirl", default=hs.bun_braid.SWIRL, min=-4 * 3.14159, max=4 * 3.14159, subtype="ANGLE",
                         description="How far the hair turns round the bun from the root to the tips (0: straight; a "
                                     "donut: 0). Its panel changes it later")
    opening: FloatProperty(name="Opening", default=0.012, min=0.0, unit="LENGTH", precision=4,
                           description="A shape with no open edge: the hole's radius round its point nearest the scalp")
    place: EnumProperty(name="Click", default="MIDDLE", items=(
        ("MIDDLE", "Its middle", "Click the middle of the bun in a reference picture that shows it from the side"),
        ("BASE", "Its base", "Click the scalp where the bun sits")))
    axis_from: EnumProperty(name="Stands out", default="SCALP", items=(
        ("SCALP", "From the scalp", "Straight out from the scalp under it"),
        ("VIEW", "Towards you", "Towards the view you clicked in"),
        ("CURSOR", "Along the cursor", "Along the 3D cursor's Z (rotate the cursor to tilt the bun)")))
    pair: BoolProperty(name="Both sides", default=False,
                       description="A mirror-image bun on the other side of the head too, as its own section")
    covering: EnumProperty(name="Covering", default="SMOOTH", items=hs.bun_braid.STYLES,
                           description="How the hair lies on the bun (its panel changes it later)")
    gather_point: BoolProperty(name="Gather point", default=False,
                               description="A small ring on the scalp under the bun where its hair goes in: a Smooth "
                                           "bun's hair runs down a collar onto the scalp there, a rope's or braid's "
                                           "strands start there. Move it later to move where the hair goes in")
    eye: FloatVectorProperty(name="Eye", size=3, options={"HIDDEN", "SKIP_SAVE"})
    look: FloatVectorProperty(name="Look", size=3, options={"HIDDEN", "SKIP_SAVE"})
    placed: BoolProperty(name="Placed", default=False, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        if context.scene.hs_surface is None:
            cls.poll_message_set("Set the Head first (1 Setup in the Hair tab)")
            return False
        return context.mode == "OBJECT"

    def _mine(self, context):
        ob = context.active_object
        return ob if ob is not None and ob.type == "MESH" and ob.select_get() and ob != context.scene.hs_surface \
            and ob != context.scene.hs_cap else None

    def invoke(self, context, event):
        if self.shape == "MINE":
            return self.execute(context)
        return _ClickPlace.invoke(self, context, event)

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.use_property_decorate = False
        lay.prop(self, "shape")
        if self.shape != "MINE":
            if self.placed:
                lay.prop(self, "place")
            lay.prop(self, "axis_from")
            for name in ("radius", "squash") + (("lift",) if self.shape in ("BALL", "CHIGNON") else ()):
                lay.prop(self, name)
            lay.prop(self, "pair")
        lay.prop(self, "swirl")
        if self.shape == "MINE":
            lay.prop(self, "opening")
        lay.prop(self, "covering")
        lay.prop(self, "gather_point")

    def execute(self, context):
        sc = context.scene
        scalp = _bun_scalp(context)
        if self.shape == "MINE":
            ob = self._mine(context)
            if ob is None:
                self.report({"ERROR"}, "Select your bun's mesh first (not the head or the cap)")
                return {"CANCELLED"}
            if hs.bun_braid.bun_modifier(ob) is not None:
                self.report({"ERROR"}, f"{ob.name} is a bun shape already")
                return {"CANCELLED"}
            coll = _section_collection(context, "Bun")
            hs.bun_shape(ob.name, ob, scalp=scalp, collection=coll.name, opening=self.opening, swirl=self.swirl,
                         gather=self.gather_point)
            made = [ob]
            sides = [False]
        else:
            me = hs.preset_mesh("tmp", self.shape, self.radius, self.squash, self.lift)
            top = max(v.co.z for v in me.vertices)
            bpy.data.meshes.remove(me)
            out = self.lift + self.radius * self.squash if self.shape == "BALL" else top / 2  # the bun's middle
            _on, at = self._where(context, out)
            if isinstance(at, str):
                self.report({"ERROR"}, at)
                return {"CANCELLED"}
            spots = [(at[0], at[1], self.swirl)]
            if self.pair:
                spots.append((*self._mirror(context, at[0], at[1], out), -self.swirl))
            made = []
            from mathutils import Vector
            head = sc.hs_surface
            centre = head.matrix_world @ (sum((Vector(b) for b in head.bound_box), Vector()) / 8)
            sides = [base.x < centre.x for base, _a, _s in spots]  # left and right buns wind opposite ways (as Bun)
            for k, (base, axis, swirl) in enumerate(spots):
                coll = _section_collection(context, "Bun" if k == 0 else made[0].users_collection[0].name + " mirror")
                made.append(hs.bun_shape(coll.name + " shape", self.shape, base, axis, radius=self.radius,
                                         squash=self.squash, lift=self.lift, scalp=scalp, collection=coll.name,
                                         swirl=0.0 if self.shape == "DONUT" else swirl, gather=self.gather_point))
        if self.covering != "SMOOTH":
            for ob, clockwise in zip(made, sides):
                try:
                    hs.cover(ob, self.covering, clockwise=clockwise)
                except ValueError as e:
                    self.report({"WARNING"}, str(e))
        for o in context.selected_objects:
            o.select_set(False)
        for ob in made:
            ob.select_set(True)
        context.view_layer.objects.active = made[0]
        self.report({"INFO"}, f"{', '.join(o.name for o in made)}: edit it like any mesh"
                              f"{' (its covering is drawn again when you leave Edit Mode)' if self.covering != 'SMOOTH' else ''}"
                              "; Grow Hair in its panel (3 Draw: Braids, Buns, Cards > Bun Shape)")
        return {"FINISHED"}


_OPEN = {}  # (mesh pointer, its size, mode) -> open edges: the Flip button's poll runs at every redraw


def _open_count(ob, raw=False):
    """How many open edges the bun shape has once the Opening cut its hole (a closed one has one then); raw: as
    modelled (0: closed)."""
    me = ob.data
    key = (me.as_pointer(), len(me.vertices), len(me.edges), len(me.polygons), ob.mode)
    if key not in _OPEN:
        if ob.mode == "EDIT":
            import bmesh
            bm = bmesh.from_edit_mesh(me)
            loops = {}

            def find(v):
                while loops.setdefault(v, v) != v:
                    v = loops[v]
                return v
            for e in bm.edges:
                if e.is_boundary:
                    loops[find(e.verts[0].index)] = find(e.verts[1].index)
            n = len({find(v) for v in loops})
        else:
            n = hs.bun_braid.open_edges(me)
        if len(_OPEN) > 64:
            _OPEN.clear()
        _OPEN[key] = n
    return _OPEN[key] if raw else max(1, _OPEN[key])


class HS_OT_bun_flip(bpy.types.Operator):
    """Swap the bun's root and tips: the hair grows from its other open edge (a donut's other cut end, a tube's
    other end)"""
    bl_idname = "hair_shapes.bun_flip"
    bl_label = "Flip"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if hs.bun_braid.bun_modifier(ob) is None:
            return False
        if hs.bun_braid.marked(ob):
            cls.poll_message_set("The root is marked by hand: Clear Marks first")
            return False
        if _open_count(ob) < 2:
            cls.poll_message_set("This shape has one open edge, so the hair can run only one way. Mark Root picks "
                                 "other edges")
            return False
        return True

    def execute(self, context):
        md = hs.bun_braid.bun_modifier(context.active_object)
        hs.bun_braid.setting(md, "Flip", not hs.bun_braid.setting(md, "Flip"))
        context.active_object.update_tag()
        return {"FINISHED"}


class HS_OT_bun_mark_root(bpy.types.Operator):
    """The selected edges become the bun's root (Edit Mode): the hair grows from them, whatever the add-on would
    find. For a shape the rule gets wrong"""
    bl_idname = "hair_shapes.bun_mark_root"
    bl_label = "Mark Root"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if hs.bun_braid.bun_modifier(ob) is None:
            return False
        if ob.mode != "EDIT":
            cls.poll_message_set("In Edit Mode: select the root's edges, then Mark Root")
            return False
        return True

    def execute(self, context):
        ob = context.active_object
        n = hs.bun_braid.mark_root(ob)
        if not n:
            hs.bun_braid.mark_root(ob, [])
            self.report({"ERROR"}, "Select the edges the hair grows from first")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{n} edges are the root")
        return {"FINISHED"}


class HS_OT_bun_clear_root(bpy.types.Operator):
    """Forget the marked root: the root is the open edge nearest the scalp again"""
    bl_idname = "hair_shapes.bun_clear_root"
    bl_label = "Clear Marks"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return hs.bun_braid.bun_modifier(ob) is not None and hs.bun_braid.marked(ob)

    def execute(self, context):
        hs.bun_braid.mark_root(context.active_object, [])
        return {"FINISHED"}


def _section_of(ob):
    """The section (lock section collection) a shape is in."""
    return next((c for c in ob.users_collection if c.get(hs.bun_braid.KIND)), None) or \
        (ob.users_collection[0] if ob.users_collection else None)


class HS_PT_bun(bpy.types.Panel):
    """The selected bun shape's settings (its modifier's inputs, kept in the file), its root and its hair."""
    bl_label = "Bun Shape"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_parent_id = "HS_PT_panel"

    @classmethod
    def poll(cls, context):
        return hs.bun_braid.bun_modifier(context.active_object) is not None

    def draw(self, context):
        lay, ob = self.layout, context.active_object
        md = hs.bun_braid.bun_modifier(ob)
        lay.label(text=ob.name, icon="MESH_UVSPHERE")
        col = lay.column(align=True)
        for name in ("Scalp", "Swirl"):
            h = hs.bun_braid._held(md, name)
            if h is not None:
                col.prop(h, "value", text=name)
        closed = _open_count(ob, raw=True) == 0
        for name in ("Opening", "Wrap"):  # only for a shape modelled closed
            h = hs.bun_braid._held(md, name)
            if h is not None:
                row = col.row()
                row.enabled = closed
                row.prop(h, "value", text=name)
        if not closed:
            col.label(text="Opening, Wrap: for a closed shape")
        n = _open_count(ob)
        mark = hs.bun_braid.marked(ob)
        lay.label(text=("Root: the edges you marked" if mark else
                        f"Root: the open edge {'farthest from' if hs.bun_braid.setting(md, 'Flip') else 'nearest'} "
                        "the scalp") + (f" ({n} open)" if n > 1 else ""), icon="INFO")
        row = lay.row(align=True)
        row.operator("hair_shapes.bun_flip", icon="ARROW_LEFTRIGHT")
        row.operator("hair_shapes.bun_mark_root", icon="EDGESEL")
        row.operator("hair_shapes.bun_clear_root", text="", icon="X")
        lay.prop(context.scene, "hs_bun_arrows")
        _cover_rows(context, lay, ob)
        _hair_rows(context, lay, ob)


# the arrows root to tip on the active bun shape, drawn while it is selected (as the Hair Shapes tool's on curves)
_ARROWS = {}
_draw_handle = None
_COVER_CLS = None
_SCALP_CLS = None


@bpy.app.handlers.persistent
def _bun_changed(_scene, depsgraph):
    """A bun shape changed: its arrows are worked out again when next drawn (nothing else here: undo-safe)."""
    if not _ARROWS:
        return
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Mesh) or (isinstance(u.id, bpy.types.Object) and u.id.name in _ARROWS):
            _ARROWS.clear()  # (an edit in Edit Mode names the mesh)
            return


def _draw_bun_arrows():
    context = bpy.context
    ob = context.active_object
    if not context.scene.hs_bun_arrows or hs.bun_braid.bun_modifier(ob) is None:
        return
    if not (ob.select_get() or ob.mode == "EDIT") or not ob.visible_get():
        return
    segs = _ARROWS.get(ob.name)
    if segs is None:
        from mathutils import Vector
        segs = []
        for a, b in hs.bun_braid.arrows(ob):
            d = b - a
            side = d.cross(context.region_data.view_rotation @ Vector((0, 0, 1)))
            side = side.normalized() * d.length * 0.3 if side.length > 1e-9 else side
            tip = a + d * 0.85
            segs += [a, tip, tip, tip - d * 0.35 + side, tip, tip - d * 0.35 - side]
        _ARROWS.clear()
        _ARROWS[ob.name] = segs
    if not segs:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    sh = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(sh, "LINES", {"pos": segs})
    gpu.state.blend_set("ALPHA")
    gpu.state.depth_test_set("LESS_EQUAL")
    sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    sh.uniform_float("lineWidth", 1.5)
    sh.uniform_float("color", (1.0, 0.55, 0.1, 0.9))
    batch.draw(sh)
    gpu.state.depth_test_set("NONE")
    gpu.state.blend_set("NONE")


def _curve_points(ob):
    """The active curve's first spline as points in world space (Bezier splines sampled along their handles)."""
    from mathutils import Vector, geometry
    sp = ob.data.splines[0]
    mw = ob.matrix_world
    if sp.type == "BEZIER":
        bp = sp.bezier_points
        segs = list(zip(bp, bp[1:])) + ([(bp[-1], bp[0])] if sp.use_cyclic_u else [])
        pts = []
        for a, b in segs:
            pts += geometry.interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 12)[:-1]
        pts.append(segs[-1][1].co if segs else bp[0].co)
    else:
        pts = [Vector(p.co[:3]) for p in sp.points]
    return [mw @ Vector(p) for p in pts]


class HS_OT_braid(_BraidProps, bpy.types.Operator):
    """A three-strand braid along the active curve, from its first point (at the tie or the scalp) to its last (the
    elastic), with a loose tail past the elastic: a new section with live strands, its roots on the hair cap. Draw
    the curve first (Shift+A, Curve, or the Draw tool onto the head)"""
    bl_idname = "hair_shapes.braid"
    bl_label = "Braid along Curve"
    bl_options = {"REGISTER", "UNDO"}
    weave: FloatProperty(name="Weave cycles", default=0.0, min=0.0, max=60.0,
                         description="Weave cycles along the braid (each shows three plaits a side); 0: one per 5 widths")
    tail: FloatProperty(name="Tail", default=0.05, min=0.0, unit="LENGTH", precision=3,
                        description="Loose hair past the elastic, carrying on the way the braid ends")
    tail_locks: IntProperty(name="Tail locks", default=4, min=0, max=12)

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == "CURVE" and len(ob.data.splines) > 0

    def execute(self, context):
        from mathutils import Vector
        src = context.active_object
        pts = _curve_points(src)
        if len(pts) < 2:
            self.report({"ERROR"}, "The curve needs two points or more")
            return {"CANCELLED"}
        length = sum((q - p).length for p, q in zip(pts, pts[1:]))
        weave = self.weave or max(2.0, length / (5.0 * (self.width_top + self.width_end) / 2))
        tail = None
        if self.tail > 0:
            d = (pts[-1] - pts[-2]).normalized()
            tail = [pts[-1] + d * (self.tail * k / 8) + Vector((0.0, 0.0, -self.tail * 0.15 * (k / 8) ** 2)) for k in range(9)]
        # the braid's flat face looks out from the head
        surf = context.scene.hs_surface
        centre = (surf.matrix_world @ (sum((Vector(b) for b in surf.bound_box), Vector()) / 8)) if surf else None
        up = (lambda p: (p - centre).normalized()) if centre is not None else (0.0, 0.0, 1.0)
        coll = _section_collection(context, "Braid")
        obs = hs.braid(coll.name, pts, width=(self.width_top, self.width_end), turns=weave, tail=tail,
                       tail_locks=self.tail_locks, resolution=max(96, int(length / 0.002)), collection=coll.name,
                       up=up, root=context.scene.hs_cap)
        ob = _braid_hair(context, coll, obs, self)
        src.hide_set(True)
        src.hide_render = True
        _shapes_visible(context, coll, False)
        context.view_layer.objects.active = ob
        self.report({"INFO"}, f"{ob.name}: {len(obs)} braided strands along {src.name}")
        return {"FINISHED"}


class HS_OT_braid_live(_BraidProps, bpy.types.Operator):
    """A three-strand braid that stays live on the active curve: from its first point (at the tie or the scalp) to its
    last (the elastic), with a loose tail. The curve moves into a new section and keeps its points: move them (Edit
    Mode) and the braid and its tail follow. Its settings: the Braid panel. Grow Hair (4 Grow Hair) makes its hair"""
    bl_idname = "hair_shapes.braid_live"
    bl_label = "Live Braid along Curve"
    bl_options = {"REGISTER", "UNDO"}
    weave: FloatProperty(name="Weave cycles", default=0.0, min=0.0, max=60.0,
                         description="Weave cycles along the braid (each shows three plaits a side); 0: one per 5 widths")
    tail: FloatProperty(name="Tail", default=0.05, min=0.0, unit="LENGTH", precision=3,
                        description="Loose hair past the elastic, carrying on the way the braid ends")
    tail_locks: IntProperty(name="Tail locks", default=4, min=0, max=12)

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if ob is None or ob.type != "CURVE" or not len(ob.data.splines):
            return False
        if hs.bun_braid.weave_modifier(ob) is not None:
            cls.poll_message_set("This curve is a live braid already: its settings are in the Braid panel")
            return False
        return True

    def execute(self, context):
        src = context.active_object
        if len(_curve_points(src)) < 2:
            self.report({"ERROR"}, "The curve needs two points or more")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        sc = context.scene
        coll = _section_collection(context, "Braid")
        # (1.2.149) the shape alone, shown as tubes: Grow Hair makes its hair, as for every other shape
        hs.braid_live(coll.name, src, width=(self.width_top, self.width_end), weave=self.weave, tail=self.tail,
                      tail_locks=self.tail_locks, scalp=sc.hs_cap, head=sc.hs_surface, collection=coll.name, tubes=True)
        context.view_layer.objects.active = src
        src.select_set(True)
        self.report({"INFO"}, f"{coll.name}: a live braid along {src.name} (move its points; settings in the Braid "
                              "panel). Grow Hair (4 Grow Hair) makes its hair")
        return {"FINISHED"}


class HS_PT_braid(bpy.types.Panel):
    """The selected live braid's settings (its AO Braid Weave modifier's inputs, kept in the file) and its hair."""
    bl_label = "Braid"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_parent_id = "HS_PT_panel"

    @classmethod
    def poll(cls, context):
        return hs.bun_braid.weave_modifier(context.active_object) is not None

    def draw(self, context):
        lay, ob = self.layout, context.active_object
        md = hs.bun_braid.weave_modifier(ob)
        lay.label(text=f"{ob.name}: move its points (Edit Mode)", icon="CURVE_DATA")
        col = lay.column(align=True)
        for name in ("Width Top", "Width End", "Weave Cycles", "Strand Thickness", "Depth", None, "Tail", "Tail Locks",
                     "Tail Stagger", "Tail Flare", "Seed", None, "Scalp", "Head"):
            if name is None:
                col.separator()
                continue
            h = hs.bun_braid._held(md, name)
            if h is not None:
                col.prop(h, "value", text=name)
        _hair_rows(context, lay, ob)


def _hair_rows(context, lay, ob):
    """A shape's hair (or Grow Hair) and Light while editing, under a bun shape's or a live braid's settings."""
    coll = _section_of(ob)
    if coll is not None:
        hair = hs.bun_braid.hair_of(ob) if hs.bun_braid.bun_modifier(ob) is not None else hs.grown_from(coll)
        covered = hs.bun_braid.bun_modifier(ob) is not None and hs.bun_braid.settings(ob)["style"] != "SMOOTH"
        if hair:
            lay.label(text=f"{', '.join(o.name for o in hair)}: follows the "
                           f"{'covering' if covered else 'shape'}", icon="OUTLINER_OB_CURVES")
        elif covered:
            grow.panel_share(context, lay.operator("hair_shapes.cover_hair", text="Grow Hair",
                                                   icon="OUTLINER_OB_CURVES")).section = coll.name
        elif coll in grow.sections(_shapes(context)):
            grow.panel_share(context, lay.operator("hair_shapes.grow_hair", text="Grow Hair",
                                                   icon="OUTLINER_OB_CURVES")).section = coll.name
        else:                                                       # (a section Grow Hair does not list: nested deeper)
            lay.operator("hair_shapes.convert", text="Grow Hair", icon="OUTLINER_OB_CURVES").section = coll.name
    lay.prop(context.scene, "hs_light_edit")


def _dragging(context):
    """Something is being moved, rotated or scaled (G, R, S, a tool's drag) in any window."""
    return any(op.bl_idname.startswith("TRANSFORM_OT_") for w in context.window_manager.windows
               for op in w.modal_operators)


def _light_update(context, dragging):
    """Light while editing: while a bun shape or a live braid is dragged, the hair grown from its section shows its
    guides only; any other hair the add-on lit shows as it was again. Returns the hair objects changed."""
    bb = hs.bun_braid
    want = []
    ob = context.view_layer.objects.active
    if dragging and context.scene.hs_light_edit and ob is not None and \
            (bb.weave_modifier(ob) is not None or bb.bun_modifier(ob) is not None):
        coll = _section_of(ob)
        want = hs.bun_braid.hair_of(ob) if bb.bun_modifier(ob) is not None else \
            (hs.grown_from(coll) if coll is not None else [])
    back = [o for o in bpy.data.objects if bb.LIGHT in o and o not in want]
    return bb.light_while_editing(back, False) + bb.light_while_editing(want, True)


def _light_tick():
    try:
        _light_update(bpy.context, _dragging(bpy.context))
    except (AttributeError, ReferenceError, RuntimeError):  # no window or scene (loading a file)
        pass
    return 0.1


# ---------------------------------------------------------------- coverings: redrawn when the shape is left alone (1.2.143)
# A Rope or Braid covering (and Gathered hair) is built in Python. Rebuilt at every step of a drag it would fight
# Blender's undo (the Hair Shapes tool froze so, hairmesh/blender/deferred.py): the depsgraph handler only notes which
# bun shape changed, and a timer redraws it as its own operator (its own undo step) once it is out of Edit Mode and
# nothing is being dragged. An undo, a redo or a file load takes the shapes as they are: the covering in that state is
# the one drawn for it (so an undone redraw is not drawn again behind your back).
_COVER = {"accept": False}


@bpy.app.handlers.persistent
def _cover_changed(_scene, depsgraph):
    bb = hs.bun_braid
    meshes = None
    for u in depsgraph.updates:
        idx = getattr(u.id, "original", u.id)
        if isinstance(idx, bpy.types.Object):
            if bb.bun_modifier(idx) is not None or hs.scalp_braids.is_scalp_braid(idx):
                bb.note(idx)
            elif idx.type == "EMPTY" and idx.get(bb.GATHER) is not None:
                bb.note(idx.get(bb.GATHER))
        elif isinstance(idx, bpy.types.Mesh):
            if meshes is None:
                meshes = {}
                for o in bpy.data.objects:
                    if o.type == "MESH" and bb.bun_modifier(o) is not None:
                        meshes.setdefault(o.data.name, []).append(o)
            for o in meshes.get(idx.name, ()):
                bb.note(o)
        elif isinstance(idx, bpy.types.Curve):
            for o in bpy.data.objects:
                if o.data == idx and hs.scalp_braids.is_scalp_braid(o):
                    bb.note(o)


@bpy.app.handlers.persistent
def _cover_accept(*_args):
    _COVER["accept"] = True
    hs.bun_braid.PENDING.clear()


def _run_redraw(context, name):
    wins = list(context.window_manager.windows) if context.window_manager else []
    if wins:
        with context.temp_override(window=wins[0]):
            return bpy.ops.hair_shapes.cover_redraw(shape=name)
    return bpy.ops.hair_shapes.cover_redraw(shape=name)


def _cover_update(context, force=False):
    """Redraw the coverings of the bun shapes that changed, each as its own undo step, when they are not in Edit Mode
    and nothing is being dragged (Redraw while dragging: at once, without a step of their own). force: now, whatever is
    going on. Returns the shapes redrawn."""
    bb = hs.bun_braid
    if _COVER["accept"]:
        _COVER["accept"] = False
        _accept_all()
        return []
    if not bb.PENDING:
        return []
    live = context.scene.hs_cover_live
    busy = _dragging(context)
    done = []
    sb = hs.scalp_braids
    for name in sorted(bb.PENDING):
        ob = bpy.data.objects.get(name)
        scalp = sb.is_scalp_braid(ob)
        if ob is None or not (scalp or (bb.bun_modifier(ob) is not None and bb.draws(ob))):
            bb.PENDING.discard(name)
            continue
        held = ob.mode == "EDIT" or busy
        if held and not (live or force):
            continue
        if not (sb.stale(ob) if scalp else bb.stale(ob)):
            bb.PENDING.discard(name)
            continue
        if held:
            sb.draw(ob) if scalp else bb.cover(ob)
        else:
            _run_redraw(context, name)
        done.append(name)
    return done


def _accept_all():
    """after an undo, a redo or a load: the bun shapes and scalp braids taken as they are"""
    bb, sb = hs.bun_braid, hs.scalp_braids
    bb.accept()
    for o in bpy.data.objects:
        if sb.is_scalp_braid(o):
            bb.SEEN[o.name] = sb.signature(o)


def _cover_tick():
    try:
        _cover_update(bpy.context)
    except (AttributeError, ReferenceError, RuntimeError):  # no window or scene (loading a file)
        pass
    return 0.25


class HS_OT_cover_redraw(bpy.types.Operator):
    """Draw the bun's covering (or the scalp braid) again from its shape as it is now (the rope or braid wound round it,
    its Gathered hair; a scalp braid's weave and pick-ups). It is redrawn by itself when you leave Edit Mode or let go
    of a drag"""
    bl_idname = "hair_shapes.cover_redraw"
    bl_label = "Redraw Covering"
    bl_options = {"UNDO", "INTERNAL"}
    shape: StringProperty(name="Shape", description="The bun shape (default: the active object)")

    def execute(self, context):
        import time
        ob = bpy.data.objects.get(self.shape) if self.shape else context.active_object
        scalp = hs.scalp_braids.is_scalp_braid(ob)
        if hs.bun_braid.bun_modifier(ob) is None and not scalp:
            self.report({"ERROR"}, "Select a bun shape or a scalp braid's curve")
            return {"CANCELLED"}
        t = time.perf_counter()
        try:
            made = hs.scalp_braids.draw(ob) if scalp else hs.cover(ob)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"{ob.name}: {'braid' if scalp else 'covering'} drawn again ({len(made)} pieces, "
                              f"{1000 * (time.perf_counter() - t):.0f} ms)")
        return {"FINISHED"}


class HS_OT_bun_gather(bpy.types.Operator):
    """The bun's gather point: a small ring on the scalp where its hair goes in. Adds it under the root opening (or
    selects it, to move it with G: the bun's hair follows)"""
    bl_idname = "hair_shapes.bun_gather"
    bl_label = "Gather Point"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return hs.bun_braid.bun_modifier(context.active_object) is not None and context.mode == "OBJECT"

    def execute(self, context):
        ob = context.active_object
        bb = hs.bun_braid
        had = ob.get(bb.GATHER) is not None
        e = bb.gather(ob)
        if had:
            for o in context.selected_objects:
                o.select_set(False)
            e.select_set(True)
            context.view_layer.objects.active = e
            self.report({"INFO"}, f"{e.name} selected: move it (G) over the scalp, the bun's hair goes in there")
        else:
            if bb.draws(ob):
                hs.cover(ob)
            self.report({"INFO"}, f"{e.name}: the bun's hair now goes into the scalp there (Gather Point again selects "
                                  "it to move)")
        return {"FINISHED"}


class HS_OT_bun_gathered(bpy.types.Operator):
    """Gathered hair: locks lying on the scalp from a point you drag to the bun's gather point, the hair combed up into
    the bun. Adds the point 3 cm below the gather point (select it and move it with G), or removes it"""
    bl_idname = "hair_shapes.bun_gathered"
    bl_label = "Gathered Hair"
    bl_options = {"REGISTER", "UNDO"}
    remove: BoolProperty(name="Remove", default=False, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if hs.bun_braid.bun_modifier(ob) is None or context.mode != "OBJECT":
            return False
        md = hs.bun_braid.bun_modifier(ob)
        if hs.bun_braid._held(md, "Scalp") is None or hs.bun_braid._held(md, "Scalp").value is None:
            cls.poll_message_set("Gathered hair lies on the scalp: set the bun's Scalp (the hair cap) first")
            return False
        return True

    def execute(self, context):
        ob = context.active_object
        bb = hs.bun_braid
        if self.remove:
            bb.ungather(ob)
            hs.cover(ob)
            return {"FINISHED"}
        e = bb.gathered_from(ob)
        hs.cover(ob)
        self.report({"INFO"}, f"{e.name}: select it and move it (G) over the scalp where the gathered hair grows")
        return {"FINISHED"}


class HS_OT_cover_hair(_BraidProps, bpy.types.Operator):
    """Grow the hair of a bun with a Rope or Braid covering: live strands on its coil (and its Gathered hair), with
    Braided Bun's settings: they follow when the covering is drawn again. On a scalp braid, the same on its strands;
    on a live hanging braid, on its weave"""
    bl_idname = "hair_shapes.cover_hair"
    bl_label = "Grow Hair"
    bl_options = {"REGISTER", "UNDO"}
    section: StringProperty(name="Section")
    own_viewport: BoolProperty(**OWN_VIEWPORT, options={"SKIP_SAVE"})
    viewport: FloatProperty(**OWN_SHARE, options={"SKIP_SAVE"})

    def execute(self, context):
        coll = bpy.data.collections.get(self.section)
        if coll is None:
            self.report({"ERROR"}, f"No section {self.section!r}")
            return {"CANCELLED"}
        bb, sb = hs.bun_braid, hs.scalp_braids
        live = next((o for o in coll.objects if o.type == "CURVE" and bb.weave_modifier(o) is not None), None)
        if live is not None:  # (1.2.149) a live hanging braid: its hair as the Live Braid button grew it
            hs.preview(coll.name, on=False)
            ob = _braid_hair(context, coll, [], self, length=bb.braid_length(live))
            self.report({"INFO"}, f"{ob.name}: grows from the braid along {live.name}; it follows when you move its "
                                  "points")
            return {"FINISHED"}
        shape = next((o for o in coll.objects if bb.bun_modifier(o) is not None or sb.is_scalp_braid(o)), None)
        scalp = sb.is_scalp_braid(shape)
        if shape is not None and shape.mode != "EDIT" and (scalp or bb.draws(shape)) and \
                (sb.stale(shape) if scalp else bb.stale(shape)):  # (1.2.149) drawn again first when it changed
            try:
                sb.draw(shape) if scalp else bb.cover(shape)
            except ValueError as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            bb.PENDING.discard(shape.name)
        if scalp:
            sub = sb.drawn_collection(shape, make=False)
        else:
            sub = bb.covering_collection(shape, make=False) if shape is not None else None
        strands = [o for o in (sub.objects if sub is not None else ()) if o.get(bb.MADE_FOR)]
        length = max((sum((q.co - p.co).length for p, q in zip(sp.points, sp.points[1:])) for o in strands
                      if o.type == "CURVE" for sp in o.data.splines), default=0.0)
        if not strands:
            self.report({"ERROR"}, "Nothing drawn on this bun yet: pick Rope or Braid (or Redraw Covering)")
            return {"CANCELLED"}
        ob = _braid_hair(context, sub, strands, self, length=length)  # the strands alone: the shape is left out
        ob.name = f"Hair {coll.name}"
        coll.hide_render = True
        self.report({"INFO"}, f"{ob.name}: grows from {len(strands)} strands; it follows when the covering is redrawn")
        return {"FINISHED"}


class HS_OT_make_editable(bpy.types.Operator):
    """Turn the selected old bun or braid (made with the Braid or Braided Bun buttons: fixed strands) into shapes you
    can edit: a braid becomes a Live Braid on a curve along its middle, a bun a Ball bun shape with its Braid or Rope
    covering. Its hair is kept and follows the new strands. One undo step"""
    bl_idname = "hair_shapes.make_editable"
    bl_label = "Make Editable"
    bl_options = {"REGISTER", "UNDO"}
    section: StringProperty(name="Section", default="", options={"HIDDEN", "SKIP_SAVE"},
                            description="The old bun's or braid's section (default: the selected object's)")

    @classmethod
    def poll(cls, context):
        if hs.old_sections.section_of(context.active_object) is None:
            cls.poll_message_set("Select an old bun or braid made with the Braid or Braided Bun button (a strand, or "
                                 "its hair)")
            return False
        return True

    def execute(self, context):
        import time
        olds = hs.old_sections
        coll = bpy.data.collections.get(self.section) if self.section else olds.section_of(context.active_object)
        if coll is None or olds.old_parts(coll) is None:
            self.report({"ERROR"}, "Select an old bun or braid made with the Braid or Braided Bun button")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        t = time.perf_counter()
        try:
            ob, info = hs.make_editable(coll)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        ms = 1000 * (time.perf_counter() - t)
        if info["kind"] == "braid":
            self.report({"INFO"}, f"{coll.name}: a Live Braid along {ob.name} now (move its points; its settings in "
                                  f"the Braid panel), {ms:.0f} ms")
        else:
            self.report({"INFO"}, f"{coll.name}: a Ball bun shape with a {info['style'].title()} covering now (the old "
                                  f"coil read back to {1000 * info['fit']:.1f} mm; settings in the Bun Shape panel), "
                                  f"{ms:.0f} ms")
        return {"FINISHED"}


class HS_OT_scalp_braid(bpy.types.Operator):
    """A braid lying on the scalp along the active curve, taking hair in as it goes: a cornrow (or a French or Dutch
    braid, by its preset). Draw the curve over the head first, where the braid's middle runs, from its start at the
    hairline (Shift+A > Curve, or the Draw tool onto the head). The curve stays as the braid's shape: move its points
    (Edit Mode) and the braid is drawn again when you leave Edit Mode. Its settings: the Scalp Braid panel"""
    bl_idname = "hair_shapes.scalp_braid"
    bl_label = "Scalp Braid"
    bl_options = {"REGISTER", "UNDO"}
    preset: EnumProperty(name="Preset", default="CORNROW", items=hs.scalp_braids.PRESETS)

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if ob is None or ob.type != "CURVE" or not len(ob.data.splines):
            cls.poll_message_set("Draw a curve over the head first, where the braid's middle runs, and keep it selected")
            return False
        if hs.scalp_braids.is_scalp_braid(ob) or hs.bun_braid.weave_modifier(ob) is not None:
            cls.poll_message_set("This curve is a braid already: its settings are in its panel")
            return False
        if context.scene.hs_cap is None and context.scene.hs_surface is None:
            cls.poll_message_set("Set the Head (and make the Hair cap) first")
            return False
        return True

    def execute(self, context):
        src = context.active_object
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        coll = _section_collection(context, "Scalp Braid")
        try:
            hs.scalp_braid(coll.name, src, cap=context.scene.hs_cap or context.scene.hs_surface, preset=self.preset,
                           collection=coll.name)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        context.view_layer.objects.active = src
        src.select_set(True)
        warn = "" if context.scene.hs_cap is not None else " (no Hair cap: the head is used, so hair may root on skin)"
        self.report({"INFO"}, f"{src.name}: a scalp braid{warn}; move its points and it is drawn again when you leave "
                              "Edit Mode; Grow Hair in its panel")
        return {"FINISHED"}


class HS_OT_scalp_braid_around(bpy.types.Operator):
    """A scalp braid wound round the 3D cursor, a crown braid or a halo: a spiral over the scalp out to Radius in Turns,
    its turns two Pick-up widths apart, so each takes hair in up to the next. Put the 3D cursor on the scalp first
    (Shift+right-click). Its curve is a scalp braid like any: move its points, change it in the Scalp Braid panel"""
    bl_idname = "hair_shapes.scalp_braid_around"
    bl_label = "Scalp Braid around a Point"
    bl_options = {"REGISTER", "UNDO"}
    preset: EnumProperty(name="Preset", default="FRENCH", items=hs.scalp_braids.PRESETS)
    radius: FloatProperty(name="Radius", default=0.06, min=0.01, unit="LENGTH", precision=3,
                          description="How far out over the scalp the braid ends, from the 3D cursor")
    turns: FloatProperty(name="Turns", default=1.0, min=0.25, max=6.0,
                         description="How many times it winds round; the turns lie two Pick-up widths apart")
    start: FloatProperty(name="Start", default=0.0, min=-360.0, max=360.0,
                         description="Where round the point it starts, in degrees (0: towards the top of the head)")
    clockwise: BoolProperty(name="Clockwise", default=False, description="Wind it clockwise, seen from outside the head")

    @classmethod
    def poll(cls, context):
        if context.scene.hs_cap is None and context.scene.hs_surface is None:
            cls.poll_message_set("Set the Head (and make the Hair cap) first")
            return False
        return True

    def execute(self, context):
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        cap = context.scene.hs_cap or context.scene.hs_surface
        coll = _section_collection(context, "Crown Braid")
        try:
            ob = hs.scalp_braids.around(coll.name, cap, context.scene.cursor.location.copy(), radius=self.radius,
                                        turns=self.turns, preset=self.preset, start=self.start,
                                        clockwise=self.clockwise, collection=coll.name)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for o in context.selected_objects:
            o.select_set(False)
        context.view_layer.objects.active = ob
        ob.select_set(True)
        self.report({"INFO"}, f"{ob.name}: a braid round the 3D cursor; move its points and it is drawn again when you "
                              "leave Edit Mode; Grow Hair in its panel")
        return {"FINISHED"}


class HS_PT_scalp_braid(bpy.types.Panel):
    """The selected scalp braid's settings (kept on its curve) and its hair."""
    bl_label = "Scalp Braid"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_parent_id = "HS_PT_panel"

    @classmethod
    def poll(cls, context):
        return hs.scalp_braids.is_scalp_braid(context.active_object)

    def draw(self, context):
        lay, ob = self.layout, context.active_object
        st = ob.hs_scalp
        lay.label(text=f"{ob.name}: move its points (Edit Mode)", icon="CURVE_DATA")
        col = lay.column(align=True)
        for name in SCALP_ROWS:
            if name is None:
                col.separator()
            else:
                col.prop(st, name)
        if context.scene.hs_cap is None:
            lay.label(text="No Hair cap: the head is used, hair may root on skin", icon="ERROR")
        lay.prop(context.scene, "hs_cover_live")
        row = lay.row()
        row.label(text="Drawn again when you leave Edit Mode", icon="INFO")
        row.operator("hair_shapes.cover_redraw", text="", icon="FILE_REFRESH").shape = ob.name
        coll = _section_of(ob)
        hair = hs.scalp_braids.hair_of(ob)
        if hair:
            lay.label(text=f"{', '.join(o.name for o in hair)}: follows the braid", icon="OUTLINER_OB_CURVES")
        elif coll is not None:
            grow.panel_share(context, lay.operator("hair_shapes.cover_hair", text="Grow Hair",
                                                   icon="OUTLINER_OB_CURVES")).section = coll.name


SCALP_ROWS = ("preset", None, "raised", "under", "width_start", "width_full", "pickup", "parting", "plait", None,
              "tail", "tail_locks", "seed")


def _cover_rows(context, lay, ob):
    """The covering settings, the gather point and Gathered hair, in the Bun Shape panel."""
    bb = hs.bun_braid
    cv = getattr(ob, "hs_cover", None)
    if cv is None:
        return
    box = lay.box()
    box.label(text="Covering: how the hair lies on it")
    box.row().prop(cv, "style", expand=True)
    if cv.style != "SMOOTH":
        col = box.column(align=True)
        if cv.style == "ROPE":
            col.prop(cv, "strands")
        for name in ("width_top", "width_end", "turns", "plait", "start", "set_in"):
            if name == "plait" and cv.style == "ROPE":
                col.prop(cv, name, text="Twist length")
            else:
                col.prop(cv, name)
        col.prop(cv, "clockwise")
        box.prop(context.scene, "hs_cover_live")
        row = box.row()
        row.label(text="Drawn again when you leave Edit Mode", icon="INFO")
        row.operator("hair_shapes.cover_redraw", text="", icon="FILE_REFRESH").shape = ob.name
    g = ob.get(bb.GATHER)
    row = box.row(align=True)
    row.operator("hair_shapes.bun_gather", text="Select Gather Point" if g else "Add Gather Point", icon="PIVOT_CURSOR")
    if g is not None and cv.style == "SMOOTH":
        h = bb._held(bb.bun_modifier(ob), "Collar")
        if h is not None:
            row.prop(h, "value", text="Collar")
    gf = ob.get(bb.GATHERED_FROM)
    row = box.row(align=True)
    if gf is None:
        row.operator("hair_shapes.bun_gathered", text="Add Gathered Hair", icon="ADD")
    else:
        row.prop(cv, "gathered")
        row.prop(cv, "gathered_width", text="Width")
        row.operator("hair_shapes.bun_gathered", text="", icon="X").remove = True


def _mat_node(mat, name):
    nt = mat.node_tree if mat is not None else None
    return nt.nodes.get(name) if nt is not None else None


def _group_prop(node, socket, **kw):
    """A Hair Material setting that is an input of one of the material's node groups (hs.hair_material): the panel
    and the Shader Editor show the same number. A material with older groups lacks the newer inputs (Update)."""
    def get(self):
        n = _mat_node(self.id_data, node)
        s = n.inputs.get(socket) if n else None
        return s.default_value if s else kw.get("default", 0.0)

    def set(self, v):
        n = _mat_node(self.id_data, node)
        s = n.inputs.get(socket) if n else None
        if s:
            s.default_value = v
    return FloatProperty(get=get, set=set, **kw)


def _bsdf_prop(socket, **kw):
    """A Hair Material setting that is an input of the material's Principled Hair BSDF; EEVEE's surface follows."""
    def get(self):
        n = _mat_node(self.id_data, hs.MAT_BSDF)
        return hs.hair_input(n, socket).default_value if n else 0.0

    def set(self, v):
        n = _mat_node(self.id_data, hs.MAT_BSDF)
        if n:
            hs.hair_input(n, socket).default_value = v
            hs.sync_eevee(self.id_data)
    return FloatProperty(get=get, set=set, **{"min": 0.0, "max": 1.0, "subtype": "FACTOR", **kw})


def _get_tint(self):
    return hs.highlight_tint_of(self.id_data)


def _set_tint(self, v):
    n = _mat_node(self.id_data, hs.MAT_TINT)
    if n:
        n.inputs["Factor"].default_value = v
        hs.sync_eevee(self.id_data)


def _get_seed(self):
    n = _mat_node(self.id_data, hs.MAT_PICK)
    return int(round(n.inputs["Seed"].default_value)) if n else 0


def _set_seed(self, v):
    n = _mat_node(self.id_data, hs.MAT_PICK)
    if n:
        n.inputs["Seed"].default_value = float(v)


MODELS = (("CHIANG", "Chiang", "Blender's default hair model, with Radial roughness and Coat", 0),
          ("HUANG", "Huang", "Elliptical strands, with the highlights apart: Reflection sets the white one", 1))


def _get_model(self):
    n = _mat_node(self.id_data, hs.MAT_BSDF)
    return 1 if n is not None and n.model == "HUANG" else 0


def _set_model(self, v):
    n = _mat_node(self.id_data, hs.MAT_BSDF)
    if n:
        n.model = MODELS[v][0]
        hs.sync_eevee(self.id_data)


class HS_HairMaterial(bpy.types.PropertyGroup):
    """The Hair Material panel's settings: each reads and writes a node of a hs.hair_material() material."""
    by_streak: _group_prop(hs.MAT_PICK, "Streaks", name="Streaks", min=0.0, max=1.0, subtype="FACTOR",
                           description="Share of the strands that take their streak's colour instead of their own. A "
                                       "streak is the strands made together (a Strand Layers first-layer copy and its "
                                       "copies, or a guide and its children), a few mm wide: strand by strand the "
                                       "colours blend into one at a distance, streaks show them, as in mixed wig fibres")
    by_clump: _group_prop(hs.MAT_PICK, "Clumps", name="Clumps", min=0.0, max=1.0, subtype="FACTOR",
                          description="Share of the strands that take their big clump's colour, over the streaks: 1 whole "
                                      "clumps one colour, 0.2 some clumps darker or lighter. Hair without clumps: no change")
    brightness: _group_prop(hs.MAT_SHADE, "Brightness", name="Brightness", min=0.0, max=1.0, soft_max=0.5, subtype="FACTOR",
                            description="Each strand up to this share lighter or darker; one colour on every strand "
                                        "reads as a smooth surface")
    seed: IntProperty(name="Seed", min=0, get=_get_seed, set=_set_seed,
                      description="Another draw of which strand (or clump) gets which colour")
    gradient_length: _group_prop(hs.MAT_ALONG, "Length", name="Gradient length", min=0.0, soft_max=0.5, subtype="DISTANCE",
                                 unit="LENGTH",
                                 description="0: Root to tip spans each whole strand. Above 0 it spans this distance from "
                                             "the root, so a short fringe and a long lock change colour the same "
                                             "distance down (grown-out roots)")
    tip_share: _group_prop(hs.MAT_PICK, "Tip Share", name="Strands", min=0.0, max=1.0, subtype="FACTOR", default=1.0,
                           description="Share of the strands Root to tip lies over, by whole big clumps (else "
                                       "streaks): the rest keep their strand colour root to tip. Pink ends on some "
                                       "pieces of a blue lock, the others blue to the tip")
    stagger: _group_prop(hs.MAT_ALONG, "Stagger", name="Stagger", min=0.0, max=1.0, soft_max=0.3, subtype="FACTOR",
                         description="Each strand's Root to tip moved up or down by up to this share of the strand, so "
                                     "the colour changes along a ragged edge, not a line across the lock")
    model: EnumProperty(name="Model", items=MODELS, get=_get_model, set=_set_model)
    roughness: _bsdf_prop("Roughness", name="Roughness",
                          description="Along the strand: lower is glossier, a narrower and brighter highlight")
    reflection: _bsdf_prop("Reflection", name="Reflection",
                           description="The white highlight off the strand's surface: higher is glossier; too much "
                                       "washes dark dye grey")
    transmission: _bsdf_prop("Transmission", name="Transmission",
                             description="Light through the strand, in its colour: the glow at the ends and edges "
                                         "against a light behind")
    secondary: _bsdf_prop("Secondary Reflection", name="Secondary",
                          description="The coloured highlight, from light that goes into the strand and back out")
    radial_roughness: _bsdf_prop("Radial Roughness", name="Radial roughness",
                                 description="Across the strand: lower makes the highlights narrower glints")
    coat: _bsdf_prop("Coat", name="Coat", description="A shiny coat on the first bounce, as on fur")
    random_roughness: _bsdf_prop("Random Roughness", name="Random roughness",
                                 description="Each strand's roughness varies by up to this share, so some shine more")
    highlight_tint: FloatProperty(name="Highlight tint", min=0.0, max=1.0, subtype="FACTOR", get=_get_tint,
                                  set=_set_tint,
                                  description="EEVEE: the highlights from white (0) to the strand's own colour (1). "
                                              "White highlights wash saturated dye out grey; tinted, a blue stays blue")
    ior: _bsdf_prop("IOR", name="IOR", min=1.0, max=3.0, soft_max=2.0, subtype="NONE",
                    description="How strongly the strand reflects at a glancing angle; hair is about 1.55")


def _shown_material(context):
    """The Hair Material panel's material: the active hair object's, else the one new hair gets."""
    ob = context.active_object
    if ob is not None and ob.type == "CURVES":
        return ob, hs.hair_material_of(ob)
    return None, context.scene.hs_material


def _put_material(targets, mat):
    """`mat` on these hair objects, and on their strays (1.2.158: strays left without it render white-grey over the
    hair). Strays picked without their hair get it as their own: they keep it when their hair's material changes."""
    for ob in targets:
        hs.use_material(ob, mat)
    for ob in targets:
        if hs.is_strays(ob):
            hs.set_own_material(ob, None if any(h in targets for h in hs.hair_of(ob)) else mat)
        else:
            hs.strays_follow(ob, mat)


def _material_items(_self, _context):
    _MATERIAL_ITEMS[:] = [(m.name, m.name, "") for m in sorted(bpy.data.materials, key=lambda m: m.name.lower())
                          if not m.is_grease_pencil] or [("", "(no materials yet: use +)", "")]
    return _MATERIAL_ITEMS


_MATERIAL_ITEMS = []


class HS_OT_pick_material(bpy.types.Operator):
    bl_idname = "hair_shapes.pick_material"
    bl_label = "Pick Hair Material"
    bl_description = ("Pick the material this hair renders with. Its strays get it too; strays picked on their own "
                      "get one of their own and keep it")
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "material"
    material: EnumProperty(name="Material", items=_material_items)

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.type == "CURVES"

    def invoke(self, context, _event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        mat = bpy.data.materials.get(self.material)
        if mat is None:
            return {"CANCELLED"}
        _put_material([context.active_object], mat)
        return {"FINISHED"}


class HS_OT_new_material(bpy.types.Operator):
    bl_idname = "hair_shapes.new_material"
    bl_label = "New Hair Material"
    bl_description = ("A hair material with the Hair Material settings (strand colours, root to tip, gloss): a copy of "
                      "the one shown when it has them, else brown hair. It goes on the selected hair (the active one and "
                      "every other hair object selected with it: both side locks at once) and on their strays, or new "
                      "hair gets it")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        hair, cur = _shown_material(context)
        if hs.is_hair_material(cur):
            mat = cur.copy()
        else:
            name, i = "Hair", 1
            while name in bpy.data.materials:
                name, i = f"Hair.{i:03d}", i + 1
            mat = hs.hair_material(name, **hs.HAIR_LOOK)
        if hair is None:
            context.scene.hs_material = mat
        else:
            # hs.use_material, not Blender's Link Materials: Shapes to Hair's own Material input is what renders
            _put_material([hair] + [o for o in context.selected_objects if o.type == "CURVES" and o is not hair], mat)
        return {"FINISHED"}


class HS_OT_make_controllable(bpy.types.Operator):
    bl_idname = "hair_shapes.make_controllable"
    bl_label = "Make Controllable"
    bl_description = ("Rebuilds this hair material with the Hair Material settings, keeping its colours and gloss; every "
                      "hair that has it keeps it. Its other nodes are replaced (Ctrl+Z undoes)")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        _hair, mat = _shown_material(context)
        if hs.make_controllable(mat) is None:
            self.report({"WARNING"}, f"{mat.name if mat else 'No material'}: no Principled Hair BSDF to start from")
            return {"CANCELLED"}
        return {"FINISHED"}


class HS_OT_update_material(bpy.types.Operator):
    bl_idname = "hair_shapes.update_material"
    bl_label = "Update Material"
    bl_description = ("Rebuilds this hair material with the newer settings (Strands and Stagger under Root to tip), "
                      "keeping its look; every hair that has it keeps it (Ctrl+Z undoes)")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        _hair, mat = _shown_material(context)
        if not hs.is_hair_material(mat):
            return {"CANCELLED"}
        hs.update_hair_material(mat)
        return {"FINISHED"}


class HS_PT_material(bpy.types.Panel):
    bl_label = "5 Style: Hair Material"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 42

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        hair, mat = _shown_material(context)
        col = lay.column(align=True)
        if hair is None:
            col.label(text="New hair gets", icon="ADD")
            col.template_ID(context.scene, "hs_material", new="hair_shapes.new_material")
        else:
            # Shapes to Hair sets the material inside the modifier stack, over the slot: change it there
            col.label(text=hair.name, icon="OUTLINER_OB_CURVES")
            row = col.row(align=True)
            # (1.2.158) picked through the add-on, not Shapes to Hair's own field, so the strays get it too
            row.operator("hair_shapes.pick_material", text=mat.name if mat is not None else "Pick a material",
                         icon="MATERIAL")
            row.operator("hair_shapes.new_material", text="", icon="DUPLICATE" if mat is not None else "ADD")
            if mat is not None:
                # the field above only picks one: a copy made here is named here ("Royal blue.001" says nothing)
                col.prop(mat, "name", text="", icon="GREASEPENCIL")
            if hs.is_strays(hair):
                col.label(text="Their own material" if hs.own_material(hair) is not None
                          else "Strays: they follow their hair", icon="INFO")
            elif hs.strays_of(hair):
                col.label(text="Its strays get it too", icon="INFO")
        if not hs.is_hair_material(mat):
            if mat is not None and mat.node_tree and any(n.bl_idname == "ShaderNodeBsdfHairPrincipled" for n in mat.node_tree.nodes):
                lay.operator("hair_shapes.make_controllable", icon="NODETREE")
                # short lines: the sidebar cuts long ones off
                lay.label(text="Keeps its colours and gloss", icon="INFO")
            else:
                lay.label(text="New makes a hair material" if mat is None else "Not a hair material: use New",
                          icon="INFO")
            return
        p, nodes = mat.hs_hair, mat.node_tree.nodes
        box = lay.box()
        box.label(text="Strand colours")
        box.template_color_ramp(nodes[hs.MAT_COLOURS], "color_ramp", expand=True)
        box.label(text="Each strand takes one colour", icon="INFO")
        col = box.column(align=True)
        col.prop(p, "by_streak", slider=True)
        col.prop(p, "by_clump", slider=True)
        col.prop(p, "brightness", slider=True)
        col.prop(p, "seed")
        box = lay.box()
        box.label(text="Root to tip")
        if hs.MAT_GRADIENT in nodes:
            box.template_color_ramp(nodes[hs.MAT_GRADIENT], "color_ramp", expand=True)
        box.label(text="Alpha: how much a stop covers", icon="INFO")
        box.prop(p, "gradient_length")
        if hs.hair_material_outdated(mat):
            box.operator("hair_shapes.update_material", icon="FILE_REFRESH")
            box.label(text="Adds Strands and Stagger", icon="INFO")
        else:
            col = box.column(align=True)
            col.prop(p, "tip_share", slider=True)
            col.prop(p, "stagger", slider=True)
        box = lay.box()
        box.label(text="Gloss")
        box.row().prop(p, "model", expand=True)
        col = box.column(align=True)
        col.prop(p, "roughness", slider=True)
        if p.model == "HUANG":
            col.prop(p, "reflection", slider=True)
            col.prop(p, "transmission", slider=True)
            col.prop(p, "secondary", slider=True)
        else:
            col.prop(p, "radial_roughness", slider=True)
            col.prop(p, "coat", slider=True)
        col.prop(p, "random_roughness", slider=True)
        col.prop(p, "ior")
        if hs.MAT_TINT in nodes:
            col.prop(p, "highlight_tint", slider=True)


# The settings a hair keeps live, by modifier node group: (input, label, mm). A group not listed shows all its plain
# inputs. Frizz, noise, trim and the rest were only set once, in the operator that made the hair, and then sat in
# the modifier stack under the bundled assets' own names, so users looked for them and did not find them.
# mm: a length, shown in millimetres on a slider that runs to that many: the inputs themselves are metres with no
# range, so a drag moved them by whole metres, and 0.0023 read as small where 2.3 mm of frizz on points 6 mm apart
# bends every step of a strand by 40 degrees.
SETTINGS = {
    "AO Shapes to Hair": (("Guides per Lock", None, None), ("Points per Guide", None, None), ("Fill", None, None),
                          ("Smoothness", None, None), ("Density", None, None), ("Even Roots", None, None)),
    "HS Strand Layers": (("Layer 1", None, None), ("Wander 1", None, 10), ("Layer 2", None, None),
                         ("Wander 2", None, 5), ("Wave Length", None, 200), ("Root Fade", None, 30),
                         ("Root Share", None, None), ("Clumping", None, None), ("Flyaways", None, None),
                         ("Flyaway Wander", None, 25), ("Seed", None, None), (hs.LIGHT, None, None)),
    "Duplicate Hair Curves": (("Amount", "Children", None), ("Radius", "Spread", 20), ("Seed", None, None)),
    "Clump Hair Curves": (("Factor", "Clumping", None), ("Shape", None, None), ("Tip Spread", None, None),
                          ("Guide Distance", "Clump Size", 30)),
    "Trim Hair Curves": (("Random Offset", "Trim", 20), ("Seed", None, None)),
    "Frizz Hair Curves": (("Distance", "Frizz", 1), ("Shape", None, None), ("Seed", None, None)),
    "Hair Curves Noise": (("Distance", "Noise", 3), ("Scale", None, None), ("Seed", None, None)),
    "Set Hair Curve Profile": (("Radius", "Strand Radius", 0.2), ("Shape", "Taper", None)),
    "HS Root Taper": (("Length", "Root Taper", 15), ("Root", "Root Radius", None),
                      ("Variation", None, None), ("Stagger", "Root Stagger", 15), ("Seed", None, None)),
    "HS Lock Tip Map": (("Carry On", None, None), ("Gather", None, 60), ("One Tip", None, None)),
    "HS Lock Tips": (("Length", "Tip Length", 150), ("Width", "Tip Width", None), ("Shape", None, None),
                     ("Amount", None, None)),
    "AO Keep Out Of Head": (("Margin", None, 3),),
}
PLAIN = {"NodeSocketFloat", "NodeSocketInt", "NodeSocketBool", "NodeSocketVector"}


def _hair_modifiers(ob):
    return [m for m in ob.modifiers if m.type == "NODES" and m.node_group] if ob and ob.type == "CURVES" else []


def _base(group):
    return next((k for k in SETTINGS if group.name == k or group.name.startswith(k + ".")), None)


def _held(md, name):
    """the value holder of a node modifier's input by name (Blender 5 keeps them in properties.inputs)"""
    sock = next((i for i in md.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and getattr(i, "name", "") == name), None)
    return getattr(md.properties.inputs, sock.identifier, None) if sock else None


def _mm_prop(base, name):
    return "hs_mm_" + "".join(c if c.isalnum() else "_" for c in f"{base}_{name}".lower())


def _mm_access(base, name):
    """getter and setter in millimetres for the first `base` modifier's input `name` (Blender's get and set take
    only the object, so the input is closed over)"""
    def held(ob):
        md = next((m for m in _hair_modifiers(ob) if _base(m.node_group) == base), None)
        return _held(md, name) if md else None

    def get(ob):
        h = held(ob)
        return h.value * 1000.0 if h is not None else 0.0

    def set_(ob, v):
        h = held(ob)
        if h is not None:
            h.value = v / 1000.0
    return get, set_


def _mm_props():
    """Object properties in millimetres over the first modifier of each group's length inputs."""
    out = {}
    for base, rows in SETTINGS.items():
        for name, label, mm in rows:
            if mm is None:
                continue
            get, set_ = _mm_access(base, name)
            out[_mm_prop(base, name)] = FloatProperty(name=f"{label or name} (mm)", get=get, set=set_, min=0.0,
                                                      soft_min=0.0, soft_max=mm, precision=3 if mm < 1.5 else 2,
                                                      step=max(1, min(100, int(mm))),
                                                      description=f"{label or name} in millimetres")
    return out


class HS_OT_point_tips(bpy.types.Operator):
    """Bring each lock of the selected live hair to one fine tip along its own curve, and carry strands that stop
    early on its side on to it. Adds Lock Tip Map and Lock Tips to the hair, adjustable in Hair Settings; press again
    to take them off. The shapes and the other settings stay as they are"""
    bl_idname = "hair_shapes.point_tips"
    bl_label = "Point Lock Tips"
    bl_options = {"REGISTER", "UNDO"}

    remove: BoolProperty(name="Remove", default=False, options={"HIDDEN", "SKIP_SAVE"})

    @staticmethod
    def _hair(context):
        obs = [o for o in context.selected_objects if o.type == "CURVES"]
        act = context.active_object
        return obs or ([act] if act is not None and act.type == "CURVES" else [])

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(cls._hair(context))

    def execute(self, context):
        done, refused = 0, []
        for ob in self._hair(context):
            try:
                if self.remove:
                    done += hs.remove_point_tips(ob)
                else:
                    hs.point_tips(ob)
                    done += 1
            except ValueError as ex:
                refused.append(str(ex))
        if refused:
            self.report({"WARNING"}, "; ".join(refused))
        elif done:
            self.report({"INFO"}, f"{done} hair objects: lock tips {'taken off' if self.remove else 'pointed'}")
        return {"FINISHED"} if done else {"CANCELLED"}


class HS_PT_settings(bpy.types.Panel):
    """The selected hair's live settings, one box per step of its modifier stack, in stack order."""
    bl_label = "5 Style: Hair Settings"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 41

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context) and any(m.node_group.name.startswith("AO Shapes to Hair") for m in _hair_modifiers(context.active_object))

    def draw(self, context):
        lay, ob = self.layout, context.active_object
        lay.label(text=ob.name, icon="OUTLINER_OB_CURVES")
        on = any(_base(m.node_group) in ("HS Lock Tips", "HS Lock Tip Map") for m in _hair_modifiers(ob))
        lay.operator("hair_shapes.point_tips", text="Remove Lock Tips" if on else "Point Lock Tips",
                     icon="X" if on else "SHARPCURVE").remove = on
        seen = set()
        for md in _hair_modifiers(ob):
            group = md.node_group
            names = [i.name for i in group.interface.items_tree
                     if getattr(i, "in_out", "") == "INPUT" and i.socket_type in PLAIN]
            base = _base(group)
            rows = [r for r in SETTINGS[base] if r[0] in names] if base else [(n, None, None) for n in names]
            box = lay.box()
            head = box.row(align=True)
            head.label(text=md.name)
            head.prop(md, "show_viewport", text="", emboss=False)
            head.prop(md, "show_render", text="", emboss=False)
            col = box.column(align=True)
            for name, label, mm in rows:
                if mm is not None and base not in seen:  # the millimetre slider drives the first such modifier
                    col.prop(ob, _mm_prop(base, name), text=f"{label or name} (mm)", slider=True)
                    continue
                held = _held(md, name)
                if held is not None:
                    col.prop(held, "value", text=label or name)
            if base == "HS Strand Layers" and hs.LIGHT not in names:  # (1.2.177) grown before it: kept as grown
                col.label(text="Light Preview: hs.light_preview()", icon="INFO")
            seen.add(base)


# The Hair tab (1.2.146): one tab, the add-on's panels and Hair Shapes' in the order of the work, each titled with
# its stage: 1 Setup, 2 References, 3 Draw, 4 Grow, 5 Style, 6 Check, 7 Bake & Export (bl_order 1, 10, 20...: the
# Hair Shapes panels of a stage sit between them). A later stage shows one line saying what comes first until it
# has something to work on: Blender keeps each panel's open or closed state itself, and Python can't open one.
# Every panel hides outside Hair Studio when the preference "Hair panels outside Hair Studio" is off.

def _sections(context):
    """The sections of the active project (or of HairShapes): drawn groups and lock sections alike."""
    coll = _shapes(context)
    return grow.sections(coll) if coll is not None else []         # (1.2.147: never the project's Hair collection)


def _any_hair(context):
    return any(o.type == "CURVES" for o in context.scene.objects)


def _first(lay, text):
    """What a stage needs first, in place of its buttons."""
    lay.label(text=text, icon="INFO")


class HS_PT_project(bpy.types.Panel):
    """First in the Hair tab (1.2.131): the project and its head, which the reference views and every section need,
    the hair cap, the material new hair gets and the viewport share."""
    bl_label = "1 Setup"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        sc, lay = context.scene, self.layout
        if not studio.is_studio(context):
            lay.operator("hair_shapes.open_studio", icon="WORKSPACE")
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator_menu_enum("hair_shapes.use_project", "project", text=_project_label(context),
                               icon="OUTLINER_COLLECTION")
        if _tools_on:
            row.operator("hairmesh.new_project", text="", icon="ADD")
        col.prop(sc, "hs_surface", text="Head")
        row = col.row(align=True)
        row.prop(sc, "hs_cap", text="Hair cap")
        row.operator("hair_shapes.make_cap", text="", icon="ADD")
        row.operator("hair_shapes.fit_cap", text="", icon="MOD_SHRINKWRAP")
        col.prop(sc, "hs_material", text="Material")
        col.prop(sc, "hs_viewport", text="Viewport", slider=True)
        col.prop(sc, "hs_light_preview")
        gathering.draw_notice(context, lay)                          # (1.2.148: a file from before one project)


class HS_PT_project_file(bpy.types.Panel):
    """The Hair Shapes project's file: its name and counts, the .hairmesh it is kept in, Set Head, Save, Export,
    Import, New and Migrate (the Hair Shapes tab's Project panel before 1.2.146)."""
    bl_label = "Hair Shapes File"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_parent_id = "HS_PT_project"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return _tools_on

    def draw(self, context):
        from .hairmesh.blender import ui
        ui.draw_project_file(self.layout, context)


class HS_PT_panel(bpy.types.Panel):
    """Stage 3, after the Hair Shapes tool's panels: sections that are not drawn with it: buns, braids, hair cards.
    The selected bun's and braid's settings are its sub-panels."""
    bl_label = "3 Draw: Braids, Buns, Cards"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 24

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        if not _tools_on:
            lay.label(text="Hair Shapes is off: the separate HairMesh add-on is enabled", icon="ERROR")
        box = lay.box()
        box.label(text="Braids and Buns")
        box.operator_menu_enum("hair_shapes.add_bun", "shape", text="Add Bun", icon="MESH_UVSPHERE")
        box.operator("hair_shapes.braid_live", text="Live Braid along Curve", icon="CURVE_DATA")
        box.operator_menu_enum("hair_shapes.scalp_braid", "preset", text="Scalp Braid (on your curve)", icon="CURVE_DATA")
        box.operator("hair_shapes.scalp_braid_around", text="Scalp Braid around a Point", icon="FORCE_VORTEX")
        row = box.row(align=True)
        row.operator("hair_shapes.braid", icon="CURVE_DATA")
        row.operator("hair_shapes.bun", text="Braided Bun", icon="MESH_UVSPHERE")
        box.operator("hair_shapes.make_editable", icon="MODIFIER")
        box.label(text="Add Bun: a shape to model, then Grow Hair", icon="INFO")
        box.label(text="Live Braid: the braid stays on your curve: move its points", icon="INFO")
        box.label(text="Bun: click it, then the bun's middle in a side picture", icon="INFO")
        box = lay.box()
        box.label(text="Hair Cards")
        row = box.row(align=True)
        row.operator("hair_shapes.cards")
        row.operator("hair_shapes.flip_roots")
        box.label(text="A section and hair per card", icon="INFO")


class HS_PT_grow(bpy.types.Panel):
    """Stage 4: hair from the sections."""
    bl_label = "4 Grow Hair"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 30

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        if not _sections(context):
            _first(lay, "No section yet (3 Draw)")
            return
        grow.draw_grow(context, lay)                                # (1.2.147: in place of Convert Section and Strands)


class HS_PT_style(bpy.types.Panel):
    """Stage 5: the sections' shapes (tubes, hidden, stacked) and, in the sub-panels after it, the selected hair's
    settings and material."""
    bl_label = "5 Style"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 40

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        if not _sections(context):
            _first(lay, "No section yet (3 Draw)")
            return
        box = lay.box()
        box.label(text="Shapes")
        row = box.row(align=True)
        row.operator("hair_shapes.tubes", text="Tubes On").on = True
        row.operator("hair_shapes.tubes", text="Tubes Off").on = False
        row.operator("hair_shapes.hide_shapes", text="Hide")
        row = box.row(align=True)
        row.operator("hair_shapes.stack")
        row.operator_menu_enum("hair_shapes.delete_section", "section", text="Delete Section", icon="TRASH")
        box.label(text="Sections stack in collection order, first nearest the scalp", icon="INFO")
        if not _hair_selected(context):
            lay.label(text="Select a hair object for its settings", icon="INFO")


class HS_PT_finish(bpy.types.Panel):
    """Stage 7: bake (comb the guides, or make every strand real), follow the head, export a groom."""
    bl_label = "7 Bake & Export"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 60

    @classmethod
    def poll(cls, context):
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        if not _any_hair(context):
            _first(lay, "No hair yet (4 Grow Hair)")
            return
        col = lay.column(align=True)
        col.operator("hair_shapes.bake_guides")
        col.operator("hair_shapes.bake")
        col.operator("hair_shapes.unbake")
        col = lay.column(align=True)
        col.operator("hair_shapes.follow")
        col.operator("hair_shapes.export_groom")
        if not _hair_selected(context):
            lay.label(text="Select the hair to bake or export", icon="INFO")


from . import grow  # noqa: E402  (it reads this module's settings and helpers, defined above)
from . import gather as gathering  # noqa: E402  (Gather into Project)

CLASSES = (HS_OT_use_project, HS_MT_convert_section, HS_OT_tubes, HS_OT_hide_shapes, HS_OT_stack, HS_OT_delete_section, HS_OT_convert, HS_OT_cards, HS_OT_flip_roots, HS_OT_bake_guides, HS_OT_bake, HS_OT_unbake, HS_OT_follow,
           HS_OT_strand_counts, HS_OT_game_budget, HS_OT_export_groom, HS_OT_shape_strands, HS_OT_make_cap, HS_OT_fit_cap, HS_OT_fit_reference,
           HS_OT_bun, HS_OT_braid, HS_OT_add_bun, HS_OT_bun_flip, HS_OT_bun_mark_root, HS_OT_bun_clear_root, HS_OT_braid_live,
           HS_OT_cover_redraw, HS_OT_bun_gather, HS_OT_bun_gathered, HS_OT_cover_hair, HS_OT_scalp_braid,
           HS_OT_scalp_braid_around, HS_OT_make_editable,
           HS_HairMaterial, HS_OT_pick_material, HS_OT_new_material, HS_OT_make_controllable, HS_OT_update_material, HS_PT_project,
           HS_PT_project_file, HS_PT_panel, HS_PT_grow, HS_PT_style, HS_OT_point_tips, HS_PT_settings,
           HS_PT_material, HS_PT_finish, HS_PT_bun, HS_PT_braid, HS_PT_scalp_braid)
CLASSES += grow.CLASSES                                             # Grow Hair (grow.py, 1.2.147)
CLASSES += gathering.CLASSES                                        # Gather into Project (gather.py, 1.2.148)


def register():
    bpy.types.Scene.hs_shapes = PointerProperty(type=bpy.types.Collection, name="Shapes",
                                                description="The collection holding the locks; its children are the "
                                                            "sections. The Project dropdown sets it to a Hair Shapes "
                                                            "project's collection")
    bpy.types.Scene.hs_cap = PointerProperty(type=bpy.types.Object, name="Hair cap", poll=lambda _s, o: o.type == "MESH",
                                             description="The scalp the hair grows from (hair_cap()); roots go on it, "
                                                         "and bakes attach to it")
    bpy.types.Scene.hs_surface = PointerProperty(type=bpy.types.Object, name="Head",
                                                 poll=_head_poll, update=_head_changed,
                                                 description="The head the hair grows from (needs a UV map for baking). "
                                                             "With a Hair Shapes project picked, its head too. The list "
                                                             "and the eyedropper leave out the hair cap and the meshes "
                                                             "the add-on made")
    bpy.types.Scene.hs_material = PointerProperty(type=bpy.types.Material, name="Material",
                                                  description="The material new hair gets")
    bpy.types.Scene.hs_viewport = FloatProperty(name="Viewport", default=0.1, min=0.0, max=1.0, update=_viewport_share,
                                                description="Share of the hair shown in the viewport (renders get all). "
                                                            "A full head at 1 can crash Material Preview")
    bpy.types.Scene.hs_light_preview = BoolProperty(
        name="Light Preview for New Hair", default=False,
        description="Hair grown from now on with Strand Layers gets Light Preview on: at a Viewport share under one "
                    "strand per clump it shows fewer clumps too, one strand a guide at least. Renders are unchanged. "
                    "Hair already grown keeps its own (its Hair Settings)")
    bpy.types.Scene.hs_grow_own_viewport = BoolProperty(**OWN_VIEWPORT)   # (1.2.182) 4 Grow Hair hands them to Grow Hair
    bpy.types.Scene.hs_grow_viewport = FloatProperty(**OWN_SHARE)
    bpy.types.Scene.hs_bun_arrows = BoolProperty(name="Arrows root to tip", default=True,
                                                 description="Arrows on the selected bun shape, from its root to its "
                                                             "tips: the way its hair runs")
    bpy.types.Scene.hs_light_edit = BoolProperty(name="Light while editing", default=True,
                                                 description="While you drag a bun shape or a live braid (or its "
                                                             "points), its hair shows its guides only, then all of it "
                                                             "again: for a slow machine")
    studio.register()
    check.register()
    bpy.types.Scene.hs_cover_live = BoolProperty(name="Redraw while dragging", default=False,
                                                 description="A Rope or Braid covering is drawn again as you drag the "
                                                             "shape or edit it, not only when you let go or leave Edit "
                                                             "Mode. Those redraws take no undo step of their own: for a "
                                                             "fast machine")
    global _COVER_CLS
    _COVER_CLS = hs.bun_braid.cover_settings_class()
    bpy.utils.register_class(_COVER_CLS)
    bpy.types.Object.hs_cover = PointerProperty(type=_COVER_CLS, name="Covering",
                                                description="How the hair lies on a bun shape (Bun Shape panel)")
    global _SCALP_CLS
    _SCALP_CLS = hs.scalp_braids.settings_class()
    bpy.utils.register_class(_SCALP_CLS)
    bpy.types.Object.hs_scalp = PointerProperty(type=_SCALP_CLS, name="Scalp braid",
                                                description="A scalp braid's settings (Scalp Braid panel)")
    ref_views.register()  # its panel comes second in the Hair tab (bl_order): after the project and its head
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Material.hs_hair = PointerProperty(type=HS_HairMaterial)
    for key, prop in _mm_props().items():
        setattr(bpy.types.Object, key, prop)
    global _draw_handle
    _draw_handle = bpy.types.SpaceView3D.draw_handler_add(_draw_bun_arrows, (), "WINDOW", "POST_VIEW")
    bpy.app.handlers.depsgraph_update_post.append(_bun_changed)
    if not bpy.app.timers.is_registered(_light_tick):
        bpy.app.timers.register(_light_tick, first_interval=0.5, persistent=True)
    bpy.app.handlers.depsgraph_update_post.append(_cover_changed)
    for h in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post, bpy.app.handlers.load_post):
        h.append(_cover_accept)
    if not bpy.app.timers.is_registered(_cover_tick):
        bpy.app.timers.register(_cover_tick, first_interval=0.5, persistent=True)
    _shape_tools(True)


def _separate_hairmesh():
    """The separate HairMesh add-on, when it is enabled too: its operators have the same names as ours."""
    return next((k for k in bpy.context.preferences.addons.keys() if k == "hairmesh" or k.endswith(".hairmesh")), None)


_tools_on = False


def _shape_tools(on):
    """Hair Shapes, the shape tools (curves over the head, walls, locks, crowns; HairMesh by Riel, a port of
    Stylized HairMesh Creator by catarackta, GPL-3.0-or-later): registered with the add-on unless the separate
    HairMesh is enabled, whose operators would clash with them."""
    global _tools_on
    from . import hairmesh
    if on:
        other = _separate_hairmesh()
        if other:
            print(f"Hair from Shapes: the separate HairMesh add-on ({other}) is enabled, so Hair Shapes stays off; "
                  "disable HairMesh and enable Hair from Shapes again to use it")
            return
        hairmesh.register()
        _tools_on = True
    elif _tools_on:
        hairmesh.unregister()
        _tools_on = False


def unregister():
    global _draw_handle
    if _draw_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, "WINDOW")
        _draw_handle = None
    if _bun_changed in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_bun_changed)
    _ARROWS.clear()
    if bpy.app.timers.is_registered(_light_tick):
        bpy.app.timers.unregister(_light_tick)
    if _cover_changed in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_cover_changed)
    for h in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post, bpy.app.handlers.load_post):
        if _cover_accept in h:
            h.remove(_cover_accept)
    if bpy.app.timers.is_registered(_cover_tick):
        bpy.app.timers.unregister(_cover_tick)
    _shape_tools(False)
    del bpy.types.Material.hs_hair
    for key in _mm_props():
        if hasattr(bpy.types.Object, key):
            delattr(bpy.types.Object, key)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    ref_views.unregister()
    check.unregister()
    studio.unregister()
    del bpy.types.Scene.hs_shapes, bpy.types.Scene.hs_surface, bpy.types.Scene.hs_material, bpy.types.Scene.hs_viewport
    del bpy.types.Scene.hs_light_preview, bpy.types.Scene.hs_grow_own_viewport, bpy.types.Scene.hs_grow_viewport
    del bpy.types.Scene.hs_cap, bpy.types.Scene.hs_bun_arrows, bpy.types.Scene.hs_light_edit, bpy.types.Scene.hs_cover_live
    del bpy.types.Object.hs_cover, bpy.types.Object.hs_scalp
    bpy.utils.unregister_class(_COVER_CLS)
    bpy.utils.unregister_class(_SCALP_CLS)
