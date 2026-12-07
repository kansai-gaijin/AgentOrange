"""Hair from Shapes (GPL-3.0-or-later), as a Blender add-on: the same library agents call (hair_shapes.py), as buttons in
the 3D view's sidebar (N), Hair tab, for a person to finish the hair by hand.

  Hair cap   + (Make Hair Cap): the scalp inside a hairline found from the ears, in the hair's colour; the hair roots on it
  Hair Shapes  draw locks on the head (curves, walls, crowns: HairMesh by Riel, a port of Stylized HairMesh
             Creator by catarackta), then strands on every converted group
  Shapes     tubes on or off, stack the sections (the collection's children, the first nearest the scalp)
  Convert    the active section collection to live hair, with its settings in the redo panel;
             Cards to Hair: imported hair cards, a section and hair each (a re-import keeps the hair)
  Bake       guides (comb them, the children stay live), strands (everything real), unbake
  Use        follow the head (cut-scenes in Blender), export a groom (.abc) for a game engine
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
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import hair_shapes as hs


def _shapes(context):
    return context.scene.hs_shapes or bpy.data.collections.get(hs.SHAPES)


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


def _root_colour(mat):
    """The hair's colour at the root, linear RGB, from its material: Principled Hair coloured directly (its Color, or
    the first stop of a gradient), Principled BSDF (Base Color) or Hair BSDF. None when it has none of them."""
    if mat is None or mat.node_tree is None:
        return None
    for kind, name in (("ShaderNodeBsdfHairPrincipled", "Color"), ("ShaderNodeBsdfPrincipled", "Base Color"),
                       ("ShaderNodeBsdfHair", "Color")):
        for n in mat.node_tree.nodes:
            if n.bl_idname != kind or name not in n.inputs or getattr(n, "parametrization", "COLOR") != "COLOR":
                continue
            sock = n.inputs[name]
            if not sock.is_linked:
                return tuple(sock.default_value[:3])
            src = sock.links[0].from_node
            if src.bl_idname == "ShaderNodeValToRGB":
                return tuple(src.color_ramp.elements[0].color[:3])
    return None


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
        for c in [coll, *coll.children_recursive]:
            hs.preview(c.name, on=self.on)
        _shapes_visible(context, coll, True)  # either way the person wants to see the shapes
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
        _shapes_visible(context, coll, False)
        return {"FINISHED"}


class HS_OT_stack(bpy.types.Operator):
    """Layer the sections like shingles: each child collection of the shapes collection is lifted over the
    ones listed before it (the first is nearest the scalp). Deep crossings are listed in the info log"""
    bl_idname = "hair_shapes.stack"
    bl_label = "Stack Sections"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        coll = _shapes(context)
        surf = _surface(context)
        if coll is None or surf is None:
            self.report({"ERROR"}, "Set the shapes collection and the head (surface) first")
            return {"CANCELLED"}
        order = [c.name for c in coll.children]
        res = hs.stack(order, surf)
        self.report({"INFO"}, "; ".join(f"{k}: {v[0]} points, up to {v[1] * 1000:.0f} mm" for k, v in res.items()))
        return {"FINISHED"}


class HS_OT_convert(bpy.types.Operator):
    """Turn the active section collection (pick it in the Outliner) into live strand hair. Edit the locks
    afterwards and the hair follows; tune it in the redo panel or on its modifiers"""
    bl_idname = "hair_shapes.convert"
    bl_label = "Convert Section"
    bl_options = {"REGISTER", "UNDO"}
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
    clump: FloatProperty(name="Clump", default=0.55, min=0.0, max=1.0)
    trim: FloatProperty(name="Trim", default=0.02, min=0.0, unit="LENGTH", precision=4)
    frizz: FloatProperty(name="Frizz", default=0.0006, min=0.0, unit="LENGTH", precision=4)
    noise: FloatProperty(name="Noise", default=0.0012, min=0.0, unit="LENGTH", precision=4)
    curl: FloatProperty(name="Curl", default=0.0, min=0.0, unit="LENGTH", precision=4)
    strand_radius: FloatProperty(name="Strand radius", default=0.00006, min=0.0, unit="LENGTH", precision=5)
    strays: BoolProperty(name="Add strays", default=True)

    def execute(self, context):
        coll = context.view_layer.active_layer_collection.collection
        if coll is None or not coll.all_objects:
            self.report({"ERROR"}, "Make the section's collection active in the Outliner first")
            return {"CANCELLED"}
        surf = _surface(context)
        hs.preview(coll.name, on=False)
        mat = context.scene.hs_material
        style = self.style
        if style == "AUTO":
            style = "LAYERS" if any(o.type == "MESH" for o in coll.all_objects) else "CLUMPS"
        layers = {"wander1": self.wander1, "wander2": self.wander2, "wave": self.wave} if style == "LAYERS" else None
        ob = hs.hair(f"Hair {coll.name}", coll.name, guides=self.guides, smoothness=self.smoothness, density=self.density,
                     layers=layers, children=self.children, spread=self.spread,
                     clump=self.clump, trim=self.trim, frizz=self.frizz, noise=self.noise, curl=self.curl,
                     strand_radius=self.strand_radius, material=mat, parent=surf, viewport=context.scene.hs_viewport,
                     cap=context.scene.hs_cap)
        if self.strays:
            hs.strays(f"Strays {coll.name}", coll.name, material=mat, parent=surf, cap=context.scene.hs_cap)
        coll.hide_render = True
        context.view_layer.objects.active = ob
        return {"FINISHED"}


class HS_OT_cards(bpy.types.Operator):
    """Hair cards from a card app (select the imported card objects): creases each card's root, gives each
    object its own section and converts it. An object you bring in again (same name or name.001) replaces
    the old cards' mesh instead, so its hair, and every setting you changed on it, stays"""
    bl_idname = "hair_shapes.cards"
    bl_label = "Cards to Hair"
    bl_options = {"REGISTER", "UNDO"}
    children: IntProperty(name="Children per guide", default=20, min=0, max=400,
                          description="For new sections (a card already gives a guide per lengthwise edge)")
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
                         parent=surf, viewport=context.scene.hs_viewport, cap=context.scene.hs_cap)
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


