"""Small on-demand references so an agent need not read the entire schema."""

from .contract import Issue
from .model import Scene

GUIDE = {
    "start": {
        "minimal": {"objects": {"ball": {"type": "sphere", "mat": "#1488bb"}}},
        "axes": "XYZ, Z up, metres, degrees. p=position r=rotation s=scale. Local to parent.",
        "edit": "JSON Merge Patch. null deletes. Arrays replace. Use rev=new to create only.",
        "workflow": "edit -> check -> stats -> png draft -> glb or final. Use get with /objects/id.",
        "topics": ["scene", "shapes", "mods", "motion", "rig", "studio", "output"],
    },
    "scene": {
        "fields": list(Scene.model_fields),
        "id": "1-48 alphanumeric, _ or -, first is a letter.",
        "node": "type,p:[x,y,z],r:[x,y,z],s:number|[x,y,z],parent:id,spin,keys,ease",
        "shape": "mat:id|#rrggbb,smooth:bool,mods:[],role:model|stage|tool,repeat:{n,step:[x,y,z]} or {n,arc:360}",
        "role": "stage renders only, tool is a hidden boolean operand. Repeat rotates around parent Z.",
        "instance": {"type": "instance", "of": "ball", "p": [2, 0, 0]},
    },
    "shapes": {
        "box": "size:[x,y,z]", "sphere": "radius,segments,texture:128|256|512|1024 (optional GLB pattern bake)", "ico": "radius,levels",
        "cylinder": "radius,height,segments", "cone": "radius,top,height,segments",
        "torus": "radius,tube,segments,sides", "plane": "size:[x,y]",
        "extrude": "points:[[x,y],...],height", "lathe": "profile:[[radius,z],...] bottom up,closed,segments",
        "tube": "points:[[x,y,z],...],radius,closed,curved,resolution",
        "mesh": "vertices:[[x,y,z],...],faces:[[i,j,k,...],...] zero-based",
        "horn": "radius,top,length,curve (degrees, bends towards +X),segments,rings: horns, flames, tails, bent hat tips",
        "other": "group, instance, particles",
    },
    "mods": [{"op": "bevel", "width": 0.03, "segments": 3, "angle": 30},
             {"op": "subdiv", "levels": 1}, {"op": "shell", "thickness": 0.1},
             {"op": "mirror", "axis": "x"}, {"op": "array", "step": [2, 0, 0], "n": 3},
             {"op": "subtract", "with_id": "tool_id"}, {"op": "union", "with_id": "tool_id"},
             {"op": "intersect", "with_id": "tool_id"},
             {"op": "displace", "strength": 0.05, "scale": 0.2, "note": "noise relief: fur, rock, foliage; subdiv first"}],
    "motion": {
        "time": "frames:48, fps:24. Tracks p,r,s: [frame,x,y,z] sorted, 1..frames+1.",
        "node": {"spin": [0, 0, 360], "keys": {"p": [[1, 0, 0, 0], [49, 0, 0, 2]]}, "ease": "linear"},
        "ease": "linear|smooth|step|back|out-back|in-back or CSS cubic-bezier [x1,y1,x2,y2] (x in 0..1, y may overshoot). spin ends at frames+1. Animate parent group for repeats.",
        "cartoon": {"ease": [0.68, -0.55, 0.27, 1.55], "keys": {"s": [[1, 1, 1, 1], [6, 1.2, 1.2, 0.75], [12, 0.85, 0.85, 1.3], [24, 1, 1, 1]]}},
        "particles": {"type": "particles", "n": 24, "spread": [2, 2, 2], "velocity": [0, 0, 1],
                      "gravity": -1, "radius": 0.02, "life": 48, "mat": "glow"},
    },
    "rig": {
        "rig": {"type": "rig", "bones": {"coxa_L": {"head": [0.1, 0, 0.6], "tail": [0.1, 0, 0.3], "parent": "quadril"}},
                "actions": {"Andar": {"frames": 24, "ease": "smooth", "bones": {"coxa_L": {"r": [[1, -25, 0, 0], [13, 25, 0, 0], [25, -25, 0, 0]]}}}},
                "play": ["Andar"], "fade": 6, "show": False},
        "bones": "head/tail in rig space, parent, roll (degrees), deform (false for control bones). IDs use _ not dots.",
        "axes": "actions.axes=rig (default): r is XYZ degrees in rig axes around the bone head, carried by the parent. Z up, front -Y: +X swings a hanging limb back, -X forward; +Z turns towards +X. p is an offset in rig axes. axes=bone uses Blender pose space.",
        "loop": "close a clip with a key at frames+1 equal to frame 1. Keys at most 180 degrees apart.",
        "skin": {"type": "mesh", "skin": {"rig": "esqueleto", "bones": ["coxa_L", "canela_L"], "weights": "nearest", "blend": 0.02}},
        "weights": "nearest (distance to bone segments, blend = joint softness in metres) | auto (Blender heat) | envelope. bones limits which bones may deform this mesh. Skinned meshes live in rig space: no parent.",
        "attach": {"type": "mesh", "parent": "esqueleto", "bone": "mao_R", "note": "rigid part, p/r/s and vertices in rig space"},
        "timeline": "play lays clips one after another with fade frames of cross-fade, for png/mp4/stats. GLB/HTML export every clip as its own animation.",
        "check": "stats --frame N measures the deformed pose. Render frames between keys to find stretching.",
    },
    "studio": {
        "mats": {"gold": {"color": "#d5a769", "rough": 0.2, "metal": 0.85, "emit": 0},
                 "stone": {"pattern": "noise", "second": "#222233", "frequency": 6, "bump": 0.2}},
        "pattern": "noise|bands|dots|cracks|wood (second colour = spots, crack lines or grain; wood is vertical grain). texture:256 on the shape bakes it into GLB",
        "jitter": "material 0..1 per-face shade variation, exported as GLB vertex colour",
        "lowpoly": "scene true: flat facets and jitter 0.12 by default", "world": "#354152", "ambient": 0.5,
        "camera": "p,look:[x,y,z]|id,lens,ortho,fstop,path:[[frame,x,y,z],...]",
        "lights": {"key": {"kind": "area", "p": [3, -3, 6], "power": 800, "size": 4, "color": "#ffffff"}},
        "kind": "area|point|sun", "fx": {"glow": 1.5, "mist": 0.01, "blur": 0.3},
        "style": "pbr (default) | toon: flat cel bands lit from the first light, exact hex colours",
        "outline": "0 none, 1-10 ink outline width (inverted hull, render only, never exported)",
        "render": {"size": [1280, 960], "samples": 48, "transparent": False},
    },
    "output": {
        "formats": "stats,glb,blend,obj,stl,png,mp4,preview,html",
        "preview": "preview.png 512x512: four automatic views (front, 3/4, side, top) of the whole model. Cheapest visual check.",
        "html": "scene.html: Three.js page with the GLB embedded, orbit controls, animation, toon and outline when set. With rig clips: one button per clip and a bone overlay.",
        "quality": "render caps (long edge/samples): draft 480/4, standard 1280/48, final 4096/1024, auto highest fitting budget",
        "budget": "million pixel-samples, excludes cache hits. Geometry needs 0, texture bake adds size squared.",
        "stats": "optional target=id includes children. Bounds in world XYZ. Nonmanifold includes boundary.",
        "glb": "animated transforms, skins and one animation per rig clip, PBR base or baked texture, no compositing. OBJ/STL static.",
    },
}


def guide(topic="start"):
    if topic not in GUIDE:
        raise Issue("topic", "use " + ", ".join(GUIDE))
    return GUIDE[topic]
