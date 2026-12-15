"""Tronquinho: personagem de madeira com taco, modelado vértice a vértice.

Gera examples/tronquinho.json: malhas poligonais próprias (corpo esculpido com rosto,
pernas, pés com dedos, braços, mãos com dedos, olhos, sobrancelhas, boca e taco),
um esqueleto de 17 ossos, pesos de skin e cinco animações.

    python examples/tronquinho.py
    vertice build examples/tronquinho.json --to preview
    vertice build examples/tronquinho.json --to glb,html,blend

Unidades de desenho: o tronco tem raio 0,42 e a figura mede 3,3. Tudo é multiplicado
por SCALE no fim, o que dá cerca de 1,65 m. Z para cima, frente em -Y, esquerda em +X.
"""

import json
import math
from pathlib import Path

SCALE = 0.5
R = 0.42  # raio do tronco


# ---------- utilidades ----------

def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def gauss(d2, sigma):
    return math.exp(-d2 / (sigma * sigma))


def add(a, b, k=1.0):
    return [a[i] + k * b[i] for i in range(3)]


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return [x / n for x in a]


def lerp(a, b, t):
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def curve(points, t):
    """Catmull-Rom pela polilinha, t de 0 a 1."""
    n = len(points) - 1
    x = min(max(t, 0.0), 1.0) * n
    i = min(int(x), n - 1)
    u = x - i
    p0, p1, p2 = points[max(i - 1, 0)], points[i], points[i + 1]
    p3 = points[min(i + 2, n)]
    return [0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * u + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u * u
                   + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * u * u * u) for k in range(3)]


