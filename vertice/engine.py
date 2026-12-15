"""Trusted worker launched by Blender 4.3 in background mode. Receives data only."""

import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geometry
import rigging
import studio


def empty(name):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.empty_display_size = 0.15
    return obj


def rotation(degrees):
    return tuple(map(math.radians, degrees))


# CSS-style cubic-bezier presets: x1, y1, x2, y2. y outside 0..1 gives overshoot.
EASES = {"back": (0.68, -0.55, 0.27, 1.55), "out-back": (0.34, 1.56, 0.64, 1),
         "in-back": (0.36, 0, 0.66, -0.56)}


def bezier(curve, x1, y1, x2, y2):
    """Apply one cubic-bezier to every segment, like CSS timing functions."""
    points = curve.keyframe_points
    for key in points:
        key.interpolation = "BEZIER"
        key.handle_left_type = key.handle_right_type = "FREE"
    for a, b in zip(points, points[1:]):
        (f0, v0), (f1, v1) = a.co, b.co
        df, dv = f1 - f0, v1 - v0
        a.handle_right = (f0 + x1 * df, v0 + y1 * dv)
        b.handle_left = (f0 + x2 * df, v0 + y2 * dv)
    first, last = points[0], points[-1]
    first.handle_left = (first.co[0] - 1, first.co[1])
    last.handle_right = (last.co[0] + 1, last.co[1])


def animate(obj, tracks, ease="linear", cycle=False):
    for prop, keys in tracks.items():
        attr = {"p": "location", "r": "rotation_euler", "s": "scale"}[prop]
        for frame, *values in keys:
            setattr(obj, attr, rotation(values) if prop == "r" else values)
            obj.keyframe_insert(data_path=attr, frame=frame)
    if tracks:
        shape_curves(obj.animation_data.action.fcurves, ease, cycle)


def shape_curves(curves, ease="linear", cycle=False):
    curve_ease = EASES.get(ease, ease) if isinstance(ease, (str, list)) else ease
    for curve in curves:
        if cycle:
            curve.modifiers.new("CYCLES")
        if isinstance(curve_ease, (list, tuple)):
            bezier(curve, *curve_ease)
            continue
        for key in curve.keyframe_points:
            key.interpolation = {"linear": "LINEAR", "smooth": "BEZIER", "step": "CONSTANT"}[ease]
            if ease == "smooth":
                key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
        curve.update()


def place(obj, node, refs, frames, copy=0):
    if "parent" in node:
        obj.parent = refs[node["parent"]]
    pos, angles = Vector(node["p"]), list(node["r"])
    layout = node.get("repeat", {})
    if "step" in layout:
        pos += copy * Vector(layout["step"])
    if "arc" in layout:
        angle = layout["arc"] * copy / layout["n"]
        theta = math.radians(angle)
        pos.x, pos.y = (pos.x * math.cos(theta) - pos.y * math.sin(theta),
                        pos.x * math.sin(theta) + pos.y * math.cos(theta))
        angles[2] += angle
    obj.location = pos
    obj.rotation_euler = rotation(angles)
    obj.scale = node["s"] if isinstance(node["s"], list) else [node["s"]] * 3
    tracks = dict(node["keys"])
    if "spin" in node:
        end = [a + delta for a, delta in zip(angles, node["spin"])]
        tracks["r"] = [[1, *angles], [frames + 1, *end]]
    animate(obj, tracks, node["ease"])


def particles(name, parent, node, spec, mat):
    rng = random.Random(f"{spec['seed']}:{name}")
    life = node.get("life", max(4, spec["frames"]))
    mesh = geometry.geometry(name, {"type": "ico", "radius": node["radius"], "levels": 1})
    mesh.materials.append(mat)
    for i in range(node["n"]):
        dot = bpy.data.objects.new(f"{name}.{i:03}", mesh)
        bpy.context.collection.objects.link(dot)
        dot.parent = parent
        origin = Vector([v * rng.uniform(-0.5, 0.5) for v in node["spread"]])
        speed = Vector(node["velocity"]) * rng.uniform(0.6, 1.4)
        size = rng.uniform(0.45, 1.3)
        start = 1 - rng.randrange(life)
        tracks = {"p": [], "s": []}
        for phase in (0, 0.12, 0.35, 0.6, 0.85, 1):
            t = phase * life / spec["fps"]
            pos = origin + speed * t
            pos.z += 0.5 * node["gravity"] * t * t
            scale = 0.0001 if phase in (0, 1) else size
            tracks["p"].append([start + phase * life, *pos])
            tracks["s"].append([start + phase * life, scale, scale, scale])
        animate(dot, tracks, cycle=True)
        yield dot


