"""Skeletons inside Blender: armatures, skin weights, bone attachments and clips."""

import math

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector


def ordered(bones):
    """Parents before children."""
    done, order = set(), []

    def visit(name):
        if name in done:
            return
        parent = bones[name].get("parent")
        if parent:
            visit(parent)
        done.add(name)
        order.append(name)

    for name in bones:
        visit(name)
    return order


def armature(name, node):
    data = bpy.data.armatures.new(name)
    data.display_type = "OCTAHEDRAL"
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.show_in_front = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    for bone_id in ordered(node["bones"]):
        spec = node["bones"][bone_id]
        bone = data.edit_bones.new(bone_id)
        bone.head, bone.tail = spec["head"], spec["tail"]
        bone.roll = math.radians(spec["roll"])
        bone.use_deform = spec["deform"]
        if spec.get("parent"):
            bone.parent = data.edit_bones[spec["parent"]]
            bone.use_connect = (bone.parent.tail - bone.head).length < 1e-6
    bpy.ops.object.mode_set(mode="OBJECT")
    for pose in obj.pose.bones:
        pose.rotation_mode = "QUATERNION"
    return obj


def show(obj, material):
    """Render-only octahedra that follow the bones, for previews of the skeleton."""
    shapes = []
    for bone in obj.data.bones:
        n = bone.length
        w = 0.1 * n
        verts = [(0, 0, 0), (w, w, w), (-w, w, w), (-w, w, -w), (w, w, -w), (0, n, 0)]
        faces = [(0, 2, 1), (0, 3, 2), (0, 4, 3), (0, 1, 4), (5, 1, 2), (5, 2, 3), (5, 3, 4), (5, 4, 1)]
        mesh = bpy.data.meshes.new(f"{obj.name}.{bone.name}.shape")
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(material)
        part = bpy.data.objects.new(f"{obj.name}.{bone.name}.shape", mesh)
        bpy.context.collection.objects.link(part)
        part.parent = obj
        part.parent_type = "BONE"
        part.parent_bone = bone.name
        part.matrix_parent_inverse = Matrix.Translation((0, -n, 0))
        shapes.append(part)
    return shapes


def segment_distance(points, head, tail):
    """Distance to the bone segment, plus how far the point lies past either end.

    The extra term breaks ties at joints: a heel below the ankle belongs to the foot,
    not to the shin whose tail is equally close."""
    import numpy
    axis = tail - head
    length = max(float(numpy.sqrt(axis @ axis)), 1e-9)
    raw = ((points - head) @ axis) / (length * length)
    t = numpy.clip(raw, 0, 1)
    gap = numpy.linalg.norm(points - (head + t[:, None] * axis), axis=1)
    return gap + numpy.abs(raw - t) * length


def nearest(obj, rig, names, blend):
    """Smooth weights from the distance to each bone segment, at most four per vertex."""
    import numpy
    count = len(obj.data.vertices)
    co = numpy.empty(count * 3)
    obj.data.vertices.foreach_get("co", co)
    to_rig = rig.matrix_world.inverted() @ obj.matrix_world
    points = co.reshape(-1, 3) @ numpy.array(to_rig.to_3x3()).T + numpy.array(to_rig.translation)
    bones = [rig.data.bones[n] for n in names]
    dist = numpy.stack([segment_distance(points, numpy.array(b.head_local), numpy.array(b.tail_local))
                        for b in bones], axis=1)
    weights = numpy.exp(-(dist - dist.min(axis=1, keepdims=True)) / blend)
    if len(bones) > 4:
        cut = numpy.sort(weights, axis=1)[:, -4][:, None]
        weights[weights < cut] = 0
    weights /= weights.sum(axis=1, keepdims=True)
    return {n: weights[:, i] for i, n in enumerate(names)}


def write_groups(obj, table):
    count = len(obj.data.vertices)
    for name, column in table.items():
        group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
        group.remove(range(count))
        for index in range(count):
            if column[index] > 1e-4:
                group.add([index], float(column[index]), "REPLACE")


def read_groups(obj, names):
    import numpy
    count = len(obj.data.vertices)
    table = {n: numpy.zeros(count) for n in names}
    lookup = {g.index: g.name for g in obj.vertex_groups}
    for vertex in obj.data.vertices:
        for element in vertex.groups:
            name = lookup.get(element.group)
            if name in table:
                table[name][vertex.index] = element.weight
    return table


