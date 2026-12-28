# SPDX-License-Identifier: GPL-3.0-or-later
"""Grow Hair (1.2.147): one button that makes hair from a section of the project, whatever its kind.

- A drawn section (a Hair Shapes group): its meshes are built first when its curves or walls changed since the last
  build (or were never built), then strands grow on them, as Strands from Hair Shapes grows them.
- A lock section (tube locks, strips, cards, a bun shape, a braid): strands grow on its locks straight away, as
  Convert Section grows them. A bun with a Rope or Braid covering and a scalp braid grow from what is drawn on them,
  through their own Grow Hair (hair_shapes.cover_hair, Braided Bun's settings).

The settings are one set, in the redo panel. The few that the two old buttons set differently keep each kind's own
default ("By kind"): Children (Layers on drawn sections and on lock sections with meshes, Clumps on curve locks),
Smoothness (drawn 0, lock 2) and Clumping (drawn 0.7, lock 0.55), so a section grown here looks as it did from its
old button. Hair objects go into the project's Hair collection, and the meshes and strips the hair grew from are
drawn as wireframes so the hair shows in Solid view.

Convert Section (hair_shapes.convert) and Strands from Hair Shapes (hair_shapes.shape_strands) stay registered,
with their ids and their output; the panels show Grow Hair in their place (draw_grow)."""
import sys

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import hair_shapes as hs

addon = sys.modules[__package__]                                    # (the add-on's __init__, imported before this)

ALL = "__ALL__"
HAIR_TAG = "hs_hair_collection"                                     # on a project's Hair collection
AUTO_SMOOTH = {"drawn": 0, "lock": 2}                               # Strands from Hair Shapes / Convert Section
AUTO_CLUMPING = {"drawn": 0.7, "lock": 0.55}


# ---------------------------------------------------------------- the project's sections and its Hair collection

def is_hair_collection(coll):
    return coll is not None and bool(coll.get(HAIR_TAG))


def sections(shapes):
    """The sections under the shapes collection (a project's or HairShapes), in the Outliner's order: its child
    collections, never the project's Hair collection."""
    return [c for c in (shapes.children if shapes is not None else ()) if not is_hair_collection(c)]


def hair_collection(shapes, make=True):
    """The project's Hair collection: where Grow Hair and Gather into Project put the hair objects, a child of the
    project's collection, tagged. None without a project (the hair stays at the top of the scene, as before)."""
    if shapes is None or addon._project_root(shapes) is None:
        return None
    found = next((c for c in shapes.children if is_hair_collection(c)), None)
    if found is None and make:
        found = bpy.data.collections.new("Hair")
        found[HAIR_TAG] = True
        shapes.children.link(found)
    return found


def move_to(coll, obs):
    """Objects moved into coll (out of every other collection), each shown or hidden as it was."""
    for ob in obs:
        try:
            hidden = ob.hide_get()
        except RuntimeError:                                        # (not in this view layer)
            hidden = None
        if ob.name not in coll.objects:
            coll.objects.link(ob)
        for c in list(ob.users_collection):
            if c != coll:
                c.objects.unlink(ob)
        if hidden is not None and ob.hide_get() != hidden:
            ob.hide_set(hidden)


def covered(coll):
    """A lock section whose hair grows from what is drawn on its shape, not from the shape (a bun with a Rope or Braid
    covering, a scalp braid), or a live hanging braid (1.2.149: with the braid buttons' hair settings, as the Live
    Braid button grew it): (the shape, its hair now), its hair grown by their own Grow Hair (hair_shapes.cover_hair);
    else (None, [])."""
    bb, sb = getattr(hs, "bun_braid", None), getattr(hs, "scalp_braids", None)
    for o in coll.objects:
        if bb is not None and o.type == "CURVE" and bb.weave_modifier(o) is not None:
            return o, hs.grown_from(coll)
        if sb is not None and sb.is_scalp_braid(o):
            return o, sb.hair_of(o)
        if bb is not None and bb.bun_modifier(o) is not None and bb.settings(o).get("style", "SMOOTH") != "SMOOTH":
            return o, bb.hair_of(o)
    return None, []


def _remove_hair(obs):
    for ob in obs:
        data = ob.data
        bpy.data.objects.remove(ob)
        if data is not None and data.users == 0 and isinstance(data, bpy.types.Curves):
            bpy.data.hair_curves.remove(data)


