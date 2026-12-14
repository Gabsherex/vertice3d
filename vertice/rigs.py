"""Rest skeletons in metres, +Z up, -Y forward, anatomical left at +X.

Only the client expands presets. The Blender worker receives plain bone data.
"""

from typing import get_args

from .model import Preset

PRESETS = get_args(Preset)
SIDES = (("L", 1), ("R", -1))


def preset_bones(preset: Preset, face=True):
    """Return independent JSON-ready bones, including both sides of each pair."""
    if preset not in PRESETS:
        raise ValueError(f"esqueleto desconhecido: {preset}")
    bones = {}

    def add(name, parent, tail, head=None, *, deform=True):
        bone = {"head": list(head if head is not None else bones[parent]["tail"]),
                "tail": list(tail), "roll": 0, "deform": deform}
        if parent:
            bone["parent"] = parent
        bones[name] = bone

    add("root", None, (0, -.15, 0), (0, 0, 0), deform=False)
    if preset == "human":
        add("hips", "root", (0, 0, .98), (0, 0, .84))
        add("spine", "hips", (0, 0, 1.19))
        add("chest", "spine", (0, 0, 1.42))
        add("neck", "chest", (0, -.01, 1.51))
        add("head", "neck", (0, -.01, 1.82))
        for side, x in SIDES:
            add("clavicle_" + side, "chest", (.20*x, 0, 1.39), (.046*x, 0, 1.38))
            add("upper_arm_" + side, "clavicle_" + side, (.47*x, 0, 1.21))
            add("forearm_" + side, "upper_arm_" + side, (.69*x, -.025, 1.06))
            add("hand_" + side, "forearm_" + side, (.77*x, -.035, 1.005))
            for i, finger in enumerate(("thumb", "index", "middle", "ring", "little")):
                y = -.035 + (i-2)*.019
                prev = "hand_" + side
                start = (.73*x, -.066, 1.033) if not i else (.77*x, y, 1.005)
                for j in range(2 if not i else 3):
                    name = f"{finger}{j+1}_{side}"
                    dx = (.014, .021, .024, .022, .017)[i]
                    tip = (round(start[0]+dx*x, 4), round(start[1]-(.02 if not i else 0), 4),
                           round(start[2]-.7*dx, 4))
                    add(name, prev, tip, start)
                    prev, start = name, tip
            add("thigh_" + side, "hips", (.116*x, -.04, .49), (.115*x, 0, .91))
            add("shin_" + side, "thigh_" + side, (.12*x, 0, .092))
            add("foot_" + side, "shin_" + side, (.12*x, -.15, .046))
            add("toes_" + side, "foot_" + side, (.12*x, -.223, .04))
    elif preset == "quadruped":
        add("hips", "root", (0, .26, .65), (0, .46, .63))
        add("spine", "hips", (0, -.12, .685))
        add("chest", "spine", (0, -.4, .70))
        add("neck", "chest", (0, -.57, .91))
        add("head", "neck", (0, -.68, 1.165))
        add("tail1", "hips", (0, .665, .72), (0, .406, .69))
        add("tail2", "tail1", (0, .85, .86))
        add("tail3", "tail2", (0, .962, 1.00))
        for side, x in SIDES:
            add("scapula_" + side, "chest", (.143*x, -.407, .593), (.11*x, -.20, .76))
            add("front_upper_" + side, "scapula_" + side, (.154*x, -.29, .36))
            add("front_lower_" + side, "front_upper_" + side, (.154*x, -.418, .098))
            add("front_paw_" + side, "front_lower_" + side, (.154*x, -.542, .046))
            add("hind_thigh_" + side, "hips", (.15*x, .173, .376), (.132*x, .364, .654))
            add("hind_shin_" + side, "hind_thigh_" + side, (.15*x, .409, .211))
            add("hock_" + side, "hind_shin_" + side, (.15*x, .354, .077))
            add("hind_paw_" + side, "hock_" + side, (.15*x, .232, .047))
            add("ear_" + side, "head", (.236*x, -.593, .933), (.161*x, -.618, 1.134))
    elif preset == "bird":
        add("hips", "root", (0, .02, .45), (0, .125, .348))
        add("chest", "hips", (0, -.088, .582))
        add("neck", "chest", (0, -.139, .691))
        add("head", "neck", (0, -.163, .943))
        add("tail1", "hips", (0, .37, .328), (0, .167, .436))
        add("tail2", "tail1", (0, .631, .208))
        for side, x in SIDES:
            add("wing_upper_" + side, "chest", (.414*x, .038, .533), (.14*x, -.02, .573))
            add("wing_lower_" + side, "wing_upper_" + side, (.623*x, -.104, .562))
            add("wing_tip_" + side, "wing_lower_" + side, (.922*x, .027, .55))
            add("thigh_" + side, "hips", (.091*x, -.062, .258), (.078*x, .061, .405))
            add("shin_" + side, "thigh_" + side, (.089*x, .042, .157))
            add("ankle_" + side, "shin_" + side, (.094*x, -.013, .038))
            add("toes_" + side, "ankle_" + side, (.094*x, -.139, .022))
            add("rear_toe_" + side, "ankle_" + side, (.094*x, .08, .022))
    else:
        add("neck", "root", (0, 0, .20), (0, 0, 0))
        add("head", "neck", (0, 0, .51))

    if face or preset == "face":
        _face(add, preset)
    return bones


def _face(add, preset):
    # Positions are offsets from the centre of the skull. Vertical controls
    # make local Y a lift and local X a horizontal slide for both sides.
    cy, cz, eye_x, eye_y, mouth_y = {
        "human": (0, 1.666, .073, -.143, -.152),
        "face": (0, .356, .073, -.143, -.152),
        "quadruped": (-.662, 1.045, .086, -.175, -.262),
        "bird": (-.155, .814, .084, -.131, -.184),
    }[preset]

    def point(x, y, z):
        return x, round(cy+y, 5), round(cz+z, 5)

    def lift(name, parent, x, y, z):
        add(name, parent, point(x, y, z+.03), point(x, y, z))

    add("jaw", "head", point(0, mouth_y, -.097), point(0, -.03, -.045))
    if preset == "bird":
        add("beak_upper", "head", point(0, -.266, -.069), point(0, -.131, -.029))
        add("beak_lower", "jaw", point(0, -.238, -.083), point(0, -.124, -.082))
    else:
        lift("lip_upper", "head", 0, mouth_y, -.063)
        lift("lip_lower", "jaw", 0, mouth_y, -.085)
        lift("nose", "head", 0, mouth_y-.015, -.029)
        add("tongue", "jaw", point(0, mouth_y-.02, -.095), point(0, mouth_y+.049, -.093))
    for side, sign in SIDES:
        x = sign*eye_x
        add("eye_" + side, "head", point(x, eye_y-.027, .01), point(x, eye_y+.025, .01))
        lift("lid_upper_" + side, "head", x, eye_y-.016, .044)
        lift("lid_lower_" + side, "head", x, eye_y-.016, -.021)
        lift("brow_" + side, "head", x, eye_y+.008, .078)
        lift("cheek_" + side, "head", x*1.25, eye_y+.005, -.042)
        if preset != "bird":
            lift("mouth_corner_" + side, "head", x*.75, mouth_y+.008, -.074)
