# SPDX-License-Identifier: GPL-3.0-or-later
"""Buns as shapes you edit (1.2.135) and live hanging braids (1.2.136), as hair_shapes.py's hs.bun_shape(),
hs.braid_live() and friends.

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
hair()'s engine is unchanged: it traces any mesh whose root edges are creased.

A live braid is the person's own curve with one Geometry Nodes modifier, "AO Braid Weave": braid()'s three strands
(and tail locks) woven along it, smoothed and spaced as lock() does, so hair() grows from them as from braid()'s
locks, and they follow the curve's points as they move. light_while_editing(): the hair's guides only while a shape
is dragged."""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

BUN_SHAPE = "AO Bun Shape"
BUN_SHAPE_VERSION = 1
ROOT_ATTR = "hs_root"   # edges the person marked as the root (Mark Root); none: the add-on finds the root
HOPS_ATTR = "hs_hops"   # per vertex: edges from the root, written by the modifier
KIND = "hs_kind"        # on a section's collection and its shape: "bun" or "braid"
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


# ---------------------------------------------------------------- live hanging braids (1.2.136)

BRAID_WEAVE = "AO Braid Weave"
BRAID_WEAVE_VERSION = 1
TAIL_STEPS = 39   # braid()'s tail: _smooth(tail, 40), its first point the braid's end
LOCK_INSIDE = 24  # slots for a tail lock's way down inside the braid (braid(): path[::res // 12], at most 24)
LIGHT = "hs_light"  # on a hair object: the modifiers Light while editing hid, to show again


def _frame_nodes(T, tan, p, head_ok, centre):
    """braid()'s _frame(): (side, depth) at p for the tangent tan, up = from the head's middle out (else +Z)."""
    up = T.switch("VECTOR", head_ok, (0.0, 0.0, 1.0), T.vec("NORMALIZE", T.vec("SUBTRACT", p, centre)))
    raw = T.vec("CROSS_PRODUCT", tan, up)
    flat = T.cmp("LESS_THAN", T.vec("LENGTH", raw), 1e-6)
    side = T.vec("NORMALIZE", T.switch("VECTOR", flat, raw, T.vec("CROSS_PRODUCT", tan, (1.0, 0.0, 0.0))))
    return side, T.vec("NORMALIZE", T.vec("CROSS_PRODUCT", side, tan))


def _sample(T, curves, factor, index):
    n = T.node("GeometryNodeSampleCurve", mode="FACTOR", use_all_curves=False)
    T.into(n, "Curves", curves)
    T.into(n, "Factor", factor)
    T.into(n, "Curve Index", index)
    return T.sock(n.outputs, "Position")


def _clamp(T, x, lo, hi):
    return T.math("MINIMUM", T.math("MAXIMUM", x, lo), hi)


def _divmod(T, i, n):
    q = T.math("FLOOR", T.math("DIVIDE", i, n))
    return q, T.math("SUBTRACT", i, T.math("MULTIPLY", q, n))


def _rand(T, lo, hi, ident, seed, extra):
    n = T.node("FunctionNodeRandomValue", data_type="FLOAT")
    T.into(n, "Min", lo)
    T.into(n, "Max", hi)
    T.into(n, "ID", ident)
    T.into(n, "Seed", T.math("ADD", seed, extra))
    return T.sock(n.outputs, "Value")


def _lerp_vec(T, a, b, f):
    return T.vec("ADD", a, T.vec("SCALE", T.vec("SUBTRACT", b, a), scale=f))