class HS_OT_game_budget(_Bake, bpy.types.Operator):
    """Fit the selected live hair to a game's strand budget: fewer, slightly wider strands, still editable"""
    bl_idname = "hair_shapes.game_budget"
    bl_label = "Game Budget"
    strands: IntProperty(name="Strands", default=hs.GAME_STRANDS, min=1000, max=1000000,
                         description="All the selected hair together. Epic's MetaHuman head hair: 50,000 at LOD0, 25,000 at LOD1")
    widen: BoolProperty(name="Widen strands", default=True, description="Keep the hair's cover with fewer strands")

    def execute(self, context):
        before, after = hs.game_budget(_hair_selected(context), self.strands, self.widen)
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
    """Grow strands on every group of the Hair Shapes project that has converted meshes (one hair object per group,
    live: it follows every conversion). A group that already has strands keeps them"""
    bl_idname = "hair_shapes.shape_strands"
    bl_label = "Strands from Hair Shapes"
    bl_options = {"REGISTER", "UNDO"}
    smoothness: IntProperty(name="Smoothness", default=0, min=0, max=4,
                            description="Smoothing levels before the guides (converted meshes are smooth already)")
    density: IntProperty(name="Density", default=1, min=0, max=4, description="Each level doubles the guides across a lock")
    wander1: FloatProperty(name="Wander (clumps)", default=0.012, min=0.0, unit="LENGTH", precision=4)
    wander2: FloatProperty(name="Wander (strands)", default=0.004, min=0.0, unit="LENGTH", precision=4)
    wave: FloatProperty(name="Wave length", default=0.07, min=0.001, unit="LENGTH", precision=3)
    strand_radius: FloatProperty(name="Strand radius", default=0.00006, min=0.0, unit="LENGTH", precision=5)

    @classmethod
    def poll(cls, context):
        return any(o.get("hairmesh_type") == "mesh" for o in context.scene.objects)

    def execute(self, context):
        from . import shape_tools
        try:
            made = shape_tools.strands(material=context.scene.hs_material, parent=_surface(context), cap=context.scene.hs_cap,
                                       layers={"wander1": self.wander1, "wander2": self.wander2, "wave": self.wave},
                                       smoothness=self.smoothness, density=self.density, strand_radius=self.strand_radius,
                                       viewport=context.scene.hs_viewport)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Strands on {len(made)} group(s): " + ", ".join(made))
        return {"FINISHED"}


