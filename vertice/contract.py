"""Cheap checks and work estimates. No process, renderer or network required."""

import hashlib
import json
import math
import struct

from pydantic import ValidationError

from .model import Scene
from .rigs import preset_bones

MAX_BYTES = 2_000_000
MAX_TRIS = 3_000_000
MAX_NODES = 2048
FORMATS = ("stats", "glb", "blend", "obj", "stl", "png", "mp4", "preview", "html")
PREVIEW = (4, 256, 8)  # views, square side in px, max samples
PROFILES = {"draft": (480, 4), "standard": (1280, 48), "final": (4096, 1024)}
DEFAULT_BUDGET = 300  # million pixel samples per build


class Issue(Exception):
    def __init__(self, code, message, path="", **details):
        self.payload = {"ok": False, "error": code, "message": message, **details}
        if path:
            self.payload["path"] = path
        super().__init__(message)


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()[:20]


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Issue("duplicate", "chave JSON repetida", key)
        obj[key] = value
    return obj


def invalid_constant(value):
    raise Issue("json", f"número inválido: {value}")


def decode(text):
    if len(text) > MAX_BYTES:
        raise Issue("limit", "JSON excede 2 MB")
    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (ValueError, RecursionError) as err:
        raise Issue("json", str(err)) from err


def check_track(track, path, frames, scale=False):
    previous = 0
    for i, (frame, *xyz) in enumerate(track):
        if not previous < frame <= frames + 1 or int(frame) != frame:
            raise Issue("frame", f"quadros inteiros crescentes de 1 a {frames+1}", f"{path}/{i}")
        if scale and min(xyz) <= 0:
            raise Issue("scale", "escala deve ser positiva", f"{path}/{i}")
        previous = frame


def check_geometry(o, path):
    kind = o["type"]
    if kind == "mesh":
        for i, face in enumerate(o["faces"]):
            if min(face) < 0 or max(face) >= len(o["vertices"]) or len(set(face)) != len(face):
                raise Issue("face", "índice fora da malha ou repetido", f"{path}/faces/{i}")
    if kind in ("lathe", "extrude", "tube"):
        points = o.get("points", o.get("profile"))
        if any(a == b for a, b in zip(points, points[1:])) or points[0] == points[-1]:
            raise Issue("points", "remova pontos consecutivos iguais ou o fechamento duplicado", path)
        if kind == "lathe" and (any(pt[0] < 0 for pt in points) or not any(pt[0] for pt in points)):
            raise Issue("profile", "raios não negativos, com pelo menos um positivo", path)
        if kind == "extrude":
            area = sum(x * b - y * a for (x, y), (a, b) in zip(points, points[1:] + points[:1]))
            if abs(area) < 1e-10:
                raise Issue("polygon", "polígono sem área", path)
        if o.get("closed") and len(points) < 3:
            raise Issue("points", "fechamento exige pelo menos três pontos", path)
    if o.get("repeat"):
        if o.get("role") == "tool":
            raise Issue("repeat", "uma ferramenta booleana não pode usar repeat", path)
        if o["keys"]:
            raise Issue("repeat", "anime o grupo pai para repetir uma peça com movimento", path)