def braid_weave_group():
    """The AO Braid Weave node group: a curve in, braid()'s three woven strands (with their radius) and tail locks
    out, for every spline of the curve, as a modifier on the person's own curve (braid_live()). The maths is
    braid()'s: the weave sped up by 1/width (widths narrowing as t^0.85), the flat face looking out from the Head's
    middle, ends eased at the tie and the elastic, the tail fanning and closing, each strand rooted on the Scalp
    under the tie, the tail locks running down inside the braid from there. Points along the braid as braid() takes
    them for the Braid along Curve button: one every 2 mm, at least 96. The random lengths and leans of the tail
    (Tail Stagger, Tail Locks) are drawn by Blender's Random Value from Seed, not Python's random: their numbers
    differ from braid()'s, their ranges are the same."""
    ng = bpy.data.node_groups.get(BRAID_WEAVE)
    if ng is not None and ng.get("hs_version", 0) >= BRAID_WEAVE_VERSION:
        return ng
    if ng is not None:
        ng.name = f"{BRAID_WEAVE} (v{ng.get('hs_version', 0)})"
    ng = bpy.data.node_groups.new(BRAID_WEAVE, "GeometryNodeTree")
    ng["hs_version"] = BRAID_WEAVE_VERSION
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    _socket(ng, "Width Top", "NodeSocketFloat", 0.014, 0.001, 1.0, "DISTANCE",
            "The strands' swing where the braid starts: the braid is about 1.8 x this across")
    _socket(ng, "Width End", "NodeSocketFloat", 0.010, 0.001, 1.0, "DISTANCE", "The same at its end (real braids narrow)")
    _socket(ng, "Weave Cycles", "NodeSocketFloat", 0.0, 0.0, 200.0,
            tip="Weave cycles along the braid (each shows three plaits a side); 0: one per 5 widths")
    _socket(ng, "Strand Thickness", "NodeSocketFloat", 0.40, 0.05, 1.0, "FACTOR",
            "Each strand's radius as a share of the width: 0.40 fat strands pressed into each other")
    _socket(ng, "Depth", "NodeSocketFloat", 0.45, 0.0, 1.0, "FACTOR",
            "How far the strands pass over and under each other, as a share of the width (0.22 reads as a rope)")
    _socket(ng, "Tail", "NodeSocketFloat", 0.05, 0.0, 1.0, "DISTANCE",
            "Loose hair past the elastic, carrying on the way the braid ends; 0: none (the braid ends at the curve's end)")
    _socket(ng, "Tail Locks", "NodeSocketInt", 4, 0, 12, tip="Thin extra locks in the tail, each its own length and lean")
    _socket(ng, "Tail Stagger", "NodeSocketFloat", 0.12, 0.0, 0.9, "FACTOR",
            "Each strand's share of the tail ends at its own length, so the tip isn't one cut")
    _socket(ng, "Tail Flare", "NodeSocketFloat", 1.6, 0.0, 5.0, tip="How wide the tail fans out past the elastic, in end widths")
    _socket(ng, "Scalp", "NodeSocketObject", tip="The hair cap: each strand starts on it, under the tie, and the tail "
            "locks run down inside the braid from there. Empty: the strands start at the curve's first point")
    _socket(ng, "Head", "NodeSocketObject", tip="The head: the braid's flat face looks out from its middle. Empty: up (+Z)")
    _socket(ng, "Seed", "NodeSocketInt", 0, 0, 100000, tip="Another draw of the tail's lengths and leans")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    T = _Tree(ng)
    gin, gout = T.node("NodeGroupInput"), T.node("NodeGroupOutput")
    G = lambda name: T.sock(gin.outputs, name)
    index = T.out("GeometryNodeInputIndex")
    sep = T.node("GeometryNodeSeparateComponents")
    T.into(sep, "Geometry", G("Geometry"))
    curve = T.sock(sep.outputs, "Curve")
    w0, w1, sr, depth, tail = G("Width Top"), G("Width End"), G("Strand Thickness"), G("Depth"), G("Tail")
    has_tail = T.cmp("GREATER_THAN", tail, 0.0)
    two_pi = 2 * math.pi

    # the head's middle (the braid's face looks out from it) and the scalp, in the curve's own space
    hinfo = T.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    T.into(hinfo, "Object", G("Head"))
    box = T.node("GeometryNodeBoundBox")
    T.into(box, "Geometry", T.sock(hinfo.outputs, "Geometry"))
    centre = T.vec("SCALE", T.vec("ADD", T.sock(box.outputs, "Min"), T.sock(box.outputs, "Max")), scale=0.5)
    hsize = T.node("GeometryNodeAttributeDomainSize", component="MESH")
    T.into(hsize, "Geometry", T.sock(hinfo.outputs, "Geometry"))
    head_ok = T.cmp("GREATER_THAN", T.sock(hsize.outputs, "Point Count"), 0, "INT")
    sinfo = T.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    T.into(sinfo, "Object", G("Scalp"))
    scalp = T.sock(sinfo.outputs, "Geometry")
    ssize = T.node("GeometryNodeAttributeDomainSize", component="MESH")
    T.into(ssize, "Geometry", scalp)
    lscalp_c = T.cmp("GREATER_THAN", T.sock(ssize.outputs, "Face Count"), 0, "INT")  # a single value: there is a scalp

    # each spline: its length, its points along the braid (braid() for Braid along Curve: one per 2 mm, at least 96)
    csize = T.node("GeometryNodeAttributeDomainSize", component="CURVE")
    T.into(csize, "Geometry", curve)
    splines = T.sock(csize.outputs, "Spline Count")
    slen = T.node("GeometryNodeSplineLength")
    res_of = lambda length: T.math("MAXIMUM", 96.0, T.math("FLOOR", T.math("DIVIDE", length, 0.002)))
    rmax = T.sock(T.stat(curve, res_of(T.sock(slen.outputs, "Length")), "CURVE").outputs, "Max")

    def per_spline(s):
        n = T.node("GeometryNodeSampleIndex", data_type="FLOAT", domain="CURVE")
        T.into(n, "Geometry", curve)
        T.into(n, "Value", T.sock(slen.outputs, "Length"))
        T.into(n, "Index", s)
        length = n.outputs[0]
        return length, res_of(length)

    def path(t, s):
        return _sample(T, curve, t, s)

    # the tails: braid()'s tail points from the end, carrying on the way the braid ends and dropping, as a curve per
    # spline, sampled by length as _smooth(tail, 40) spaces them
    tail_pts = T.node("GeometryNodePoints")
    T.into(tail_pts, "Count", T.math("MULTIPLY", splines, 64))
    ts, tq = _divmod(T, index, 64)
    tx = T.math("DIVIDE", tq, 63)
    _tl, tres = per_spline(ts)
    tend = path(1.0, ts)
    tway = T.vec("NORMALIZE", T.vec("SUBTRACT", tend, path(T.math("DIVIDE", T.math("SUBTRACT", tres, 2), T.math(
        "SUBTRACT", tres, 1)), ts)))
    drop = T.node("ShaderNodeCombineXYZ")
    T.put(T.math("MULTIPLY", T.math("MULTIPLY", tail, -0.15), T.math("MULTIPLY", tx, tx)), drop.inputs["Z"])
    tpos = T.node("GeometryNodeSetPosition")
    T.into(tpos, "Geometry", tail_pts.outputs[0])
    T.into(tpos, "Position", T.vec("ADD", T.vec("ADD", tend, T.vec("SCALE", tway, scale=T.math("MULTIPLY", tail, tx))),
                                   drop.outputs[0]))
    tcurves = T.node("GeometryNodePointsToCurves")
    T.into(tcurves, "Points", tpos.outputs[0])
    T.into(tcurves, "Curve Group ID", ts)
    T.into(tcurves, "Weight", tx)
    tails = tcurves.outputs[0]

    def tail_at(jt, s):
        """the tail's point jt (0..39), its side and depth (braid()'s _frame on the tail)"""
        p = _sample(T, tails, T.math("DIVIDE", jt, TAIL_STEPS), s)
        before = _sample(T, tails, T.math("DIVIDE", T.math("MAXIMUM", T.math("SUBTRACT", jt, 1), 0), TAIL_STEPS), s)
        after = _sample(T, tails, T.math("DIVIDE", T.math("MINIMUM", T.math("ADD", jt, 1), TAIL_STEPS), TAIL_STEPS), s)
        side, dvec = _frame_nodes(T, T.vec("NORMALIZE", T.vec("SUBTRACT", after, before)), p, head_ok, centre)
        return p, side, dvec

    def start_of(s):
        """(the path's first point, the strands' start on the scalp, whether there is a scalp)"""
        p0 = path(0.0, s)
        prox = T.node("GeometryNodeProximity", target_element="FACES")
        T.into(prox, "Geometry", scalp)
        T.into(prox, "Sample Position", p0)
        return p0, T.sock(prox.outputs, "Position"), T.sock(prox.outputs, "Is Valid")

    # ---- the three strands: per strand two root slots (on the scalp), the braid, the tail
    per = T.math("ADD", rmax, 2 + TAIL_STEPS)
    pts = T.node("GeometryNodePoints")
    T.into(pts, "Count", T.math("MULTIPLY", T.math("MULTIPLY", splines, 3), per))
    sid, j = _divmod(T, index, per)
    s, k = _divmod(T, sid, 3)
    length, res = per_spline(s)
    last = T.math("SUBTRACT", res, 1)
    jb = _clamp(T, T.math("SUBTRACT", j, 2), 0, last)
    t = T.math("DIVIDE", jb, last)
    c = path(t, s)
    before = path(T.math("DIVIDE", T.math("MAXIMUM", T.math("SUBTRACT", jb, 1), 0), last), s)
    after = path(T.math("DIVIDE", T.math("MINIMUM", T.math("ADD", jb, 1), last), last), s)
    side, dvec = _frame_nodes(T, T.vec("NORMALIZE", T.vec("SUBTRACT", after, before)), c, head_ok, centre)
    w = T.math("ADD", w0, T.math("MULTIPLY", T.math("SUBTRACT", w1, w0), T.math("POWER", t, 0.85)))
    is_root = T.cmp("LESS_THAN", j, 1.5)
    is_tail = T.cmp("GREATER_THAN", j, T.math("ADD", rmax, 1.5))
    is_body = T.logic("AND", T.logic("NOT", is_root), T.cmp("LESS_THAN", T.math("SUBTRACT", j, 2), T.math("SUBTRACT", res, 0.5)))
    is_body = T.logic("AND", is_body, T.logic("NOT", is_tail))
    inv = T.switch("FLOAT", is_body, 0.0, T.math("DIVIDE", 1.0, w))
    acc = T.node("GeometryNodeAccumulateField", data_type="FLOAT", domain="POINT")
    T.into(acc, "Value", inv)
    T.into(acc, "Group ID", sid)
    inv0, inv1 = T.math("DIVIDE", 1.0, w0), T.math("DIVIDE", 1.0, w1)
    cum = T.math("ADD", T.sock(acc.outputs, "Trailing"), T.math("MULTIPLY", T.math("SUBTRACT", inv, inv0), 0.5))
    cum_all = T.math("SUBTRACT", T.sock(acc.outputs, "Total"), T.math("MULTIPLY", T.math("ADD", inv0, inv1), 0.5))
    auto = T.math("MAXIMUM", 2.0, T.math("DIVIDE", length, T.math("MULTIPLY", T.math("ADD", w0, w1), 2.5)))
    turns = T.switch("FLOAT", T.cmp("GREATER_THAN", G("Weave Cycles"), 0.0), auto, G("Weave Cycles"))
    th = T.math("ADD", T.math("MULTIPLY", T.math("DIVIDE", T.math("MULTIPLY", turns, cum), cum_all), two_pi),
                T.math("MULTIPLY", k, two_pi / 3))
    ease = T.math("MINIMUM", 1.0, T.math("DIVIDE", t, 0.04))
    ease = T.math("MINIMUM", ease, T.switch("FLOAT", has_tail, 1.0, T.math("DIVIDE", T.math("SUBTRACT", 1.0, t), 0.05)))
    off = T.vec("ADD", T.vec("SCALE", side, scale=T.math("MULTIPLY", T.math("MULTIPLY", w, 0.5), T.math("SINE", th))),
                T.vec("SCALE", dvec, scale=T.math("MULTIPLY", T.math("MULTIPLY", w, depth),
                                                  T.math("SINE", T.math("MULTIPLY", th, 2.0)))))
    body_pos = T.vec("ADD", c, T.vec("SCALE", off, scale=ease))
    body_rad = T.math("MULTIPLY", T.math("MULTIPLY", sr, w), T.math("MULTIPLY_ADD", ease, 0.25, 0.75))
    # the root slots: from the scalp, under the gathered hair, to the tie (side and width at the path's start)
    p0, start, scalp_ok = start_of(s)
    away = T.vec("NORMALIZE", T.vec("SUBTRACT", start, p0))
    root0 = T.vec("ADD", T.vec("SUBTRACT", start, T.vec("SCALE", away, scale=0.0015)),
                  T.vec("SCALE", side, scale=T.math("MULTIPLY", T.math("MULTIPLY", w0, 0.25), T.math("SUBTRACT", k, 1))))
    root1 = T.vec("SCALE", T.vec("ADD", start, p0), scale=0.5)
    r0 = T.math("MULTIPLY", T.math("MULTIPLY", sr, w0), 0.75)
    first = T.cmp("LESS_THAN", j, 0.5)
    root_pos = T.switch("VECTOR", first, root1, root0)
    root_rad = T.switch("FLOAT", first, r0, T.math("MULTIPLY", r0, 0.8))
    # the tail slots: each strand fans out and closes to a point, its share ending at its own length
    jt = T.math("SUBTRACT", j, T.math("ADD", rmax, 1))
    u = T.math("DIVIDE", jt, TAIL_STEPS)
    stop = T.math("SUBTRACT", 1.0, T.math("MULTIPLY", T.math("MULTIPLY", G("Tail Stagger"), k),
                                          _rand(T, 0.8, 1.0, sid, G("Seed"), 0)))
    v = T.math("DIVIDE", u, stop)
    tp, tside, tdvec = tail_at(jt, s)
    a = T.math("ADD", T.math("MULTIPLY", k, two_pi / 3), 0.6)
    spread = T.math("MULTIPLY", T.math("MULTIPLY", T.math("MULTIPLY", w1, 0.5), G("Tail Flare")),
                    T.math("SINE", T.math("MULTIPLY", T.math("MINIMUM", 1.0, T.math("MULTIPLY", v, 2.2)), math.pi / 2)))
    spread = T.math("MULTIPLY", spread, T.math("SUBTRACT", 1.0, T.math("MULTIPLY", T.math("MULTIPLY", v, v), 0.7)))
    fan = T.vec("ADD", T.vec("SCALE", tside, scale=T.math("COSINE", a)), T.vec("SCALE", tdvec, scale=T.math("SINE", a)))
    tail_pos = T.vec("ADD", tp, T.vec("SCALE", fan, scale=T.math("MULTIPLY", spread, 0.6)))
    sr1 = T.math("MULTIPLY", sr, w1)
    swell = T.math("SINE", T.math("MULTIPLY", T.math("MINIMUM", T.math("MULTIPLY", v, 2.4), 1.0), math.pi / 2))
    tail_rad = T.math("ADD", T.math("MULTIPLY", T.math("ADD", T.math("MULTIPLY", sr1, 0.75), T.math("MULTIPLY", T.math(
        "MULTIPLY", sr1, 0.9), swell)), T.math("POWER", T.math("MAXIMUM", T.math("SUBTRACT", 1.0, v), 0.0), 0.8)), 0.0006)
    pos = T.switch("VECTOR", is_root, T.switch("VECTOR", is_tail, body_pos, tail_pos), root_pos)
    rad = T.switch("FLOAT", is_root, T.switch("FLOAT", is_tail, body_rad, tail_rad), root_rad)
    keep = T.logic("OR", is_body, T.logic("AND", is_root, scalp_ok))
    keep = T.logic("OR", keep, T.logic("AND", T.logic("AND", is_tail, has_tail), T.cmp("LESS_EQUAL", u, T.math(
        "ADD", stop, 1e-6))))
    strands = _to_curves(T, pts.outputs[0], pos, rad, keep, sid, j, count=_own_count)

    # ---- the tail locks: from the scalp down inside the braid (with a scalp), out through the elastic
    locks_n = G("Tail Locks")
    slots = 1 + LOCK_INSIDE + 1 + 10
    lpts = T.node("GeometryNodePoints")
    lcount = T.math("MULTIPLY", T.math("MULTIPLY", splines, locks_n), slots)
    T.into(lpts, "Count", T.switch("FLOAT", has_tail, 0.0, lcount))
    lid, q = _divmod(T, index, slots)
    ls, m = _divmod(T, lid, T.math("MAXIMUM", locks_n, 1))
    llen, lres = per_spline(ls)
    llast = T.math("SUBTRACT", lres, 1)
    seed = G("Seed")
    reach = _rand(T, 0.5, 1.05, lid, seed, 1)
    angle = T.math("DIVIDE", T.math("MULTIPLY", T.math("ADD", m, _rand(T, -0.3, 0.3, lid, seed, 2)), two_pi),
                   T.math("MAXIMUM", locks_n, 1))
    lean = T.math("MULTIPLY", w1, _rand(T, 0.3, 0.9, lid, seed, 3))
    tip_r = (T.math("MULTIPLY", w1, 0.17), T.math("MULTIPLY", T.math("MULTIPLY", w1, 0.3), _rand(T, 0.7, 1.1, lid, seed, 4)),
             0.0005)
    lp0, lstart, lscalp = start_of(ls)
    step = T.math("MAXIMUM", 1.0, T.math("FLOOR", T.math("DIVIDE", lres, 12)))
    in_pos = T.math("MULTIPLY", step, T.math("SUBTRACT", q, 1))  # path[::step]
    inside_pos = T.switch("VECTOR", T.cmp("LESS_THAN", q, 0.5),
                          T.switch("VECTOR", T.cmp("GREATER_THAN", q, LOCK_INSIDE + 0.5),
                                   path(T.math("DIVIDE", _clamp(T, in_pos, 0, llast), llast), ls), path(1.0, ls)),
                          T.vec("SUBTRACT", lstart, T.vec("SCALE", T.vec("NORMALIZE", T.vec("SUBTRACT", lstart, lp0)),
                                                          scale=0.0015)))
    in_keep = T.logic("AND", lscalp, T.logic("OR", T.cmp("LESS_THAN", q, 0.5), T.logic(
        "OR", T.cmp("GREATER_THAN", q, LOCK_INSIDE + 0.5), T.cmp("LESS_THAN", in_pos, T.math("SUBTRACT", lres, 0.5)))))
    q2 = T.math("SUBTRACT", q, LOCK_INSIDE + 2)  # the tail part: braid()'s range(0, 40, 4)
    ljt = T.math("MULTIPLY", q2, 4)
    lu = T.math("DIVIDE", ljt, TAIL_STEPS)
    kept = T.math("MINIMUM", 10.0, T.math("ADD", T.math("FLOOR", T.math("DIVIDE", T.math("MULTIPLY", reach, TAIL_STEPS),
                                                                                4)), 1))
    ltp, lside, ldvec = tail_at(ljt, ls)
    lfan = T.vec("ADD", T.vec("SCALE", lside, scale=T.math("COSINE", angle)), T.vec("SCALE", ldvec, scale=T.math("SINE", angle)))
    out_pos = T.vec("ADD", ltp, T.vec("SCALE", lfan, scale=T.math("MULTIPLY", lean, T.math(
        "SINE", T.math("MULTIPLY", T.math("MINIMUM", 1.0, T.math("MULTIPLY", lu, 1.5)), math.pi / 2)))))
    x = T.math("MULTIPLY", T.math("DIVIDE", q2, T.math("MAXIMUM", T.math("SUBTRACT", kept, 1), 1)), 2.0)  # _radii()
    out_rad = T.switch("FLOAT", T.cmp("LESS_THAN", x, 1.0),
                       T.math("ADD", tip_r[1], T.math("MULTIPLY", T.math("SUBTRACT", tip_r[2], tip_r[1]), T.math("SUBTRACT", x, 1))),
                       T.math("ADD", tip_r[0], T.math("MULTIPLY", T.math("SUBTRACT", tip_r[1], tip_r[0]), x)))
    is_out = T.cmp("GREATER_THAN", q, LOCK_INSIDE + 1.5)
    out_keep = T.logic("AND", T.logic("AND", is_out, T.cmp("LESS_EQUAL", lu, T.math("ADD", reach, 1e-6))),
                       T.logic("NOT", T.logic("AND", lscalp, T.cmp("LESS_THAN", q2, 0.5))))
    lkeep = T.logic("AND", T.cmp("GREATER_THAN", kept, 1.5),
                    T.switch("BOOLEAN", is_out, in_keep, out_keep))
    # lock(): from the scalp, as many points as it was given and 8 more; without, 24
    lcount = lambda T: T.switch("INT", lscalp_c, 24, _own_count(T, 9))
    locks = _to_curves(T, lpts.outputs[0], T.switch("VECTOR", is_out, inside_pos, out_pos),
                       T.switch("FLOAT", is_out, 0.0008, out_rad), lkeep, lid, q, count=lcount, by_index=False)
    join = T.node("GeometryNodeJoinGeometry")
    T.put(locks, join.inputs[0])
    T.put(strands, join.inputs[0])
    T.put(join.outputs[0], gout.inputs[0])
    return ng