def skin(obj, rig, spec):
    import numpy
    names = spec.get("bones") or [b.name for b in rig.data.bones if b.use_deform]
    if not names:
        raise ValueError(f"{obj.name}: o rig não tem ossos deformadores")
    if obj.parent is None:
        obj.parent = rig
    bpy.context.view_layer.update()
    fallback = nearest(obj, rig, names, spec["blend"])
    if spec["weights"] == "nearest":
        table = fallback
    else:
        # Blender heat or envelope weights; keep only the allowed bones and fill any gaps.
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        world = obj.matrix_world.copy()
        mode = "ARMATURE_AUTO" if spec["weights"] == "auto" else "ARMATURE_ENVELOPE"
        try:
            bpy.ops.object.parent_set(type=mode)
        except RuntimeError:
            pass
        for mod in [m for m in obj.modifiers if m.type == "ARMATURE"]:
            obj.modifiers.remove(mod)
        obj.parent = rig
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = world
        table = read_groups(obj, names)
        for group in [g for g in obj.vertex_groups if g.name in {b.name for b in rig.data.bones}
                      and g.name not in names]:
            obj.vertex_groups.remove(group)
        total = sum(table.values())
        empty = total < 1e-4
        for name in names:
            column = numpy.where(empty, fallback[name], table[name] / numpy.maximum(total, 1e-12))
            table[name] = column
    write_groups(obj, table)
    mod = obj.modifiers.new("rig", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = False


def follow(obj, rig, bone_name):
    """Rigid bone parent that keeps the object's rest placement in rig space."""
    bone = rig.data.bones[bone_name]
    basis = obj.matrix_basis.copy()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
    obj.matrix_basis = basis


def quaternion(bone, degrees, axes):
    q = Euler([math.radians(d) for d in degrees], "XYZ").to_quaternion()
    if axes == "rig":
        rest = bone.matrix_local.to_quaternion()
        q = rest.inverted() @ q @ rest
    return q


def clips(rig, node, shape_curves):
    """One Blender action per clip, plus an NLA timeline that plays node['play']."""
    actions = {}
    for clip_id, spec in node["actions"].items():
        action = bpy.data.actions.new(clip_id)
        action.id_root = "OBJECT"
        action.use_fake_user = True
        curves = []

        def track(path, group, values):
            for i, keys in enumerate(values):
                curve = action.fcurves.new(path, index=i, action_group=group)
                curve.keyframe_points.add(len(keys))
                for point, (frame, value) in zip(curve.keyframe_points, keys):
                    point.co = (frame, value)
                curves.append(curve)

        for bone in rig.data.bones:
            base = f'pose.bones["{bone.name}"].'
            tracks = spec["bones"].get(bone.name, {})
            rest = bone.matrix_local.to_quaternion()
            if "r" in tracks:
                columns, previous = [[] for _ in range(4)], None
                for frame, *xyz in tracks["r"]:
                    q = quaternion(bone, xyz, spec["axes"])
                    if previous is not None and previous.dot(q) < 0:
                        q.negate()
                    previous = q
                    for i in range(4):
                        columns[i].append((frame, q[i]))
                track(base + "rotation_quaternion", bone.name, columns)
            else:
                track(base + "rotation_quaternion", bone.name, [[(1, v)] for v in (1, 0, 0, 0)])
            if "p" in tracks:
                columns = [[] for _ in range(3)]
                for frame, *xyz in tracks["p"]:
                    v = Vector(xyz)
                    if spec["axes"] == "rig":
                        v = rest.inverted() @ v
                    for i in range(3):
                        columns[i].append((frame, v[i]))
                track(base + "location", bone.name, columns)
            else:
                track(base + "location", bone.name, [[(1, 0)] for _ in range(3)])
            if "s" in tracks:
                columns = [[(k[0], k[1 + i]) for k in tracks["s"]] for i in range(3)]
                track(base + "scale", bone.name, columns)
            else:
                track(base + "scale", bone.name, [[(1, 1)] for _ in range(3)])
        shape_curves(curves, spec["ease"])
        action.frame_range = (1, spec["frames"] + 1)
        action.use_frame_range = True
        actions[clip_id] = action
    if not actions:
        return actions
    order = node["play"] or [next(iter(actions))]
    data = rig.animation_data_create()
    data.action = None
    lanes = [data.nla_tracks.new(), data.nla_tracks.new()]
    lanes[0].name, lanes[1].name = "vertice.a", "vertice.b"
    start, fade = 1, node["fade"]
    for i, clip_id in enumerate(order):
        action = actions[clip_id]
        length = node["actions"][clip_id]["frames"]
        strip = lanes[i % 2].strips.new(f"{i}.{clip_id}", int(start), action)
        strip.action_frame_start, strip.action_frame_end = 1, length + 1
        strip.frame_end = start + length
        strip.blend_type = "REPLACE"
        last = i == len(order) - 1
        strip.extrapolation = ("HOLD" if i == 0 else "HOLD_FORWARD") if last else "NOTHING"
        span = min(fade, length // 2)
        if i > 0:
            strip.blend_in = span
        if i < len(order) - 1:
            strip.blend_out = span
        start = start + length - (span if i < len(order) - 1 else 0)
    return actions


def timeline(node):
    """Frames used by the play sequence, including cross-fades."""
    order = node["play"] or list(node["actions"])[:1]
    total, fade = 0, node["fade"]
    for i, clip_id in enumerate(order):
        length = node["actions"][clip_id]["frames"]
        total += length - (min(fade, length // 2) if i < len(order) - 1 else 0)
    return total
