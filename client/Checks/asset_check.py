"""Agent Orange's asset check: a 3D file opened in Blender, with no window, and checked for the
problems that are almost always mistakes in a game asset, so an agent can't call it ready by eye.

    blender --background --factory-startup --disable-autoexec [file.blend] --python asset_check.py -- <file> <result.json>

It writes one JSON object: what's in the file (objects, triangles, size) and a list of checks, each
pass, warn, fail or skipped with a line on what it found. Fail is for what's wrong in any game asset;
warn is for what's often wrong but fine in some, such as open edges on a leaf card.

The ideas follow the deterministic mesh audit in Co-Evolution (github.com/wrong-nebula/coevolution,
Apache-2.0), written again here for any asset rather than generated buildings.
"""
import json
import math
import sys
import time
import traceback

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# Past this many triangles, checking every face against every other takes too long to wait for.
MOST_TRIANGLES_FOR_OVERLAPS = 400_000
# What's listed by name, at most, in a check's line.
LISTED = 4


def arguments():
    after = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(after) < 2:
        raise SystemExit("Give the file and where to write the result, after --.")
    return after[0], after[1]


def open_file(path):
    """Opens or imports the file into an empty scene. A .blend is opened by Blender before this runs."""
    lower = path.lower()
    if lower.endswith(".blend"):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if lower.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif lower.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    elif lower.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    elif lower.endswith(".stl"):
        bpy.ops.wm.stl_import(filepath=path)
    elif lower.endswith(".ply"):
        bpy.ops.wm.ply_import(filepath=path)
    elif lower.endswith((".usd", ".usda", ".usdc", ".usdz")):
        bpy.ops.wm.usd_import(filepath=path)
    elif lower.endswith(".abc"):
        bpy.ops.wm.alembic_import(filepath=path)
    else:
        raise SystemExit("Blender can't open this kind of file.")


def names(items):
    items = list(items)
    shown = ", ".join(items[:LISTED])
    return shown + (f" and {len(items) - LISTED} more" if len(items) > LISTED else "")


def plural(count, one, many=None):
    return f"{count} {one if count == 1 else (many or one + 's')}"


def islands(bm):
    """Each connected piece of a mesh, as lists of face indices."""
    seen = set()
    found = []
    for face in bm.faces:
        if face.index in seen:
            continue
        piece = []
        stack = [face]
        seen.add(face.index)
        while stack:
            current = stack.pop()
            piece.append(current.index)
            for edge in current.edges:
                for other in edge.link_faces:
                    if other.index not in seen:
                        seen.add(other.index)
                        stack.append(other)
        found.append(piece)
    return found


def box_of(points):
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high


def boxes_touch(a, b, gap):
    return all(a[0][i] - gap <= b[1][i] and b[0][i] - gap <= a[1][i] for i in range(3))


def is_collision(name):
    """Unreal's collision shapes sit inside the mesh they're for on purpose."""
    return name.upper().startswith(("UCX_", "UBX_", "USP_", "UCP_"))


