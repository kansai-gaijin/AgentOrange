"""Reference Views: pictures of the hair style from fixed cameras round the head, shown on those cameras over (or
behind) the 3D view, to draw the hair against and to check it from the same spots.

The cameras are the ones the pictures were made from, so they line up with the head. The usual way to get such
pictures: square renders of the bald head from these cameras, given to an image generator that puts the hair on
and keeps the framing. Each camera is a perspective camera of Lens mm on a 36 mm sensor, level with the head's
centre and aimed at it, far enough back that Frame metres across fill the picture's width there. The centre is half
way across the skull from front to back, 17 cm under the top of the head. The angles go round her left:
Front 0, Front 45 (her left side, three-quarter), Left 90, Back 180, Right -90.
"""
import math
import os
import re

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from mathutils import Vector

COLL = "Reference Views"
ANGLE_KEY = "hs_ref_angle"
SKULL = 0.16    # the skull: the head's vertices within this of its top
DROP = 0.17     # the centre's height under the top of the head
NAMES = {0: "Front", 45: "Front 45", 90: "Left", 135: "Back 45", 180: "Back", -135: "Back 45 Right", -90: "Right",
         -45: "Front 45 Right"}


def guess_angle(path):
    """The view a picture shows, from its file name: front, back, left, right, a three-quarter (45, 34, three,
    quarter) or a number of degrees (45, -90, 315). None when the name says nothing."""
    n = os.path.splitext(os.path.basename(path))[0].lower()
    right = "right" in n
    three = any(k in n for k in ("45", "34", "three", "quarter", "3q"))
    if "front" in n:
        return (-45 if right else 45) if three else 0
    if "back" in n:
        return (-135 if right else 135) if three else 180
    if "left" in n or "side" in n:
        return 90
    if right:
        return -90
    m = re.search(r"-?\d{1,3}", n)
    if m:
        a = int(m.group()) % 360
        return a - 360 if a > 180 else a
    return None


def head_of(context):
    """The head the views aim at: the Head field, else the head guessed from the active object (1.2.141: never a hair
    cap or a mesh the add-on made, and a mesh lying on its mesh parent, as a cap on its head, gives way to it)."""
    ob = context.scene.hs_surface
    if ob is None and context.active_object is not None:
        try:
            from .hairmesh.blender import heads
            ob = heads.guess(context.active_object)
        except ImportError:
            ob = context.active_object if context.active_object.type == "MESH" else None
    return ob


def head_centre(head):
    """Half way across the head from side to side, half way across the skull from front to back, DROP under the top of
    the head (world space). Side to side over the whole head: the skull alone is a millimetre off its middle."""
    import numpy as np
    co = np.empty(len(head.data.vertices) * 3)
    head.data.vertices.foreach_get("co", co)
    m = np.array(head.matrix_world)
    w = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    top = float(w[:, 2].max())
    skull = w[w[:, 2] > top - SKULL]
    return Vector((float(w[:, 0].min() + w[:, 0].max()) / 2, float(skull[:, 1].min() + skull[:, 1].max()) / 2, top - DROP))


def views(scene=None):
    """The reference cameras in the scene, by angle."""
    coll = bpy.data.collections.get(COLL)
    if coll is None:
        return []
    return sorted((o for o in coll.objects if o.type == "CAMERA" and ANGLE_KEY in o), key=lambda o: (o[ANGLE_KEY] < 0, abs(o[ANGLE_KEY])))


def place(cam, centre, scene):
    """Lens, sensor and spot for one camera from the scene's Lens and Frame: the square's width is the picture's
    width when the render is wider than tall, its height otherwise (the picture fits the frame's shorter side)."""
    lens, frame = scene.hs_ref_lens, scene.hs_ref_frame
    a = math.radians(cam[ANGLE_KEY])
    dist = frame / 2 * lens / 18.0
    cam.data.lens, cam.data.sensor_width, cam.data.sensor_height = lens, 36.0, 36.0
    r = scene.render
    cam.data.sensor_fit = "HORIZONTAL" if r.resolution_x <= r.resolution_y else "VERTICAL"
    cam.location = centre + Vector((math.sin(a), -math.cos(a), 0.0)) * dist
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start, cam.data.clip_end = 0.01, 100.0


