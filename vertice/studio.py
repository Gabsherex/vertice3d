"""Cycles materials, studio lighting and post-processing inside Blender."""

import math

import bpy
from mathutils import Vector


def color(hex_rgb):
    def linear(byte):
        x = int(byte, 16) / 255
        return x / 12.92 if x < 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return tuple(linear(hex_rgb[i:i + 2]) for i in (1, 3, 5))


# Set by setup() for style=toon: world direction towards the key light.
TOON = None


def paint(tree, spec, rgb, crisp):
    """Base colour socket: flat colour or procedural pattern between color and second."""
    base = tree.nodes.new("ShaderNodeRGB")
    base.outputs[0].default_value = rgb
    pattern = spec.get("pattern")
    if not pattern:
        return base.outputs[0], None
    second = (*color(spec["second"]), 1)
    if pattern in ("dots", "cracks"):
        tex = tree.nodes.new("ShaderNodeTexVoronoi")
        tex.inputs["Scale"].default_value = spec["frequency"]
        if pattern == "cracks":
            tex.feature = "DISTANCE_TO_EDGE"
        tex.inputs["Randomness"].default_value = 0.85
        fac, edge = tex.outputs["Distance"], 0.32 if pattern == "dots" else 0.035
        first, last = second, rgb
    elif pattern == "wood":
        # Vertical grain: noise stretched along Z, in object space so it follows skinning.
        coords = tree.nodes.new("ShaderNodeTexCoord")
        mapping = tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (1, 1, 0.08)
        tree.links.new(coords.outputs["Object"], mapping.inputs["Vector"])
        tex = tree.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = spec["frequency"]
        tex.inputs["Detail"].default_value = 8
        tex.inputs["Distortion"].default_value = 1.5
        tree.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        fac, edge, first, last = tex.outputs["Fac"], 0.5, rgb, second
    else:
        bands = pattern == "bands"
        tex = tree.nodes.new("ShaderNodeTexWave" if bands else "ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = spec["frequency"]
        if bands:
            tex.bands_direction = "Z"
            if not crisp:
                tex.inputs["Distortion"].default_value = 4
                tex.inputs["Detail Scale"].default_value = 2
        else:
            tex.inputs["Detail"].default_value = 4
        fac, edge, first, last = tex.outputs["Fac"], 0.5, rgb, second
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    low, high = ramp.color_ramp.elements
    low.color, high.color = first, last
    if crisp or pattern in ("dots", "cracks"):
        ramp.color_ramp.interpolation = "CONSTANT"
        high.position = edge
    else:
        low.position, high.position = 0.18, 0.82
    tree.links.new(fac, ramp.inputs[0])
    return ramp.outputs[0], tex


def jitter(tree, socket):
    """Multiply by the per-face 'jitter' colour attribute (low-poly look)."""
    attr = tree.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "jitter"
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    tree.links.new(socket, mix.inputs[6])
    tree.links.new(attr.outputs["Color"], mix.inputs[7])
    return mix.outputs[2]


def toon(mat, spec, rgb):
    """Cel shading for Cycles: soft bands from normal . light, cool shadows,
    a rim light on the silhouette and a highlight on shiny materials."""
    tree = mat.node_tree
    tree.nodes.clear()
    geo = tree.nodes.new("ShaderNodeNewGeometry")
    dot = tree.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = TOON
    tree.links.new(geo.outputs["Normal"], dot.inputs[0])
    remap = tree.nodes.new("ShaderNodeMapRange")
    remap.inputs["From Min"].default_value = -1
    tree.links.new(dot.outputs["Value"], remap.inputs["Value"])
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    shadow, light = ramp.color_ramp.elements
    shadow.position, shadow.color = 0, (0.5, 0.47, 0.62, 1)
    light.position, light.color = 0.45, (0.8, 0.78, 0.86, 1)
    ramp.color_ramp.elements.new(0.62).color = (1, 1, 1, 1)
    if spec.get("metal", 0) > 0.5 or spec.get("rough", 0.36) < 0.25:
        ramp.color_ramp.elements.new(0.9).color = (1.7, 1.7, 1.7, 1)
    tree.links.new(remap.outputs["Result"], ramp.inputs[0])
    colour, _ = paint(tree, spec, rgb, crisp=True)
    flat = colour
    if spec.get("jitter"):
        colour = jitter(tree, colour)
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    tree.links.new(colour, mix.inputs[6])
    tree.links.new(ramp.outputs["Color"], mix.inputs[7])
    # Rim: lighten the outer silhouette a little, like a back light.
    weight = tree.nodes.new("ShaderNodeLayerWeight")
    weight.inputs["Blend"].default_value = 0.35
    rim = tree.nodes.new("ShaderNodeValToRGB")
    rim.color_ramp.interpolation = "CONSTANT"
    off, on = rim.color_ramp.elements
    off.color, on.color, on.position = (0, 0, 0, 1), (0.16, 0.15, 0.13, 1), 0.82
    tree.links.new(weight.outputs["Facing"], rim.inputs[0])
    add = tree.nodes.new("ShaderNodeMix")
    add.data_type, add.blend_type = "RGBA", "ADD"
    add.inputs["Factor"].default_value = 1
    tree.links.new(mix.outputs[2], add.inputs[6])
    tree.links.new(rim.outputs["Color"], add.inputs[7])
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1 + spec.get("emit", 0)
    tree.links.new(add.outputs[2], emit.inputs["Color"])
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emit.outputs[0], out.inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    # Off the output: lets GLB export and texture bakes read the painted colour.
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = "Principled BSDF"
    bsdf.inputs["Base Color"].default_value = rgb
    bsdf.inputs["Metallic"].default_value = spec.get("metal", 0)
    bsdf.inputs["Roughness"].default_value = spec.get("rough", 0.36)
    if spec.get("emit"):
        bsdf.inputs["Emission Color"].default_value = rgb
        bsdf.inputs["Emission Strength"].default_value = spec["emit"]
    if spec.get("pattern"):
        tree.links.new(flat, bsdf.inputs["Base Color"])
    return mat


def material(name, spec):
    if isinstance(spec, str):
        spec = {"color": spec}
    spec = {"color": "#b8c3cc", "second": "#ffffff", "frequency": 5, **spec}
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    rgb = (*color(spec["color"]), 1)
    mat.diffuse_color = rgb
    bsdf.inputs["Base Color"].default_value = rgb
    bsdf.inputs["Metallic"].default_value = spec.get("metal", 0)
    bsdf.inputs["Roughness"].default_value = spec.get("rough", 0.36)
    if TOON is not None:
        return toon(mat, spec, rgb)
    if spec.get("emit"):
        bsdf.inputs["Emission Color"].default_value = rgb
        bsdf.inputs["Emission Strength"].default_value = spec["emit"]
        # Many small decorative emitters would otherwise dominate light sampling.
        mat.cycles.emission_sampling = "NONE"
    tex = None
    if spec.get("pattern"):
        colour, tex = paint(tree, spec, rgb, crisp=False)
        if spec.get("jitter"):
            colour = jitter(tree, colour)
        tree.links.new(colour, bsdf.inputs["Base Color"])
    elif spec.get("jitter"):
        base = tree.nodes.new("ShaderNodeRGB")
        base.outputs[0].default_value = rgb
        tree.links.new(jitter(tree, base.outputs[0]), bsdf.inputs["Base Color"])
    if spec.get("bump"):
        if tex is None:
            tex = tree.nodes.new("ShaderNodeTexNoise")
            tex.inputs["Scale"].default_value = spec["frequency"]
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = spec["bump"]
        bump.inputs["Distance"].default_value = 0.04
        out = tex.outputs.get("Fac") or tex.outputs["Distance"]
        tree.links.new(out, bump.inputs["Height"])
        tree.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return mat


def setup(scene, spec, plan):
    scene.frame_start, scene.frame_end = 1, spec["frames"]
    render, fx = scene.render, spec["fx"]
    render.fps = spec["fps"]
    render.engine = "CYCLES"
    render.resolution_percentage = 100
    render.resolution_x, render.resolution_y = plan["size"]
    render.film_transparent = spec["render"]["transparent"]
    render.use_motion_blur = bool(fx["blur"])
    render.motion_blur_shutter = fx["blur"]
    global TOON
    TOON = None
    if spec["style"] == "toon":
        # Flat colours must keep their sRGB hex values on screen.
        scene.view_settings.view_transform = "Standard"
        lights = list(spec["lights"].values())
        source = Vector(lights[0]["p"]) - Vector(lights[0]["look"]) if lights else Vector((-0.45, -0.55, 0.7))
        TOON = tuple(source.normalized())
    else:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    scene.cycles.device = "CPU"
    scene.cycles.seed = spec["seed"]
    scene.cycles.samples = plan["samples"]
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 3
    scene.cycles.sample_clamp_indirect = 4
    scene.cycles.use_adaptive_sampling = plan["samples"] >= 16
    scene.cycles.adaptive_threshold = 0.025 if plan["samples"] <= 48 else 0.01
    import _cycles
    scene.cycles.use_denoising = bool(getattr(_cycles, "with_openimagedenoise", False))

    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*color(spec["world"]), 1)
    bg.inputs["Strength"].default_value = 1 if TOON else spec["ambient"]
    for name, lamp in spec["lights"].items():
        data = bpy.data.lights.new(name, lamp["kind"].upper())
        data.color = color(lamp["color"])
        data.energy = lamp["power"]
        if data.type == "AREA":
            data.shape = "DISK"
            data.size = lamp["size"]
        elif data.type == "POINT":
            data.shadow_soft_size = lamp["size"]
        else:
            data.angle = math.radians(lamp["size"])
        light = bpy.data.objects.new("light." + name, data)
        scene.collection.objects.link(light)
        light.location = lamp["p"]
        light.rotation_euler = (Vector(lamp["look"]) - light.location).to_track_quat("-Z", "Y").to_euler()
    if fx.get("glow") or fx["mist"]:
        composite(scene, spec)