def estimate(o, previous):
    kind = o["type"]
    n = o.get("segments", 0)
    if kind == "instance":
        return previous[o["of"]]
    if kind == "mesh":
        triangles = sum(len(face) - 2 for face in o["faces"])
    elif kind == "tube":
        triangles = len(o["points"]) * (o["resolution"] if o["curved"] else 1) * 32 + 32
    elif kind == "horn":
        triangles = 2 * n * o["rings"] + 2 * n
    else:
        triangles = {
            "armature": 0, "group": 0, "plane": 2, "box": 12, "sphere": 2 * n * (max(n // 2, 3) - 1),
            "cylinder": 4 * n - 4, "cone": 4 * n - 4, "torus": 2 * n * o.get("sides", 0),
            "lathe": 2 * n * len(o.get("profile", [])), "extrude": 4 * len(o.get("points", [])) - 4,
            "ico": 20 * 4 ** (o.get("levels", 1) - 1), "particles": 20 * o.get("n", 0),
        }[kind]
    for mod in o.get("mods", []):
        if "with_id" in mod:
            triangles += 2 * previous[mod["with_id"]]
        else:
            triangles *= {"bevel": 1 + 3 * mod.get("segments", 0), "mirror": 2, "shell": 3,
                          "subdiv": 4 ** mod.get("levels", 0), "array": mod.get("n", 1),
                          "displace": 1}[mod["op"]]
        if triangles > MAX_TRIS:
            break
    return triangles


def error_path(raw, location):
    """Remove virtual union tags inserted by Pydantic from the JSON path."""
    path = []
    value = raw
    for key in location:
        if isinstance(value, dict):
            if key in (value.get("type"), value.get("op")) and key not in value:
                continue
            value = value.get(key)
        elif isinstance(value, list) and isinstance(key, int) and key < len(value):
            value = value[key]
        else:
            value = None
        path.append(str(key).replace("~", "~0").replace("/", "~1"))
    return "/" + "/".join(path)


def check_armature(node, path, frames):
    """Expand the preset once and sort the parent graph before starting Blender."""
    bones = preset_bones(node["preset"], node["face"]) if "preset" in node else {}
    bones.update(node["bones"])
    if not 1 <= len(bones) <= 256:
        raise Issue("bones", "use um preset ou defina de 1 a 256 ossos", path + "/bones")
    order, depths, visiting = {}, {}, set()

    def visit(name):
        if name in order:
            return depths[name]
        here = f"{path}/bones/{name}"
        if name in visiting:
            raise Issue("cycle", "parentesco circular entre ossos", here + "/parent")
        if len(visiting) >= 64:
            raise Issue("limit", "hierarquia excede 64 ossos", here)
        visiting.add(name)
        bone = bones[name]
        # Blender drops very short bones when leaving Edit mode. Check the
        # precision actually used by EditBone, including large coordinates.
        head, tail = (struct.unpack("3f", struct.pack("3f", *bone[k])) for k in ("head", "tail"))
        if math.dist(head, tail) < 1e-5:
            raise Issue("bone", "comprimento do osso deve ser de pelo menos 0,00001 m", here + "/tail")
        parent = bone.get("parent")
        if parent and parent not in bones:
            raise Issue("reference", f"osso pai inexistente: {parent}", here + "/parent")
        depth = 1 + (visit(parent) if parent else 0)
        if depth > 64:
            raise Issue("limit", "hierarquia excede 64 ossos", here)
        order[name], depths[name] = bone, depth
        visiting.remove(name)
        return depth

    for name in sorted(bones):
        visit(name)
    node["bones"] = order
    for name, pose in node["pose"].items():
        here = f"{path}/pose/{name}"
        if name not in bones:
            raise Issue("reference", f"osso inexistente: {name}", here)
        for prop, track in pose["keys"].items():
            check_track(track, f"{here}/keys/{prop}", frames, prop == "s")


def check_skin(node, nodes, path):
    skin = node["skin"]
    here = path + "/skin"
    rig = nodes.get(skin["rig"])
    if not rig or rig["type"] != "armature":
        raise Issue("reference", "skin.rig deve indicar uma armature", here + "/rig")
    if node.get("parent", skin["rig"]) != skin["rig"] or node.get("role", "model") != "model":
        raise Issue("skin", "use uma forma do modelo, com o próprio esqueleto como pai", here)
    if node["keys"] or "spin" in node:
        raise Issue("skin", "anime o esqueleto ou os ossos da peça vinculada", here)
    node["parent"] = skin["rig"]
    bones = rig["bones"]

    def require_bone(name, field):
        if name not in bones or not bones[name]["deform"]:
            raise Issue("reference", f"osso inexistente ou sem deformação: {name}", here + field)

    if "bone" in skin:
        require_bone(skin["bone"], "/bone")
    elif "weights" in skin:
        source = nodes.get(node.get("of")) if node["type"] == "instance" else node
        if not source or source["type"] != "mesh" or len(skin["weights"]) != len(source["vertices"]):
            raise Issue("skin", "weights exige uma entrada por vértice de mesh", here + "/weights")
        for i, row in enumerate(skin["weights"]):
            for name in row:
                require_bone(name, f"/weights/{i}/{name}")
    else:
        choices = skin.setdefault("auto", [n for n, b in bones.items() if b["deform"]])
        if not choices or len(set(choices)) != len(choices):
            raise Issue("skin", "auto exige ossos distintos que deformam a malha", here + "/auto")
        for i, name in enumerate(choices):
            require_bone(name, f"/auto/{i}")


def validate(raw):
    try:
        scene = Scene.model_validate(raw).model_dump(exclude_none=True)
    except ValidationError as err:
        first = err.errors(include_url=False, include_input=False)[0]
        raise Issue("schema", first["msg"], error_path(raw, first["loc"])) from err
    if len(encode(raw).encode()) > MAX_BYTES:
        raise Issue("limit", "JSON excede 2 MB")
    nodes = scene["objects"]
    bone_count = 0
    for name, node in nodes.items():
        if node["type"] == "armature":
            check_armature(node, "/objects/" + name, scene["frames"])
            bone_count += len(node["bones"])
            if bone_count > MAX_NODES:
                raise Issue("limit", "cena excede o limite de ossos", "/objects/" + name)
    camera = scene["camera"]
    if isinstance(camera["look"], str) and camera["look"] not in nodes:
        raise Issue("reference", "alvo inexistente", "/camera/look")
    if camera["look"] == camera["p"] and "path" not in camera:
        raise Issue("camera", "câmera e alvo coincidem", "/camera/p")
    if "path" in camera:
        check_track(camera["path"], "/camera/path", scene["frames"])
    order, visiting, counts = [], set(), {}
    total = 0
    expanded = bone_count

    def visit(name):
        nonlocal total, expanded
        if name in counts:
            return
        path = "/objects/" + name
        if name in visiting:
            raise Issue("cycle", "dependência circular", path)
        if len(visiting) >= 64:
            raise Issue("limit", "hierarquia excede 64 níveis", path)
        visiting.add(name)
        o = nodes[name]
        check_geometry(o, path)
        if "skin" in o:
            check_skin(o, nodes, path)
        mat = o.get("mat", "#ffffff")
        if not mat.startswith("#") and mat not in scene["mats"]:
            raise Issue("reference", f"material inexistente: {mat}", path + "/mat")
        if "texture" in o:
            material = scene["mats"].get(mat)
            if o["role"] != "model" or not isinstance(material, dict) or "pattern" not in material:
                raise Issue("texture", "use texture numa forma do modelo com material pattern", path)
        if "spin" in o and "r" in o["keys"]:
            raise Issue("animation", "use spin ou keys.r", path)
        for key, track in o["keys"].items():
            check_track(track, path + "/keys/" + key, scene["frames"], key == "s")
        refs = [(k, o[k]) for k in ("parent", "of") if k in o]
        refs.extend((f"mods/{i}/with_id", m["with_id"]) for i, m in enumerate(o.get("mods", [])) if "with_id" in m)
        for field, target in refs:
            if target not in nodes:
                raise Issue("reference", f"objeto inexistente: {target}", path + "/" + field)
            other = nodes[target]
            if field == "of" and (other["type"] in ("armature", "group", "instance", "particles") or other["role"] != "model"):
                raise Issue("reference", "instancie uma forma do modelo", path + "/of")
            if field == "parent" and other.get("role") in ("tool", "stage"):
                raise Issue("reference", "o pai deve fazer parte do modelo", path + "/parent")
            if field.startswith("mods") and (other.get("role") != "tool" or other["keys"] or "spin" in other):
                raise Issue("boolean", "o operando deve ser uma forma estática com role=tool", path + "/" + field)
            visit(target)
        visiting.remove(name)
        count = counts[name] = estimate(o, counts)
        copies = o.get("repeat", {}).get("n", 1)
        total += count * copies
        expanded += copies + (o["n"] if o["type"] == "particles" else 0)
        if total > MAX_TRIS or expanded > MAX_NODES:
            raise Issue("limit", "complexidade excessiva, reduza segmentos, cópias ou modificadores",
                        path, max_triangles=MAX_TRIS, max_nodes=MAX_NODES)
        order.append(name)

    for name in sorted(nodes):
        visit(name)
    scene["objects"] = {name: nodes[name] for name in order}
    summary = {"rev": digest(raw), "objects": len(nodes), "expanded": expanded,
               "tri_estimate": total, "frames": scene["frames"]}
    if bone_count:
        summary["bones"] = bone_count
    return scene, summary


def plan(scene, formats=("stats",), quality="draft", frame=1, budget=DEFAULT_BUDGET, target=None):
    if not formats or any(f not in FORMATS for f in formats):
        raise Issue("format", "formatos: " + ",".join(FORMATS))
    if quality == "auto":
        for profile in reversed(PROFILES):
            option = plan(scene, formats, profile, frame, budget, target)
            if option["within_budget"]:
                return option
        return option
    if quality not in PROFILES:
        raise Issue("quality", "use draft, standard, final ou auto")
    if not 1 <= frame <= scene["frames"]:
        raise Issue("frame", f"use quadro de 1 a {scene['frames']}")
    if target and (target not in scene["objects"] or "stats" not in formats):
        raise Issue("target", "use stats com o ID de um objeto existente")
    if not math.isfinite(budget) or budget < 0:
        raise Issue("budget", "orçamento deve ser finito e não negativo")
    cap, sample_cap = PROFILES[quality]
    render = scene["render"]
    ratio = min(1, cap / max(render["size"]))
    size = [max(16, 2 * round(dim * ratio / 2)) for dim in render["size"]]
    samples = min(sample_cap, render["samples"])
    frames = int("png" in formats) + (scene["frames"] if "mp4" in formats else 0)
    texels = 0
    if {"glb", "html"}.intersection(formats):
        texels = sum(o.get("texture", 0) ** 2 for o in scene["objects"].values())
    views, side, preview_cap = PREVIEW
    preview = views * side * side * min(samples, preview_cap) if "preview" in formats else 0
    cost = math.prod(size) * samples * frames + texels + preview
    return {"profile": quality, "size": size, "samples": samples, "render_frames": frames, "bake_pixels": texels,
            "preview_mp_samples": preview / 1e6,
            "mp_samples": cost / 1e6, "within_budget": cost <= budget * 1e6}
