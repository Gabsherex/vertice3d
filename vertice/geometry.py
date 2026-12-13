"""Blender-side geometry constructors. All dimensions are local, before scale."""

import math

import bmesh
import bpy


def surface(name, coords, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coords, [], faces)
    if mesh.validate():
        raise ValueError(f"{name}: a malha contém faces inválidas")
    mesh.update()
    return mesh


def lathe(name, profile, n, closed=False):
    # Each pole has just one vertex. Never produce a zero-area quad on the axis.
    vertices, rings, faces = [], [], []
    for radius, z in profile:
        ring = []
        for i in range(n if radius else 1):
            angle = math.tau * i / n
            ring.append(len(vertices))
            vertices.append((radius * math.cos(angle), radius * math.sin(angle), z))
        rings.append(ring if radius else ring * n)
    for a, b in zip(rings, rings[1:] + rings[:int(closed)]):
        for i in range(n):
            j = (i + 1) % n
            face = list(dict.fromkeys((a[i], a[j], b[j], b[i])))
            if len(face) > 2:
                faces.append(face)
    return surface(name, vertices, faces)


def extrude(name, points, height):
    n = len(points)
    area = sum(x * b - y * a for (x, y), (a, b) in zip(points, points[1:] + points[:1]))
    if area < 0:
        points = points[::-1]
    vertices = [(x, y, z) for z in (-height / 2, height / 2) for x, y in points]
    faces = [list(reversed(range(n))), list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, j + n, i + n])
    return surface(name, vertices, faces)


def tube(name, o):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = o["resolution"]
    curve.bevel_depth = o["radius"]
    curve.bevel_resolution = 3
    curve.use_fill_caps = True
    spline = curve.splines.new("BEZIER" if o["curved"] else "POLY")
    spline.use_cyclic_u = o["closed"]
    points = spline.bezier_points if o["curved"] else spline.points
    points.add(len(o["points"]) - 1)
    for point, co in zip(points, o["points"]):
        if o["curved"]:
            point.co = co
            point.handle_left_type = point.handle_right_type = "AUTO"
        else:
            point.co = (*co, 1)
    temp = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(temp)
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(temp.evaluated_get(graph))
    bpy.data.objects.remove(temp, do_unlink=True)
    bpy.data.curves.remove(curve)
    # Blender produces separate end caps on curves.
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def horn(name, o):
    """Rings along a circular arc in the XZ plane; radius goes from radius to top."""
    n, rings, length = o["segments"], o["rings"], o["length"]
    bend = math.radians(o["curve"])
    vertices, faces, loops = [], [], []
    for i in range(rings + 1):
        t = i / rings
        theta = bend * t
        if abs(bend) < 1e-6:
            centre, side = (0, 0, length * t), (1, 0, 0)
        else:
            arc = length / bend
            centre = (arc * (1 - math.cos(theta)), 0, arc * math.sin(theta))
            side = (math.cos(theta), 0, -math.sin(theta))
        radius = o["radius"] + (o["top"] - o["radius"]) * t
        if i == rings and radius == 0:
            loops.append([len(vertices)])
            vertices.append(centre)
            break
        loop = []
        for k in range(n):
            a = math.tau * k / n
            c, d = radius * math.cos(a), radius * math.sin(a)
            loop.append(len(vertices))
            vertices.append((centre[0] + c * side[0], centre[1] + d, centre[2] + c * side[2]))
        loops.append(loop)
    faces.append(list(reversed(loops[0])))
    for a, b in zip(loops, loops[1:]):
        for k in range(n):
            j = (k + 1) % n
            if len(b) == 1:
                faces.append([a[k], a[j], b[0]])
            else:
                faces.append([a[k], a[j], b[j], b[k]])
    if len(loops[-1]) > 1:
        faces.append(loops[-1])
    return surface(name, vertices, faces)


