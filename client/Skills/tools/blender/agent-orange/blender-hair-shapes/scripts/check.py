# SPDX-License-Identifier: GPL-3.0-or-later
"""The Check panel (1.2.140): buttons on checks the Python API already has, their results in a pop-up.

  Hair Inside Head?  hs.report(): strands that go into the head, roots off the hair cap, strands that run backwards
  Bare Scalp         hs.coverage(): the share of the hair cap no hair covers, the bare patches, shown in red on the cap
                     until Clear Bare Scalp; measure_only=True (1.2.161) writes and shows nothing (name=None)
  Check Through Head the Hair Shapes curves and walls that run through the head (hairmesh.through_head, unchanged)
  Count Strands      hs.strand_counts() (hair_shapes.strand_counts, unchanged; its table now also in a pop-up)
  Game Budget        hs.game_budget() (hair_shapes.game_budget, unchanged)
  Give Strays Their Hair's Material  shown when hair has a material and its strays have none (hs.strays_bare, 1.2.158)

The hair checked is the selected hair, else every hair object in the scene, or with This project only (1.2.161,
the scene's hs_check_project) the hair of the project picked in 1 Setup. report() and coverage() read the
hair as the viewport shows it: the Viewport share of 1 Setup (renders get all of it). Each button's
numbers are kept in LAST, so a script (and tests/check.py) can read what the pop-up showed."""
import sys

import bpy
from bpy.props import BoolProperty

from . import hair_shapes as hs

LAST = {}                   # "inside": report()'s dict, "bare": coverage()'s, "counts": strand_counts()'s;
                            # "scope": what the last check read ("selected", "project" or "scene")
SCOPE = "hs_check_project"  # on the scene (1.2.161): with no hair selected, check only the picked project's hair
BARE = "hs_bare"            # the colour attribute coverage() writes on the cap (red: bare)
BARE_KEY = "hs_bare_shown"  # on the scene, while the bare scalp shows: what Clear Bare Scalp puts back
SHARE_TIP = ("Reads the hair as the viewport shows it, at the Viewport share of 1 Setup (renders get all of "
             "it), so a full head stays quick")


def project_hair(scene):
    """The hair of the project picked in 1 Setup (scene.hs_shapes), hidden or shown: the curves objects in its
    collection (its Hair collection, its sections) and those elsewhere in the scene that grow from it (their Shapes
    is one of its sections, or a strands section of one of its drawn groups; a bake by its source: Gather into
    Project's rule). ValueError when no project is picked."""
    from . import gather
    shapes = scene.hs_shapes
    if shapes is None:
        raise ValueError("No project picked (1 Setup > Project): pick one, or untick This project only")
    root = sys.modules[__package__]._project_root(shapes)           # (None: the HairShapes collection, no project)
    tree = gather._tree(shapes)

    def ours(ob):
        if any(c in tree for c in ob.users_collection):
            return True
        if root is not None:
            return gather._of_project(ob, tree, root)
        return any(c in tree for c in hs._shape_collections(gather._source(ob)))
    return [o for o in scene.objects if o.type == "CURVES" and ours(o)]


def scope(context, project=None):
    """What the checks read: "selected" (hair is selected), "project" (This project only) or "scene"."""
    if any(o.type == "CURVES" for o in context.selected_objects):
        return "selected"
    on = getattr(context.scene, SCOPE, False) if project is None else project
    return "project" if on else "scene"


def hair_to_check(context, project=None):
    """The selected hair objects; else, with This project only (project=None reads the scene's setting), the picked
    project's hair (project_hair()); else every hair object (curves) in the scene."""
    sel = [o for o in context.selected_objects if o.type == "CURVES"]
    if sel:
        return sel
    if scope(context, project) == "project":
        return project_hair(context.scene)
    return [o for o in context.scene.objects if o.type == "CURVES"]