def profile(keys, t):
    """Interpolação suave entre pares [t, valor]."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * smooth(t0, t1, t)
    return keys[-1][1]


class Mesh:
    """Lista própria de vértices e faces. Cada loft é uma ilha fechada."""

    def __init__(self):
        self.v, self.f = [], []

    def loft(self, rings, cap0=True, cap1=True):
        start = len(self.v)
        n = len(rings[0])
        for ring in rings:
            self.v.extend(ring)
        faces = []
        for i in range(len(rings) - 1):
            a, b = start + i * n, start + (i + 1) * n
            for j in range(n):
                k = (j + 1) % n
                faces.append([a + j, a + k, b + k, b + j])
        if cap0:
            c = len(self.v)
            self.v.append([sum(p[i] for p in rings[0]) / n for i in range(3)])
            faces.extend([c, start + (j + 1) % n, start + j] for j in range(n))
        if cap1:
            c = len(self.v)
            last = start + (len(rings) - 1) * n
            self.v.append([sum(p[i] for p in rings[-1]) / n for i in range(3)])
            faces.extend([c, last + j, last + (j + 1) % n] for j in range(n))
        # Faces anti-horárias vistas de fora: volume assinado positivo.
        volume = 0.0
        for face in faces:
            p0 = self.v[face[0]]
            for a, b in zip(face[1:], face[2:]):
                volume += dot(p0, cross(self.v[a], self.v[b]))
        if volume < 0:
            faces = [list(reversed(face)) for face in faces]
        self.f.extend(faces)

    def tube(self, path, radius, n=12, rings=16, up=(0, 0, 1), squash=1.0, round_ends=True):
        """Loft ao longo de uma curva. radius(t) dá o raio; squash achata o eixo 'up'."""
        out = []
        for i in range(rings + 1):
            t = i / rings
            c = curve(path, t)
            tangent = norm(sub(curve(path, min(1, t + 0.01)), curve(path, max(0, t - 0.01))))
            side = norm(cross(tangent, up))
            if dot(side, side) < 1e-6:
                side = norm(cross(tangent, [1, 0, 0]))
            top = norm(cross(side, tangent))
            r = radius(t)
            if round_ends:
                r *= math.sqrt(max(math.sin(math.pi * (0.04 + 0.92 * t)), 0.02))
            out.append([add(add(c, side, r * math.cos(a)), top, squash * r * math.sin(a))
                        for a in (math.tau * j / n for j in range(n))])
        self.loft(out)

    def json(self, scale=SCALE):
        return {"vertices": [[round(x * scale, 5) for x in p] for p in self.v], "faces": self.f}


# ---------- tronco esculpido com o rosto ----------

EYE = [(0.16, 2.86), (-0.16, 2.86)]
SMILE_C, SMILE_R, SMILE_A = (0.0, 2.66), 0.2, math.radians(52)
NOSE_TIP = (0.0, 2.6)


def arc_distance(x, z, center, radius, half_angle):
    """Distância de (x, z) ao arco inferior do sorriso."""
    dx, dz = x - center[0], z - center[1]
    angle = math.atan2(dx, -dz)
    if abs(angle) <= half_angle:
        return abs(math.hypot(dx, dz) - radius)
    end = (center[0] + radius * math.sin(math.copysign(half_angle, angle)),
           center[1] - radius * math.cos(half_angle))
    return math.hypot(x - end[0], z - end[1])


def face_relief(x, z):
    """Deslocamento radial do rosto: órbitas, nariz, bochechas, sorriso e queixo."""
    d = 0.0
    for ex, ez in EYE:
        rho = math.hypot(x - ex, z - ez)
        d += -0.06 * gauss(rho * rho, 0.095) + 0.022 * gauss((rho - 0.132) ** 2, 0.026)
        # arco da sobrancelha: crista acima do olho
        d += 0.018 * gauss((rho - 0.165) ** 2, 0.03) * smooth(ez - 0.02, ez + 0.08, z)
    # nariz: ponte que engrossa para baixo e ponta arredondada
    bridge = (0.025 + 0.08 * smooth(2.84, 2.62, z)) * gauss(x * x, 0.042 + 0.02 * smooth(2.84, 2.62, z))
    bridge *= smooth(2.92, 2.8, z) * smooth(2.5, 2.6, z)
    tip = 0.16 * gauss(x * x + (z - NOSE_TIP[1]) ** 2, 0.066)
    d += max(bridge, tip)
    for sx in (-1, 1):
        d += -0.012 * gauss((x - sx * 0.035) ** 2 + (z - 2.545) ** 2, 0.016)  # narinas
        d += 0.034 * gauss((x - sx * 0.205) ** 2 + (z - 2.57) ** 2, 0.065)  # bochechas
        end = (sx * SMILE_R * math.sin(SMILE_A), SMILE_C[1] - SMILE_R * math.cos(SMILE_A))
        d += -0.012 * gauss((x - end[0]) ** 2 + (z - end[1]) ** 2, 0.02)  # cantos da boca
    groove = arc_distance(x, z, SMILE_C, SMILE_R, SMILE_A)
    d += -0.03 * gauss(groove * groove, 0.018) + 0.008 * gauss((groove - 0.03) ** 2, 0.015) * (z < 2.5)
    d += 0.015 * gauss(x * x + (z - 2.36) ** 2, 0.08)  # queixo
    return d


def trunk_radius(angle, z):
    """Irregularidade de tora na seção circular."""
    return R * (1 + 0.012 * math.sin(5 * angle + 3 * z) + 0.008 * math.sin(11 * angle - 7 * z))


def trunk_point(angle, z, radius_scale=1.0):
    r = trunk_radius(angle, z) * radius_scale
    x, y = r * math.sin(angle), -r * math.cos(angle)
    front = smooth(0.05, -0.25, y)
    d = face_relief(x, z) * front if front else 0.0
    return [x + d * math.sin(angle), y - d * math.cos(angle), z]


def surface(x, z, out=0.0):
    """Ponto na frente do tronco esculpido, deslocado 'out' para fora."""
    angle = math.asin(max(-1, min(1, x / R)))
    p = trunk_point(angle, z)
    return [p[0] + out * math.sin(angle), p[1] - out * math.cos(angle), z]


def trunk(n=96, rings=128):
    bottom, top, low_round, top_round = 1.1, 3.27, 0.07, 0.14
    # perfil (raio relativo, z) da base ao topo, reamostrado por comprimento
    poly = []
    for i in range(10):
        a = -math.pi / 2 + (i / 9) * math.pi / 2
        poly.append((1 - low_round / R + low_round / R * math.cos(a), bottom + low_round + low_round * math.sin(a)))
    for i in range(1, 40):
        poly.append((1.0, bottom + low_round + i / 40 * (top - top_round - bottom - low_round)))
    for i in range(16):
        a = i / 15 * math.pi / 2
        poly.append((1 - top_round / R + top_round / R * math.cos(a), top - top_round + top_round * math.sin(a)))
    poly = [(0.6, bottom)] + poly + [(0.0, top)]
    lengths = [0.0]
    for (r0, z0), (r1, z1) in zip(poly, poly[1:]):
        lengths.append(lengths[-1] + math.hypot((r1 - r0) * R, z1 - z0))
    out = []
    for i in range(1, rings + 1):
        s = lengths[-1] * i / (rings + 1)
        k = max(j for j in range(len(lengths) - 1) if lengths[j] <= s)
        u = (s - lengths[k]) / (lengths[k + 1] - lengths[k])
        rel = poly[k][0] + (poly[k + 1][0] - poly[k][0]) * u
        z = poly[k][1] + (poly[k + 1][1] - poly[k][1]) * u
        out.append([trunk_point(math.tau * j / n, z, rel) for j in range(n)])
    mesh = Mesh()
    mesh.loft(out)
    return mesh


# ---------- partes do rosto ----------

def eyes():
    white, iris, pupil, shine = Mesh(), Mesh(), Mesh(), Mesh()
    for ex, ez in EYE:
        center = surface(ex, ez, -0.052)
        radius = 0.118
        gaze = norm([-0.12 * math.copysign(1, ex), -1, 0.02])

        def ball(mesh, r, cone=None, around=gaze, rings=18, n=24):
            # calota (ou esfera inteira) com polo na direção 'around'
            side = norm(cross(around, [0, 0, 1]))
            up = cross(side, around)
            top = cone or math.pi
            outer = []
            for i in range(1, rings + 1):
                theta = top * i / (rings + (0 if cone else 1))
                outer.append([add(center, add(add([c * r * math.cos(theta) for c in around],
                                                  side, r * math.sin(theta) * math.cos(a)),
                                              up, r * math.sin(theta) * math.sin(a)))
                              for a in (math.tau * j / n for j in range(n))])
            if cone:
                inner = [[add(center, [(p[k] - center[k]) * 0.97 for k in range(3)]) for p in ring]
                         for ring in reversed(outer)]
                mesh.loft(outer + inner)
            else:
                mesh.loft(outer)

        ball(white, radius)
        ball(iris, radius * 1.012, math.radians(34))
        ball(pupil, radius * 1.022, math.radians(17))
        glint = norm(add(gaze, [0.25, 0.0, 0.32]))
        ball(shine, radius * 1.03, math.radians(7), around=glint, rings=4, n=12)
    return white, iris, pupil, shine


def brows():
    mesh = Mesh()
    for ex, ez in EYE:
        s = math.copysign(1, ex)
        path = []
        for i in range(9):
            a = math.radians(150 - i * 13) if s > 0 else math.radians(30 + i * 13)
            x = ex + 0.15 * math.cos(a)
            z = ez + 0.05 + 0.11 * math.sin(a) - 0.025 * (1 - i / 8 if s > 0 else i / 8)
            path.append(surface(x, z, 0.004))
        mesh.tube(path, lambda t: 0.032 * (1 - 0.35 * t if s > 0 else 0.65 + 0.35 * t),
                  n=12, rings=20, up=[0, -1, 0], squash=0.55)
    return mesh


def mouth():
    mesh = Mesh()
    path = []
    for i in range(13):
        a = -SMILE_A + 2 * SMILE_A * i / 12
        x, z = SMILE_C[0] + SMILE_R * math.sin(a), SMILE_C[1] - SMILE_R * math.cos(a)
        path.append(surface(x, z, 0.004))
    mesh.tube(path, lambda t: 0.021 * (1 - 0.3 * abs(2 * t - 1)), n=10, rings=36, up=[0, -1, 0], squash=0.6)
    return mesh


# ---------- membros ----------

def legs():
    mesh = Mesh()
    for s in (1, -1):
        x = 0.2 * s
        hip, knee, ankle = [x, 0.0, 1.24], [x, -0.012, 0.64], [x, 0.0, 0.1]
        radius = [(0, 0.088), (0.3, 0.076), (0.5, 0.057), (0.64, 0.068), (0.85, 0.05), (1, 0.043)]
        rings = []
        for i in range(48):
            t = i / 47
            c = lerp(hip, knee, t / 0.52) if t < 0.52 else lerp(knee, ankle, (t - 0.52) / 0.48)
            r = profile(radius, t)
            ring = []
            for j in range(16):
                a = math.tau * j / 16
                rr = r * (1 + 0.12 * gauss((t - 0.52) ** 2, 0.04) * max(0, -math.cos(a)))  # joelho
                ring.append([c[0] + rr * math.sin(a), c[1] - rr * math.cos(a), c[2]])
            rings.append(ring)
        mesh.loft(rings)
        # pé: loft para a frente, sola achatada, ligeiramente virado para fora
        yaw = math.radians(8) * s

        def turn(p):
            dx, dy = p[0] - x, p[1]
            return [x + dx * math.cos(yaw) + dy * math.sin(yaw), -dx * math.sin(yaw) + dy * math.cos(yaw), p[2]]

        foot = []
        for i in range(24):
            t = i / 23
            y = 0.085 - 0.27 * t
            half_w = profile([(0, 0.05), (0.35, 0.064), (0.8, 0.08), (1, 0.078)], t)
            half_h = profile([(0, 0.048), (0.3, 0.07), (0.7, 0.045), (1, 0.035)], t)
            env = math.sqrt(max(math.sin(math.pi * (0.03 + 0.94 * t)), 0.03))
            ring = []
            for j in range(18):
                a = math.tau * j / 18
                ca, sa = math.cos(a), math.sin(a)
                h = half_h * env * (0.55 if sa < 0 else 1.0)
                w = half_w * env * (1 - 0.15 * s * ca * (sa < 0))  # arco interno
                ring.append(turn([x + w * ca, y, half_h * 0.55 + h * sa]))
            foot.append(ring)
        mesh.loft(foot)
        for k, (dx, r, length) in enumerate([(-0.055, 0.025, 0.07), (-0.022, 0.019, 0.06), (0.005, 0.017, 0.055),
                                             (0.03, 0.015, 0.048), (0.053, 0.013, 0.04)]):
            bx = x + s * dx
            path = [turn([bx, -0.15, 0.03 - 0.002 * k]), turn([bx, -0.15 - length * 0.6, 0.026]),
                    turn([bx + s * 0.004 * k, -0.15 - length, 0.02])]
            mesh.tube(path, lambda t, r=r: r * (1 + 0.15 * math.sin(math.pi * t)), n=10, rings=8)
    return mesh


SHOULDER = [0.39, 0.0, 2.33]
ELBOW = [0.47, 0.0, 1.73]
WRIST = [0.48, -0.02, 1.18]
HAND_END = [0.485, -0.03, 0.98]


def side(p, s):
    return [p[0] * s, p[1], p[2]]


def arms():
    mesh = Mesh()
    for s in (1, -1):
        shoulder, elbow, wrist = side(SHOULDER, s), side(ELBOW, s), side(WRIST, s)
        radius = [(0, 0.056), (0.3, 0.047), (0.5, 0.037), (0.66, 0.045), (0.92, 0.032), (1, 0.03)]
        mesh.tube([shoulder, lerp(shoulder, elbow, 0.5), elbow, lerp(elbow, wrist, 0.5), wrist],
                  lambda t: profile(radius, t), n=14, rings=40, up=[0, -1, 0], round_ends=False)
        inward = -s  # a palma olha para o corpo
        hx = 0.485 * s
        grip = s < 0  # a mão direita segura o taco
        # palma: achatada em X, larga em Y
        palm = []
        for i in range(14):
            t = i / 13
            z = 1.19 - 0.13 * t
            half_w = profile([(0, 0.032), (0.4, 0.05), (1, 0.046)], t)
            half_t = profile([(0, 0.03), (0.5, 0.026), (1, 0.02)], t)
            env = math.sqrt(max(math.sin(math.pi * (0.5 + 0.47 * t)), 0.05)) if t > 0.5 else 1.0
            palm.append([[hx + half_t * env * math.cos(a), -0.025 + half_w * env * math.sin(a), z]
                         for a in (math.tau * j / 16 for j in range(16))])
        mesh.loft(palm)
        curl = (40, 75, 70) if grip else (10, 22, 22)
        for k, (dy, r, length) in enumerate([(-0.034, 0.0145, 0.085), (-0.012, 0.015, 0.095),
                                             (0.01, 0.014, 0.088), (0.03, 0.012, 0.07)]):
            p = [hx, -0.025 + dy, 1.08]
            path, angle = [p], 0.0
            for bend in curl:
                angle += math.radians(bend)
                p = [p[0] + inward * math.sin(angle) * length / 3, p[1], p[2] - math.cos(angle) * length / 3]
                path.append(p)
            mesh.tube(path, lambda t, r=r: r * (1 - 0.2 * t), n=10, rings=10)
        thumb = [[hx + inward * 0.012, -0.06, 1.15], [hx + inward * 0.03, -0.09, 1.11],
                 [hx + inward * (0.05 if grip else 0.04), -0.1, 1.07]]
        mesh.tube(thumb, lambda t: 0.017 * (1 - 0.2 * t), n=10, rings=10)
    return mesh


BAT_GRIP = [-0.452, -0.025, 1.035]
BAT_DIR = norm([-0.08, -0.62, -0.78])


def bat():
    mesh = Mesh()
    side_a = norm(cross(BAT_DIR, [0, 0, 1]))
    side_b = cross(side_a, BAT_DIR)
    start = add(BAT_GRIP, BAT_DIR, -0.14)
    shape = [(0, 0.004), (0.006, 0.04), (0.02, 0.046), (0.035, 0.032), (0.06, 0.023), (0.4, 0.025),
             (0.62, 0.045), (0.92, 0.068), (1.02, 0.072), (1.07, 0.06), (1.095, 0.03), (1.1, 0.004)]
    rings = []
    for i in range(1, 70):
        u = 1.1 * i / 70
        r = profile([(a / 1.1, b) for a, b in shape], u / 1.1)
        c = add(start, BAT_DIR, u)
        rings.append([add(add(c, side_a, r * math.cos(a)), side_b, r * math.sin(a))
                      for a in (math.tau * j / 20 for j in range(20))])
    mesh.loft(rings)
    return mesh


# ---------- esqueleto ----------

def bones():
    b = {
        "raiz": {"head": [0, 0, 0], "tail": [0, 0.35, 0], "deform": False},
        "quadril": {"head": [0, 0, 1.15], "tail": [0, 0, 1.6], "parent": "raiz"},
        "coluna": {"head": [0, 0, 1.6], "tail": [0, 0, 2.0], "parent": "quadril"},
        "peito": {"head": [0, 0, 2.0], "tail": [0, 0, 2.4], "parent": "coluna"},
        "cabeca": {"head": [0, 0, 2.4], "tail": [0, 0, 3.25], "parent": "peito"},
    }
    for s, tag in ((1, "L"), (-1, "R")):
        x = 0.2 * s
        b[f"coxa_{tag}"] = {"head": [x, 0, 1.24], "tail": [x, -0.012, 0.64], "parent": "quadril"}
        b[f"canela_{tag}"] = {"head": [x, -0.012, 0.64], "tail": [x, 0, 0.1], "parent": f"coxa_{tag}"}
        b[f"pe_{tag}"] = {"head": [x, 0, 0.1], "tail": [x + 0.03 * s, -0.22, 0.03], "parent": f"canela_{tag}"}
        b[f"braco_{tag}"] = {"head": side(SHOULDER, s), "tail": side(ELBOW, s), "parent": "peito"}
        b[f"antebraco_{tag}"] = {"head": side(ELBOW, s), "tail": side(WRIST, s), "parent": f"braco_{tag}"}
        b[f"mao_{tag}"] = {"head": side(WRIST, s), "tail": side(HAND_END, s), "parent": f"antebraco_{tag}"}
    for bone in b.values():
        bone["head"] = [round(v * SCALE, 5) for v in bone["head"]]
        bone["tail"] = [round(v * SCALE, 5) for v in bone["tail"]]
    return b


# ---------- animações (eixos do rig: X lateral, Y para trás, Z para cima) ----------

def keys(samples):
    """{osso: {canal: [[quadro, x, y, z], ...]}} a partir de poses amostradas."""
    out = {}
    for frame, pose in samples:
        for bone, channels in pose.items():
            for channel, value in channels.items():
                if channel == "p":
                    value = [v * SCALE for v in value]
                out.setdefault(bone, {}).setdefault(channel, []).append([frame, *[round(v, 4) for v in value]])
    return out


def merge_pose(base, extra):
    pose = {bone: dict(ch) for bone, ch in base.items()}
    for bone, channels in extra.items():
        pose.setdefault(bone, {}).update(channels)
    return pose


def idle():
    def pose(t):
        b = math.sin(math.tau * t)
        return {
            "quadril": {"p": [0, 0, -0.012 * (1 - math.cos(math.tau * t)) / 2]},
            "coluna": {"r": [1.5 * b, 0, 0]}, "peito": {"r": [1.2 * b, 0, 1.5 * b]},
            "cabeca": {"r": [-1 * b, 0, -5 * math.cos(math.tau * t)]},
            "braco_L": {"r": [2 * b, -6, 0]}, "braco_R": {"r": [-6 - 2 * b, 6, 0]},
            "antebraco_L": {"r": [-10, 0, 0]}, "antebraco_R": {"r": [-16, 0, 0]},
            "coxa_L": {"r": [0, -2, 0]}, "coxa_R": {"r": [0, 2, 0]},
        }
    return {"frames": 48, "ease": "smooth", "bones": keys((1 + f, pose(f / 48)) for f in range(0, 49, 6))}


def walk():
    def pose(t):
        ph = 2 * math.tau * t
        s, c = math.sin(ph), math.cos(ph)
        thigh_l, thigh_r = -28 * s, 28 * s
        shin_l, shin_r = 5 + 52 * max(0, c), 5 + 52 * max(0, -c)
        return {
            "quadril": {"p": [0, 0, -0.035 + 0.045 * abs(c)], "r": [0, 0, 6 * s]},
            "coluna": {"r": [4, 0, -3 * s]}, "peito": {"r": [0, 2 * c, -6 * s]},
            "cabeca": {"r": [-3, 0, 3 * s]},
            "coxa_L": {"r": [thigh_l, 0, 0]}, "coxa_R": {"r": [thigh_r, 0, 0]},
            "canela_L": {"r": [shin_l, 0, 0]}, "canela_R": {"r": [shin_r, 0, 0]},
            "pe_L": {"r": [-0.8 * (thigh_l + shin_l) + 6, 0, 0]}, "pe_R": {"r": [-0.8 * (thigh_r + shin_r) + 6, 0, 0]},
            "braco_L": {"r": [26 * s, -6, 0]}, "braco_R": {"r": [-14 * s - 8, 8, 0]},
            "antebraco_L": {"r": [-14 - 22 * max(0, -s), 0, 0]}, "antebraco_R": {"r": [-22, 0, 0]},
        }
    return {"frames": 48, "ease": "linear", "bones": keys((1 + f, pose(f / 48)) for f in range(0, 49, 2))}


def swing():
    ready = {
        "quadril": {"p": [0, 0, -0.045], "r": [0, 0, 0]}, "coluna": {"r": [6, 0, 0]}, "peito": {"r": [0, 0, 0]},
        "cabeca": {"r": [-6, 0, 0]},
        "braco_R": {"r": [-38, 10, 0]}, "antebraco_R": {"r": [-42, 0, 0]}, "mao_R": {"r": [0, 0, 0]},
        "braco_L": {"r": [-36, 30, 0]}, "antebraco_L": {"r": [-44, 0, 0]},
        "coxa_L": {"r": [-8, -7, 0]}, "coxa_R": {"r": [6, 7, 0]},
        "canela_L": {"r": [14, 0, 0]}, "canela_R": {"r": [12, 0, 0]},
        "pe_L": {"r": [-6, 0, 0]}, "pe_R": {"r": [-14, 0, 0]},
    }
    windup = merge_pose(ready, {
        "quadril": {"p": [0, 0, -0.03], "r": [0, 0, -34]}, "coluna": {"r": [4, 0, -8]}, "peito": {"r": [0, 0, -6]},
        "cabeca": {"r": [-4, 0, 30]},
        "braco_R": {"r": [-125, 42, 0]}, "antebraco_R": {"r": [-72, 0, 0]}, "mao_R": {"r": [38, 0, 0]},
        "braco_L": {"r": [-98, 46, 0]}, "antebraco_L": {"r": [-52, 0, 0]},
        "coxa_L": {"r": [-24, -7, 0]}, "canela_L": {"r": [34, 0, 0]}, "pe_L": {"r": [-4, 0, 0]},
    })
    strike = merge_pose(ready, {
        "quadril": {"p": [0, 0, -0.065], "r": [0, 0, 30]}, "coluna": {"r": [8, 0, 8]}, "peito": {"r": [0, 0, 8]},
        "cabeca": {"r": [-8, 0, -30]},
        "braco_R": {"r": [-82, 12, 0]}, "antebraco_R": {"r": [-10, 0, 0]}, "mao_R": {"r": [-26, 0, 0]},
        "braco_L": {"r": [-76, 6, 0]}, "antebraco_L": {"r": [-20, 0, 0]},
        "coxa_L": {"r": [-12, -7, 0]}, "coxa_R": {"r": [10, 7, 14]}, "pe_R": {"r": [-20, 0, 0]},
    })
    follow = merge_pose(ready, {
        "quadril": {"p": [0, 0, -0.04], "r": [0, 0, 52]}, "coluna": {"r": [4, 0, 12]}, "peito": {"r": [0, 0, 12]},
        "cabeca": {"r": [-4, 0, -40]},
        "braco_R": {"r": [-104, -40, 0]}, "antebraco_R": {"r": [-46, 0, 0]}, "mao_R": {"r": [-40, 0, 0]},
        "braco_L": {"r": [-70, -46, 0]}, "antebraco_L": {"r": [-42, 0, 0]},
        "coxa_R": {"r": [14, 7, 24]}, "canela_R": {"r": [28, 0, 0]}, "pe_R": {"r": [-30, 0, 0]},
    })
    poses = [(1, ready), (22, windup), (32, windup), (40, strike), (47, follow), (60, follow), (73, ready)]
    return {"frames": 72, "ease": "smooth", "bones": keys(poses)}


def jump():
    rest = {"quadril": {"p": [0, 0, 0]}, "coxa_L": {"r": [0, -2, 0]}, "coxa_R": {"r": [0, 2, 0]},
            "canela_L": {"r": [0, 0, 0]}, "canela_R": {"r": [0, 0, 0]}, "pe_L": {"r": [0, 0, 0]},
            "pe_R": {"r": [0, 0, 0]}, "coluna": {"r": [0, 0, 0]}, "cabeca": {"r": [0, 0, 0]},
            "braco_L": {"r": [0, -6, 0]}, "braco_R": {"r": [-6, 6, 0]},
            "antebraco_L": {"r": [-10, 0, 0]}, "antebraco_R": {"r": [-16, 0, 0]}}

    def crouch(depth):
        return merge_pose(rest, {
            "quadril": {"p": [0, 0, -0.16 * depth]}, "coluna": {"r": [14 * depth, 0, 0]},
            "coxa_L": {"r": [-40 * depth, -4, 0]}, "coxa_R": {"r": [-40 * depth, 4, 0]},
            "canela_L": {"r": [78 * depth, 0, 0]}, "canela_R": {"r": [78 * depth, 0, 0]},
            "pe_L": {"r": [-38 * depth, 0, 0]}, "pe_R": {"r": [-38 * depth, 0, 0]},
            "braco_L": {"r": [30 * depth, -10, 0]}, "braco_R": {"r": [24 * depth, 10, 0]},
        })
    air = merge_pose(rest, {
        "quadril": {"p": [0, 0, 0.55]}, "coluna": {"r": [-4, 0, 0]}, "cabeca": {"r": [-8, 0, 0]},
        "coxa_L": {"r": [-18, -6, 0]}, "coxa_R": {"r": [-8, 6, 0]},
        "canela_L": {"r": [34, 0, 0]}, "canela_R": {"r": [20, 0, 0]},
        "pe_L": {"r": [16, 0, 0]}, "pe_R": {"r": [16, 0, 0]},
        "braco_L": {"r": [-20, -125, 0]}, "braco_R": {"r": [-30, 110, 0]},
        "antebraco_L": {"r": [0, -10, 0]}, "antebraco_R": {"r": [-10, 10, 0]},
    })
    poses = [(1, rest), (8, crouch(1)), (13, merge_pose(rest, {"quadril": {"p": [0, 0, 0.1]}})),
             (18, air), (24, merge_pose(rest, {"quadril": {"p": [0, 0, 0.05]}})), (27, crouch(0.8)),
             (33, crouch(0.15)), (37, rest)]
    return {"frames": 36, "ease": "smooth", "bones": keys(poses)}


def wave():
    frames = list(range(1, 50, 3))
    out = {"braco_L": {"r": []}, "antebraco_L": {"r": []}, "mao_L": {"r": []}, "cabeca": {"r": []},
           "peito": {"r": [[1, 0, 0, 0], [12, 0, -4, 0], [40, 0, -4, 0], [49, 0, 0, 0]]},
           "braco_R": {"r": [[1, -6, 6, 0], [49, -6, 6, 0]]}, "antebraco_R": {"r": [[1, -16, 0, 0], [49, -16, 0, 0]]},
           "coxa_L": {"r": [[1, 0, -2, 0], [49, 0, -2, 0]]}, "coxa_R": {"r": [[1, 0, 2, 0], [49, 0, 2, 0]]}}
    for f in frames:
        up = smooth(1, 11, f) * smooth(49, 40, f)
        w = math.sin((f - 10) / 6 * math.pi) * up
        out["braco_L"]["r"].append([f, round(-12 * up, 3), round(-6 - 142 * up, 3), 0])
        out["antebraco_L"]["r"].append([f, round(-10 + 6 * up, 3), round(-18 * up + 26 * w, 3), 0])
        out["mao_L"]["r"].append([f, 0, round(-12 * w, 3), 0])
        out["cabeca"]["r"].append([f, round(-3 * up, 3), round(9 * up, 3), round(6 * up, 3)])
    return {"frames": 48, "ease": "smooth", "bones": out}


# ---------- cena ----------

def main():
    body = trunk()
    white, iris, pupil, shine = eyes()
    trunk_bones = ["quadril", "coluna", "peito", "cabeca"]
    face_skin = {"rig": "esqueleto", "bones": trunk_bones, "blend": 0.03}
    objects = {
        "esqueleto": {"type": "rig", "bones": bones(), "fade": 8,
                      "actions": {"Parado": idle(), "Andar": walk(), "Rebatida": swing(),
                                  "Pular": jump(), "Acenar": wave()},
                      "play": ["Parado", "Andar", "Rebatida", "Pular", "Acenar", "Parado"]},
        "corpo": {"type": "mesh", "texture": 512, "mat": "madeira", "smooth": True, **body.json(), "skin": face_skin},
        "olhos": {"type": "mesh", "mat": "olho", "smooth": True, **white.json(), "skin": face_skin},
        "iris": {"type": "mesh", "mat": "iris", "smooth": True, **iris.json(), "skin": face_skin},
        "pupilas": {"type": "mesh", "mat": "pupila", "smooth": True, **pupil.json(), "skin": face_skin},
        "brilho": {"type": "mesh", "mat": "brilho", "smooth": True, **shine.json(), "skin": face_skin},
        "sobrancelhas": {"type": "mesh", "mat": "escuro", "smooth": True, **brows().json(), "skin": face_skin},
        "boca": {"type": "mesh", "mat": "boca", "smooth": True, **mouth().json(), "skin": face_skin},
        "pernas": {"type": "mesh", "texture": 512, "mat": "membros", "smooth": True, **legs().json(),
                   "skin": {"rig": "esqueleto", "blend": 0.018,
                            "bones": ["coxa_L", "canela_L", "pe_L", "coxa_R", "canela_R", "pe_R"]}},
        "bracos": {"type": "mesh", "texture": 512, "mat": "membros", "smooth": True, **arms().json(),
                   "skin": {"rig": "esqueleto", "blend": 0.014,
                            "bones": ["braco_L", "antebraco_L", "mao_L", "braco_R", "antebraco_R", "mao_R"]}},
        "taco": {"type": "mesh", "texture": 512, "mat": "taco", "smooth": True, **bat().json(),
                 "parent": "esqueleto", "bone": "mao_R"},
        "chao": {"type": "plane", "size": [8, 8], "mat": "#e2d6c2", "role": "stage"},
    }
    scene = {
        "frames": 262, "fps": 24, "world": "#efe7da", "ambient": 0.55,
        "camera": {"p": [2.6, -6.0, 1.55], "look": [0, 0, 0.85], "lens": 85},
        "lights": {
            "key": {"kind": "area", "p": [-3, -4, 5], "power": 1100, "size": 4},
            "fill": {"kind": "area", "p": [4, -2, 2.5], "power": 380, "color": "#ffe8cc"},
            "rim": {"kind": "area", "p": [1, 4, 4], "power": 700, "color": "#d6e6ff"},
        },
        "mats": {
            "madeira": {"color": "#c07535", "rough": 0.5, "pattern": "wood", "second": "#8f4f1f",
                        "frequency": 9, "bump": 0.1},
            "membros": {"color": "#c98340", "rough": 0.45, "pattern": "wood", "second": "#9c5c28",
                        "frequency": 14, "bump": 0.06},
            "taco": {"color": "#c58447", "rough": 0.3, "pattern": "wood", "second": "#94592a", "frequency": 10},
            "escuro": {"color": "#6b3d1c", "rough": 0.6},
            "boca": {"color": "#4a2410", "rough": 0.5},
            "olho": {"color": "#fbf7ef", "rough": 0.18},
            "iris": {"color": "#3a2414", "rough": 0.2},
            "pupila": {"color": "#120a06", "rough": 0.15},
            "brilho": {"color": "#ffffff", "rough": 0.1, "emit": 0.6},
        },
        "render": {"size": [720, 720], "samples": 24},
        "objects": objects,
    }
    path = Path(__file__).with_name("tronquinho.json")
    path.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    counts = {k: len(o.get("vertices", [])) for k, o in objects.items()}
    print(path, f"{path.stat().st_size / 1e6:.2f} MB", counts)


if __name__ == "__main__":
    main()
