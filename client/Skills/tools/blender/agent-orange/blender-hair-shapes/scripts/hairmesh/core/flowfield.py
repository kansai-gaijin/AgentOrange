# SPDX-License-Identifier: GPL-3.0-or-later
"""The way the hair runs over a hair reference mesh (a sculpt or a generated model), per vertex, as an axis (no sign).

Two things on the mesh show it, and both go in as tensors, so a direction and its reverse count the same:
- the strokes painted in its texture: generated hair (Hunyuan, Tripo, Meshy) carries strand streaks in its colour map
  even where the surface is smooth. Along a streak the brightness changes least, so the structure tensor of the image
  (its gradients, blurred) has its minor eigenvector along the strands; how much the two eigenvalues differ says how
  sure it is. Each face corner reads the tensor at its UV and carries that direction onto the face in 3D.
- the grooves sculpted in its surface: across a lock the normal turns fast, along it slowly. The tensor of the
  normal's change over each vertex's edges has its major eigenvector across the lock; the hair runs at right angles
  to it, in the tangent plane.
Each vertex's tensors are summed, averaged with its neighbours a few times (tensors average without the sign
problem of vectors), and the major eigenvector is the axis, the eigenvalue gap its strength.
A weak pull straight down breaks ties where neither says anything.

The idea of reading painted streaks and sculpted ridges this way comes from vibegameengine/mesh-2-hair (MIT), which
uses a 3x3 Sobel tensor on the texture and the normal-change tensor on the 1-ring. This is our own numpy version:
a blurred tensor over the whole image, every face corner, and tensor smoothing instead of vector smoothing.
Pure numpy: no bpy here."""
import numpy as np


def _box(a, r, axis):
    """a box blur of radius r along an axis (cumulative sums, edges clamped)"""
    if r < 1:
        return a
    n = a.shape[axis]
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis, dtype=np.float64)
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def _blur(a, sigma):
    """near-Gaussian blur: three box passes each way"""
    r = max(1, int(round(sigma * 0.9)))
    for _ in range(3):
        a = _box(_box(a, r, 0), r, 1)
    return a


def image_tensor(luma, sigma=3.0):
    """the structure tensor of a 2D brightness image (rows bottom to top, as Blender stores pixels): Jxx, Jxy, Jyy,
    each blurred over about sigma pixels"""
    L = luma.astype(np.float32)
    p = np.pad(L, 1, mode='edge')
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    return _blur(gx * gx, sigma), _blur(gx * gy, sigma), _blur(gy * gy, sigma)


def texture_tensors(J, P, F, UVF):
    """per-vertex tensors (n, 3, 3) from the painted streaks. J: image_tensor(); P: (n, 3) vertex positions;
    F: (tris, 3) vertex indices; UVF: (tris, 3, 2) the UVs of the triangles' corners (a vertex on a UV seam has one
    per side)"""
    Jxx, Jxy, Jyy = J
    nverts = len(P)
    uv = UVF.reshape(-1, 2)
    corner_face = np.repeat(np.arange(len(F)), 3)
    corner_vert = F.reshape(-1)
    H, W = Jxx.shape
    x = np.clip((uv[:, 0] % 1.0) * W - 0.5, 0, W - 1).round().astype(np.int64)
    y = np.clip((uv[:, 1] % 1.0) * H - 0.5, 0, H - 1).round().astype(np.int64)
    a, b, c = Jxx[y, x], Jxy[y, x], Jyy[y, x]
    tr = a + c
    disc = np.sqrt((a - c) ** 2 + 4 * b * b)
    coh = np.where(tr > 1e-8, disc / np.maximum(tr, 1e-8), 0.0)   # 0 no streak .. 1 clean streak
    l2 = 0.5 * (tr - disc)                                          # the minor eigenvalue: along the streak
    ex, ey = b, l2 - a
    flat = np.hypot(ex, ey) < 1e-12
    ex = np.where(flat, l2 - c, ex)
    ey = np.where(flat, b, ey)
    n = np.hypot(ex, ey)
    ok = n > 1e-12
    du = np.where(ok, ex / np.maximum(n, 1e-12), 0.0) / W           # pixels to UV units
    dv = np.where(ok, ey / np.maximum(n, 1e-12), 0.0) / H
    # each face's map from UV to 3D, from its first triangle
    p0, p1, p2 = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    t0, t1, t2 = UVF[:, 0], UVF[:, 1], UVF[:, 2]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = t1 - t0, t2 - t0
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    good = np.abs(det) > 1e-14
    inv = np.where(good, 1.0 / np.where(good, det, 1.0), 0.0)[:, None]
    Tu = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * inv
    Tv = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * inv
    f = corner_face
    d3 = Tu[f] * du[:, None] + Tv[f] * dv[:, None]
    ln = np.linalg.norm(d3, axis=1)
    w = np.where((ln > 1e-12) & good[f], coh, 0.0)
    d3 = d3 / np.maximum(ln, 1e-12)[:, None]
    return _accumulate(d3, w, corner_vert, nverts)


