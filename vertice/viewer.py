"""Self-contained Three.js page around a GLB. Pure Python, used by engine.py."""

import base64
import json
import math

PAGE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vértice 3D</title>
<style>html,body{margin:0;height:100%;overflow:hidden;background:__BG__}canvas{display:block;touch-action:none}</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script>
</head>
<body>
<script type="module">
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { OutlineEffect } from "three/addons/effects/OutlineEffect.js";

const CFG = __CFG__;
const GLB = "__GLB__";

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(CFG.background);
const camera = new THREE.PerspectiveCamera(CFG.fov, innerWidth / innerHeight, 0.01, 10000);
camera.position.fromArray(CFG.camera);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.fromArray(CFG.target);
controls.enableDamping = true;
controls.update();

scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, CFG.toon ? 1.2 : 1.0));
const sun = new THREE.DirectionalLight(0xffffff, CFG.toon ? 2.2 : 2.5);
sun.position.fromArray(CFG.light);
scene.add(sun);

const steps = new Uint8Array([90, 180, 255]);
const gradient = new THREE.DataTexture(steps, steps.length, 1, THREE.RedFormat);
gradient.minFilter = gradient.magFilter = THREE.NearestFilter;
gradient.needsUpdate = true;

const effect = CFG.outline > 0
  ? new OutlineEffect(renderer, { defaultThickness: 0.0025 * CFG.outline, defaultColor: [0.07, 0.07, 0.09] })
  : null;

let mixer = null;
const bytes = Uint8Array.from(atob(GLB), (c) => c.charCodeAt(0));
new GLTFLoader().parse(bytes.buffer, "", (gltf) => {
  if (CFG.toon) {
    gltf.scene.traverse((obj) => {
      if (!obj.isMesh) return;
      const old = obj.material;
      obj.material = new THREE.MeshToonMaterial({
        color: old.color, map: old.map, gradientMap: gradient, vertexColors: old.vertexColors,
        emissive: old.emissive, emissiveIntensity: old.emissiveIntensity,
      });
    });
  }
  scene.add(gltf.scene);
  if (gltf.animations.length) {
    mixer = new THREE.AnimationMixer(gltf.scene);
    if (CFG.clips.length) rigControls(gltf);
    else gltf.animations.forEach((clip) => mixer.clipAction(clip).play());
  }
});

// Skeleton clips: one button per clip with a cross-fade, plus a bone overlay.
function rigControls(gltf) {
  const bar = document.createElement("div");
  bar.style.cssText = "position:fixed;left:12px;top:12px;display:flex;flex-wrap:wrap;gap:6px;font:600 13px system-ui,sans-serif";
  document.body.appendChild(bar);
  const style = (b, on) => { b.style.cssText = "border:0;border-radius:16px;padding:7px 14px;cursor:pointer;box-shadow:0 1px 4px #0004;"
    + (on ? "background:#ff6a1a;color:#fff" : "background:#fff;color:#333"); };
  let current = null;
  const rank = (clip) => { const i = CFG.clips.indexOf(clip.name); return i < 0 ? 1e9 : i; };
  const clips = [...gltf.animations].sort((a, b) => rank(a) - rank(b));
  const buttons = clips.map((clip) => {
    const b = document.createElement("button");
    b.textContent = clip.name;
    b.onclick = () => {
      const next = mixer.clipAction(clip);
      next.reset().play();
      if (current && current !== next) current.crossFadeTo(next, 0.35, false);
      current = next;
      buttons.forEach((x) => style(x, x === b));
    };
    bar.appendChild(b);
    return b;
  });
  const helper = new THREE.SkeletonHelper(gltf.scene);
  helper.visible = false;
  scene.add(helper);
  const bones = document.createElement("button");
  bones.textContent = "Ossos";
  style(bones, false);
  bones.onclick = () => {
    helper.visible = !helper.visible;
    style(bones, helper.visible);
    gltf.scene.traverse((o) => { if (o.isMesh) { o.material.transparent = helper.visible; o.material.opacity = helper.visible ? 0.35 : 1; } });
  };
  bar.appendChild(bones);
  buttons[0].onclick();
}

const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  if (mixer) mixer.update(dt);
  controls.update();
  (effect || renderer).render(scene, camera);
});
addEventListener("resize", () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});
</script>
</body>
</html>
"""


def y_up(v):
    """Blender Z-up to glTF Y-up."""
    return [round(v[0], 5), round(v[2], 5), round(-v[1], 5)]


def clip_order(spec):
    """Clip names for the viewer buttons: play order first, then the other clips."""
    names = []
    for o in spec["objects"].values():
        if o["type"] == "rig":
            for name in [*o["play"], *o["actions"]]:
                if name not in names:
                    names.append(name)
    return names


def page(glb_bytes, spec, camera, target, light):
    width, height = spec["render"]["size"]
    half = math.atan(18 / spec["camera"]["lens"])  # 36 mm sensor on the long side
    if width >= height:
        half = math.atan(math.tan(half) * height / width)
    cfg = {
        "background": spec["world"], "fov": round(math.degrees(2 * half), 3),
        "camera": y_up(camera), "target": y_up(target), "light": y_up(light),
        "toon": spec["style"] == "toon", "outline": spec["outline"],
        "clips": clip_order(spec),
    }
    text = PAGE.replace("__CFG__", json.dumps(cfg)).replace("__BG__", spec["world"])
    return text.replace("__GLB__", base64.b64encode(glb_bytes).decode("ascii"))