def show(scene):
    """Each camera's picture: opacity, in front of the scene or behind it."""
    for cam in views(scene):
        for bg in cam.data.background_images:
            bg.alpha = scene.hs_ref_opacity
            bg.display_depth = "FRONT" if scene.hs_ref_front else "BACK"


def _replace(scene, _context):
    centre = Vector(scene.hs_ref_centre)
    for cam in views(scene):
        place(cam, centre, scene)


def _show(scene, _context):
    show(scene)


class HS_OT_reference_views(bpy.types.Operator, ImportHelper):
    """Load pictures of the hair style taken from cameras round the head (front, 45, left, back... from their file
    names) onto cameras placed where they were taken, so they line up with the head"""
    bl_idname = "hair_shapes.reference_views"
    bl_label = "Load Reference Views"
    bl_options = {"REGISTER", "UNDO"}

    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.webp;*.tif;*.tiff;*.exr", options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        scene = context.scene
        head = head_of(context)
        if head is None:
            self.report({"ERROR"}, "Set the Head first (the views aim at its centre)")
            return {"CANCELLED"}
        names = [f.name for f in self.files if f.name] or [os.path.basename(self.filepath)]
        picked, skipped = {}, []
        for n in names:
            a = guess_angle(n)
            if a is None:
                skipped.append(n)
            else:
                picked[a] = os.path.join(self.directory or os.path.dirname(self.filepath), n)
        if not picked:
            self.report({"ERROR"}, "No view in the file names (front, 45, left, back, right or degrees)")
            return {"CANCELLED"}
        centre = head_centre(head)
        scene.hs_ref_centre = centre
        coll = bpy.data.collections.get(COLL)
        if coll is None:
            coll = bpy.data.collections.new(COLL)
            scene.collection.children.link(coll)
        old = {o[ANGLE_KEY]: o for o in views(scene)}
        for a, path in sorted(picked.items()):
            cam = old.get(a)
            if cam is None:
                name = "Ref " + NAMES.get(a, f"{a} deg")
                cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
                coll.objects.link(cam)
                cam[ANGLE_KEY] = a
            place(cam, centre, scene)
            known = set(bpy.data.images)
            img = bpy.data.images.load(path, check_existing=True)
            if img not in known:                                    # (a picture already in the file keeps its path)
                portable(img)
            cam.data.show_background_images = True
            bg = cam.data.background_images[0] if cam.data.background_images else cam.data.background_images.new()
            bg.image, bg.frame_method = img, "FIT"
            cam.data.passepartout_alpha = 0.85
        show(scene)
        ref = _studio().reference_view(context)                     # Hair Studio: its reference view shows the first
        if ref is not None and views(scene):
            look_through(ref, (studio_buttons(scene) or [(None, views(scene)[0])])[0][1])
            ref.tag_redraw()
        msg = f"{len(picked)} views: " + ", ".join(NAMES.get(a, f"{a} deg") for a in sorted(picked))
        if skipped:
            msg += "; no view in the names of " + ", ".join(skipped)
        self.report({"WARNING"} if skipped else {"INFO"}, msg)
        return {"FINISHED"}


def portable(img):
    """A newly loaded picture's path relative to the saved .blend (//...), as Blender's own Open Image does when the
    preference Default Relative Paths is on (1.2.162). Kept as it is in an unsaved file, on another drive, packed or
    linked."""
    path = img.filepath
    if (not bpy.data.is_saved or img.library is not None or img.packed_file is not None or path.startswith("//")
            or not path or not bpy.context.preferences.filepaths.use_relative_paths):
        return
    try:
        img.filepath_raw = bpy.path.relpath(path)
    except ValueError:                                              # (another drive: no relative path to it)
        pass