def outside_hair(context, checked):
    """With This project only: the hair Gather into Project would bring into the project that was not checked (it
    grows from a HairShapes collection outside it), so the pop-up can say so."""
    from . import gather
    found = gather.outside(context)
    return [o.name for o in (found[2] if found else []) if o not in checked]


def _shapes(context):
    return context.scene.hs_shapes or bpy.data.collections.get(hs.SHAPES)


def inside(context):
    """hs.report() on the hair to check, against the Head and the Hair cap of the Project panel."""
    head = context.scene.hs_surface
    if head is None:
        raise ValueError("Set the Head first (1 Setup in the Hair tab): the check looks for hair inside it")
    hair = hair_to_check(context)
    if not hair:
        raise ValueError("This project has no hair: Grow Hair first, or select hair objects"
                         if scope(context) == "project" else "No hair to check: Grow Hair first, or select hair objects")
    shapes = _shapes(context)
    return hs.report(hair, surface=head, shapes=shapes if shapes is not None else hs.SHAPES,
                     cap=context.scene.hs_cap)


def bare_targets(context):
    """(the scalp, what covers it): the Hair cap (else the Head), and the hair to check, else the sections of the
    project (the blockout: tubes, strips and drawn meshes)."""
    sc = context.scene
    scalp = sc.hs_cap or sc.hs_surface
    if scalp is None:
        raise ValueError("Set the Hair cap or the Head first (1 Setup in the Hair tab): the bare scalp is measured on it")
    hair = hair_to_check(context) or ([_shapes(context)] if _shapes(context) is not None else [])
    if not hair:
        raise ValueError("Nothing covers the scalp yet: draw or add sections, or Grow Hair")
    return scalp, hair


def bare(context, write=True):
    """hs.coverage() on bare_targets(); write=False measures only (name=None): nothing is written on the cap."""
    scalp, hair = bare_targets(context)
    return hs.coverage(scalp, hair=hair, name=BARE if write else None)


def _views(context):
    screen = context.screen
    return [a.spaces.active for a in (screen.areas if screen is not None else []) if a.type == "VIEW_3D"]


def show_bare(context, scalp):
    """Shows the attribute coverage() wrote: the scalp shown, the 3D views of this screen in Solid coloured by
    Attribute. What it changed is kept on the scene for clear_bare()."""
    sc = context.scene
    if BARE_KEY not in sc:
        views = _views(context)
        sc[BARE_KEY] = {"scalp": scalp.name, "hidden": scalp.hide_get(), "disabled": scalp.hide_viewport,
                        "color": views[0].shading.color_type if views else "MATERIAL"}
    scalp.hide_viewport = False
    try:
        scalp.hide_set(False)
    except RuntimeError:
        pass                                                        # (not in this view layer)
    for sp in _views(context):
        if sp.shading.type == "SOLID":
            sp.shading.color_type = "VERTEX"                         # (Solid > Color > Attribute: the active colour attribute)


def clear_bare(context):
    """Takes the red off: the attribute goes, the views' colouring and the scalp's visibility come back. True when
    there was something to clear."""
    sc = context.scene
    kept = sc.get(BARE_KEY)
    done = False
    names = {kept["scalp"]} if kept else set()
    names |= {o.name for o in (sc.hs_cap, sc.hs_surface) if o is not None}
    for name in names:
        ob = bpy.data.objects.get(name)
        attr = ob.data.color_attributes.get(BARE) if ob is not None and ob.type == "MESH" else None
        if attr is not None:
            ob.data.color_attributes.remove(attr)
            done = True
    if kept:
        for sp in _views(context):
            if sp.shading.color_type == "VERTEX":
                sp.shading.color_type = kept["color"]
        ob = bpy.data.objects.get(kept["scalp"])
        if ob is not None:
            ob.hide_viewport = kept["disabled"]
            try:
                ob.hide_set(kept["hidden"])
            except RuntimeError:
                pass
        del sc[BARE_KEY]
        done = True
    return done