def check():
    path, out = arguments()
    started = time.perf_counter()
    open_file(path)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene_objects = list(bpy.context.scene.objects)
    shaped = [o for o in scene_objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"} and o.visible_get() is not False]
    armatures = [o for o in scene_objects if o.type == "ARMATURE"]
    actions = len(bpy.data.actions)

    checks = []

    def add(key, name, result, detail):
        checks.append({"id": key, "name": name, "result": result, "detail": detail})

    # Each object's evaluated mesh, in world space, with coincident vertices welded on a copy, as
    # exported files split them at UV seams and hard edges, which would read as open edges.
    pieces = []  # (object name, bmesh)
    triangles = 0
    vertices = 0
    no_uvs = []
    no_material = []
    for o in shaped:
        evaluated = o.evaluated_get(depsgraph)
        try:
            mesh = evaluated.to_mesh()
        except RuntimeError:
            continue
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        vertices += len(mesh.vertices)
        if len(mesh.polygons) > 0 and len(mesh.uv_layers) == 0:
            no_uvs.append(o.name)
        if len(mesh.polygons) > 0 and not any(slot.material for slot in o.material_slots):
            no_material.append(o.name)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.transform(o.matrix_world)
        evaluated.to_mesh_clear()
        pieces.append((o.name, bm))

    all_points = [v.co for _, bm in pieces for v in bm.verts]
    if not all_points:
        add("has_mesh", "Has a mesh", "fail", "There's no mesh in the file.")
        write(out, path, started, checks, shaped, armatures, actions, 0, 0, None)
        return
    add("has_mesh", "Has a mesh", "pass", f"{plural(len(pieces), 'object')} with a mesh.")

    low, high = box_of(all_points)
    size = high - low
    largest = max(size.x, size.y, size.z)
    weld = max(1e-6, largest * 1e-6)

    loose_vertices = []
    loose_edges = []
    tiny_faces = []
    crowded_edges = []
    open_edges = []
    pinched = []
    inside_out = []
    piece_boxes = []  # (object name, (low, high)) per connected piece
    trees = []
    for name, bm in pieces:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        bm.normal_update()
        lone_v = sum(1 for v in bm.verts if not v.link_edges)
        lone_e = sum(1 for e in bm.edges if not e.link_faces)
        if lone_v:
            loose_vertices.append((name, lone_v))
        if lone_e:
            loose_edges.append((name, lone_e))
        tiny = sum(1 for f in bm.faces if f.calc_area() < (weld * weld))
        if tiny:
            tiny_faces.append((name, tiny))
        crowded = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        if crowded:
            crowded_edges.append((name, crowded))
        boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
        if boundary:
            open_edges.append((name, boundary))
        pinch = sum(1 for v in bm.verts if v.link_faces and not v.is_manifold and not v.is_boundary)
        if pinch:
            pinched.append((name, pinch))

        # A closed piece whose volume comes out negative has its faces pointing inwards.
        for piece in islands(bm):
            faces = [bm.faces[i] for i in piece]
            closed = all(len(e.link_faces) == 2 for f in faces for e in f.edges)
            if closed and len(faces) >= 4:
                volume = 0.0
                for f in faces:
                    first = f.verts[0].co
                    for i in range(1, len(f.verts) - 1):
                        volume += first.dot(f.verts[i].co.cross(f.verts[i + 1].co)) / 6.0
                if volume < -(weld ** 3):
                    inside_out.append(name)
            if not is_collision(name):
                piece_boxes.append((name, box_of([v.co for f in faces for v in f.verts])))

        trees.append((name, bm, BVHTree.FromBMesh(bm, epsilon=0.0) if bm.faces and not is_collision(name) else None))

    def counted(found, what):
        return "; ".join(f"{n}: {plural(c, what)}" for n, c in found[:LISTED]) + (f"; and {len(found) - LISTED} more objects" if len(found) > LISTED else "")

    add("loose", "No loose vertices or edges",
        "fail" if loose_vertices or loose_edges else "pass",
        "Vertices and edges that belong to no face: " + counted(loose_vertices + loose_edges, "loose part") + "." if loose_vertices or loose_edges else "Every vertex and edge belongs to a face.")
    add("tiny_faces", "No faces with no area",
        "fail" if tiny_faces else "pass",
        "Faces squashed to nothing, which break shading and lightmaps: " + counted(tiny_faces, "face") + "." if tiny_faces else "Every face has an area.")
    add("crowded_edges", "No edge shared by three or more faces",
        "fail" if crowded_edges else "pass",
        "Edges with three or more faces, usually doubled or stray faces: " + counted(crowded_edges, "edge") + "." if crowded_edges else "Each edge has at most two faces.")
    mirrored = [o.name for o in shaped if o.matrix_world.determinant() < 0]
    add("normals", "Faces point outwards",
        "fail" if inside_out or mirrored else "pass",
        (("Closed pieces inside out: " + names(sorted(set(inside_out))) + ". " if inside_out else "")
         + ("Mirrored by a negative scale, which turns faces inside out in most engines: " + names(mirrored) + "." if mirrored else "")).strip()
        if inside_out or mirrored else "Every closed piece faces outwards.")
    add("open_edges", "Closed surfaces",
        "warn" if open_edges else "pass",
        "Edges on a hole or open border: " + counted(open_edges, "edge") + ". Fine for flat parts such as cards, leaves and planes; otherwise a hole." if open_edges else "No holes.")
    add("pinched", "No pinched vertices",
        "warn" if pinched else "pass",
        "Vertices where surfaces meet at a single point: " + counted(pinched, "vertex", "vertices") + "." if pinched else "No pinched vertices.")

    # Faces cutting through others in the same object, and objects poking into each other.
    if triangles > MOST_TRIANGLES_FOR_OVERLAPS:
        add("self_intersections", "No faces through each other", "skipped", f"Not checked: {triangles:,} triangles is more than {MOST_TRIANGLES_FOR_OVERLAPS:,}.")
        add("parts_through", "No parts through each other", "skipped", f"Not checked: {triangles:,} triangles is more than {MOST_TRIANGLES_FOR_OVERLAPS:,}.")
    else:
        crossing = []
        for name, bm, tree in trees:
            if tree is None:
                continue
            count = 0
            for i, j in tree.overlap(tree):
                if i < j and not (set(bm.faces[i].verts) & set(bm.faces[j].verts)):
                    count += 1
            if count:
                crossing.append((name, count))
        add("self_intersections", "No faces through each other",
            "warn" if crossing else "pass",
            "Faces cutting through others in the same object: " + counted(crossing, "pair") + ". Fine where pieces are meant to overlap; otherwise it shows as flicker or seams." if crossing else "No face cuts through another.")
        through = []
        for a in range(len(trees)):
            for b in range(a + 1, len(trees)):
                if trees[a][2] is None or trees[b][2] is None:
                    continue
                pairs = trees[a][2].overlap(trees[b][2])
                if len(pairs) >= 4:
                    through.append(f"{trees[a][0]} and {trees[b][0]}")
        add("parts_through", "No parts through each other",
            "warn" if through else "pass",
            "Objects that cut into each other: " + names(through) + ". Fine where one sits in another on purpose." if through else "No object cuts into another.")

    # Pieces touching nothing else, such as a part left hanging in the air.
    if len(piece_boxes) > 1:
        gap = largest * 0.005
        parent = list(range(len(piece_boxes)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for a in range(len(piece_boxes)):
            for b in range(a + 1, len(piece_boxes)):
                if boxes_touch(piece_boxes[a][1], piece_boxes[b][1], gap):
                    parent[root(b)] = root(a)
        groups = {}
        for i in range(len(piece_boxes)):
            groups.setdefault(root(i), []).append(i)
        if len(groups) > 1:
            biggest = max(groups.values(), key=len)
            apart = sorted({piece_boxes[i][0] for group in groups.values() if group is not biggest for i in group})
            add("floating", "Nothing floating", "warn", f"{plural(len(groups) - 1, 'group')} of pieces touch nothing else, in {names(apart)}. Fine for separate props in one file; otherwise a part is hanging in the air.")
        else:
            add("floating", "Nothing floating", "pass", "Every piece touches the rest.")
    else:
        add("floating", "Nothing floating", "pass", "It's one piece.")

    unscaled = [o.name for o in shaped if any(abs(s - 1.0) > 1e-4 for s in o.scale)]
    add("scale", "Scale applied",
        "warn" if unscaled else "pass",
        "Objects with a scale other than 1, which engines and rigs can read differently: " + names(unscaled) + "." if unscaled else "Every object's scale is 1.")
    add("uvs", "Has UVs", "warn" if no_uvs else "pass",
        "No UV map, so a texture can't be put on: " + names(no_uvs) + "." if no_uvs else "Every mesh has a UV map.")
    add("materials", "Has materials", "warn" if no_material else "pass",
        "No material: " + names(no_material) + "." if no_material else "Every mesh has a material.")
    odd_size = largest > 1000 or largest < 0.001
    add("size", "A believable size", "warn" if odd_size else "pass",
        f"{largest:.4g} m across at its largest, which suggests the wrong units." if odd_size else f"{size.x:.3g} × {size.y:.3g} × {size.z:.3g} m.")

    for _, bm in pieces:
        bm.free()
    write(out, path, started, checks, shaped, armatures, actions, triangles, vertices, size)


def write(out, path, started, checks, shaped, armatures, actions, triangles, vertices, size):
    result = {
        "ok": True,
        "file": path,
        "blender": bpy.app.version_string,
        "objects": len(shaped),
        "armatures": len(armatures),
        "actions": actions,
        "triangles": triangles,
        "vertices": vertices,
        "size": [round(size.x, 4), round(size.y, 4), round(size.z, 4)] if size is not None else None,
        "seconds": round(time.perf_counter() - started, 2),
        "checks": checks,
    }
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(result, handle)


try:
    check()
except SystemExit as stop:
    _, out = arguments()
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"ok": False, "error": str(stop)}, handle)
except Exception:
    _, out = arguments()
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"ok": False, "error": traceback.format_exc()[-1500:]}, handle)