class HS_OT_make_cap(bpy.types.Operator):
    """The hair cap: the Head's scalp inside a hairline found from its ears, as its own mesh just over the head in the
    hair's colour, so no skin shows between strands. It becomes the Hair cap and the Head's hair roots on it. Made
    again, it replaces the cap this button made"""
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
        old = sc.hs_cap if sc.hs_cap is not None and sc.hs_cap.get("hs_cap_of") == head.name else None
        colour = _root_colour(sc.hs_material)
        cap = hs.hair_cap(head, line, fade=self.fade, **({"color": colour} if colour else {}))
        cap["hs_cap_of"] = head.name
        sc.hs_cap = cap
        hair = hs.use_cap(cap, head)
        if old is not None:
            me = old.data
            bpy.data.objects.remove(old)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
            cap.name = cap.data.name = "HairCap"
        self.report({"INFO"}, f"{cap.name}: {len(cap.data.polygons)} faces on {head.name}; "
                              f"{len(hair)} hair object(s) root on it")
        return {"FINISHED"}


class HS_PT_panel(bpy.types.Panel):
    bl_label = "Hair from Shapes"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"

    def draw(self, context):
        sc, lay = context.scene, self.layout
        col = lay.column(align=True)
        col.prop(sc, "hs_shapes", text="Shapes")
        col.prop(sc, "hs_surface", text="Head")
        row = col.row(align=True)
        row.prop(sc, "hs_cap", text="Hair cap")
        row.operator("hair_shapes.make_cap", text="", icon="ADD")
        col.prop(sc, "hs_material", text="Material")
        col.prop(sc, "hs_viewport", text="Viewport", slider=True)
        box = lay.box()
        box.label(text="Hair Shapes (draw locks on the head)")
        if _tools_on:
            row = box.row(align=True)
            row.operator("hairmesh.new_project", text="New Project")
            row.operator("hairmesh.toggle_tool", text="Tool (Shift+Alt+H)")
            box.operator("hair_shapes.shape_strands")
            box.label(text="Curves root to tip, walls between them, Convert (D), then Strands", icon="INFO")
        else:
            box.label(text="Off: the separate HairMesh add-on is enabled", icon="ERROR")
        box = lay.box()
        box.label(text="Shapes")
        row = box.row(align=True)
        row.operator("hair_shapes.tubes", text="Tubes On").on = True
        row.operator("hair_shapes.tubes", text="Tubes Off").on = False
        row.operator("hair_shapes.hide_shapes", text="Hide")
        box.operator("hair_shapes.stack")
        box.label(text="Sections stack in collection order, first nearest the scalp", icon="INFO")
        box = lay.box()
        box.label(text="Convert")
        box.operator("hair_shapes.convert")
        row = box.row(align=True)
        row.operator("hair_shapes.cards")
        row.operator("hair_shapes.flip_roots")
        box = lay.box()
        box.label(text="Bake")
        box.operator("hair_shapes.bake_guides")
        box.operator("hair_shapes.bake")
        box.operator("hair_shapes.unbake")
        box = lay.box()
        box.label(text="Use")
        box.operator("hair_shapes.follow")
        box.operator("hair_shapes.game_budget")
        box.operator("hair_shapes.export_groom")


CLASSES = (HS_OT_tubes, HS_OT_hide_shapes, HS_OT_stack, HS_OT_convert, HS_OT_cards, HS_OT_flip_roots, HS_OT_bake_guides, HS_OT_bake, HS_OT_unbake, HS_OT_follow,
           HS_OT_game_budget, HS_OT_export_groom, HS_OT_shape_strands, HS_OT_make_cap, HS_PT_panel)


def register():
    bpy.types.Scene.hs_shapes = PointerProperty(type=bpy.types.Collection, name="Shapes",
                                                description="The collection holding the locks; its children are the sections")
    bpy.types.Scene.hs_cap = PointerProperty(type=bpy.types.Object, name="Hair cap", poll=lambda _s, o: o.type == "MESH",
                                             description="The scalp the hair grows from (hair_cap()); roots go on it, "
                                                         "and bakes attach to it")
    bpy.types.Scene.hs_surface = PointerProperty(type=bpy.types.Object, name="Head",
                                                 poll=lambda _s, o: o.type == "MESH",
                                                 description="The head the hair grows from (needs a UV map for baking)")
    bpy.types.Scene.hs_material = PointerProperty(type=bpy.types.Material, name="Material",
                                                  description="The material new hair gets")
    bpy.types.Scene.hs_viewport = FloatProperty(name="Viewport", default=0.1, min=0.0, max=1.0, update=_viewport_share,
                                                description="Share of the hair shown in the viewport (renders get all). "
                                                            "A full head at 1 can crash Material Preview")
    for c in CLASSES:
        bpy.utils.register_class(c)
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
    _shape_tools(False)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    del bpy.types.Scene.hs_shapes, bpy.types.Scene.hs_surface, bpy.types.Scene.hs_material, bpy.types.Scene.hs_viewport
    del bpy.types.Scene.hs_cap