# ---------------------------------------------------------------- what the pop-ups say

def _names(names, most=3):
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def inside_lines(result, outside=()):
    """[(text, icon)] for report()'s dict. The first line is green only when strands were read in every object and
    none goes into the head, none is off the cap and none runs backwards. outside: names of hair left out (This
    project only). An object whose direction could not be measured (report()'s `backwards` None, 1.2.175) is named
    as untested, never counted as running the right way."""
    lines, total_in, total_off, total_back, read, empty, unread = [], 0, 0, 0, 0, [], []
    untested = []
    for name, info in result.items():
        if info.get("strands") is None:
            unread.append(name)
            continue
        if not info["strands"]:
            empty.append(name)
            continue
        read += info["strands"]
        bits = [f"{info['strands']:,} strands, {info['checked']:,} checked"]
        if "inside" in info:
            total_in += info["inside"]
            bits.append(f"{info['inside']} inside" + (f" (up to {info['inside_deepest_mm']} mm)" if info["inside"] else ""))
        if "off_cap" in info:
            total_off += info["off_cap"]
            bits.append(f"{info['off_cap']} roots off the cap")
        if info.get("backwards"):
            total_back += info["backwards"]
            bits.append(f"{info['backwards']} backwards")
        if "backwards" in info and info["backwards"] is None:
            untested.append(name)
            bits.append("direction untested")
        elif info.get("direction_unjudged"):
            bits.append(f"direction measured on {info.get('direction_checked', 0):,}")
        bad = info.get("inside") or info.get("off_cap") or info.get("backwards")
        lines.append((f"{name}: " + ", ".join(bits), "ERROR" if bad else "CHECKMARK"))
    missed = len(empty) + len(unread)
    if not read:
        head = (f"Nothing checked: no strands read in {len(result)} hair object{'s' if len(result) != 1 else ''}",
                "ERROR")
    elif total_in:
        head = (f"{total_in} strands go into the head: Rest On Body or Keep Out Of Head, then check again", "ERROR")
    elif missed:
        head = (f"No hair inside the head in the strands read, but {missed} of {len(result)} hair objects gave none",
                "ERROR")
    elif total_off or total_back:
        head = ("No hair inside the head, but some roots are off the cap or strands run backwards", "ERROR")
    else:
        head = ("No hair inside the head", "CHECKMARK")
    top = [head]
    if total_off:
        top.append((f"{total_off} roots are more than 1 mm off the hair cap", "ERROR"))
    if total_back:
        top.append((f"{total_back} strands run backwards (the tip further back along its own lock than the root)", "ERROR"))
    if empty:
        top.append((f"No strands in {len(empty)}: {_names(empty)}", "ERROR"))
    if unread:
        top.append((f"Not read (excluded from the view layer) {len(unread)}: {_names(unread)}", "ERROR"))
    if untested:
        top.append((f"Direction untested in {len(untested)} (baby hair, or no lock of the section lies along the "
                    f"strands): {_names(untested)}", "INFO"))
    if outside:
        top.append((f"Not checked, outside this project: {_names(list(outside))} (1 Setup > Gather into Project)",
                    "INFO"))
    return top + lines


def bare_lines(result, shown=True, outside=()):
    """[(text, icon)] for coverage()'s dict; shown=False: measured only, nothing on the cap."""
    lines = [(f"Bare: {result['bare'] * 100:.1f}% of the scalp" + (" (red on it)" if shown else ""), "INFO")]
    for cm2, _centre, where in result["patches"][:8]:
        lines.append((f"{cm2:.1f} cm2 at {where}", "ERROR"))
    if len(result["patches"]) > 8:
        lines.append((f"... and {len(result['patches']) - 8} more patches (see the console)", "INFO"))
    if not result["patches"]:
        lines.append(("No bare patch over 1 cm2", "CHECKMARK"))
    if result.get("unread"):
        lines.append(("Not read (excluded from the view layer): " + ", ".join(result["unread"]), "ERROR"))
    if outside:
        lines.append((f"Not counted, outside this project: {_names(list(outside))}", "INFO"))
    lines.append(("Clear Bare Scalp takes the red off" if shown else "Measured only: nothing written or shown", "INFO"))
    return lines