# ---------------------------------------------------------------- drawn sections: their meshes, built when needed

def _tree(P, gid):
    """The group and every group inside it."""
    out, stack = [], [gid]
    while stack:
        g = stack.pop()
        out.append(g)
        stack.extend(c for c in P.items[g].children if c in P.items and P.items[c].type == "group")
    return out


def _mods():
    from .hairmesh.blender import meshes, session
    from .hairmesh.core import conversion, convert
    return meshes, session, conversion, convert


def build_plan(root, P, gid):
    """What Grow Hair must build for this drawn section before strands grow: (groups to build, why) with groups None
    when its meshes are up to date. The groups are the ones that have meshes now (a sub-group built apart keeps its
    own mesh), and the group itself when it has none; walls no mesh covers yet add their own group. A mesh is out of
    date when its walls changed since it was built; after a file is opened the add-on cannot tell, so it counts as
    changed once (a crown's mesh has no record of what it was built from, so it always does)."""
    meshes, _session, CONV, CV = _mods()
    tree = set(_tree(P, gid))
    walls = {s.id for s in CV.collect(P, gid, set(), ["surface"])}
    crowns = CV.collect(P, gid, set(), ["crown"])
    if not walls and not crowns:
        return None, "no walls"
    ms = [m for m in CONV.meshes(P) if m.parent in tree and not m.pending]
    ticked = list(dict.fromkeys(m.parent for m in ms)) or [gid]
    covered = set()
    for t in ticked:
        covered |= {s.id for s in CV.collect(P, t, set(ticked), ["surface"])}
    new = [P.items[w].parent for w in walls - covered if P.items[w].parent in tree]
    if not ms:
        return ticked, "never built"
    if new:
        return list(dict.fromkeys(ticked + new)), "new walls"
    meshes.tables(root, P)                                          # (the walls' grids current: what changed() compares)
    if any(meshes.changed(root, P, m) for m in ms):
        return ticked, "changed"
    return None, None


def mesh_objects(root, P, gid):
    """The converted mesh objects of a drawn section (its group and the groups inside it)."""
    tree = set(_tree(P, gid))
    return [o for o in bpy.data.objects if o.get("hairmesh_type") == "mesh" and o.get("hairmesh_root") == root.name
            and o.get("hairmesh_group_id") in tree and not o.get("hairmesh_pending")]


# ---------------------------------------------------------------- the operator

_ITEMS = []                                                         # (a dynamic enum's strings must outlive the callback)


def _choices(_self, context):
    """Grow Hair's sections: All, then every section of the project (or of HairShapes), each kind."""
    shapes = addon._shapes(context)
    items = [(ALL, "All sections", "Every section without hair gets it; drawn sections whose curves or walls "
                                   "changed are built again, and their hair follows")]
    if shapes is not None and addon._project_root(shapes) is None and any(o.type in ("CURVE", "MESH")
                                                                          for o in shapes.objects):
        items.append((shapes.name, f"{shapes.name} (its own locks)",
                      f"The locks directly in {shapes.name}, not in a section of their own"))
    for c in sections(shapes):
        if addon._drawn(c):
            items.append((c.name, f"{c.name} (drawn)", f"{c.name}: a Hair Shapes group. Its meshes are built first "
                                                       "if its curves or walls changed, then its hair grows (again)"))
        else:
            items.append((c.name, c.name, f"{c.name}: its locks grow hair (again, with these settings)"))
    _ITEMS[:] = items
    return _ITEMS


def _apply_look(self, _context):
    """A Look fills the settings for a kind of hair (the Layers children it was made with); Smoothness stays by kind."""
    look = addon.LOOKS.get(self.look)
    if not look:
        return
    for k, v in look.items():
        if k != "smoothness" and hasattr(self, k):
            setattr(self, k, v)
    self.style = "LAYERS"
    self.clumping_auto = False


