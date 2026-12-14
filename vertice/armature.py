"""Blender side of the declarative armature and skin contract."""

import math

import bpy
import numpy as np


def create(name, spec):
    data = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.show_in_front = True
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for key, item in spec["bones"].items():
            bone = data.edit_bones.new(key)
            bone.head = item["head"]
            bone.tail = item["tail"]
            bone.roll = math.radians(item["roll"])
            bone.use_deform = item["deform"]
            if "parent" in item:
                bone.parent = data.edit_bones[item["parent"]]
                # Keep translations available for facial controls and other
                # bones with a position channel, even where endpoints meet.
                pose = spec["pose"].get(key, {})
                movable = "p" in pose.get("keys", {}) or any(pose.get("p", []))
                bone.use_connect = not movable and bone.head == bone.parent.tail
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    if len(data.bones) != len(spec["bones"]):
        raise ValueError(f"{name}: o Blender descartou um osso degenerado")
    return obj


def proximity(obj, rig, names):
    """Blend the two closest rest segments. Never allocate vertices × bones."""
    xyz = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", xyz)
    matrix = np.asarray(obj.matrix_basis, dtype=float)
    points = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    best = np.full(len(points), np.inf)
    second = best.copy()
    first_idx = np.zeros(len(points), dtype=int)
    other_idx = first_idx.copy()
    for i, name in enumerate(names):
        bone = rig.data.bones[name]
        start = np.asarray(bone.head_local, dtype=float)
        axis = np.asarray(bone.tail_local, dtype=float) - start
        delta = points - start
        t = np.clip(np.einsum("ij,j->i", delta, axis) / axis.dot(axis), 0, 1)
        delta -= t[:, None] * axis
        distance = np.einsum("ij,ij->i", delta, delta)
        closer = distance < best
        replaces = distance < second
        second[replaces] = distance[replaces]
        other_idx[replaces] = i
        second[closer] = best[closer]
        other_idx[closer] = first_idx[closer]
        best[closer] = distance[closer]
        first_idx[closer] = i

    for i, (a, b) in enumerate(zip(first_idx, other_idx)):
        if a == b or not math.isfinite(second[i]):
            yield {names[a]: 1.0}
        else:
            total = best[i] + second[i]
            weight = best[i] / total if total > 1e-15 else .5
            yield {names[a]: 1.0 - weight, names[b]: weight}


def bind(obj, rig, skin):
    # Vertex group indices live on the mesh. Separate instances before writing.
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    if "bone" in skin:
        group = obj.vertex_groups.new(name=skin["bone"])
        group.add(list(range(len(obj.data.vertices))), 1, "REPLACE")
    else:
        rows = skin["weights"] if "weights" in skin else proximity(obj, rig, skin["auto"])
        groups = {}
        for index, influences in enumerate(rows):
            total = sum(influences.values())
            for name, weight in influences.items():
                if not weight:
                    continue
                if name not in groups:
                    groups[name] = obj.vertex_groups.new(name=name)
                groups[name].add([index], float(weight / total), "REPLACE")
    # Geometry (especially mirror) must be completed BEFORE skeletal motion.
    obj.modifiers.new("skin", "ARMATURE").object = rig