def count_lines(result):
    lines = [(f"{result['strands']:,} strands render, viewports show {result['shown']:,}", "INFO")]
    for name, info in sorted(result["objects"].items(), key=lambda kv: -(kv[1]["strands"] or 0)):
        n = info["strands"]
        lines.append((f"{name}: {n:,}" if n is not None else f"{name}: not counted ({info.get('why', '')})",
                      "DOT" if n is not None else "ERROR"))
    return lines


def popup(context, title, lines, icon="VIEWZOOM"):
    """The results in a pop-up under the mouse (nothing in background mode, where a pop-up crashes Blender)."""
    if bpy.app.background or context.window is None:
        return

    def draw(menu, _context):
        col = menu.layout.column(align=True)
        for text, ic in lines:
            col.label(text=text, icon=ic)
    context.window_manager.popup_menu(draw, title=title, icon=icon)


class HS_OT_check_inside(bpy.types.Operator):
    """Check whether hair goes into the head: strands that dip under the skin, roots more than 1 mm off the hair
    cap, strands that run backwards. The selected hair, else all of it, or with This project only the project's
    (hs.report)"""
    bl_idname = "hair_shapes.check_inside"
    bl_label = "Hair Inside Head?"

    @classmethod
    def description(cls, _context, _props):
        return cls.__doc__.replace("\n    ", " ") + ". " + SHARE_TIP

    def execute(self, context):
        try:
            result = inside(context)
        except ValueError as e:
            self.report({"WARNING"}, str(e))
            return {"CANCELLED"}
        LAST["inside"], LAST["scope"] = result, scope(context)
        lines = inside_lines(result, _outside(context))
        popup(context, "Hair Inside Head?", lines)
        self.report({"WARNING"} if lines[0][1] == "ERROR" else {"INFO"}, lines[0][0])
        return {"FINISHED"}


def _outside(context):
    """The names of the hair left out by This project only that Gather into Project would bring in."""
    if scope(context) != "project":
        return []
    try:
        return outside_hair(context, set(hair_to_check(context)))
    except ValueError:
        return []


class HS_OT_check_bare(bpy.types.Operator):
    """Measure how much of the scalp no hair covers, and show it in red on the hair cap (Clear Bare Scalp takes it
    off). The selected hair, else all of it, or with This project only the project's; before any hair, the sections
    (hs.coverage)"""
    bl_idname = "hair_shapes.check_bare"
    bl_label = "Bare Scalp"
    bl_options = {"REGISTER", "UNDO"}

    measure_only: BoolProperty(name="Measure only", default=False,
                               description="Measure without writing the red on the hair cap or changing how the cap "
                                           "and the views show (hs.coverage with name=None)")

    @classmethod
    def description(cls, _context, _props):
        return cls.__doc__.replace("\n    ", " ") + ". " + SHARE_TIP

    def execute(self, context):
        try:
            scalp, _hair = bare_targets(context)
            result = bare(context, write=not self.measure_only)
        except ValueError as e:
            self.report({"WARNING"}, str(e))
            return {"CANCELLED"}
        LAST["bare"], LAST["scope"] = result, scope(context)
        if not self.measure_only:
            show_bare(context, scalp)
        popup(context, "Bare Scalp", bare_lines(result, not self.measure_only, _outside(context)))
        self.report({"INFO"}, f"Bare: {result['bare'] * 100:.1f}% of the scalp, {len(result['patches'])} patches "
                              "over 1 cm2" + (" (measured only)" if self.measure_only else " (red on the hair cap)"))
        return {"FINISHED"}