def first_view(scene):
    """The camera the reference view starts on: the first of its header's buttons (Front first), else the first
    reference camera; only cameras in this scene. None when there are none."""
    here = [o for o in views(scene) if scene.objects.get(o.name) == o]
    return next((ob for _label, ob in studio_buttons(scene) if ob in here), here[0] if here else None)


# The reference view's buttons (Hair Studio, 1.2.139): each the first loaded view of these angles
STUDIO_BUTTONS = (("Front", (0,)), ("45", (45, -45)), ("Side", (90, -90)), ("Back", (180,)))


def studio_buttons(scene=None):
    """[(label, camera)] for the reference view's header: Front, 45, Side and Back, each the loaded view at that
    angle (45 and Side: her left, else her right); the ones not loaded are left out."""
    by_angle = {o[ANGLE_KEY]: o for o in views(scene)}
    out = []
    for label, angles in STUDIO_BUTTONS:
        cam = next((by_angle[a] for a in angles if a in by_angle), None)
        if cam is not None:
            out.append((label, cam))
    return out


def _studio():
    try:
        from . import studio
    except ImportError:                                             # (the tests import this file on its own)
        import studio
    return studio


def look_through(area, cam):
    """Makes this 3D view look through `cam` as a camera of its own (a local camera): the scene's camera and every
    other view stay as they are. Its picture shows over the view (the overlays are turned on for it). True when
    the overlays had to be turned on."""
    sp = area.spaces.active
    sp.use_local_camera, sp.camera = True, cam
    sp.region_3d.view_perspective = "CAMERA"
    turned_on = not sp.overlay.show_overlays                        # (a camera's pictures are an overlay: none without them)
    sp.overlay.show_overlays = True
    win = next((r for r in area.regions if r.type == "WINDOW"), None)
    if win is not None and win.width > 1:
        try:
            with bpy.context.temp_override(area=area, region=win):
                bpy.ops.view3d.view_center_camera()
        except (RuntimeError, TypeError):
            pass                                                    # (no window to fit it in: background mode, or a
                                                                    # new workspace no window shows yet)
    return turned_on


class HS_OT_ref_look(bpy.types.Operator):
    """Look through this reference camera, its picture over the view (the scene's own camera stays as it is)"""
    bl_idname = "hair_shapes.ref_look"
    bl_label = "Look Through"

    camera: StringProperty()
    reference_view: BoolProperty(name="In the Reference View", default=False, options={"SKIP_SAVE"},
                                 description="In Hair Studio: aim its reference view, and leave this view free")

    @classmethod
    def description(cls, _context, props):
        if props.reference_view:
            return ("Look through this reference camera in Hair Studio's reference view, its picture over it. The "
                    "main view and the scene's camera stay as they are")
        return None

    def execute(self, context):
        cam = bpy.data.objects.get(self.camera)
        if cam is None:
            self.report({"WARNING"}, f'No reference camera "{self.camera}": load the reference views again')
            return {"CANCELLED"}
        area = _studio().reference_view(context) if self.reference_view else None
        if area is None:
            area = context.area
        if area is None or area.type != "VIEW_3D":
            return {"CANCELLED"}
        if look_through(area, cam):
            self.report({"INFO"}, "Viewport overlays on: the picture shows with them")
        area.tag_redraw()
        return {"FINISHED"}


def draw_reference_header(self, context):
    """The reference view's header in Hair Studio: Front, 45, Side, Back (the views loaded), or Load Reference Views
    when there are none."""
    area = context.area
    st = _studio()
    if area is None or not st.is_studio(context) or st.reference_view(context) != area:
        return
    row = self.layout.row(align=True)
    buttons = studio_buttons(context.scene)
    if not buttons:
        row.label(text="No reference views", icon="INFO")
        row.operator("hair_shapes.reference_views", icon="IMAGE_REFERENCE")
        return
    cam = area.spaces.active.camera if area.spaces.active.use_local_camera else None
    for label, ob in buttons:
        row.operator("hair_shapes.ref_look", text=label, depress=ob == cam).camera = ob.name
    self.layout.separator()