class HS_OT_grow_hair(bpy.types.Operator):
    """Grow hair from a section of the project: a drawn section (Hair Shapes) has its meshes built first when its
    curves or walls changed, a lock section (tubes, strips, cards, a bun, a braid) grows straight away. One section:
    its hair is made again with these settings. All sections: every section without hair gets it. Tune it in the
    redo panel (bottom left) or in Hair Settings"""
    bl_idname = "hair_shapes.grow_hair"
    bl_label = "Grow Hair"
    bl_options = {"REGISTER", "UNDO"}
    section: EnumProperty(name="Section", items=_choices, default=0, options={"SKIP_SAVE"},
                          description="The section to grow hair from, or all of them")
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
    style: EnumProperty(name="Children", default="AUTO", items=(
        ("AUTO", "By kind", "Layers on drawn sections and on sections with mesh shapes, Clumps on curve locks only"),
        ("LAYERS", "Layers", "Copies of copies, each wandering on its own: big shapes break up like a groom"),
        ("CLUMPS", "Clumps", "Children spread round each guide and clumped to it: thin locks stay thin")))
    guides: IntProperty(name="Guides per lock", default=10, min=1, max=64,
                        description="Curve locks: guides round each lock's edge")
    smoothness_auto: BoolProperty(name="By kind", default=True,
                                  description="Smoothness as each kind had it: drawn sections 0 (their meshes are "
                                              "smooth already), lock sections 2 (a low-poly shape turns round)")
    smoothness: IntProperty(name="Smoothness", default=0, min=0, max=4,
                            description="Mesh shapes: smoothing levels before the guides")
    density: IntProperty(name="Density", default=1, min=0, max=4, description="Each level doubles the guides across a shape")
    even_roots: BoolProperty(name="Even roots", default=True,
                             description="Guides in between where two neighbouring guides lie much farther apart "
                                         "than the average two, so the hair is as thick there and no stripes of scalp "
                                         "show")
    points: IntProperty(name="Points", default=24, min=4, max=100,
                        description="Points along each strand: more for long or curving hair (40 on a lock to the chin)")
    volume: FloatProperty(name="Volume", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                          description="How deep the strands go into the hair's thickness: 0 all on the shape; 1 some "
                                      "of them down to the head. A shape drawn on the outside of the hair needs it")
    layer1: IntProperty(name="Copies (clumps)", default=7, min=1, max=100,
                        description="Layers: copies of every guide, each wandering on its own: the clumps")
    wander1: FloatProperty(name="Wander (clumps)", default=0.012, min=0.0, unit="LENGTH", precision=4)
    layer2: IntProperty(name="Copies (strands)", default=10, min=1, max=200,
                        description="Layers: copies of every clump copy: the strands. A render gets guides x clumps x "
                                    "strands; the viewport shows the Viewport share of them")
    wander2: FloatProperty(name="Wander (strands)", default=0.004, min=0.0, unit="LENGTH", precision=4)
    flyaways: FloatProperty(name="Flyaways", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                            description="Layers: share of strands that stray from each clump")
    flyaway_wander: FloatProperty(name="Flyaway wander", default=0.008, min=0.0, max=1.0, unit="LENGTH", precision=4)
    wave: FloatProperty(name="Wave length", default=0.07, min=0.001, unit="LENGTH", precision=3)
    root_fade: FloatProperty(name="Root fade", default=0.03, min=0.0, max=1.0, unit="LENGTH", precision=3,
                             description="Layers: the wander grows to full over this far from the root")
    root_share: FloatProperty(name="Root share", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                              description="Layers: the share of the wander at the root itself")
    children: IntProperty(name="Children per guide", default=60, min=0, max=400,
                          description="Clumps: children spread round each guide")
    spread: FloatProperty(name="Spread", default=0.0025, min=0.0, unit="LENGTH", precision=4,
                          description="Clumps: how far round its guide the children spread")
    clumping_auto: BoolProperty(name="By kind", default=True,
                                description="Clumping as each kind had it: drawn sections 0.7, lock sections 0.55")
    clumping: FloatProperty(name="Clumping", default=0.7, min=0.0, max=1.0,
                            description="How far strands pull together at the tip (Layers: into clumps Clump size "
                                        "across; Clumps: round each guide)")
    clump_size: FloatProperty(name="Clump size", default=0.006, min=0.0, unit="LENGTH", precision=4,
                              description="Layers: how wide the clumps are. 0: no clumps")
    clump_shape: FloatProperty(name="Clump shape", default=0.8, min=0.0, max=1.0,
                               description="Layers: where along the strands the clumps gather (0.8 the last 40%)")
    tip_spread: FloatProperty(name="Tip spread", default=0.0, min=0.0, unit="LENGTH", precision=4,
                              description="Layers: how far each clump's tips fan apart. 0: off")
    trim: FloatProperty(name="Trim", default=addon.TRIM, min=0.0, unit="LENGTH", precision=4, description=addon.TRIM_TIP)
    thin: FloatProperty(name="Thin tips", default=addon.THIN["amount"], min=0.0, max=1.0, subtype="FACTOR",
                        description=addon.THIN_TIP)
    thin_bias: FloatProperty(name="Thin bias", default=addon.THIN["bias"], min=1.0, max=10.0, description=addon.BIAS_TIP)
    clump_lengths: FloatProperty(name="Clump lengths", default=addon.THIN["clump_amount"], min=0.0, max=1.0,
                                 subtype="FACTOR", description=addon.CLUMP_LENGTHS_TIP + " (Layers with a Clump size)")
    frizz: FloatProperty(name="Frizz", default=0.0006, min=0.0, unit="LENGTH", precision=4,
                         description="A small random kink along every strand")
    noise: FloatProperty(name="Noise", default=0.0012, min=0.0, unit="LENGTH", precision=4,
                         description="A slow random drift along every strand")
    curl: FloatProperty(name="Curl", default=0.0, min=0.0, unit="LENGTH", precision=4)
    root_taper: FloatProperty(name="Root taper", default=0.0, min=0.0, max=1.0, unit="LENGTH", precision=4,
                              description="Soften a sharp hairline by thinning each strand over this distance from "
                                          "its root. 0 keeps the full radius")
    root_radius: FloatProperty(name="Root radius", default=0.1, min=0.0, max=1.0, subtype="FACTOR",
                               description="Root taper: each strand's width at its root, as a share of its full "
                                           "width. 0 starts it from nothing")
    root_variation: FloatProperty(name="Taper variation", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                                  description="Root taper: each strand's taper is shortened by a random share up to "
                                              "this, so the strands reach full width at different distances")
    root_stagger: FloatProperty(name="Root stagger", default=0.0, min=0.0, max=1.0, soft_max=0.03, unit="LENGTH",
                                precision=4,
                                description="Root taper: each strand stays at Root radius for a random distance up to "
                                            "this before its taper starts, so a ruler-sharp hairline breaks into a "
                                            "feathered edge. No root moves and no strand is added, cut or removed; "
                                            "on short strands at most a quarter of the strand. 0: off")
    strand_radius: FloatProperty(name="Strand radius", default=0.00006, min=0.0, unit="LENGTH", precision=5)
    taper: FloatProperty(name="Tip taper", default=0.1, min=0.0, max=1.0,
                         description="How early each strand thins towards its tip: 0.1 stays full almost to the end; "
                                     "0.5 thins evenly from the root; 0 never thins")
    fade: FloatProperty(name="Tip fade", default=addon.FADE, min=0.0, max=1.0, subtype="FACTOR",
                        description=addon.FADE_TIP)
    strays: BoolProperty(name="Add strays", default=True,
                         description="A sparse layer of loose hairs that leave the flow and end early")
    own_viewport: BoolProperty(**addon.OWN_VIEWPORT, options={"SKIP_SAVE"})
    viewport: FloatProperty(**addon.OWN_SHARE, options={"SKIP_SAVE"})

    def draw(self, context):
        draw_operator(self.layout, self, context)

    @classmethod
    def poll(cls, context):
        if addon._shapes(context) is None:
            cls.poll_message_set("No project yet: make one with + beside Project")
            return False
        return True

    # ---- the settings for one kind

    def _kind(self, coll):
        return "drawn" if addon._drawn(coll) else "lock"

    def _style(self, kind, coll):
        if self.style != "AUTO":
            return self.style
        if kind == "drawn" or any(o.type == "MESH" for o in coll.all_objects):
            return "LAYERS"
        return "CLUMPS"

    def _clumping(self, kind):
        return AUTO_CLUMPING[kind] if self.clumping_auto else self.clumping

    def _smoothness(self, kind):
        return AUTO_SMOOTH[kind] if self.smoothness_auto else self.smoothness

    def _layers(self):
        return {"layer1": self.layer1, "wander1": self.wander1, "layer2": self.layer2, "wander2": self.wander2,
                "wave": self.wave, "root_fade": self.root_fade, "root_share": self.root_share,
                "flyaways": self.flyaways, "flyaway_wander": self.flyaway_wander}

    def _clumps(self, factor):
        if self.clump_size <= 0 or factor <= 0:
            return None
        out = {"size": self.clump_size, "factor": factor, "shape": self.clump_shape}
        if self.tip_spread > 0:
            out["tip_spread"] = self.tip_spread
        return out

    def _args(self, kind, coll):
        """hair()'s settings for a section of this kind"""
        layers = self._layers() if self._style(kind, coll) == "LAYERS" else None
        factor = self._clumping(kind)
        clumps = self._clumps(factor) if layers else None
        return dict(layers=layers, clumps=clumps, guides=self.guides, points=self.points,
                    smoothness=self._smoothness(kind), density=self.density, even_roots=self.even_roots,
                    volume=self.volume, children=self.children, spread=self.spread, clump=factor, trim=self.trim,
                    frizz=self.frizz, noise=self.noise, curl=self.curl, strand_radius=self.strand_radius,
                    taper=self.taper, fade=self.fade, root_taper=self.root_taper, root_radius=self.root_radius,
                    root_variation=self.root_variation, root_stagger=self.root_stagger,
                    thin=addon._thin(self.thin, self.thin_bias, self.clump_lengths if clumps else 0.0))

    def _strays_share(self):
        """strays()'s viewport share with Own Viewport Share on; off, strays keep the share they always had (0.1)"""
        return {"viewport": self.viewport} if self.own_viewport else {}

    # ---- growing

    def execute(self, context):
        shapes = addon._shapes(context)
        if shapes is None:
            self.report({"ERROR"}, "No project yet: make one with + beside Project")
            return {"CANCELLED"}
        one = self.section != ALL
        if one:
            coll = bpy.data.collections.get(self.section)
            if coll is None:
                self.report({"ERROR"}, f"No section {self.section}")
                return {"CANCELLED"}
            todo = [coll]
        else:
            todo = sections(shapes)
            if not todo:
                self.report({"ERROR"}, "No sections yet: draw a group with the Hair Shapes tool, or add a braid or "
                                       "a bun")
                return {"CANCELLED"}
        grown, built, kept, empty, made = [], [], [], [], []
        for coll in todo:
            try:
                if addon._drawn(coll):
                    r = self._drawn(context, shapes, coll, one)
                else:
                    r = self._lock(context, coll, one)
            except RuntimeError as e:
                self.report({"ERROR"}, f"{coll.name}: {e}")
                return {"CANCELLED"}
            if r is None:
                empty.append(coll.name)
                continue
            obs, made_meshes = r
            built += made_meshes
            made += obs
            (grown if obs else kept).append(coll.name)
            hc = hair_collection(shapes)
            if hc is not None and obs:
                move_to(hc, obs)
        if not grown and not built:
            if empty:
                self.report({"ERROR"}, f"Nothing to grow from in {', '.join(empty)}: a drawn section needs curves "
                                       "and walls (F), a lock section shapes")
            else:
                self.report({"INFO"}, f"Every section has hair already ({', '.join(kept)}): pick one to grow it again "
                                      "with these settings")
            return {"CANCELLED"} if empty else {"FINISHED"}
        first = next((bpy.data.objects.get(f"Hair {n}") for n in grown if bpy.data.objects.get(f"Hair {n}")), None)
        if first is not None:
            context.view_layer.objects.active = first
        msg = f"Hair grown on {', '.join(grown)}" if grown else "No new hair"
        if built:
            msg += f"; meshes built for {', '.join(built)}"
        if kept:
            msg += f"; kept the hair of {', '.join(kept)} (pick one to grow it again)"
        if empty:
            msg += f"; nothing to grow from in {', '.join(empty)}"
        hints = taper_hints(made) if self.root_taper > 0 else []
        if hints:                                                   # (1.2.172) said, never changed for you
            self.report({"WARNING"}, msg + ". " + hints[0] + (f" ({len(hints) - 1} more sections alike)"
                                                               if len(hints) > 1 else ""))
        else:
            self.report({"INFO"}, msg + ". Tune it in the redo panel or Hair Settings")
        return {"FINISHED"}

    def _lock(self, context, coll, one):
        """Convert Section's work on a lock section: (hair objects made, []), or None when it has no shapes."""
        if addon._project_root(coll) is not None:
            raise RuntimeError("a whole Hair Shapes project: pick one of its sections")
        if not coll.all_objects:
            return None
        shape, had = covered(coll)
        if shape is not None:                                       # (its own Grow Hair, with Braided Bun's settings)
            if had and not one:
                return [], []
            _remove_hair(had)
            try:
                r = bpy.ops.hair_shapes.cover_hair(section=coll.name, own_viewport=self.own_viewport,
                                                   viewport=self.viewport)
            except RuntimeError:                                    # (nothing drawn on it yet: said as an error)
                return None
            ob = bpy.data.objects.get(f"Hair {coll.name}")
            if r != {"FINISHED"} or ob is None:
                return None
            return [ob], []
        old = hs.grown_from(coll)
        if old and not one:
            return [], []
        had, own = hs.kept_materials(old)                           # (1.2.158) grown again: the same material
        _remove_hair(old)
        sc, surf, mat = context.scene, addon._surface(context), had or context.scene.hs_material
        hs.preview(coll.name, on=False)
        ob = hs.hair(f"Hair {coll.name}", coll.name, material=mat, parent=surf, cap=sc.hs_cap,
                     viewport=addon._grow_share(context, self), light=sc.hs_light_preview, **self._args("lock", coll))
        out = [ob]
        if self.strays:                                             # they curl like the section, or a little
            out.append(hs.strays(f"Strays {coll.name}", coll.name, material=mat, parent=surf, cap=sc.hs_cap,
                                 curl=max(self.curl, 0.0015), **self._strays_share()))
            if own is not None:
                hs.set_own_material(out[-1], own)
        coll.hide_render = True
        _wire(o for o in coll.all_objects if o.type == "MESH")
        return out, []

    def _drawn(self, context, shapes, coll, one):
        """Strands from Hair Shapes' work on a drawn section, after Build Meshes when its walls changed: (hair objects
        made, [the section's name] when its meshes were built), or None when it has no walls."""
        from . import shape_tools
        meshes, session, CONV, _CV = _mods()
        root = addon._project_root(shapes)
        if root is None or not addon._tools_on:
            raise RuntimeError("a Hair Shapes group, and its project's tools are not on here")
        P = session.get_project(root)
        gid = coll["hairmesh_id"]
        if gid not in P.items or P.items[gid].type != "group":
            raise RuntimeError("no such group in the project")
        made = []
        with context.temp_override(active_object=root, object=root):
            groups, why = build_plan(root, P, gid)
            if why == "no walls":
                return None
            if groups is not None:
                if P.conv:
                    raise RuntimeError("a Build Meshes preview (orange) is waiting: Confirm or Cancel it first "
                                       "(D > Build Meshes), then Grow Hair")
                shape_tools.convert(groups)
                made.append(coll.name)
                P = session.get_project(root)
            obs = mesh_objects(root, P, gid)
            names = list(dict.fromkeys(o.get("hairmesh_group") or "Hair" for o in obs))
            if not names:
                return None
            have = [n for n in names if (o := bpy.data.objects.get(f"Hair {n}")) is not None and o.get("hs_section")]
            kept = {}
            if one:
                for n in names:
                    kept[n] = addon._group_materials(n)             # (1.2.158) grown again: the same materials
                    addon._drop_strands(n)
            elif len(have) == len(names):
                return [], made
            args = self._args("drawn", coll)
            got = shape_tools.strands(groups=names, material=context.scene.hs_material, parent=addon._surface(context),
                                      cap=context.scene.hs_cap, viewport=addon._grow_share(context, self),
                                      light=context.scene.hs_light_preview,
                                      strays=self.strays and (self._strays_share() or True), **args)
            for n, k in kept.items():
                hs.give_materials(addon._group_hair(n), *k)
        out = [o for n, o in got.items() if one or n not in have]
        out += [s for n in names if (s := bpy.data.objects.get(f"Strays {n}")) is not None and (one or n not in have)]
        _wire(obs)
        return out, made