def populate(spec):
    refs, export, by_id = {}, [], {}
    # Per-face jitter: from the material, or 0.12 by default in low-poly scenes.
    default = 0.12 if spec.get("lowpoly") else 0
    jitters = {}
    for node in spec["objects"].values():
        key = node.get("mat")
        if key and key not in jitters:
            data = spec["mats"].get(key, key)
            amount = data.get("jitter") if isinstance(data, dict) else None
            jitters[key] = default if amount is None else amount
    jitters.setdefault("#b8c3cc", default)

    def with_jitter(key, data):
        data = {"color": data} if isinstance(data, str) else dict(data)
        if jitters.get(key):
            data["jitter"] = jitters[key]
        return data

    mats = {name: studio.material(name, with_jitter(name, data)) for name, data in spec["mats"].items()}

    def get_mat(key):
        if key == "vertice.bone" and key not in mats:
            mats[key] = studio.material(key, {"color": "#ff6a1a", "emit": 1.5, "rough": 0.4})
        if key not in mats:
            mats[key] = studio.material(key, with_jitter(key, key))
        return mats[key]

    for name, node in spec["objects"].items():
        kind = node["type"]
        if kind in ("group", "particles"):
            base = empty(name)
        elif kind == "rig":
            base = rigging.armature(name, node)
        elif kind == "instance":
            base = refs[node["of"]].copy()
            base.animation_data_clear()
            base.name = name
            bpy.context.collection.objects.link(base)
            base.parent = None
            if "mat" in node:
                base.material_slots[0].link = "OBJECT"
                base.material_slots[0].material = get_mat(node["mat"])
        else:
            if spec.get("lowpoly") and "smooth" not in node:
                node = {**node, "smooth": False}
            base = geometry.shape(name, node, refs)
            key = node.get("mat", "#b8c3cc")
            base.data.materials.append(get_mat(key))
            amount = jitters.get(key)
            if amount:
                geometry.facets(base.data, amount, f"{spec['seed']}:{name}")
        refs[name] = base
        instances = by_id[name] = [base]
        for i in range(1, node.get("repeat", {}).get("n", 1)):
            clone = base.copy()
            clone.name = f"{name}.{i:03}"
            bpy.context.collection.objects.link(clone)
            instances.append(clone)
        for i, obj in enumerate(instances):
            place(obj, node, refs, spec["frames"], i)
        if "bone" in node:
            rigging.follow(base, refs[node["parent"]], node["bone"])
        if "skin" in node:
            rigging.skin(base, refs[node["skin"]["rig"]], node["skin"])
        if kind == "rig":
            rigging.clips(base, node, shape_curves)
            if node["show"]:
                rigging.show(base, get_mat("vertice.bone"))
        if kind == "particles":
            instances.extend(particles(name, base, node, spec, get_mat(node["mat"])))
        if node.get("role", "model") == "model":
            export.extend(instances)
    return refs, export, by_id


def camera(scene, settings, refs):
    data = bpy.data.cameras.new("Camera")
    data.lens = settings["lens"]
    data.clip_end = 10000
    if "ortho" in settings:
        data.type = "ORTHO"
        data.ortho_scale = settings["ortho"]
    obj = bpy.data.objects.new("camera.main", data)
    scene.collection.objects.link(obj)
    scene.camera = obj
    obj.location = settings["p"]
    if "path" in settings:
        animate(obj, {"p": settings["path"]}, "smooth")
    look = settings["look"]
    if isinstance(look, str):
        target = refs[look]
    else:
        target = empty("camera.target")
        target.location = look
    constraint = obj.constraints.new(type="TRACK_TO")
    constraint.track_axis, constraint.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
    constraint.target = target
    if "fstop" in settings:
        data.dof.use_dof = True
        data.dof.focus_object = target
        data.dof.aperture_fstop = settings["fstop"]


def metrics(objects, limit):
    graph = bpy.context.evaluated_depsgraph_get()
    stats = dict(meshes=0, vertices=0, triangles=0, boundary_edges=0, nonmanifold_edges=0, degenerate=0)
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    topology = {}
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.data
        stats["meshes"] += 1
        stats["triangles"] += len(mesh.loop_triangles)
        if stats["triangles"] > limit:
            raise ValueError("a geometria avaliada excede o limite de triângulos")
        stats["vertices"] += len(mesh.vertices)
        if mesh.as_pointer() not in topology:
            use = [0] * len(mesh.edges)
            for loop in mesh.loops:
                use[loop.edge_index] += 1
            topology[mesh.as_pointer()] = (
                use.count(1), sum(x != 2 for x in use),
                sum(face.area < 1e-12 for face in mesh.polygons),
            )
        boundary, nonmanifold, degenerate = topology[mesh.as_pointer()]
        stats["boundary_edges"] += boundary
        stats["nonmanifold_edges"] += nonmanifold
        stats["degenerate"] += degenerate
        world = evaluated.matrix_world
        for vertex in mesh.vertices:
            for i, value in enumerate(world @ vertex.co):
                lo[i], hi[i] = min(lo[i], value), max(hi[i], value)
    if stats["vertices"]:
        stats["bounds"] = [[round(v, 5) for v in corner] for corner in (lo, hi)]
    return stats


