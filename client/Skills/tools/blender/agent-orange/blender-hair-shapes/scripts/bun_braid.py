# SPDX-License-Identifier: GPL-3.0-or-later
"""Buns as shapes you edit (1.2.135), as hair_shapes.py's hs.bun_shape() and friends.

A bun is a mesh: a preset (Ball, Funnel, Donut, Chignon, Top knot) or any mesh of the person's. One Geometry Nodes
modifier on it, "AO Bun Shape", reads it live and never changes the mesh itself:
  - Opening: a mesh with no open edge (modelled closed) gets a hole round its point nearest the scalp. With Wrap (on by
    default) rings are first wrapped onto it, lined up from that point to its far side, each cast from the shape's
    middle: hair follows a mesh's edges, and a UV sphere lying on its side (its rings across the bun) traced only part
    way. Off (or with a marked root), the hole is cut in the person's own edges;
  - the root: the open edge whose middle lies nearest the scalp (Flip: the farthest), or the edges the person marked
    (Mark Root: the edge attribute hs_root), written as crease_edge, which hair() takes as a mesh shape's root;
  - Swirl: the shape's vertices turned round its axis (from the root's middle through the shape's middle) by up to
    Swirl at the tips, then put back onto the shape: the edges the hair follows lean round the bun as they climb;
  - hs_hops on each vertex: how many edges it is from the root (the arrows root to tip are drawn from it).
The hair (hair(), Convert Section) reads the section's collection, so it follows the shape as it is edited.
hair()'s engine is unchanged: it traces any mesh whose root edges are creased."""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

BUN_SHAPE = "AO Bun Shape"
BUN_SHAPE_VERSION = 1
ROOT_ATTR = "hs_root"   # edges the person marked as the root (Mark Root); none: the add-on finds the root
HOPS_ATTR = "hs_hops"   # per vertex: edges from the root, written by the modifier
KIND = "hs_kind"        # on a section's collection and its shape: "bun"
SINK = 0.0015           # a preset's opening sits this far into the scalp, so its roots start on it, not over it
PRESETS = ("BALL", "FUNNEL", "DONUT", "CHIGNON", "TOPKNOT")
SWIRL = math.radians(30.0)  # the default: a slight swirl (hair straight to one point on top reads as a pom-pom)


# ---------------------------------------------------------------- a small node-tree builder