def _to_curves(T, points, pos, rad, keep, group, order, count=None, by_index=True):
    """points placed and sized, the ones not kept left out, then one curve per group, in order. count (a field on
    the curves, the curve's own point count as Points of Curve's Total): then smoothed through its points and spaced
    evenly by length to that many, as lock() does with every strand braid() makes. by_index: each point keeps the
    radius of the point with its number (lock() with as many points as it was given), else the radius where it
    lands."""
    setp = T.node("GeometryNodeSetPosition")
    T.into(setp, "Geometry", points)
    T.into(setp, "Position", pos)
    capt = T.node("GeometryNodeCaptureAttribute", domain="POINT")
    for kind, name in (("FLOAT", "Radius"), ("BOOLEAN", "Keep"), ("FLOAT", "Group"), ("FLOAT", "Order")):
        capt.capture_items.new(kind, name)
    T.into(capt, "Geometry", setp.outputs[0])
    for name, value in (("Radius", rad), ("Keep", keep), ("Group", group), ("Order", order)):
        T.into(capt, name, value)
    drop = T.node("GeometryNodeDeleteGeometry", domain="POINT", mode="ALL")
    T.into(drop, "Geometry", capt.outputs[0])
    T.into(drop, "Selection", T.logic("NOT", T.sock(capt.outputs, "Keep")))
    radius = T.store(drop.outputs[0], "radius", T.sock(capt.outputs, "Radius"))
    curves = T.node("GeometryNodePointsToCurves")
    T.into(curves, "Points", radius)
    T.into(curves, "Curve Group ID", T.sock(capt.outputs, "Group"))
    T.into(curves, "Weight", T.sock(capt.outputs, "Order"))
    if count is None:
        return curves.outputs[0]
    kind = T.node("GeometryNodeCurveSplineType", spline_type="CATMULL_ROM")
    T.into(kind, "Curve", curves.outputs[0])
    res = T.node("GeometryNodeSetSplineResolution")
    T.into(res, "Curve", kind.outputs[0])
    T.into(res, "Resolution", 16)
    even = T.node("GeometryNodeResampleCurve")
    T.into(even, "Curve", res.outputs[0])
    T.into(even, "Mode", "Count")
    T.into(even, "Count", count(T))
    poly = T.node("GeometryNodeCurveSplineType", spline_type="POLY")
    T.into(poly, "Curve", even.outputs[0])
    if not by_index:
        return poly.outputs[0]
    # lock() keeps each point's radius by its number, not where it lands along the strand: the same counts, the same
    # order, so the point with the same index
    keep_r = T.node("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT")
    T.into(keep_r, "Geometry", curves.outputs[0])
    T.into(keep_r, "Value", T.attr("radius"))
    T.into(keep_r, "Index", T.out("GeometryNodeInputIndex"))
    return T.store(poly.outputs[0], "radius", keep_r.outputs[0])