def expose_bsdf():
    """Toon materials keep a Principled node off the output; connect it for bakes and GLB."""
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        tree = mat.node_tree
        bsdf = tree.nodes.get("Principled BSDF")
        output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if bsdf and output and not any(l.from_node == bsdf for l in output.inputs["Surface"].links):
            tree.links.new(bsdf.outputs[0], output.inputs["Surface"])


def bake_textures(scene, spec, refs):
    """Optional albedo bake of patterned materials, once per source, shared by copies."""
    scene.cycles.samples = 1
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    for name, node in spec["objects"].items():
        if "texture" not in node:
            continue
        obj = refs[name]
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if not obj.data.uv_layers:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(island_margin=0.02)
            bpy.ops.object.mode_set(mode="OBJECT")
        # Only copies linked to this mesh should pick up its UV texture.
        mat = obj.data.materials[0].copy()
        obj.data.materials[0] = mat
        tree = mat.node_tree
        texture = tree.nodes.new("ShaderNodeTexImage")
        size = node["texture"]
        texture.image = bpy.data.images.new(name + ".albedo", width=size, height=size, alpha=False)
        tree.nodes.active = texture
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=8)
        texture.image.pack()
        bsdf = tree.nodes.get("Principled BSDF")
        tree.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])


def export_geometry(scene, spec, refs, objects, formats, folder):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if "obj" in formats:
        bpy.ops.wm.obj_export(filepath=str(folder / "scene.obj"), export_selected_objects=True)
    if "stl" in formats:
        bpy.ops.wm.stl_export(filepath=str(folder / "scene.stl"), export_selected_objects=True)
    if {"glb", "html"}.intersection(formats):
        expose_bsdf()
        bake_textures(scene, spec, refs)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        # Keep the explicit base color when the procedural shader was not baked.
        for mat in bpy.data.materials:
            if mat.use_nodes:
                tree = mat.node_tree
                bsdf = tree.nodes.get("Principled BSDF")
                output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if bsdf and output and not any(l.from_node == bsdf for l in output.inputs["Surface"].links):
                    tree.links.new(bsdf.outputs[0], output.inputs["Surface"])  # toon: export base colour
                if bsdf:
                    for socket in ("Base Color", "Normal"):
                        for link in list(bsdf.inputs[socket].links):
                            if link.from_node.type != "TEX_IMAGE":
                                tree.links.remove(link)
        rigs = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
        for obj in rigs:
            obj.select_set(True)
        clips = any(obj.animation_data and obj.animation_data.nla_tracks for obj in rigs)
        for obj in rigs:
            # The NLA timeline is for renders. Export one glTF animation per action instead.
            if obj.animation_data:
                for lane in list(obj.animation_data.nla_tracks):
                    obj.animation_data.nla_tracks.remove(lane)
                for action in bpy.data.actions:
                    if action.fcurves and action.fcurves[0].data_path.startswith("pose.bones"):
                        lane = obj.animation_data.nla_tracks.new()
                        lane.name = action.name
                        lane.strips.new(action.name, int(action.frame_range[0]), action)
                        lane.mute = True
        animated = clips or any(obj.animation_data and obj.animation_data.action for obj in objects)
        # Include the closing pose so a loop has exactly frames / fps seconds.
        scene.frame_end += 1
        scene.frame_set(1)
        # With skeleton clips every action becomes its own glTF animation (Parado, Andar...).
        bpy.ops.export_scene.gltf(
            filepath=str(folder / "scene.glb"), export_format="GLB", use_selection=True,
            export_apply=True, export_animations=animated,
            export_animation_mode="ACTIONS" if clips else "SCENE",
            export_anim_scene_split_object=False, export_anim_slide_to_zero=True,
            export_frame_range=not clips, export_optimize_animation_size=True, export_force_sampling=True,
            export_skins=True, export_def_bones=False, export_rest_position_armature=True,
            export_vertex_color="ACTIVE", export_all_vertex_colors=False,
        )


