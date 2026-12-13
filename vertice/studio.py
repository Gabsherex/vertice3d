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


def toon(mat, spec, rgb):
    """Cel shading for Cycles: bands from normal . light, flat emission, no noise."""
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
    shadow.position, shadow.color = 0, (0.42, 0.42, 0.46, 1)
    light.position, light.color = 0.5, (0.78, 0.78, 0.8, 1)
    full = ramp.color_ramp.elements.new(0.66)
    full.color = (1, 1, 1, 1)
    if spec.get("metal", 0) > 0.5 or spec.get("rough", 0.36) < 0.25:
        shine = ramp.color_ramp.elements.new(0.9)
        shine.color = (1.6, 1.6, 1.6, 1)
    tree.links.new(remap.outputs["Result"], ramp.inputs[0])
    base = tree.nodes.new("ShaderNodeRGB")
    base.outputs[0].default_value = rgb
    paint = base.outputs[0]
    if spec.get("pattern"):
        tex = tree.nodes.new("ShaderNodeTexWave" if spec["pattern"] == "bands" else "ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = spec["frequency"]
        pattern = tree.nodes.new("ShaderNodeValToRGB")
        pattern.color_ramp.interpolation = "CONSTANT"
        low, high = pattern.color_ramp.elements
        low.color, high.color = rgb, (*color(spec["second"]), 1)
        high.position = 0.5
        tree.links.new(tex.outputs["Fac"], pattern.inputs[0])
        paint = pattern.outputs[0]
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    tree.links.new(paint, mix.inputs[6])
    tree.links.new(ramp.outputs["Color"], mix.inputs[7])
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1 + spec.get("emit", 0)
    tree.links.new(mix.outputs[2], emit.inputs["Color"])
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emit.outputs[0], out.inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    # Keep a Principled node off the output so GLB export still finds the base color.
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = "Principled BSDF"
    bsdf.inputs["Base Color"].default_value = rgb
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
    if spec.get("pattern") or spec.get("bump"):
        bands = spec.get("pattern") == "bands"
        tex = tree.nodes.new("ShaderNodeTexWave" if bands else "ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = spec["frequency"]
        tex.inputs["Detail"].default_value = 4
        tex.location = (-820, 120)
        if bands:
            tex.bands_direction = "Z"
            tex.inputs["Distortion"].default_value = 4
            tex.inputs["Detail Scale"].default_value = 2
        if spec.get("pattern"):
            ramp = tree.nodes.new("ShaderNodeValToRGB")
            ramp.location = (-480, 300)
            low, high = ramp.color_ramp.elements
            low.color = rgb
            high.color = (*color(spec["second"]), 1)
            low.position, high.position = 0.18, 0.82
            tree.links.new(tex.outputs["Fac"], ramp.inputs[0])
            tree.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
        if spec.get("bump"):
            bump = tree.nodes.new("ShaderNodeBump")
            bump.location = (-480, -80)
            bump.inputs["Strength"].default_value = spec["bump"]
            bump.inputs["Distance"].default_value = 0.04
            tree.links.new(tex.outputs["Fac"], bump.inputs["Height"])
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


def ink(objects, bounds, width):
    """Cartoon outline by inverted hull: an outward shell with flipped normals,
    black where it faces the camera's far side and invisible elsewhere.
    Returns the modifiers so that geometry exports can remove them."""
    lo, hi = Vector(bounds[0]), Vector(bounds[1])
    thickness = width * 0.01 * max((hi - lo).length / 2, 1e-3)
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