def facets(mesh, amount, seed):
    """Per-face brightness variation stored as the 'jitter' colour attribute."""
    import random
    rng = random.Random(seed)
    layer = mesh.color_attributes.new("jitter", "BYTE_COLOR", "CORNER")
    for poly in mesh.polygons:
        v = 1 - amount * rng.random()
        for index in poly.loop_indices:
            layer.data[index].color = (v, v, v, 1)
    mesh.color_attributes.active_color = layer


def geometry(name, o):
    kind = o["type"]
    if kind == "horn":
        return horn(name, o)
    if kind == "mesh":
        return surface(name, o["vertices"], o["faces"])
    if kind == "tube":
        return tube(name, o)
    if kind == "lathe":
        return lathe(name, o["profile"], o["segments"], o["closed"])
    if kind == "torus":
        profile = [(o["radius"] + o["tube"] * math.cos(t), o["tube"] * math.sin(t))
                   for t in (math.tau * i / o["sides"] for i in range(o["sides"]))]
        return lathe(name, profile, o["segments"], True)
    if kind == "extrude":
        return extrude(name, o["points"], o["height"])
    if kind in ("box", "plane"):
        x, y = (v / 2 for v in o["size"][:2])
        corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
        if kind == "box":
            return extrude(name, corners, o["size"][2])
        return surface(name, [(a, b, 0) for a, b in corners], [[0, 1, 2, 3]])
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    if kind == "sphere":
        bm.loops.layers.uv.verify()
        bmesh.ops.create_uvsphere(bm, u_segments=o["segments"], v_segments=max(o["segments"] // 2, 3),
                                  radius=o["radius"], calc_uvs=True)
    elif kind == "ico":
        bmesh.ops.create_icosphere(bm, subdivisions=o["levels"], radius=o["radius"])
    elif kind in ("cylinder", "cone"):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=o["segments"], depth=o["height"],
                              radius1=o["radius"], radius2=o.get("top", o["radius"]))
    else:
        raise ValueError(kind)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def shape(name, o, refs):
    mesh = geometry(name, o)
    smooth = o.get("smooth", o["type"] not in ("box", "plane", "extrude", "mesh", "ico"))
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.set_sharp_from_angle(angle=math.radians(48))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for spec in o["mods"]:
        op = spec["op"]
        add = obj.modifiers.new
        if op == "bevel":
            mod = add(op, "BEVEL")
            mod.width = spec["width"]
            mod.segments = spec["segments"]
            mod.limit_method = "ANGLE"
            mod.angle_limit = math.radians(spec["angle"])
            mod.harden_normals = True
            mod.use_clamp_overlap = True
        elif op == "subdiv":
            mod = add(op, "SUBSURF")
            mod.levels = mod.render_levels = spec["levels"]
        elif op == "shell":
            mod = add(op, "SOLIDIFY")
            mod.thickness = spec["thickness"]
            mod.use_even_offset = True
        elif op == "mirror":
            mod = add(op, "MIRROR")
            mod.use_axis = tuple(spec["axis"] == axis for axis in "xyz")
        elif op == "array":
            mod = add(op, "ARRAY")
            mod.count = spec["n"]
            mod.use_relative_offset = False
            mod.use_constant_offset = True
            mod.constant_offset_displace = spec["step"]
        elif op == "displace":
            noise = bpy.data.textures.new(name + ".noise", "CLOUDS")
            noise.noise_scale = spec["scale"]
            mod = add(op, "DISPLACE")
            mod.texture = noise
            mod.texture_coords = "LOCAL"
            mod.strength = spec["strength"]
        else:
            mod = add(op, "BOOLEAN")
            mod.operation = {"subtract": "DIFFERENCE", "intersect": "INTERSECT", "union": "UNION"}[op]
            mod.solver = "EXACT"
            mod.object = refs[spec["with_id"]]
    if o["role"] == "tool":
        obj.hide_render = True
        obj.display_type = "WIRE"
    return obj