def preview(scene, bounds, folder, samples, layout):
    """Contact sheet with four automatic views of the whole model (2 x 2, 256 px each)."""
    import numpy
    views, side, cap = layout
    lo, hi = Vector(bounds[0]), Vector(bounds[1])
    center, radius = (lo + hi) / 2, max((hi - lo).length / 2, 1e-3)
    data = bpy.data.cameras.new("preview")
    data.lens = 50
    data.clip_end = 10000
    cam = bpy.data.objects.new("camera.preview", data)
    scene.collection.objects.link(cam)
    distance = radius / math.sin(math.atan(18 / data.lens)) * 1.08
    render, saved = scene.render, (scene.camera, scene.render.resolution_x, scene.render.resolution_y,
                                   scene.cycles.samples, scene.render.filepath)
    scene.camera = cam
    render.resolution_x = render.resolution_y = side
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    scene.cycles.samples = min(samples, cap)
    sheet = numpy.zeros((2 * side, 2 * side, 4), dtype=numpy.float32)
    # Front, three-quarter, right side, high three-quarter.
    for i, (azimuth, elevation) in enumerate([(-90, 12), (-45, 25), (0, 12), (-60, 62)][:views]):
        az, el = math.radians(azimuth), math.radians(elevation)
        direction = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
        cam.location = center + direction * distance
        cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        render.filepath = str(folder / f"view{i}.png")
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(render.filepath)
        pixels = numpy.empty(side * side * 4, dtype=numpy.float32)
        image.pixels.foreach_get(pixels)
        bpy.data.images.remove(image)
        row, col = 1 - i // 2, i % 2  # image rows start at the bottom
        sheet[row * side:(row + 1) * side, col * side:(col + 1) * side] = pixels.reshape(side, side, 4)
    out = bpy.data.images.new("preview", width=2 * side, height=2 * side, alpha=True)
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw = str(folder / "preview.png")
    out.file_format = "PNG"
    out.save()
    scene.camera, render.resolution_x, render.resolution_y, scene.cycles.samples, render.filepath = saved
    bpy.data.objects.remove(cam, do_unlink=True)


def write_html(spec, folder, refs):
    import viewer
    cam = spec["camera"]
    target = cam["look"]
    if isinstance(target, str):
        target = list(refs[target].matrix_world.translation)
    lights = list(spec["lights"].values())
    light = lights[0]["p"] if lights else [-4, -4, 6]
    text = viewer.page((folder / "scene.glb").read_bytes(), spec, cam["p"], target, light)
    (folder / "scene.html").write_text(text, encoding="utf8")


def run(job, folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    spec, formats = job["scene"], job["formats"]
    studio.setup(scene, spec, job["plan"])
    refs, objects, by_id = populate(spec)
    camera(scene, spec["camera"], refs)
    scene.frame_set(job["frame"])
    stats = metrics(objects, job["max_tris"])
    if not stats["triangles"] and set(formats) - {"stats", "png", "mp4", "blend", "preview"}:
        raise ValueError("não há geometria de modelo para exportar")
    hulls = []
    if spec["outline"] and stats["triangles"] and {"preview", "png", "mp4", "blend"}.intersection(formats):
        cam = spec["camera"]
        look = refs[cam["look"]].matrix_world.translation if isinstance(cam["look"], str) else Vector(cam["look"])
        hulls = studio.ink(objects, (Vector(cam["p"]) - look).length, cam["lens"], spec["outline"])
    if "preview" in formats:
        if not stats["triangles"]:
            raise ValueError("não há geometria de modelo para a prévia")
        preview(scene, stats["bounds"], folder, job["plan"]["samples"], job["preview"])
    if job.get("target"):
        target = by_id[job["target"]]
        subtree = {item for obj in target for item in [obj, *obj.children_recursive]}
        stats = metrics(subtree, job["max_tris"])
    if "blend" in formats:
        bpy.ops.wm.save_as_mainfile(filepath=str(folder / "scene.blend"), compress=True)
    render = scene.render
    if "png" in formats:
        render.filepath = str(folder / "scene.png")
        render.image_settings.file_format = "PNG"
        render.image_settings.color_mode = "RGBA" if render.film_transparent else "RGB"
        bpy.ops.render.render(write_still=True)
    if "mp4" in formats:
        render.use_persistent_data = True
        render.filepath = str(folder / "scene.mp4")
        render.use_file_extension = False
        render.image_settings.file_format = "FFMPEG"
        render.ffmpeg.format = "MPEG4"
        render.ffmpeg.codec = "H264"
        render.ffmpeg.constant_rate_factor = "HIGH"
        render.film_transparent = False
        bpy.ops.render.render(animation=True)
        scene.frame_set(job["frame"])
    denoise = scene.cycles.use_denoising
    for obj, mod in hulls:  # outlines are a render effect, never exported geometry
        obj.modifiers.remove(mod)
    if {"glb", "obj", "stl", "html"}.intersection(formats):
        export_geometry(scene, spec, refs, objects, formats, folder)
    if "html" in formats:
        scene.frame_set(1)
        write_html(spec, folder, refs)
    return {"stats": stats, "blender": bpy.app.version_string,
            "denoise": denoise}


if __name__ == "__main__":
    path = Path(sys.argv[sys.argv.index("--") + 1])
    result = run(json.loads(path.read_text(encoding="utf8")), path.parent)
    path.with_name("result.json").write_text(json.dumps(result), encoding="utf8")