def ink(objects, distance, lens, width):
    """Cartoon outline by inverted hull: an outward shell with flipped normals,
    black where it faces the camera's far side and invisible elsewhere.
    Returns the modifiers so that geometry exports can remove them."""
    # Constant width on screen: proportional to camera distance over focal length.
    thickness = width * 0.0018 * distance * 50 / lens
    mat = bpy.data.materials.new("outline")
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    geo = tree.nodes.new("ShaderNodeNewGeometry")
    black = tree.nodes.new("ShaderNodeEmission")
    black.inputs["Color"].default_value = (0.012, 0.012, 0.016, 1)
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    mix = tree.nodes.new("ShaderNodeMixShader")
    tree.links.new(geo.outputs["Backfacing"], mix.inputs[0])
    tree.links.new(black.outputs[0], mix.inputs[1])
    tree.links.new(clear.outputs[0], mix.inputs[2])
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(mix.outputs[0], out.inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    added, slots = [], {}
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        if mesh.as_pointer() not in slots:
            mesh.materials.append(mat)
            slots[mesh.as_pointer()] = len(mesh.materials) - 1
        scale = sum(abs(v) for v in obj.matrix_world.to_scale()) / 3 or 1
        mod = obj.modifiers.new("ink", "SOLIDIFY")
        mod.thickness = thickness / scale
        mod.offset = 1
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.use_quality_normals = True
        mod.material_offset = slots[mesh.as_pointer()]
        added.append((obj, mod))
    return added


def composite(scene, spec):
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    layers = tree.nodes.new("CompositorNodeRLayers")
    layers.location = (-600, 0)
    image = layers.outputs["Image"]
    fx = spec["fx"]
    if fx["mist"]:
        scene.view_layers[0].use_pass_mist = True
        scene.world.mist_settings.start = 0
        scene.world.mist_settings.depth = 1 / fx["mist"]
        scene.world.mist_settings.falloff = "LINEAR"
        mix = tree.nodes.new("CompositorNodeMixRGB")
        mix.location = (-380, 0)
        tree.links.new(layers.outputs["Mist"], mix.inputs[0])
        tree.links.new(image, mix.inputs[1])
        mix.inputs[2].default_value = (*color(spec["world"]), 1)
        image = mix.outputs[0]
    if fx.get("glow"):
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.location = (-160, 0)
        glare.glare_type = "FOG_GLOW"
        glare.quality = "HIGH"
        glare.threshold = fx["glow"]
        glare.size = 7
        tree.links.new(image, glare.inputs["Image"])
        image = glare.outputs["Image"]
    output = tree.nodes.new("CompositorNodeComposite")
    output.location = (80, 0)
    tree.links.new(image, output.inputs["Image"])