def taper_hints(obs):
    """(1.2.172) For hair just grown with a Root taper: a line for each object whose taper has no point inside it on
    most strands (hair_shapes.root_taper_points), saying which Points or Root taper would give it about three. It
    reads the strands as the viewport evaluates them; nothing is changed."""
    out = []
    for ob in obs:
        if ob is None or ob.type != "CURVES" or ob.modifiers.get("Root Taper") is None:
            continue
        info = hs.root_taper_points(ob)
        if info and info["hint"]:
            out.append(info["hint"])
    return out


def _wire(obs):
    """The shapes hair grew from, drawn as wireframes: in Solid view a mesh drawn whole hides the strands inside it
    (Viewport share 0.1). Display As in the object's Viewport Display puts one back."""
    for o in obs:
        if o.display_type in ("TEXTURED", "SOLID"):
            o.display_type = "WIRE"


def draw_operator(op_lay, op, context):
    """Grow Hair's redo panel: the section, the Look, then the settings by what they shape."""
    lay = op_lay
    lay.prop(op, "section")
    lay.prop(op, "look")
    lay.prop(op, "style")
    col = lay.column(align=True)
    col.label(text="Guides")
    col.prop(op, "guides")
    row = col.row(align=True)
    sub = row.row(align=True)
    sub.enabled = not op.smoothness_auto
    sub.prop(op, "smoothness")
    row.prop(op, "smoothness_auto", toggle=True)
    col.prop(op, "density")
    col.prop(op, "even_roots")
    col.prop(op, "points")
    col.prop(op, "volume")
    col = lay.column(align=True)
    col.label(text="Children: Layers")
    for k in ("layer1", "wander1", "layer2", "wander2", "flyaways", "flyaway_wander", "wave", "root_fade", "root_share"):
        col.prop(op, k)
    col = lay.column(align=True)
    col.label(text="Children: Clumps")
    col.prop(op, "children")
    col.prop(op, "spread")
    col = lay.column(align=True)
    col.label(text="Clumps")
    row = col.row(align=True)
    sub = row.row(align=True)
    sub.enabled = not op.clumping_auto
    sub.prop(op, "clumping")
    row.prop(op, "clumping_auto", toggle=True)
    for k in ("clump_size", "clump_shape", "tip_spread"):
        col.prop(op, k)
    col = lay.column(align=True)
    col.label(text="Ends and strands")
    for k in ("trim", "thin", "thin_bias", "clump_lengths", "fade", "frizz", "noise", "curl", "root_taper",
              "strand_radius", "taper"):
        col.prop(op, k)
        if k == "root_taper" and op.root_taper > 0:                 # (1.2.172) its own settings, while it is on
            sub = col.column(align=True)
            for r in ("root_radius", "root_variation", "root_stagger"):
                sub.prop(op, r)
    lay.prop(op, "strays")
    _share_row(lay, op, "own_viewport", "viewport")


