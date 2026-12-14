"""Editable sample characters. Output uses only public v1 scene fields."""

import math

from .rigs import SIDES, preset_bones


def _vec(values):
    return [round(x, 6) for x in values]


class _Figure:
    def __init__(self, preset):
        self.bones = preset_bones(preset)
        self.pose = {}
        self.objects = {"rig": {"type": "armature", "preset": preset, "pose": self.pose}}

    def oval(self, name, bone, center, size, color, rotation=None):
        self.objects[name] = {
            "type": "sphere", "segments": 24, "p": _vec(center), "s": _vec(size),
            "mat": "#" + color, "skin": {"rig": "rig", "bone": bone},
        }
        if rotation:
            self.objects[name]["r"] = _vec(rotation)

    def link(self, bone, radius, color, *, extra=.5, depth=1):
        """Stretch the local Z axis along the segment, slightly overlapping joints."""
        a, b = (self.bones[bone][k] for k in ("head", "tail"))
        center = [(x+y)/2 for x, y in zip(a, b)]
        x, y, z = (v-u for u, v in zip(a, b))
        rotation = [0, math.degrees(math.atan2(math.hypot(x, y), z)), math.degrees(math.atan2(y, x))]
        size = [radius, radius*depth, math.dist(a, b)/2 + radius*extra]
        self.oval("part_" + bone, bone, center, size, color, rotation)

    def path(self, name, bone, points, radius, color):
        self.objects[name] = {"type": "tube", "radius": radius, "points": [_vec(p) for p in points],
                              "mat": "#" + color, "skin": {"rig": "rig", "bone": bone}}

    def move(self, bone, prop, *keys):
        control = self.pose.setdefault(bone, {"ease": "smooth", "keys": {}})
        control["keys"][prop] = [_vec(key) for key in keys]

    def swing(self, bone, x=0, y=0, z=0):
        self.move(bone, "r", (1, 0, 0, 0), (25, x, y, z), (49, 0, 0, 0))

    def eyes(self, size):
        for side, sign in SIDES:
            bone = "eye_" + side
            x, y, z = self.bones[bone]["head"]
            y -= .024
            self.oval("eye_white_" + side, bone, (x, y, z), (size, size*.65, size*1.16), "fff5df")
            self.oval("iris_" + side, bone, (x-sign*.003, y-size*.5, z),
                      (size*.7, size*.35, size*.91), "292036")
            self.oval("glint_" + side, bone, (x-size*.23, y-size*.83, z+size*.34),
                      [size*.179]*3, "ffffff")
            self.move(bone, "s", (1, 1, 1, 1), (29, 1, 1, 1), (32, 1, 1, .06),
                      (35, 1, 1, 1), (49, 1, 1, 1))
            self.move("brow_" + side, "p", (1, 0, 0, 0), (23, 0, .013, 0), (49, 0, 0, 0))

    def smile(self, z):
        """A continuous lip mesh, with weights at both corners and the jaw."""
        vertices, weights, faces = [], [], []
        for i in range(17):
            u = (i-8)/8
            side = "L" if u > 0 else "R"
            radius = .0045 - .002*u*u
            for j in range(8):
                a = math.tau*j/8
                vertices.append(_vec((.061*u, -.155+.011*u*u+radius*math.cos(a),
                                      z-.078+.012*u*u+radius*math.sin(a))))
                w = {"lip_lower": 1-abs(u)} if abs(u) < 1 else {}
                if u:
                    w["mouth_corner_" + side] = abs(u)
                weights.append(w)
                if i:
                    k, n = i*8+j, i*8+(j+1)%8
                    faces.append([k-8, n-8, n, k])
        faces += [list(reversed(range(8))), list(range(128, 136))]
        self.objects["smile"] = {
            "type": "mesh", "vertices": vertices, "faces": faces, "smooth": True, "mat": "#66283a",
            "skin": {"rig": "rig", "weights": weights},
        }
        self.swing("jaw", x=4)
        for side, sign in SIDES:
            self.move("mouth_corner_" + side, "p", (1, 0, 0, 0), (25, .004*sign, .012, 0), (49, 0, 0, 0))

    def human(self, portrait=False):
        skin, hair, coat = "dc8a61", "512c34", "167778"
        z = .356 if portrait else 1.666
        self.oval("skull", "head", (0, 0, z), (.173, .155, .183), skin)
        self.oval("hair", "head", (0, .028, z+.056), (.19, .17, .159), hair)
        self.oval("fringe", "head", (-.063, -.094, z+.136), (.123, .059, .052), hair, [0, -23, 0])
        self.oval("curl", "head", (.086, -.084, z+.133), (.092, .054, .057), hair, [0, 24, 0])
        self.oval("nose_tip", "nose", (0, -.154, z-.025), (.023, .022, .018), "cf7458")
        self.eyes(.033)
        self.smile(z)
        self.link("neck", .071, skin)
        for side, x in SIDES:
            self.oval("ear_" + side, "head", (.168*x, 0, z-.019), (.033, .025, .044), skin)
            self.oval("bun_" + side, "head", (.155*x, .056, z+.15), (.082, .079, .085), hair)
            self.oval("band_" + side, "head", (.128*x, .055, z+.118),
                      (.078, .082, .03), "f1ad45", [0, x*41, 0])
            self.oval("blush_" + side, "cheek_" + side, (x*.105, -.117, z-.039),
                      (.032, .008, .014), "cd6160", [0, 0, 32*x])
            self.path("brow_arc_" + side, "brow_" + side,
                      [(.039*x, -.146, z+.066), (.073*x, -.134, z+.074), (.104*x, -.109, z+.063)],
                      .007, hair)
            self.path("lash_" + side, "lid_upper_" + side,
                      [(.095*x, -.164, z+.031), (.107*x, -.15, z+.038)], .0035, hair)
            self.move("lid_upper_" + side, "p", (1, 0, 0, 0), (29, 0, 0, 0),
                      (32, 0, -.023, 0), (35, 0, 0, 0), (49, 0, 0, 0))
            self.move("cheek_" + side, "p", (1, 0, 0, 0), (25, 0, .008, 0), (49, 0, 0, 0))
        self.swing("head", y=12, z=-6)
        if portrait:
            self.oval("shoulders", "neck", (0, .006, .067), (.243, .123, .109), coat)
            self.oval("collar", "neck", (0, 0, .153), (.114, .096, .04), "ffc355")
            return
        self.oval("jacket", "chest", (0, 0, 1.242), (.23, .154, .225), coat)
        self.oval("waist", "spine", (0, 0, 1.11), (.207, .147, .154), coat)
        self.oval("shorts", "hips", (0, 0, .938), (.217, .155, .135), "334267")
        self.oval("scarf", "neck", (0, 0, 1.445), (.14, .129, .055), "ffc355")
        self.oval("scarf_end", "chest", (.042, -.159, 1.334), (.049, .028, .126), "ef9545", [0, -21, 0])
        self.path("zip", "chest", [(0, -.151, 1.055), (0, -.155, 1.25), (0, -.125, 1.42)],
                  .006, "dcecea")
        for side, x in SIDES:
            self.link("upper_arm_" + side, .093, coat, extra=.85)
            self.link("forearm_" + side, .075, "379c96", extra=.65)
            self.link("hand_" + side, .059, skin)
            for digit in ("thumb", "index", "middle", "ring", "little"):
                for j in range(1, 3 if digit == "thumb" else 4):
                    self.link(f"{digit}{j}_{side}", .0115, skin)
            self.link("thigh_" + side, .104, "334267", extra=.7)
            self.link("shin_" + side, .083, "445680", extra=.7)
            self.oval("shoe_" + side, "foot_" + side, (.12*x, -.07, .091), (.101, .171, .086), "df6949")
            self.oval("sole_" + side, "toes_" + side, (.12*x, -.078, .035), (.104, .177, .034), "ffeacc")
        self.swing("upper_arm_L", x=58)
        self.swing("forearm_L", x=44)
        self.move("hand_L", "r", (1, 0, 0, 0), (17, -22, 0, 0), (25, 16, 0, 0),
                  (33, -22, 0, 0), (49, 0, 0, 0))

    def quadruped(self):
        gold, brown, white = "db8840", "824134", "fff0c9"
        self.oval("body", "spine", (0, 0, .613), (.235, .558, .235), gold)
        self.oval("bib", "chest", (0, -.379, .625), (.204, .204, .253), white)
        self.link("neck", .176, gold)
        self.oval("collar", "neck", (0, -.507, .807), (.19, .207, .056), "217c80", [36, 0, 0])
        self.oval("tag", "neck", (0, -.661, .692), (.049, .022, .05), "ffc950")
        self.oval("skull", "head", (0, -.662, 1.04), (.213, .183, .207), gold)
        self.oval("muzzle", "head", (0, -.827, .966), (.112, .109, .075), white)
        self.oval("nose_tip", "nose", (0, -.925, .995), (.063, .042, .041), "302638")
        self.oval("chin", "jaw", (0, -.836, .917), (.09, .081, .033), brown)
        self.oval("tongue_tip", "tongue", (.011, -.914, .897), (.046, .032, .061), "ee7c81")
        self.eyes(.043)
        for side, x in SIDES:
            self.link("ear_" + side, .089, brown, extra=.8, depth=1.17)
            self.oval("brow_mark_" + side, "brow_" + side, (.093*x, -.81, 1.117),
                      (.039, .016, .016), white, [0, 0, x*22])
            for n in ("front_upper", "front_lower", "hind_thigh", "hind_shin", "hock"):
                self.link(n+"_"+side, .105 if n == "hind_thigh" else .066, gold, extra=.84)
            for n in ("front_paw_", "hind_paw_"):
                self.link(n+side, .061, white, extra=.8, depth=1.4)
        for i, radius in enumerate((.059, .049, .043), 1):
            bone = "tail"+str(i)
            self.link(bone, radius, white if i == 3 else gold, extra=.85)
            self.move(bone, "r", *[(f, 0, 0, r/i) for f, r in zip((1, 13, 25, 37, 49), (0, 38, 0, -38, 0))])
        self.swing("head", z=11)
        self.swing("jaw", x=9)
        self.swing("ear_L", x=24)
        self.swing("ear_R", x=-12)

    def bird(self):
        turquoise, blue, mint = "2d9c9b", "27517d", "9cded1"
        self.oval("body", "chest", (0, .026, .448), (.209, .259, .268), turquoise)
        self.oval("bib", "chest", (0, -.113, .444), (.173, .154, .228), mint)
        self.link("neck", .111, turquoise)
        self.oval("skull", "head", (0, -.155, .814), (.184, .156, .171), "ffca56")
        self.oval("crest", "head", (0, -.083, .986), (.041, .039, .11), "f49a43", [-37, 0, 0])
        self.link("beak_upper", .046, "e98432", extra=.39, depth=1.26)
        self.link("beak_lower", .032, "b95436", depth=1.35)
        self.eyes(.033)
        for side, x in SIDES:
            self.oval("cheek_patch_" + side, "cheek_" + side, (.132*x, -.257, .78),
                      (.041, .012, .035), "f06c45", [0, 0, x*48])
            for i, n in enumerate(("wing_upper_", "wing_lower_", "wing_tip_")):
                side_bone = n+side
                self.link(side_bone, .079-i*.014, turquoise if i == 0 else blue, depth=1.1)
                a, b = (self.bones[side_bone][k] for k in ("head", "tail"))
                for j in range(4):
                    t = (j+.5)/4
                    px, py, pz = (u*(1-t)+v*t for u, v in zip(a, b))
                    self.oval(f"feather{i}{j}_{side}", side_bone, (px+.048*x, py+.084, pz-.031),
                              (.067, .173, .034), [mint, turquoise, blue][i], [-18, 0, -x*(23+i*8)])
                self.move(side_bone, "r", *[(f, r/(i+1), 0, 0)
                                            for f, r in zip((1, 13, 25, 37, 49), (0, 42, 0, -17, 0))])
            self.link("thigh_"+side, .067, turquoise)
            self.link("shin_"+side, .026, "e0893c")
            self.link("ankle_"+side, .021, "e0893c")
            self.link("rear_toe_"+side, .018, "e0893c")
            for j in range(-1, 2):
                self.oval(f"toe{j}_{side}", "toes_"+side, (.094*x+.029*j, -.071, .025),
                          (.019, .085, .021), "ed9d42", [0, 0, 21*j])
        self.link("tail1", .065, turquoise, depth=1.65)
        self.link("tail2", .051, blue, depth=2.5)
        self.swing("tail1", x=13)
        self.swing("beak_lower", x=19)
        self.swing("head", y=14)


def template(preset):
    """A two-second loop and a camera framed for the selected character."""
    fig = _Figure(preset)
    if preset in ("human", "face"):
        fig.human(portrait=preset == "face")
    elif preset == "bird":
        fig.bird()
    else:
        fig.quadruped()
    extent, center, camera = {
        "human": (2.23, [0, 0, .99], [1.5, -6, 1.99]),
        "quadruped": (2.39, [0, 0, .65], [4.6, -4.9, 2.23]),
        "bird": (2.21, [0, 0, .58], [2, -6, 2.25]),
        "face": (.707, [0, 0, .286], [.54, -3, .65]),
    }[preset]
    return {"objects": fig.objects, "frames": 48, "fps": 24,
            "camera": {"ortho": extent, "p": camera, "look": center},
            "world": "#ece6db", "ambient": .47,
            "render": {"size": [896, 896], "samples": 24, "transparent": True}}
