"""Girl from examples/refs/girl.jpg: the reference fixes proportions, every part is modelled.

python examples/refs/girl.py  ->  examples/refs/girl.json
"""
import json, math, sys
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from vertice import reference as R, sculpt as S

front, side = R.sheet(HERE / "girl.jpg")
X, Y = R.measure(front), R.measure(side, facing="left")
CY = sum(sum(Y(z)) / 2 for z in (0.3, 0.34, 0.38)) / 3     # body centre in depth, from the profile
HY, HZ = sum(Y(0.65)) / 2, 0.70                              # head centre
o = {}

# ---- head: rounder chin, wide cheeks ----
def head_r(z):
    t = (z - HZ) / (0.215 if z >= HZ else 0.225)
    s = math.sqrt(max(0.0, 1 - t * t))
    return (0.235 * (s if z >= HZ else s ** 0.8), 0.2 * (s if z >= HZ else s ** 0.85))
rings = [(0, HY, z, *head_r(z)) for z in (0.48 + 0.44 * k / 30 for k in range(1, 30))]
o["head"] = S.loft(rings, "skin", 36)

def face_y(x, z):
    rx, ry = head_r(z)
    return HY - ry * math.sqrt(max(0.0, 1 - (x / rx) ** 2))

# Hair: shell over the top and back of the head, curls by displacement.
V, F = o["head"]["vertices"], o["head"]["faces"]
keep = []
for f in F:
    x, y, z = (sum(V[i][j] for i in f) / len(f) for j in range(3))
    line = 0.795 - 0.12 * min(1.0, (abs(x) / 0.2) ** 2)
    if z > line or (y > HY + 0.02 and z > 0.57) or (abs(x) > 0.19 and z > 0.64 and y > HY - 0.06):
        keep.append(f)
ids = sorted({i for f in keep for i in f}); m = {v: k for k, v in enumerate(ids)}
grow = []
for i in ids:
    x, y, z = V[i]
    d = [x, y - HY, z - HZ]; L = math.sqrt(sum(c * c for c in d)) or 1
    grow.append([x + d[0] / L * 0.018, y + d[1] / L * 0.018, z + d[2] / L * 0.018])
o["hair"] = {"type": "mesh", "mat": "hair", "smooth": True, "vertices": grow,
             "faces": [[m[i] for i in f] for f in keep],
             "mods": [{"op": "subdiv", "levels": 1}, {"op": "displace", "strength": 0.012, "scale": 0.03}]}

# Buns with curls and striped hair ties.
for sx, tag in ((-1, "l"), (1, "r")):
    o[f"bun_{tag}"] = S.ellipsoid((sx * 0.235, HY + 0.03, 0.86), (0.108, 0.1, 0.105), "hair", 28, 14,
                                  mods=[{"op": "subdiv", "levels": 1}, {"op": "displace", "strength": 0.03, "scale": 0.035}])
    for k, (dx, mat) in enumerate(((0.0, "tie_a"), (0.011, "tie_b"), (0.022, "tie_c"))):
        x = sx * (0.14 + dx)
        ring = [(x, HY + 0.03 + 0.062 * math.cos(t), 0.815 + 0.062 * math.sin(t))
                for t in (math.tau * i / 24 for i in range(25))]
        o[f"tie_{tag}{k}"] = S.sweep(ring, [0.009] * 25, mat, 8, caps=False)
    o[f"ear_{tag}"] = S.ellipsoid((sx * 0.232, HY + 0.01, 0.635), (0.028, 0.03, 0.045), "skin", 16, 8)

# ---- face ----
for sx, tag in ((-1, "l"), (1, "r")):
    x, z = sx * 0.1, 0.603
    y = face_y(x, z)
    o[f"eye_{tag}"] = S.ellipsoid((x, y + 0.012, z), (0.056, 0.03, 0.058), "white", 24, 12)
    o[f"iris_{tag}"] = S.ellipsoid((x * 0.98, y - 0.012, z - 0.004), (0.043, 0.014, 0.046), "iris", 22, 10)
    o[f"pupil_{tag}"] = S.ellipsoid((x * 0.98, y - 0.022, z - 0.004), (0.022, 0.008, 0.024), "ink", 16, 8)
    o[f"shine_{tag}"] = S.ellipsoid((x * 0.98 - 0.014, y - 0.028, z + 0.016), (0.011, 0.004, 0.012), "white", 10, 6)
    o[f"brow_{tag}"] = S.sweep([(x - 0.03, face_y(x - 0.03, 0.675) - 0.004, 0.672), (x, face_y(x, 0.683) - 0.006, 0.684),
                                (x + 0.03, face_y(x + 0.03, 0.676) - 0.004, 0.676)], [0.006, 0.008, 0.004], "hair", 8)
    lash = [(x + sx * 0.05, y - 0.005, z + 0.03), (x + sx * 0.068, y + 0.005, z + 0.045)]
    o[f"lash_{tag}"] = S.sweep(lash, [0.006, 0.002], "ink", 6)
    bx = sx * 0.135
    o[f"blush_{tag}"] = S.ellipsoid((bx, face_y(bx, 0.55) + 0.004, 0.55), (0.04, 0.008, 0.028), "blush", 16, 6)
o["nose"] = S.ellipsoid((0, face_y(0, 0.565) - 0.004, 0.565), (0.016, 0.012, 0.012), "skin", 12, 6)
o["mouth"] = S.sweep([(x, face_y(x, 0.53) - 0.003, 0.53 - 0.012 * (1 - (x / 0.025) ** 2)) for x in (-0.025, -0.012, 0, 0.012, 0.025)],
                     [0.004] * 5, "mouth", 6)

