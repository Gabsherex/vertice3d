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
<style>
html,body{margin:0;height:100%;overflow:hidden;background:__BG__}canvas{display:block;touch-action:none}
#tools{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);white-space:nowrap}
button{font:600 15px system-ui;border:0;padding:12px 18px;border-radius:24px;background:#172839;color:white;cursor:pointer}
button[aria-pressed=true]{background:#6be7d3;color:#112336}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script>
</head>
<body>
<div id="tools" hidden>
  <button id="bones" aria-pressed="false">Ossos</button>
  <button id="play" hidden>Pausar</button>
</div>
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
const camera = CFG.ortho ? new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 10000)
                         : new THREE.PerspectiveCamera(CFG.fov, innerWidth / innerHeight, 0.01, 10000);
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
function rigControls(root) {
  // A glTF joint only stores its pivot. Restore its length along local +Y.
  const bones = [];
  root.traverse(obj => { if (obj.isBone) bones.push(obj); });
  if (!bones.length) return;
  const shape = new THREE.OctahedronGeometry(1);
  shape.translate(0, 1, 0);
  const material = new THREE.MeshBasicMaterial({color:0x35ffcc, depthTest:false, depthWrite:false});
  const edge = new THREE.EdgesGeometry(shape);
  const ink = new THREE.LineBasicMaterial({color:0x102838, depthTest:false, depthWrite:false});
  const markers = bones.map(bone => {
    let rig = bone.parent;
    while (rig.isBone) rig = rig.parent;
    const length = CFG.rigs[rig.userData.name]?.[bone.userData.name] || 0.05;
    const marker = new THREE.Mesh(shape, material);
    const lines = new THREE.LineSegments(edge, ink);
    marker.renderOrder = 1;
    lines.renderOrder = 2;
    marker.add(lines);
    marker.scale.set(length * .10, length / 2, length * .10);
    bone.add(marker);
    return marker;
  });
  const toggle = document.querySelector("#bones");
  function show(active) {
    markers.forEach(marker => marker.visible = active);
    toggle.setAttribute("aria-pressed", String(active));
  }
  show(!CFG.meshes);
  toggle.onclick = () => show(!markers[0].visible);
  if (mixer) {
    const play = document.querySelector("#play");
    play.hidden = false;
    play.onclick = () => {
      mixer.timeScale = mixer.timeScale ? 0 : 1;
      play.textContent = mixer.timeScale ? "Pausar" : "Reproduzir";
    };
  }
  document.querySelector("#tools").hidden = false;
}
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
    gltf.animations.forEach((clip) => mixer.clipAction(clip).play());
  }
  if (CFG.rigs) rigControls(gltf.scene);
});

const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  if (mixer) mixer.update(dt);
  controls.update();
  (effect || renderer).render(scene, camera);
});
function resize() {
  const aspect = innerWidth / innerHeight;
  if (CFG.ortho) {
    camera.right = CFG.ortho * Math.max(1, aspect) / 2;
    camera.left = -camera.right;
    camera.top = camera.right / aspect;
    camera.bottom = -camera.top;
  } else camera.aspect = aspect;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
}
resize();
addEventListener("resize", resize);
</script>
</body>
</html>
"""


def y_up(v):
    """Blender Z-up to glTF Y-up."""
    return [round(v[0], 5), round(v[2], 5), round(-v[1], 5)]


def page(glb_bytes, spec, camera, target, light):
    width, height = spec["render"]["size"]
    half = math.atan(18 / spec["camera"]["lens"])  # 36 mm sensor on the long side
    if width >= height:
        half = math.atan(math.tan(half) * height / width)
    cfg = {
        "background": spec["world"], "fov": round(math.degrees(2 * half), 3),
        "camera": y_up(camera), "target": y_up(target), "light": y_up(light),
        "toon": spec["style"] == "toon", "outline": spec["outline"],
    }
    if spec["camera"].get("ortho"):
        cfg["ortho"] = spec["camera"]["ortho"]
    rigs = {name: {key: math.dist(b["head"], b["tail"]) for key, b in o["bones"].items()}
            for name, o in spec["objects"].items() if o["type"] == "armature"}
    if rigs:
        cfg["rigs"] = rigs
        cfg["meshes"] = any(o["type"] not in ("group", "armature") and o.get("role", "model") == "model"
                            for o in spec["objects"].values())
    text = PAGE.replace("__CFG__", json.dumps(cfg)).replace("__BG__", spec["world"])
    return text.replace("__GLB__", base64.b64encode(glb_bytes).decode("ascii"))