def _own_count(T, extra=0):
    """(on the curves) each curve's point count, plus extra"""
    total = T.sock(T.node("GeometryNodePointsOfCurve").outputs, "Total")
    return total if not extra else T.math("ADD", total, extra)


def weave_modifier(ob):
    """The AO Braid Weave modifier of a live braid's curve, else None."""
    if ob is None or ob.type != "CURVE":
        return None
    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.name.startswith(BRAID_WEAVE)), None)


def braid_live(name, curve, width=(0.014, 0.010), weave=0.0, strand_radius=0.40, depth=0.45, tail=0.05, tail_locks=4,
               tail_stagger=0.12, tail_flare=1.6, scalp=None, head=None, collection=None, seed=0, tubes=True):
    """A hanging braid that stays live: the AO Braid Weave modifier on the person's own curve (braid() along it, from
    its first point at the tie to its last at the elastic, then the tail). The curve stays visible, moves into its
    own section (collection, default `name`, made under the project's collection), and the hair (hair(), the
    section's) grows from the woven strands: drag a point and the braid weaves again along it, with no script
    running. The settings are the modifier's inputs (setting(weave_modifier(curve), "Tail", 0.08)). width: one
    number or (top, end); weave: cycles, 0 one per 5 widths; scalp: the hair cap (roots on it); head: the braid's
    face looks out from its middle. tubes: show the strands as tubes (preview(): the hair ignores them).
    Returns the curve."""
    if curve.type != "CURVE":
        raise ValueError(f"{curve.name} is not a curve")
    coll = bpy.data.collections.get(collection or name)
    if coll is None:
        coll = bpy.data.collections.new(collection or name)
        _sections_parent().children.link(coll)
    coll[KIND] = "braid"
    for c in list(curve.users_collection):
        c.objects.unlink(curve)
    coll.objects.link(curve)
    curve[KIND] = "braid"
    w0, w1 = (width, width) if isinstance(width, (int, float)) else (float(width[0]), float(width[-1]))
    md = weave_modifier(curve) or curve.modifiers.new("Braid Weave", "NODES")
    md.node_group = braid_weave_group()
    md.show_in_editmode = True
    md.show_on_cage = False
    for k, v in (("Width Top", w0), ("Width End", w1), ("Weave Cycles", float(weave)), ("Strand Thickness", strand_radius),
                 ("Depth", depth), ("Tail", tail), ("Tail Locks", int(tail_locks)), ("Tail Stagger", tail_stagger),
                 ("Tail Flare", tail_flare), ("Seed", int(seed))):
        setting(md, k, v)
    if scalp is not None:
        setting(md, "Scalp", scalp)
    if head is not None:
        setting(md, "Head", head)
    while curve.modifiers[0] != md:  # first: the tubes (preview) go after it
        bpy.context.view_layer.objects.active = curve
        with bpy.context.temp_override(object=curve):
            bpy.ops.object.modifier_move_up(modifier=md.name)
    if tubes:
        _hs().preview(coll.name, on=True)
    return curve