class HS_PT_references(bpy.types.Panel):
    bl_label = "2 References"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Hair"
    bl_order = 10  # after 1 Setup, whose Head the pictures need (Hair from Shapes 1.2.131; stage 2 since 1.2.146)

    @classmethod
    def poll(cls, context):
        return _studio().panels_here(context)

    def draw(self, context):
        sc, lay = context.scene, self.layout
        lay.operator("hair_shapes.reference_views", icon="IMAGE_REFERENCE")
        cams = views(sc)
        if not cams:
            lay.label(text="Pictures from cameras round the head", icon="INFO")
            col = lay.column(align=True)
            col.prop(sc, "hs_ref_lens")
            col.prop(sc, "hs_ref_frame")
            _draw_reference_mesh(lay, context)
            return
        col = lay.column(align=True)
        in_studio = _studio().reference_view(context) is not None
        if in_studio:
            col.label(text="Aims the reference view", icon="INFO")
        for cam in cams:
            row = col.row(align=True)
            img = cam.data.background_images[0].image if cam.data.background_images else None
            op = row.operator("hair_shapes.ref_look", text=cam.name[4:] if cam.name.startswith("Ref ") else cam.name,
                              icon="VIEW_CAMERA")
            op.camera, op.reference_view = cam.name, in_studio
            row.label(text=img.name if img else "-")
        col = lay.column(align=True)
        col.prop(sc, "hs_ref_opacity", slider=True)
        col.prop(sc, "hs_ref_front")
        col = lay.column(align=True)
        col.prop(sc, "hs_ref_lens")
        col.prop(sc, "hs_ref_frame")
        _draw_reference_mesh(lay, context)


def _draw_reference_mesh(lay, context):
    """A mesh of the hairstyle to trace on (Freehand, Project On Reference), and Fit Reference to put it on the head
    (in the Sections and Hair panel before 1.2.146)."""
    hm = getattr(context.scene, "hairmesh", None)
    if hm is None or not hasattr(hm, "draw_reference"):             # (Hair Shapes off: the separate HairMesh add-on)
        return
    col = lay.column(align=True)
    col.prop(hm, "draw_reference")
    col.operator("hair_shapes.fit_reference", icon="SNAP_FACE")


CLASSES = (HS_OT_reference_views, HS_OT_ref_look, HS_PT_references)


def register():
    S = bpy.types.Scene
    S.hs_ref_lens = FloatProperty(name="Lens", default=85.0, min=1.0, soft_max=300.0, unit="CAMERA", update=_replace,
                                  description="The focal length the pictures were taken with (36 mm sensor)")
    S.hs_ref_frame = FloatProperty(name="Frame", default=0.56, min=0.01, soft_max=3.0, unit="LENGTH", update=_replace,
                                   description="How wide the picture is at the head's centre")
    S.hs_ref_centre = bpy.props.FloatVectorProperty(name="Centre", size=3, subtype="TRANSLATION", unit="LENGTH",
                                                    update=_replace, description="The point the cameras aim at")
    S.hs_ref_opacity = FloatProperty(name="Opacity", default=0.5, min=0.0, max=1.0, update=_show,
                                     description="How much the picture covers the view")
    S.hs_ref_front = BoolProperty(name="Picture in Front", default=True, update=_show,
                                  description="Over the scene (on) or only where nothing is in front of it (off)")
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.VIEW3D_HT_header.prepend(draw_reference_header)


def unregister():
    bpy.types.VIEW3D_HT_header.remove(draw_reference_header)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    S = bpy.types.Scene
    del S.hs_ref_lens, S.hs_ref_frame, S.hs_ref_centre, S.hs_ref_opacity, S.hs_ref_front