def _share_row(lay, data, on, share):
    """Own Viewport Share and its value, greyed out while it is off (the redo panel's and 4 Grow Hair's)"""
    row = lay.row(align=True)
    row.prop(data, on)
    sub = row.row(align=True)
    sub.enabled = getattr(data, on)
    sub.prop(data, share, slider=True)


def panel_share(context, op):
    """(1.2.182) Hands 4 Grow Hair's Own Viewport Share to a Grow Hair button, so the hair has it from its first
    evaluation, not only once the redo panel sets it. Returns the button's settings."""
    op.own_viewport, op.viewport = context.scene.hs_grow_own_viewport, context.scene.hs_grow_viewport
    return op


def draw_grow(context, lay):
    """Grow Hair's rows in a panel (the Hair tab's 4 Grow Hair; any panel can call it)."""
    box = lay.column()
    shapes = addon._shapes(context)
    row = box.row()
    row.enabled = shapes is not None
    panel_share(context, row.operator_menu_enum("hair_shapes.grow_hair", "section", text="Grow Hair",
                                                icon="OUTLINER_OB_CURVES"))
    _share_row(box, context.scene, "hs_grow_own_viewport", "hs_grow_viewport")
    if shapes is None:
        box.label(text="Make a project first (+ beside Project)", icon="INFO")
    else:
        box.label(text="Drawn sections build their meshes first if changed", icon="INFO")
        box.label(text="Settings: the redo panel (bottom left)", icon="INFO")


CLASSES = (HS_OT_grow_hair,)