def braid_length(curve, depsgraph=None):
    """The longest woven strand of a live braid (hair()'s points along each: one per 2.5 mm)."""
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    ev = curve.evaluated_get(dg)
    geo = ev.evaluated_geometry()  # held: the curves below are its
    cv = geo.curves
    if cv is None or not len(cv.points):
        return 0.0
    pos = np.empty(3 * len(cv.points))
    cv.attributes["position"].data.foreach_get("vector", pos)
    pos = pos.reshape(-1, 3)
    total = 0.0
    for c in cv.curves:
        p = pos[c.first_point_index:c.first_point_index + c.points_length]
        total = max(total, float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()))
    return total


def light_while_editing(hair_objects, light):
    """Light while editing: hair shows its guides only (every modifier after Shapes to Hair hidden in the viewport),
    or again as it was. Only the modifiers that were showing are hidden, and only those come back (kept on the hair
    object as hs_light). Returns the hair objects changed."""
    changed = []
    for ob in hair_objects:
        if light and LIGHT not in ob:
            hid = [m.name for m in ob.modifiers[1:] if m.show_viewport]
            if hid:
                for name in hid:
                    ob.modifiers[name].show_viewport = False
                ob[LIGHT] = hid
                changed.append(ob)
        elif not light and LIGHT in ob:
            for name in ob[LIGHT]:
                if name in ob.modifiers:
                    ob.modifiers[name].show_viewport = True
            del ob[LIGHT]
            changed.append(ob)
    return changed
