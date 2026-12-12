"""Cycles materials, studio lighting and post-processing inside Blender."""

import math

import bpy
from mathutils import Vector


def color(hex_rgb):
    def linear(byte):
        x = int(byte, 16) / 255
        return x / 12.92 if x < 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return tuple(linear(hex_rgb[i:i + 2]) for i in (1, 3, 5))


def material(name, spec):
    if isinstance(spec, str):
        spec = {"color": spec}
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    rgb = (*color(spec["color"]), 1)
    mat.diffuse_color = rgb
    bsdf.inputs["Base Color"].default_value = rgb
    bsdf.inputs["Metallic"].default_value = spec.get("metal", 0)
    bsdf.inputs["Roughness"].default_value = spec.get("rough", 0.36)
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
    bg.inputs["Strength"].default_value = spec["ambient"]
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