class _Tree:
    """Shorthand for building a node group: sockets by name (the enabled one), constants set in place."""

    def __init__(self, ng):
        self.ng = ng

    def node(self, kind, **props):
        n = self.ng.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    @staticmethod
    def sock(sockets, name, i=0):
        found = [s for s in sockets if s.name == name and s.enabled]
        return found[i]

    def put(self, value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            self.ng.links.new(value, socket)
        elif value is not None:
            socket.default_value = value

    def into(self, node, name, value, i=0):
        self.put(value, self.sock(node.inputs, name, i))

    def math(self, op, a, b=None, c=None):
        n = self.node("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b, c)):
            self.put(v, n.inputs[i])
        return n.outputs[0]

    def vec(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.put(a, n.inputs[0])
        if b is not None:
            self.put(b, n.inputs[1])
        if scale is not None:
            self.put(scale, self.sock(n.inputs, "Scale"))
        return self.sock(n.outputs, "Value" if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else "Vector")

    def cmp(self, op, a, b, kind="FLOAT", eps=None):
        n = self.node("FunctionNodeCompare", data_type=kind, operation=op)
        self.into(n, "A", a)
        self.into(n, "B", b)
        if eps is not None:
            self.into(n, "Epsilon", eps)
        return n.outputs[0]

    def logic(self, op, a, b=None):
        n = self.node("FunctionNodeBooleanMath", operation=op)
        self.put(a, n.inputs[0])
        if b is not None:
            self.put(b, n.inputs[1])
        return n.outputs[0]

    def switch(self, kind, test, no, yes):
        n = self.node("GeometryNodeSwitch", input_type=kind)
        self.into(n, "Switch", test)
        self.into(n, "False", no)
        self.into(n, "True", yes)
        return n.outputs[0]

    def stat(self, geo, value, domain="POINT", kind="FLOAT", sel=None):
        n = self.node("GeometryNodeAttributeStatistic", data_type=kind, domain=domain)
        self.into(n, "Geometry", geo)
        self.into(n, "Attribute", value)
        if sel is not None:
            self.into(n, "Selection", sel)
        return n

    def attr(self, name, kind="FLOAT"):
        n = self.node("GeometryNodeInputNamedAttribute", data_type=kind)
        self.into(n, "Name", name)
        return self.sock(n.outputs, "Attribute")

    def store(self, geo, name, value, kind="FLOAT", domain="POINT"):
        n = self.node("GeometryNodeStoreNamedAttribute", data_type=kind, domain=domain)
        self.into(n, "Geometry", geo)
        self.into(n, "Name", name)
        self.into(n, "Value", value)
        return n.outputs[0]

    def at(self, value, index, domain="POINT", kind="FLOAT"):
        n = self.node("GeometryNodeFieldAtIndex", domain=domain, data_type=kind)
        self.into(n, "Value", value)
        self.into(n, "Index", index)
        return n.outputs[0]

    def out(self, kind):
        return self.node(kind).outputs[0]


def _socket(ng, name, kind, default=None, lo=None, hi=None, subtype=None, tip=""):
    s = ng.interface.new_socket(name, in_out="INPUT", socket_type=kind)
    if subtype:
        s.subtype = subtype
    if default is not None:
        s.default_value = default
    if lo is not None:
        s.min_value = lo
    if hi is not None:
        s.max_value = hi
    s.description = tip
    return s


def _xyz(T, v):
    n = T.node("ShaderNodeSeparateXYZ")
    T.put(v, n.inputs[0])
    return n


def _proximity_or_z(T, scalp, where):
    """How far `where` is from the scalp; without a scalp object its height along the shape's own Z (the presets
    stand on their opening, Z up)."""
    prox = T.node("GeometryNodeProximity", target_element="FACES")
    T.into(prox, "Geometry", scalp)
    T.into(prox, "Sample Position", where)
    z = T.node("ShaderNodeSeparateXYZ")
    T.put(where, z.inputs[0])
    return T.switch("FLOAT", T.sock(prox.outputs, "Is Valid"), z.outputs["Z"], T.sock(prox.outputs, "Distance"))


def bun_shape_group():
    """The AO Bun Shape node group (see the module's notes). Inputs: Scalp (the hair cap or the head), Flip, Opening
    (the hole's radius round the point nearest the scalp, for a mesh with no open edge), Swirl (the turn at the tips,
    an angle). Its output is the shape with crease_edge on the root edges and hs_hops on every vertex."""
    ng = bpy.data.node_groups.get(BUN_SHAPE)
    if ng is not None and ng.get("hs_version", 0) >= BUN_SHAPE_VERSION:
        return ng
    if ng is not None:  # an older one in this file: kept for its modifiers, a new one built
        ng.name = f"{BUN_SHAPE} (v{ng.get('hs_version', 0)})"
    ng = bpy.data.node_groups.new(BUN_SHAPE, "GeometryNodeTree")
    ng["hs_version"] = BUN_SHAPE_VERSION
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    _socket(ng, "Scalp", "NodeSocketObject", tip="The hair cap (or the head): the root is the open edge nearest it")
    _socket(ng, "Flip", "NodeSocketBool", False, tip="The root is the open edge farthest from the scalp instead "
            "(a shape with two open edges: a donut, a tube)")
    _socket(ng, "Opening", "NodeSocketFloat", 0.012, 0.0, 1.0, "DISTANCE",
            "A shape with no open edge: the radius of the hole cut round its point nearest the scalp (the hair "
            "goes in there). The mesh itself is not changed")
    _socket(ng, "Wrap", "NodeSocketBool", True, tip="A shape with no open edge: rings wrapped onto it, lined up "
            "from the opening to its far side, for the hair to follow (any closed ball, whichever way its own rings "
            "run). Off: the hole is cut in your own edges")
    _socket(ng, "Wrap Segments", "NodeSocketInt", 32, 3, 256, tip="Wrap: guides round the shape")
    _socket(ng, "Wrap Rings", "NodeSocketInt", 16, 3, 256, tip="Wrap: rings from the opening to the far side")
    _socket(ng, "Swirl", "NodeSocketFloat", SWIRL, -4 * math.pi, 4 * math.pi, "ANGLE",
            "How far the hair turns round the bun from the root to the tips (0: straight up to the top)")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    T = _Tree(ng)
    gin, gout = T.node("NodeGroupInput"), T.node("NodeGroupOutput")
    G = lambda name: T.sock(gin.outputs, name)
    pos, index = T.out("GeometryNodeInputPosition"), T.out("GeometryNodeInputIndex")

    # a UV seam would read as a root to hair(): the root is only what this group finds
    m0 = T.node("GeometryNodeRemoveAttribute")
    T.into(m0, "Geometry", G("Geometry"))
    T.into(m0, "Name", "uv_seam")
    m0 = m0.outputs[0]
    boundary = T.cmp("EQUAL", T.sock(T.node("GeometryNodeInputMeshEdgeNeighbors").outputs, "Face Count"), 1, "INT")
    has_open = T.cmp("GREATER_THAN", T.sock(T.stat(m0, boundary, "EDGE").outputs, "Max"), 0.5)

    info = T.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    T.into(info, "Object", G("Scalp"))
    scalp = T.sock(info.outputs, "Geometry")

    marked = T.attr(ROOT_ATTR)
    has_mark = T.cmp("GREATER_THAN", T.sock(T.stat(m0, marked, "EDGE").outputs, "Max"), 0.5)

    # a closed mesh: rings wrapped onto it (Wrap), lined up from its point nearest the scalp to its far side, as the
    # hair follows rings: a UV sphere modelled lying on its side (its rings across the bun) traced only part way.
    # Each ring vertex is cast from the shape's middle out onto it (a ball, a funnel, a knot: any shape that every
    # line from its middle leaves once). Wrap off, or edges marked by hand: the person's own edges.
    dist = _proximity_or_z(T, scalp, pos)
    dmin = T.sock(T.stat(m0, dist).outputs, "Min")
    nearest = T.cmp("LESS_EQUAL", dist, T.math("ADD", dmin, 1e-6))
    pnear = T.sock(T.stat(m0, pos, "POINT", "FLOAT_VECTOR", nearest).outputs, "Mean")
    centre = T.sock(T.stat(m0, pos, "POINT", "FLOAT_VECTOR").outputs, "Mean")
    a = T.vec("NORMALIZE", T.vec("SUBTRACT", centre, pnear))
    ref = T.switch("VECTOR", T.cmp("GREATER_THAN", T.math("ABSOLUTE", T.sock(_xyz(T, a).outputs, "Z")), 0.9),
                   (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
    u = T.vec("NORMALIZE", T.vec("CROSS_PRODUCT", a, ref))
    w = T.vec("CROSS_PRODUCT", a, u)
    sph = T.node("GeometryNodeMeshUVSphere")
    T.into(sph, "Segments", G("Wrap Segments"))
    T.into(sph, "Rings", G("Wrap Rings"))
    T.into(sph, "Radius", 1.0)
    v = _xyz(T, pos)
    d = T.vec("ADD", T.vec("ADD", T.vec("SCALE", u, scale=v.outputs["X"]), T.vec("SCALE", w, scale=v.outputs["Y"])),
              T.vec("SCALE", a, scale=v.outputs["Z"]))
    cast = T.node("GeometryNodeRaycast")
    T.into(cast, "Target Geometry", m0)
    T.into(cast, "Source Position", centre)
    T.into(cast, "Ray Direction", d)
    T.into(cast, "Ray Length", 100.0)
    wrapped = T.node("GeometryNodeSetPosition")
    T.into(wrapped, "Geometry", sph.outputs["Mesh"])
    T.into(wrapped, "Position", T.switch("VECTOR", T.sock(cast.outputs, "Is Hit"), centre,
                                         T.sock(cast.outputs, "Hit Position")))
    pole = T.node("GeometryNodeRaycast")  # the wrap's pole at the opening: where its hole is cut round
    T.into(pole, "Target Geometry", m0)
    T.into(pole, "Source Position", centre)
    T.into(pole, "Ray Direction", T.vec("SCALE", a, scale=-1.0))
    T.into(pole, "Ray Length", 100.0)
    wrap = T.logic("AND", T.logic("AND", T.logic("NOT", has_open), G("Wrap")), T.logic("NOT", has_mark))
    m0 = T.switch("GEOMETRY", wrap, m0, wrapped.outputs[0])

    # the Opening: a closed mesh loses its faces round the point nearest the scalp (the wrap's pole there)
    hole = T.switch("VECTOR", wrap, pnear, T.sock(pole.outputs, "Hit Position"))
    fdist = T.vec("DISTANCE", pos, hole)
    fmin = T.sock(T.stat(m0, fdist, "FACE").outputs, "Min")
    reach = T.math("MAXIMUM", G("Opening"), T.math("MULTIPLY_ADD", fmin, 1.001, 1e-7))  # at least one face goes
    cut = T.logic("AND", T.logic("NOT", has_open), T.cmp("LESS_THAN", fdist, reach))
    m1 = T.node("GeometryNodeDeleteGeometry", domain="FACE", mode="ALL")
    T.into(m1, "Geometry", m0)
    T.into(m1, "Selection", cut)
    m1 = m1.outputs[0]

    # the open edges alone (every vertex kept, so indices match): each loop an island
    loops = T.node("GeometryNodeDeleteGeometry", domain="EDGE", mode="EDGE_FACE")
    T.into(loops, "Geometry", m1)
    T.into(loops, "Selection", T.logic("NOT", boundary))
    island = T.sock(T.node("GeometryNodeInputMeshIsland").outputs, "Island Index")
    on_loop = T.cmp("GREATER_THAN", T.sock(T.node("GeometryNodeInputMeshVertexNeighbors").outputs, "Vertex Count"),
                    0, "INT")
    total = T.node("GeometryNodeAccumulateField", data_type="FLOAT_VECTOR", domain="POINT")
    T.into(total, "Value", pos)
    T.into(total, "Group ID", island)
    count = T.node("GeometryNodeAccumulateField", data_type="FLOAT", domain="POINT")
    T.into(count, "Value", 1.0)
    T.into(count, "Group ID", island)
    middle = T.vec("SCALE", T.sock(total.outputs, "Total"), scale=T.math("DIVIDE", 1.0, T.sock(count.outputs, "Total")))
    cap = T.node("GeometryNodeCaptureAttribute", domain="POINT")
    for kind, name in (("FLOAT", "Distance"), ("INT", "Loop"), ("BOOLEAN", "On Loop")):
        cap.capture_items.new(kind, name)
    T.into(cap, "Geometry", loops.outputs[0])
    T.into(cap, "Distance", _proximity_or_z(T, scalp, middle))
    T.into(cap, "Loop", island)
    T.into(cap, "On Loop", on_loop)
    B = cap.outputs[0]
    d, loop, onl = (T.sock(cap.outputs, n) for n in ("Distance", "Loop", "On Loop"))
    ds = T.stat(B, d, sel=onl)
    target = T.switch("FLOAT", G("Flip"), T.sock(ds.outputs, "Min"), T.sock(ds.outputs, "Max"))
    tied = T.logic("AND", onl, T.cmp("LESS_THAN", T.math("ABSOLUTE", T.math("SUBTRACT", d, target)), 1e-4))
    ls = T.stat(B, loop, sel=tied)  # loops as near as each other (a donut's two cut ends): the first, Flip the last
    pick = T.switch("FLOAT", G("Flip"), T.sock(ls.outputs, "Min"), T.sock(ls.outputs, "Max"))
    chosen = T.logic("AND", onl, T.cmp("LESS_THAN", T.math("ABSOLUTE", T.math("SUBTRACT", loop, pick)), 0.5))
    sample = T.node("GeometryNodeSampleIndex", data_type="BOOLEAN", domain="POINT")
    T.into(sample, "Geometry", B)
    T.into(sample, "Value", chosen)
    T.into(sample, "Index", index)
    root_pt = sample.outputs[0]
    ev = T.node("GeometryNodeInputMeshEdgeVertices")
    auto = T.logic("AND", boundary, T.logic("AND", T.at(root_pt, T.sock(ev.outputs, "Vertex Index 1"), kind="BOOLEAN"),
                                            T.at(root_pt, T.sock(ev.outputs, "Vertex Index 2"), kind="BOOLEAN")))
    root_edge = T.switch("BOOLEAN", has_mark, auto, T.cmp("GREATER_THAN", marked, 0.5))
    m2 = T.store(m1, "crease_edge", root_edge, "FLOAT", "EDGE")

    # edges from the root, for the swirl and the arrows
    paths = T.node("GeometryNodeInputShortestEdgePaths")
    is_root = T.cmp("GREATER_THAN", T.attr("crease_edge"), 0.01)  # on points: any vertex of a root edge
    T.into(paths, "End Vertex", is_root)
    m3 = T.store(m2, HOPS_ATTR, T.sock(paths.outputs, "Total Cost"))
    hops = T.attr(HOPS_ATTR)
    most = T.math("MAXIMUM", T.sock(T.stat(m3, hops).outputs, "Max"), 1.0)
    rmid = T.sock(T.stat(m3, pos, "POINT", "FLOAT_VECTOR", is_root).outputs, "Mean")
    gmid = T.sock(T.stat(m3, pos, "POINT", "FLOAT_VECTOR").outputs, "Mean")
    rot = T.node("ShaderNodeVectorRotate", rotation_type="AXIS_ANGLE")
    T.into(rot, "Vector", pos)
    T.into(rot, "Center", rmid)
    T.into(rot, "Axis", T.vec("NORMALIZE", T.vec("SUBTRACT", gmid, rmid)))
    T.into(rot, "Angle", T.math("MULTIPLY", G("Swirl"), T.math("DIVIDE", T.math("MINIMUM", hops, most), most)))
    onto = T.node("GeometryNodeProximity", target_element="FACES")  # back onto the shape (any mesh, not only round)
    T.into(onto, "Geometry", m3)
    T.into(onto, "Sample Position", rot.outputs[0])
    swirled = T.node("GeometryNodeSetPosition")
    T.into(swirled, "Geometry", m3)
    T.into(swirled, "Position", T.sock(onto.outputs, "Position"))
    turn = T.cmp("GREATER_THAN", T.math("ABSOLUTE", G("Swirl")), 1e-5)
    T.put(T.switch("GEOMETRY", turn, m3, swirled.outputs[0]), gout.inputs[0])
    return ng


# ---------------------------------------------------------------- the presets

def _lathe(profile, segs):
    """Rings of quads round Z through `profile` [(radius, z)] from the head end; a radius of 0 is a pole."""
    verts, faces, rings = [], [], []
    for r, z in profile:
        if r < 1e-9:
            rings.append([len(verts)])
            verts.append((0.0, 0.0, z))
            continue
        rings.append(list(range(len(verts), len(verts) + segs)))
        verts += [(r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z) for k in range(segs)]
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            k1 = (k + 1) % segs
            if len(b) == 1:
                faces.append((a[k], a[k1], b[0]))
            elif len(a) == 1:
                faces.append((a[0], b[k1], b[k]))
            else:
                faces.append((a[k], a[k1], b[k1], b[k]))
    return verts, faces


def _ball(radius, squash, lift):
    """A ball `lift` off the scalp, its depth squash x radius, on a short neck open at the head."""
    zc = lift + radius * squash
    prof = [(0.45 * radius, -SINK)]
    prof += [(radius * math.sin(math.radians(a)), zc + radius * squash * math.cos(math.radians(a)))
             for a in range(150, -1, -15)]
    return prof


def _torus_gap(major, minor, segs, sides=12, gap=3):
    """A ring standing on the head (its axis across the scalp), `gap` of its `segs` segments cut out where it meets
    the head: two open ends side by side there."""
    verts, faces, rings = [], [], []
    for i in range(segs - gap + 1):
        a = 2 * math.pi * (i + gap / 2) / segs - math.pi / 2
        c = Vector((major * math.cos(a), 0.0, major * math.sin(a) + major - SINK))
        out = Vector((math.cos(a), 0.0, math.sin(a)))
        rings.append(list(range(len(verts), len(verts) + sides)))
        verts += [tuple(c + (out * math.cos(2 * math.pi * j / sides) + Vector((0, 1, 0)) * math.sin(2 * math.pi * j / sides))
                        * minor) for j in range(sides)]
    for a, b in zip(rings, rings[1:]):
        for j in range(sides):
            j1 = (j + 1) % sides
            faces.append((a[j], a[j1], b[j1], b[j]))
    return verts, faces


def preset_mesh(name, preset="BALL", radius=0.030, squash=0.75, lift=0.0085, segments=24):
    """A bun preset as a new mesh, made about +Z with its opening at the origin (just under it, SINK), so an object
    at a point on the scalp with its Z along the bun's axis stands it there.
    BALL: today's bun ball (radius, depth squash x radius, lift off the scalp) on a short neck;
    FUNNEL: a narrow neck flaring to a fat cap; DONUT: a ring standing on the head, cut open where it meets it;
    CHIGNON: a wide flat disc lying low; TOPKNOT: a tall rounded cylinder."""
    preset = preset.upper()
    k = squash / 0.75  # the presets were drawn at depth 0.75
    if preset == "BALL":
        verts, faces = _lathe(_ball(radius, squash, lift), segments)
    elif preset == "CHIGNON":
        verts, faces = _lathe(_ball(radius * 1.25, squash * 0.5, lift * 0.5), segments)
    elif preset == "FUNNEL":
        s = radius / 0.035
        prof = [(0.008, 0.0), (0.012, 0.008), (0.022, 0.016), (0.032, 0.026), (0.035, 0.036), (0.032, 0.046),
                (0.022, 0.053), (0.010, 0.057), (0.0, 0.058)]
        verts, faces = _lathe([(r * s, z * s * k - SINK) for r, z in prof], segments)
    elif preset == "TOPKNOT":
        s = 0.6 * radius / 0.02
        prof = [(0.018, 0.0), (0.02, 0.02), (0.02, 0.05), (0.018, 0.065), (0.012, 0.075), (0.0, 0.078)]
        verts, faces = _lathe([(r * s, z * s * k - SINK) for r, z in prof], segments)
    elif preset == "DONUT":
        verts, faces = _torus_gap(radius, 0.5 * radius * k, segments)
    else:
        raise ValueError(f"no bun preset {preset!r}: one of {', '.join(PRESETS)}")
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


# ---------------------------------------------------------------- the shape

def bun_modifier(ob):
    """The AO Bun Shape modifier of a bun shape, else None."""
    if ob is None or ob.type != "MESH":
        return None
    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.name.startswith(BUN_SHAPE)), None)


def _held(md, name):
    sock = next((i for i in md.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and getattr(i, "name", "") == name), None)
    return getattr(md.properties.inputs, sock.identifier, None) if sock else None


def setting(md, name, value=None):
    """A node modifier's input by name: its value, or set to `value`."""
    h = _held(md, name)
    if h is None:
        raise KeyError(f"{md.name} has no input {name!r}")
    if value is not None:
        h.value = value
    return h.value


def _hs():
    try:
        from . import hair_shapes as hs
    except ImportError:  # imported as a plain script beside hair_shapes.py
        import hair_shapes as hs
    return hs


def _sections_parent():
    hs = _hs()
    return hs.project_collection() or hs._collection(hs.SHAPES)


def bun_shape(name, shape="BALL", base=None, axis=None, radius=0.030, squash=0.75, lift=0.0085, scalp=None,
              collection=None, flip=False, opening=0.012, swirl=None, segments=24):
    """A bun as a shape: a mesh with the AO Bun Shape modifier, in its own section (a collection under the
    project's, or HairShapes), for hair() / Convert Section to grow hair over.
    shape: a preset (BALL, FUNNEL, DONUT, CHIGNON, TOPKNOT: preset_mesh(), sized by radius, squash, lift and stood
    at `base`, a point on the scalp, its Z along `axis`, the way the bun stands out), or a mesh object of the
    person's (it keeps its place and moves into the section; its mesh is never changed).
    scalp: the hair cap or the head: the root is the open edge nearest it. flip, opening, swirl (radians; None:
    a slight swirl, none on a donut): the modifier's inputs (see the module's notes).
    collection: the section's name (default `name`), made under the project's collection when missing.
    Returns the shape object."""
    coll = bpy.data.collections.get(collection or name)
    if coll is None:
        coll = bpy.data.collections.new(collection or name)
        _sections_parent().children.link(coll)
    coll[KIND] = "bun"
    if isinstance(shape, bpy.types.Object):
        ob = shape
        if ob.type != "MESH":
            raise ValueError(f"{ob.name} is not a mesh")
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        preset = "MINE"
    else:
        if base is None or axis is None:
            raise ValueError("a preset needs base (a point on the scalp) and axis (the way the bun stands out)")
        preset = shape.upper()
        ob = bpy.data.objects.new(name, preset_mesh(name, preset, radius, squash, lift, segments))
        coll.objects.link(ob)
        a = Vector(axis).normalized()
        ob.matrix_world = Matrix.Translation(Vector(base)) @ a.to_track_quat("Z", "Y").to_matrix().to_4x4()
    ob[KIND] = "bun"
    md = bun_modifier(ob) or ob.modifiers.new("Bun Shape", "NODES")
    md.node_group = bun_shape_group()
    md.show_in_editmode = True
    md.show_on_cage = False
    if scalp is not None:
        setting(md, "Scalp", scalp)
    setting(md, "Flip", bool(flip))
    setting(md, "Opening", float(opening))
    setting(md, "Swirl", float((0.0 if preset == "DONUT" else SWIRL) if swirl is None else swirl))
    return ob


def mark_root(ob, edges=None):
    """Mark Root: these edges (indices; None: the selected ones) become the bun's root instead of the one the
    modifier finds. An empty list clears the marks, and the root is found again. Works in Edit Mode too."""
    if ob.mode == "EDIT":
        import bmesh
        bm = bmesh.from_edit_mesh(ob.data)
        layer = bm.edges.layers.float.get(ROOT_ATTR)
        if edges is not None and not edges:
            if layer is not None:
                bm.edges.layers.float.remove(layer)
            bmesh.update_edit_mesh(ob.data)
            return 0
        layer = layer or bm.edges.layers.float.new(ROOT_ATTR)
        bm.edges.ensure_lookup_table()
        pick = set(edges) if edges is not None else {e.index for e in bm.edges if e.select}
        for e in bm.edges:
            e[layer] = 1.0 if e.index in pick else 0.0
        bmesh.update_edit_mesh(ob.data)
        return len(pick)
    me = ob.data
    if edges is not None and not edges:
        if ROOT_ATTR in me.attributes:
            me.attributes.remove(me.attributes[ROOT_ATTR])
        me.update()
        return 0
    pick = set(edges) if edges is not None else {e.index for e in me.edges if e.select}
    a = me.attributes.get(ROOT_ATTR) or me.attributes.new(ROOT_ATTR, "FLOAT", "EDGE")
    a.data.foreach_set("value", [1.0 if i in pick else 0.0 for i in range(len(me.edges))])
    me.update()
    return len(pick)


def marked(ob):
    """True when the person marked the root (Mark Root)."""
    me = ob.data
    if ob.mode == "EDIT":
        import bmesh
        return bmesh.from_edit_mesh(me).edges.layers.float.get(ROOT_ATTR) is not None
    return ROOT_ATTR in me.attributes


def open_edges(me):
    """How many open edges (loops of boundary edges) a mesh has."""
    ne = len(me.edges)
    if not ne:
        return 0
    loop_edges = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("edge_index", loop_edges)
    faces = np.bincount(loop_edges, minlength=ne)
    ev = np.empty(2 * ne, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)[faces == 1]
    parent = {}

    def find(v):
        while parent.setdefault(v, v) != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    for a, b in ev.tolist():
        parent[find(a)] = find(b)
    return len({find(v) for v in parent})


def evaluated(ob, depsgraph=None):
    """The bun shape as the modifier gives it (opening cut, root marked, swirled)."""
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    return ob.evaluated_get(dg).data


def _read(ob, depsgraph, fn):
    """fn(the evaluated mesh). In Edit Mode the evaluated object's data is the edit mesh without the modifier's
    attributes: the final mesh is taken with to_mesh() then."""
    if ob.mode != "EDIT":
        return fn(evaluated(ob, depsgraph))
    ev = ob.evaluated_get(depsgraph or bpy.context.evaluated_depsgraph_get())
    try:
        return fn(ev.to_mesh())
    finally:
        ev.to_mesh_clear()


def root_info(ob, depsgraph=None):
    """{"open": open edges the shape has after the Opening, "root": root edges, "hops": the most edges from the root
    to a tip, "marked": the root was marked by hand}"""
    return _read(ob, depsgraph, lambda me: _root_info(ob, me))


def _root_info(ob, me):
    cr = me.attributes.get("crease_edge")
    hops = me.attributes.get(HOPS_ATTR)
    root = 0
    if cr is not None and len(me.edges):
        v = np.empty(len(me.edges), dtype=np.float32)
        cr.data.foreach_get("value", v)
        root = int((v > 0.5).sum())
    most = 0
    if hops is not None and len(me.vertices):
        h = np.empty(len(me.vertices), dtype=np.float32)
        hops.data.foreach_get("value", h)
        h = h[np.isfinite(h) & (h < 1e9)]
        most = int(h.max()) if h.size else 0
    return {"open": open_edges(me), "root": root, "hops": most, "marked": marked(ob)}


def arrows(ob, depsgraph=None, most=240):
    """The arrows root to tip on a bun shape, in world space: [(from, to)] along edges that lead one step away from
    the root, thinned to at most `most`."""
    return _read(ob, depsgraph, lambda me: _arrows(ob, me, most))


def _arrows(ob, me, most):
    hops = me.attributes.get(HOPS_ATTR)
    if hops is None or not len(me.edges):
        return []
    n = len(me.vertices)
    h = np.empty(n, dtype=np.float64)
    hops.data.foreach_get("value", h)
    co = np.empty(3 * n, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    ev = np.empty(2 * len(me.edges), dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    ha, hb = h[ev[:, 0]], h[ev[:, 1]]
    ok = np.isfinite(ha) & np.isfinite(hb) & (np.abs(np.abs(ha - hb) - 1.0) < 0.01)
    ev, ha, hb = ev[ok], ha[ok], hb[ok]
    up = np.where((ha < hb)[:, None], ev, ev[:, ::-1])
    every = max(1, int(math.ceil(len(up) / most)))
    up = up[::every]
    mw = np.array(ob.matrix_world)
    pts = co @ mw[:3, :3].T + mw[:3, 3]
    return [(Vector(pts[a]), Vector(pts[b])) for a, b in up]