class HS_OT_clear_bare(bpy.types.Operator):
    """Take the red of Bare Scalp off the hair cap, and put the views' colouring and the cap's visibility back"""
    bl_idname = "hair_shapes.clear_bare"
    bl_label = "Clear Bare Scalp"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if not clear_bare(context):
            self.report({"INFO"}, "No bare scalp shown")
        return {"FINISHED"}


class HS_OT_strays_material(bpy.types.Operator):
    """Strays with no material render as bright white-grey specks over the hair: each gets its hair's material"""
    bl_idname = "hair_shapes.strays_material"
    bl_label = "Give Strays Their Hair's Material"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        done = []
        for h, s in hs.strays_bare():
            hs.use_material(s, hs.hair_material_of(h))
            done.append(s.name)
        self.report({"INFO"}, f"Material from their hair on {', '.join(done)}" if done else "Every strays object has a "
                              "material")
        return {"FINISHED"}


class HS_PT_check(bpy.types.Panel):
    """Checks on the hair: inside the head, bare scalp, through the head, how many strands, a game's budget."""
    bl_label = "6 Check"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 50                                                   # (stage 6 of the Hair tab: 1.2.146)

    @classmethod
    def poll(cls, context):
        from . import studio
        return studio.panels_here(context)

    def draw(self, context):
        lay = self.layout
        coll = _shapes(context)
        if not any(o.type == "CURVES" for o in context.scene.objects) and not (coll is not None and coll.children):
            lay.label(text="Nothing to check yet: draw sections, grow hair", icon="INFO")
            return
        bare = hs.strays_bare(o for o in context.scene.objects if o.type == "CURVES")
        if bare:                                                    # (1.2.158) they render white-grey over the hair
            box = lay.box().column(align=True)
            box.label(text=f"{len(bare)} strays with no material", icon="ERROR")
            box.label(text="They render white over the hair")
            box.operator(HS_OT_strays_material.bl_idname, icon="MATERIAL")
        col = lay.column(align=True)
        col.operator(HS_OT_check_inside.bl_idname, icon="VIEWZOOM")
        row = col.row(align=True)
        row.operator(HS_OT_check_bare.bl_idname, icon="GROUP_VCOL")
        if BARE_KEY in context.scene:
            row.operator(HS_OT_clear_bare.bl_idname, text="", icon="X")
        if hasattr(bpy.types, "HAIRMESH_OT_through_head"):
            col.operator("hairmesh.through_head", icon="MOD_MASK")
        n = sum(o.type == "CURVES" for o in context.selected_objects)
        sc = context.scene
        if n:
            col.label(text=f"Checks the selected hair ({n})", icon="INFO")
        elif getattr(sc, SCOPE, False):
            try:
                col.label(text=f"Checks this project's hair ({len(project_hair(sc))})", icon="INFO")
            except ValueError:
                col.label(text="No project picked (1 Setup)", icon="ERROR")
        else:
            col.label(text="Checks all the hair (none selected)", icon="INFO")
        if sc.hs_shapes is not None or getattr(sc, SCOPE, False):
            col.prop(sc, SCOPE)
        col = lay.column(align=True)
        col.operator("hair_shapes.strand_counts", icon="LINENUMBERS_ON")
        col.operator("hair_shapes.game_budget", icon="SORTSIZE")
        if not n:
            col.label(text="These two: select hair first", icon="INFO")


CLASSES = (HS_OT_check_inside, HS_OT_check_bare, HS_OT_clear_bare, HS_OT_strays_material, HS_PT_check)


def register():
    setattr(bpy.types.Scene, SCOPE, BoolProperty(
        name="This project only", default=False,
        description="With no hair selected, Hair Inside Head? and Bare Scalp check only the hair of the project picked "
                    "in 1 Setup (in its collection or growing from its sections), shown or hidden, not every hair "
                    "object in the scene"))
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    delattr(bpy.types.Scene, SCOPE)
