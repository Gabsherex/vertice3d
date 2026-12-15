"""Mesh builders for refining a reference base into a real character, in plain Python.

Each builder returns a Vértice `mesh` object (own vertices and faces, CCW from outside):
- loft: stacked elliptical rings (cx, cy, z, rx, ry), bottom to top, with poles. Bodies, heads.
- sweep: elliptical rings along a 3D path, each ring (a, b) wide; `flat` orients the a-axis.
  Limbs, fingers, feathers, tails, crests, beaks.
- ellipsoid: a loft shortcut for eyes, buns and small volumes, with optional squash.
Profiles come from `reference.measure` so the volumes follow the drawing instead of guesses.
"""

import math


def _mesh(verts, faces, mat, **extra):
    return {"type": "mesh", "mat": mat, "smooth": True,
            "vertices": [[round(c, 4) for c in v] for v in verts], "faces": faces, **extra}


def loft(rings, mat, n=32, caps=True, **extra):
    verts, faces = [], []
    if caps:
        cx, cy, z, *_ = rings[0]
        verts.append((cx, cy, z - 1e-4))
    start = len(verts)
    for cx, cy, z, rx, ry in rings:
        for i in range(n):
            t = math.tau * i / n
            verts.append((cx + rx * math.cos(t), cy + ry * math.sin(t), z))
    for r in range(len(rings) - 1):
        a, b = start + r * n, start + (r + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append([a + i, a + j, b + j, b + i])
    if caps:
        for i in range(n):
            faces.append([0, start + (i + 1) % n, start + i])
        cx, cy, z, *_ = rings[-1]
        top = len(verts)
        verts.append((cx, cy, z + 1e-4))
        last = start + (len(rings) - 1) * n
        for i in range(n):
            faces.append([last + i, last + (i + 1) % n, top])
    return _mesh(verts, faces, mat, **extra)


def ellipsoid(centre, radii, mat, n=24, rows=12, squash=0.0, **extra):
    """squash > 0 flattens the bottom half (a sitting bun, a cheek)."""
    cx, cy, cz = centre
    rx, ry, rz = radii
    rings = []
    for k in range(1, rows):
        phi = math.pi * k / rows - math.pi / 2
        s = math.cos(phi)
        z = math.sin(phi) * rz * (1 - squash if phi < 0 else 1)
        rings.append((cx, cy, cz + z, rx * s, ry * s))
    return loft(rings, mat, n, **extra)


def _norm(v):
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return [c / length for c in v]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def sweep(path, widths, mat, n=12, flat=None, caps=True, **extra):
    """path: points; widths: (a, b) per point (b defaults to a); flat: vector for the a-axis."""
    pts = [list(p) for p in path]
    widths = [(w, w) if isinstance(w, (int, float)) else tuple(w) for w in widths]
    verts, faces = [], []
    rings = []
    for k, p in enumerate(pts):
        nxt, prv = pts[min(k + 1, len(pts) - 1)], pts[max(k - 1, 0)]
        tan = _norm([nxt[i] - prv[i] for i in range(3)])
        ref = flat or ([0, 0, 1] if abs(tan[2]) < 0.9 else [1, 0, 0])
        side = _norm(_cross(tan, _cross(ref, tan)))  # ref projected on the ring plane
        up = _norm(_cross(tan, side))
        a, b = widths[k]
        ring = []
        for i in range(n):
            t = math.tau * i / n
            c, s = a * math.cos(t), b * math.sin(t)
            ring.append(len(verts))
            verts.append([p[j] + c * side[j] + s * up[j] for j in range(3)])
        rings.append(ring)
    for ra, rb in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            faces.append([ra[i], ra[j], rb[j], rb[i]])
    if caps:
        for ring, end, sign in ((rings[0], pts[0], 1), (rings[-1], pts[-1], -1)):
            pole = len(verts)
            verts.append(end)
            for i in range(n):
                j = (i + 1) % n
                faces.append([ring[j], ring[i], pole] if sign > 0 else [ring[i], ring[j], pole])
    return _mesh(verts, faces, mat, **extra)


def mirror_x(obj):
    """Mirror copy across X with faces flipped so normals stay outward."""
    out = dict(obj)
    out["vertices"] = [[-x, y, z] for x, y, z in obj["vertices"]]
    out["faces"] = [f[::-1] for f in obj["faces"]]
    return out


def shell(obj, faces, mat, offset=0.004, **extra):
    """A painted patch: the chosen faces of `obj`, lifted along the vertex normals.
    Keeps the base closed (no seams) while colour regions sit on top of it."""
    V = obj["vertices"]
    acc = [[0.0, 0.0, 0.0] for _ in V]
    for f in obj["faces"]:
        a, b, c = (V[i] for i in f[:3])
        nrm = _cross([b[j] - a[j] for j in range(3)], [c[j] - a[j] for j in range(3)])
        for i in f:
            for j in range(3):
                acc[i][j] += nrm[j]
    ids = sorted({i for f in faces for i in f})
    m = {v: k for k, v in enumerate(ids)}
    verts = []
    for i in ids:
        nrm = _norm(acc[i])
        verts.append([V[i][j] + nrm[j] * offset for j in range(3)])
    return _mesh(verts, [[m[i] for i in f] for f in faces], mat, **extra)
