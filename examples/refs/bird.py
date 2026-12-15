"""Bird from examples/refs/bird.jpg: reference silhouettes drive the volumes, parts are modelled.

python examples/refs/bird.py  ->  examples/refs/bird.json
"""
import json, math, sys
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from vertice import reference as R, sculpt as S

front, side = R.sheet(HERE / "bird.jpg")
X, Y = R.measure(front), R.measure(side, facing="right")

# Body and head: one loft, width from the front view, depth and centre from the profile.
rings = []
for k in range(41):
    z = 0.13 + 0.8 * k / 40
    a, b = X(z)
    lo, hi = Y(z)
    rx = (b - a) / 2 * (0.9 if z < 0.53 else 1.0)  # wings take the rest of the front width
    lo = max(lo, -0.34)                            # the beak is its own part
    if 0.33 < z < 0.47:                            # the tail is its own part
        t = (z - 0.33) / 0.14
        hi = 0.30 * (1 - t) + 0.23 * t
    rings.append((0.0, (lo + hi) / 2, z, rx, (hi - lo) / 2))
n = 40
body = S.loft(rings, "blue", n)

# Paint by the front drawing: faces looking forward take its colour, the rest stay blue.
pal = {"blue": "#86bce6", "light": "#bfe0f4", "cream": "#f6ebb9"}
rgb = {k: [int(v[i:i + 2], 16) for i in (1, 3, 5)] for k, v in pal.items()}
V, F = body["vertices"], body["faces"]
label = []
for f in F:
    p = [V[i] for i in f]
    c = [sum(q[j] for q in p) / len(p) for j in range(3)]
    u = [p[1][j] - p[0][j] for j in range(3)]; w = [p[-1][j] - p[0][j] for j in range(3)]
    nrm = S._norm(S._cross(u, w))
    name = "blue"
    if nrm[1] < -0.3 and len(f) == 4:
        h = R.sample(front, c[0], c[2], size=6)
        col = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        name = min(rgb, key=lambda k: sum((col[i] - rgb[k][i]) ** 2 for i in range(3)))
        if name == "light" and not 0.55 < c[2] < 0.79:  # pale face mask only around the eyes
            name = "blue"
    label.append(name)
# majority filter on the ring grid (faces 0..(rings-1)*n-1 are quads, then caps)
quads = (len(rings) - 1) * n
for _ in range(3):
    new = label[:]
    for idx in range(quads):
        r, i = divmod(idx, n)
        votes = {}
        for dr in (-1, 0, 1):
            for di in (-1, 0, 1):
                rr, ii = r + dr, (i + di) % n
                if 0 <= rr < len(rings) - 1:
                    votes[label[rr * n + ii]] = votes.get(label[rr * n + ii], 0) + 1
        new[idx] = max(votes, key=votes.get)
    label = new

smooth = [{"op": "subdiv", "levels": 1}]
body["mods"] = smooth
objs = {"body": body}
for k in ("light", "cream"):
    objs[f"patch_{k}"] = S.shell(body, [f for f, l in zip(F, label) if l == k], k, 0.004, mods=smooth)

def head_y(x, z):
    a, b = X(z); lo, hi = Y(z); lo = max(lo, -0.34)
    rx, cy, ry = (b - a) / 2, (lo + hi) / 2, (hi - lo) / 2
    return cy - ry * math.sqrt(max(0.0, 1 - (x / rx) ** 2))

# Eyes: white, pupil, highlight, set into the face surface.
for side_x, tag in ((-0.112, "l"), (0.112, "r")):
    y = head_y(side_x, 0.715)
    objs[f"eye_{tag}"] = S.ellipsoid((side_x, y + 0.012, 0.715), (0.042, 0.028, 0.05), "white", 20, 10)
    objs[f"pupil_{tag}"] = S.ellipsoid((side_x * 1.02, y - 0.006, 0.708), (0.03, 0.016, 0.036), "ink", 18, 9)
    objs[f"shine_{tag}"] = S.ellipsoid((side_x * 1.02 - 0.01, y - 0.02, 0.722), (0.009, 0.005, 0.01), "white", 10, 6)
    brow = [(side_x * 0.75, y + 0.004, 0.775), (side_x, y - 0.002, 0.785), (side_x * 1.25, y + 0.012, 0.777)]
    objs[f"brow_{tag}"] = S.sweep(brow, [0.006, 0.008, 0.005], "ink", 8)

# Beak: tapered wedge pointing forward, flattened vertically.
objs["beak"] = S.sweep([(0, head_y(0, 0.66) + 0.03, 0.66), (0, -0.37, 0.655), (0, -0.415, 0.645)],
                       [(0.07, 0.042), (0.05, 0.03), (0.006, 0.005)], "beak", 16, flat=[1, 0, 0])

# Crest: three curved feathers.
for k, (tip, base) in enumerate((((0.03, -0.15, 1.0), (0, -0.11, 0.9)),
                                 ((-0.035, -0.09, 0.975), (-0.01, -0.07, 0.895)),
                                 ((0.07, -0.05, 0.955), (0.02, -0.04, 0.89)))):
    mid = [(base[i] + tip[i]) / 2 for i in range(3)]; mid[2] += 0.02
    objs[f"crest_{k}"] = S.sweep([base, mid, tip], [0.035, 0.02, 0.002], "blue", 10)

# Wings: flat, hugging the body side, tip pointing back and down.
wing = [(0.255, -0.06, 0.49), (0.285, 0.04, 0.41), (0.27, 0.15, 0.32), (0.22, 0.27, 0.25)]
w = S.sweep(wing, [(0.085, 0.03), (0.11, 0.035), (0.08, 0.028), (0.012, 0.008)], "wing", 16, flat=[0, 0, 1])
objs["wing_r"], objs["wing_l"] = w, S.mirror_x(w)

# Tail: three-feather fan.
for k, dx in enumerate((-0.045, 0, 0.045)):
    objs[f"tail_{k}"] = S.sweep([(dx * 0.4, 0.2, 0.4), (dx * 0.8, 0.31, 0.425), (dx * 1.2, 0.41, 0.44 - abs(dx))],
                                [(0.05, 0.016), (0.045, 0.013), (0.016, 0.006)], "wing", 12, flat=[1, 0, 0])

# Legs and toes.
for x, tag in ((-0.123, "l"), (0.123, "r")):
    objs[f"leg_{tag}"] = S.sweep([(x, 0.0, 0.16), (x, -0.005, 0.08), (x, -0.01, 0.03)], [0.02, 0.017, 0.016], "beak", 10)
    for k, (dx, dy) in enumerate(((-0.055, -0.07), (0, -0.095), (0.055, -0.07), (0, 0.045))):
        objs[f"toe_{tag}{k}"] = S.sweep([(x, -0.01, 0.025), (x + dx * 0.6, -0.01 + dy * 0.6, 0.014), (x + dx, -0.01 + dy, 0.01)],
                                        [0.015, 0.012, 0.006], "beak", 8)

scene = {"style": "toon", "outline": 2, "world": "#f4f4f2",
         "mats": {**pal, "wing": "#6fa3d6", "white": "#ffffff", "ink": "#1f2a33", "beak": "#efa24f"},
         "objects": objs}
(HERE / "bird.json").write_text(json.dumps(scene, separators=(",", ":")))
print("ok", len(objs), "parts")