# ---- body ----
o["neck"] = S.loft([(0, CY + 0.01, z, 0.042, 0.04) for z in (0.44, 0.48, 0.52)], "skin", 16)
shirt = [(0.255, 0.113, 0.08), (0.29, 0.104, 0.076), (0.33, 0.094, 0.072), (0.37, 0.088, 0.071), (0.405, 0.09, 0.071),
         (0.43, 0.096, 0.068), (0.452, 0.08, 0.058), (0.468, 0.048, 0.046)]
o["shirt"] = S.loft([(0, CY, z, rx, ry) for z, rx, ry in shirt], "shirt", 32)
o["belt"] = S.loft([(0, CY, z, 0.1, 0.077) for z in (0.312, 0.322, 0.334)], "belt", 32, caps=False)
o["buckle"] = S.ellipsoid((0, CY - 0.078, 0.323), (0.022, 0.007, 0.015), "buckle", 12, 6)
for k, z in enumerate((0.415, 0.385, 0.355)):
    o[f"button_{k}"] = S.ellipsoid((-0.012, CY - 0.073, z), (0.008, 0.004, 0.008), "belt", 10, 5)
o["scarf_band"] = S.sweep([(-0.055, CY - 0.01, 0.468), (-0.03, CY - 0.05, 0.462), (0, CY - 0.058, 0.457),
                           (0.03, CY - 0.05, 0.462), (0.055, CY - 0.01, 0.468)], [0.014] * 5, "scarf", 8)
o["scarf_knot"] = S.ellipsoid((0, CY - 0.066, 0.452), (0.02, 0.014, 0.017), "scarf", 12, 6)
o["scarf_tail_l"] = S.sweep([(-0.005, CY - 0.07, 0.445), (-0.018, CY - 0.074, 0.42), (-0.022, CY - 0.074, 0.392)],
                            [(0.016, 0.005), (0.014, 0.005), (0.003, 0.003)], "scarf", 8, flat=[1, 0, 0])
o["scarf_tail_r"] = S.sweep([(0.005, CY - 0.07, 0.445), (0.02, CY - 0.074, 0.418), (0.03, CY - 0.073, 0.396)],
                            [(0.016, 0.005), (0.014, 0.005), (0.003, 0.003)], "scarf", 8, flat=[1, 0, 0])
o["hips"] = S.loft([(0, CY, z, rx, 0.074) for z, rx in ((0.215, 0.1), (0.24, 0.106), (0.265, 0.108), (0.28, 0.104))], "shorts", 32)

for sx, tag in ((-1, "l"), (1, "r")):
    # shorts leg, cuff, leg, sock, shoe
    o[f"shorts_{tag}"] = S.sweep([(sx * 0.052, CY, 0.24), (sx * 0.058, CY, 0.2), (sx * 0.062, CY, 0.175)],
                                 [0.054, 0.052, 0.05], "shorts", 20)
    o[f"cuff_{tag}"] = S.sweep([(sx * 0.062, CY, 0.182), (sx * 0.062, CY, 0.162)], [0.053, 0.053], "cuff", 20)
    o[f"leg_{tag}"] = S.sweep([(sx * 0.062, CY, 0.17), (sx * 0.061, CY, 0.11), (sx * 0.06, CY, 0.08)],
                              [0.032, 0.029, 0.028], "skin", 14)
    o[f"sock_{tag}"] = S.sweep([(sx * 0.06, CY, 0.095), (sx * 0.06, CY, 0.045)], [0.032, 0.031], "sock", 14)
    o[f"shoe_{tag}"] = S.sweep([(sx * 0.06, CY + 0.045, 0.028), (sx * 0.06, CY, 0.03), (sx * 0.061, CY - 0.055, 0.026),
                                (sx * 0.062, CY - 0.075, 0.02)], [(0.036, 0.026), (0.042, 0.03), (0.042, 0.026), (0.02, 0.014)],
                               "shoe", 16, flat=[1, 0, 0])
    # sleeve, arm, mitten hand with thumb
    o[f"sleeve_{tag}"] = S.sweep([(sx * 0.07, CY, 0.43), (sx * 0.13, CY, 0.437), (sx * 0.172, CY, 0.44)],
                                 [0.05, 0.048, 0.046], "shirt", 18)
    o[f"arm_{tag}"] = S.sweep([(sx * 0.16, CY, 0.44), (sx * 0.24, CY, 0.443), (sx * 0.3, CY, 0.445)],
                              [0.029, 0.026, 0.024], "skin", 14)
    o[f"hand_{tag}"] = S.ellipsoid((sx * 0.328, CY, 0.445), (0.036, 0.016, 0.025), "skin", 16, 8)
    o[f"thumb_{tag}"] = S.sweep([(sx * 0.31, CY - 0.008, 0.452), (sx * 0.32, CY - 0.02, 0.466), (sx * 0.328, CY - 0.024, 0.474)],
                                [0.01, 0.009, 0.005], "skin", 8)

scene = {"style": "toon", "outline": 2, "world": "#f4f4f2",
         "mats": {"skin": "#b8754d", "hair": "#3b2619", "white": "#ffffff", "iris": "#2b8a98", "ink": "#13201f",
                  "blush": "#e17b68", "mouth": "#6b2d22", "shirt": "#dcc77c", "belt": "#5b3a24", "buckle": "#e9e9e6",
                  "scarf": "#e2a23a", "shorts": "#c86d45", "cuff": "#e09a7e", "sock": "#f1e4c8", "shoe": "#5a3322",
                  "tie_a": "#59b7c9", "tie_b": "#f2c94c", "tie_c": "#e86a6a"},
         "objects": o}
(HERE / "girl.json").write_text(json.dumps(scene, separators=(",", ":")))
print("ok", len(o), "parts")