def _accumulate(d, w, idx, n):
    """sum over items of w * d d^T into n vertices, normalised by the summed weight count"""
    T = np.zeros((n, 3, 3))
    for i in range(3):
        for j in range(i, 3):
            s = np.bincount(idx, weights=w * d[:, i] * d[:, j], minlength=n)
            T[:, i, j] = s
            T[:, j, i] = s
    cnt = np.bincount(idx, minlength=n).astype(float)
    return T / np.maximum(cnt, 1.0)[:, None, None]


def groove_tensors(P, N, E):
    """per-vertex tensors from the sculpted grooves: the hair runs where the normal turns least. E: (edges, 2)"""
    n = len(P)
    i = np.concatenate([E[:, 0], E[:, 1]])
    j = np.concatenate([E[:, 1], E[:, 0]])
    dn = N[j] - N[i]
    dn = dn - (dn * N[i]).sum(1, keepdims=True) * N[i]
    el = np.maximum(np.linalg.norm(P[j] - P[i], axis=1), 1e-9)
    dn = dn / el[:, None]                                           # the normal's turn per metre: curvature
    C = _accumulate(dn, np.ones(len(i)), i, n)
    w, v = np.linalg.eigh(C)                                        # ascending: ~0 (the normal), along, across
    across = v[:, :, 2]
    along = np.cross(N, across)
    ln = np.linalg.norm(along, axis=1)
    along = along / np.maximum(ln, 1e-12)[:, None]
    aniso = np.where(w[:, 2] + w[:, 1] > 1e-12, (w[:, 2] - w[:, 1]) / np.maximum(w[:, 2] + w[:, 1], 1e-12), 0.0)
    aniso = np.where(ln > 1e-12, aniso, 0.0)
    return aniso[:, None, None] * along[:, :, None] * along[:, None, :]


def smooth(T, E, passes=4):
    """each vertex's tensor averaged with its neighbours', passes times"""
    n = len(T)
    i = np.concatenate([E[:, 0], E[:, 1]])
    j = np.concatenate([E[:, 1], E[:, 0]])
    deg = np.bincount(i, minlength=n).astype(float)
    flat = T.reshape(n, 9)
    for _ in range(passes):
        s = np.stack([np.bincount(i, weights=flat[j, k], minlength=n) for k in range(9)], 1)
        flat = (flat + s) / (1.0 + deg)[:, None]
    return flat.reshape(n, 3, 3)


def axes(T, N, down=(0.0, 0.0, -1.0), tie=1e-3):
    """the hair's axis at each vertex (unit, in the tangent plane) and how sure (0..1): the major eigenvector of the
    tensor in the tangent plane, a weak pull along `down` added to break ties"""
    g = np.asarray(down, float)[None].repeat(len(N), 0)
    g = g - (g * N).sum(1, keepdims=True) * N
    gl = np.linalg.norm(g, axis=1)
    g = np.where(gl[:, None] > 1e-9, g / np.maximum(gl, 1e-9)[:, None], 0.0)
    scale = np.maximum(np.trace(T, axis1=1, axis2=2), 1e-12)
    T = T + (tie * scale)[:, None, None] * g[:, :, None] * g[:, None, :]
    Pn = np.eye(3)[None] - N[:, :, None] * N[:, None, :]
    T = Pn @ T @ Pn
    w, v = np.linalg.eigh(T)
    a = v[:, :, 2]
    sure = np.where(w[:, 2] > 1e-15, (w[:, 2] - w[:, 1]) / np.maximum(w[:, 2] + w[:, 1], 1e-15), 0.0)
    return a, sure


