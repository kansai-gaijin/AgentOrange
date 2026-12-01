"""Blender: render the front portrait MetaHuman's face tracker needs, and print the matching Unreal camera.

    blender -b <file.blend> -P render_portrait.py -- --object Head --out D:/work/portrait.png [--distance 0.75] [--eye-height 1.45]

The character faces -Y in Blender (Blender's front view), at real scale in metres, standing on Z = 0. The camera
looks straight at the face from --distance metres in front, at --eye-height (the eyes' height if not given:
the mesh's top less 12%). It prints the camera as Unreal sees it after an FBX export with
apply_scale_options='FBX_SCALE_ALL': Blender (x, y, z) m becomes Unreal (x, -y, z) cm, so the face points +Y and
the camera sits at +Y with yaw -90, as Epic's example has it. The field of view is horizontal in both.
"""
import argparse
import math
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument("--object", required=True, help="The head or character mesh to frame.")
parser.add_argument("--out", required=True, help="Where to save the PNG.")
parser.add_argument("--distance", type=float, default=0.75, help="Metres in front of the face.")
parser.add_argument("--eye-height", type=float, default=None, help="Metres above the ground.")
parser.add_argument("--fov", type=float, default=40.0, help="Horizontal field of view, degrees.")
parser.add_argument("--size", type=int, default=1024)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])

scene = bpy.context.scene
target = bpy.data.objects[args.object]
corners = [target.matrix_world @ Vector(c) for c in target.bound_box]
top = max(c.z for c in corners)
bottom = min(c.z for c in corners)
centre_x = sum(c.x for c in corners) / 8
front_y = min(c.y for c in corners)
# An adult's eyes are about 13 cm below the crown, on a bust or a whole body alike.
eye_height = args.eye_height if args.eye_height is not None else top - 0.13

# Only the target shows, lit evenly from the front, so the tracker sees the face's shape and features.
for o in scene.objects:
    if o.type in ("CAMERA", "LIGHT"):
        o.hide_render = True
    elif o.type == "MESH":
        o.hide_render = o is not target
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = args.size
scene.render.film_transparent = False
world = bpy.data.worlds.new("portrait")
scene.world = world
world.color = (0.6, 0.6, 0.6)

camera = bpy.data.objects.new("PortraitCamera", bpy.data.cameras.new("PortraitCamera"))
scene.collection.objects.link(camera)
camera.location = (centre_x, front_y - args.distance, eye_height)
camera.rotation_euler = (math.radians(90), 0, 0)
camera.data.sensor_fit = "HORIZONTAL"
camera.data.angle = math.radians(args.fov)
key = bpy.data.objects.new("PortraitKey", bpy.data.lights.new("PortraitKey", "SUN"))
scene.collection.objects.link(key)
key.rotation_euler = (math.radians(70), 0, math.radians(10))
key.data.energy = 2.5

scene.camera = camera
scene.render.filepath = args.out
bpy.ops.render.render(write_still=True)

x, y, z = camera.location
print(f"UNREAL_CAMERA location=({x * 100:.3f}, {-y * 100:.3f}, {z * 100:.3f}) rotation=(pitch=0, yaw=-90, roll=0) fov={args.fov} size={args.size}x{args.size}")