def _otsu(x, bins=256):
    """the threshold that best splits x in two"""
    h, edges = np.histogram(x, bins)
    c = (edges[:-1] + edges[1:]) * 0.5
    w0 = np.cumsum(h)
    w1 = w0[-1] - w0
    m0 = np.cumsum(h * c) / np.maximum(w0, 1)
    m1 = ((h * c).sum() - np.cumsum(h * c)) / np.maximum(w1, 1)
    return c[int(np.argmax(w0 * w1 * (m0 - m1) ** 2))]


def components(mask, E):
    """a label per vertex: vertices of `mask` joined by edges share one (hook and compress)"""
    n = len(mask)
    lab = np.arange(n)
    e = E[mask[E[:, 0]] & mask[E[:, 1]]]
    while True:
        a, b = lab[e[:, 0]], lab[e[:, 1]]
        hi, lo = np.maximum(a, b), np.minimum(a, b)
        diff = hi != lo
        if not diff.any():
            return lab
        np.minimum.at(lab, hi[diff], lo[diff])
        while True:
            nxt = lab[lab]
            if (nxt == lab).all():
                break
            lab = nxt


def drop_small(mask, P, F, E, min_area):
    """mask without its patches smaller than min_area (m²): painted lashes, a lip line, a seam's stray bit"""
    if min_area <= 0 or not mask.any():
        return mask
    a = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 6.0
    va = np.bincount(F.reshape(-1), weights=np.repeat(a, 3), minlength=len(P))
    lab = components(mask, E)
    area = np.bincount(lab[mask], weights=va[mask], minlength=len(P))
    return mask & (area[lab] >= min_area)


def hair_vertices(J, P, F, UVF, E, passes=20, rings=6, min_area=0.0003):
    """which vertices are hair: where the colour map has painted streaks. Skin, a face, a bust are smooth there and hair
    is not, so the streak strength (the root of the tensor's gradient energy times its coherence, per triangle, at its
    middle) averaged over neighbours splits them; Otsu's threshold sets the line. Bright bands where the map's UV islands
    end (the padding's edge reads as a streak) are thin, so taking `rings` rings of vertices off and putting them back
    (an opening) removes them and the edges of eyes and lips, and keeps every lock wider than that. Where the two
    sides' mean strengths differ less than threefold there is only one kind (a mesh of hair alone): all of it is hair.
    Run it on the whole mesh: a region of hair alone would be split in two. Patches under min_area (3 cm²) go."""
    Jxx, Jxy, Jyy = J
    H, W = Jxx.shape
    uv = UVF.mean(1)
    x = np.clip((uv[:, 0] % 1.0) * W, 0, W - 1).astype(np.int64)
    y = np.clip((uv[:, 1] % 1.0) * H, 0, H - 1).astype(np.int64)
    a, b, c = Jxx[y, x], Jxy[y, x], Jyy[y, x]
    tr = a + c
    coh = np.sqrt((a - c) ** 2 + 4 * b * b) / np.maximum(tr, 1e-12)
    s = np.sqrt(np.maximum(tr, 0)) * coh
    n = len(P)
    cnt = np.maximum(np.bincount(F.reshape(-1), minlength=n), 1)
    v = np.bincount(F.reshape(-1), weights=np.repeat(s, 3), minlength=n) / cnt
    i = np.concatenate([E[:, 0], E[:, 1]])
    j = np.concatenate([E[:, 1], E[:, 0]])
    deg = np.bincount(i, minlength=n)
    for _ in range(passes):
        v = (v + np.bincount(i, weights=v[j], minlength=n)) / (1 + deg)
    t = _otsu(v)
    m = v > t
    lo, hi = v[~m].mean() if (~m).any() else 0.0, v[m].mean() if m.any() else 0.0
    if hi < 3 * max(lo, 1e-12):                                     # one kind only (a hair-only mesh): all hair
        return np.ones(n, bool)
    for _ in range(rings):                                          # erode: a vertex stays if all its neighbours are hair
        m = m & (np.bincount(i, weights=~m[j], minlength=n) == 0)
    for _ in range(rings):                                          # dilate back
        m = m | (np.bincount(i, weights=m[j], minlength=n) > 0)
    return drop_small(m, P, F, E, min_area)


def field(P, N, E, tex=None, groove=0.5, passes=4):
    """the hair's axis per vertex and how sure. tex: texture_tensors() or None; groove: the weight of the sculpted
    grooves against the painted streaks"""
    T = np.zeros((len(P), 3, 3))
    if tex is not None:
        T = T + tex
    if groove > 0:
        T = T + groove * groove_tensors(P, N, E)
    T = smooth(T, E, passes)
    return axes(T, N)
