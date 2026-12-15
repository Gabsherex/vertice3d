"""Reference images to a starting mesh: silhouettes, inflated volume and colour regions.

Runs without Blender. Needs numpy, Pillow and scipy (pip install '.[ref]').
Front view looks along +Y (the model faces -Y), side view is the profile, Z is up.
"""

import json

from .contract import Issue

try:
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy import ndimage
except ImportError:  # pragma: no cover - optional extra
    np = None


def need():
    if np is None:
        raise Issue("ref", "instale as dependências: python -m pip install '.[ref]' (numpy, Pillow, scipy)")


# ---------- image -> silhouette ----------

def load(spec):
    """'image.png' or 'image.png@x0,y0,x1,y1' (crop box in pixels)."""
    path, _, box = str(spec).partition("@")
    img = Image.open(path).convert("RGB")
    if box:
        img = img.crop(tuple(int(v) for v in box.split(",")))
    return np.asarray(img)


def silhouette(rgb, threshold=40, clean=2):
    """Foreground = far from the border colour. Thin guide lines are opened away."""
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(float)
    bg = np.median(border, axis=0)
    diff = rgb.astype(float) - bg
    light = diff.mean(2)
    chroma = np.linalg.norm(diff - light[..., None], axis=2)
    # Soft grey ground shadows only darken the paper a little: colour or strong darkening is figure.
    mask = (chroma > threshold * 0.6) | (light < -threshold * 1.75)
    if clean:
        mask = ndimage.binary_opening(mask, iterations=clean)
        mask = ndimage.binary_closing(mask, iterations=clean)
    return ndimage.binary_fill_holes(mask)


def blobs(mask, count, merge=6):
    """The `count` largest figures, left to right, as bounding boxes."""
    labels, n = ndimage.label(ndimage.binary_dilation(mask, iterations=merge))
    if n < count:
        raise Issue("ref", f"encontrei {n} figura(s) na imagem, esperava {count}; passe recortes com @x0,y0,x1,y1")
    sizes = ndimage.sum(np.ones_like(labels), labels, range(1, n + 1))
    keep = np.argsort(sizes)[::-1][:count] + 1
    found = ndimage.find_objects(labels)
    boxes = [found[k - 1] for k in keep]
    return sorted(boxes, key=lambda b: b[1].start)


def crop(rgb, mask):
    ys, xs = np.nonzero(mask)
    if not len(ys):
        raise Issue("ref", "silhueta vazia: ajuste threshold ou o recorte")
    sl = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    return rgb[sl], mask[sl]


# ---------- colour regions ----------

def palette(pixels, k, seed=0):
    rng = np.random.default_rng(seed)
    pts = pixels[rng.choice(len(pixels), min(len(pixels), 20000), replace=False)].astype(float)
    centres = [pts[0]]
    for _ in range(1, k):  # farthest-point start, then k-means
        d = np.min([np.linalg.norm(pts - c, axis=1) for c in centres], axis=0)
        centres.append(pts[d.argmax()])
    centres = np.array(centres)
    for _ in range(12):
        lab = np.argmin(((pts[:, None] - centres[None]) ** 2).sum(2), axis=1)
        for i in range(k):
            if (lab == i).any():
                centres[i] = pts[lab == i].mean(0)
    return centres


def nearest(colours, centres):
    return np.argmin(((colours[..., None, :].astype(float) - centres) ** 2).sum(-1), axis=-1)


# ---------- volume ----------

def inflate(inside):
    """Height field over a node grid: a round cross-section sized by the largest inscribed disk."""
    cells = inside[:-1, :-1] & inside[1:, :-1] & inside[:-1, 1:] & inside[1:, 1:]
    used = np.zeros_like(inside)
    for dr in (0, 1):
        for dc in (0, 1):
            used[dr:dr + cells.shape[0], dc:dc + cells.shape[1]] |= cells
    padded = np.pad(cells, 1)
    shared = np.zeros_like(inside)
    # A node is on the rim when one of its four cells is outside the region.
    for dr in (0, 1):
        for dc in (0, 1):
            shared |= ~padded[dr:dr + inside.shape[0], dc:dc + inside.shape[1]]
    shared &= used
    t = ndimage.distance_transform_edt(used & ~shared)
    w = np.zeros_like(t)
    for r in range(1, int(t.max()) + 1):
        core = t >= r
        w[(ndimage.distance_transform_edt(~core) <= r) & used] = r
    w = np.maximum(w, t)
    return cells, used, shared, np.sqrt(np.clip(2 * w * t - t * t, 0, None))


def edges_of(faces):
    return np.concatenate([faces[:, [i, (i + 1) % faces.shape[1]]] for i in range(faces.shape[1])])


def smooth(verts, edges, fixed, rounds=4):
    """Taubin smoothing: removes the grid staircase without shrinking the volume."""
    edges = np.unique(np.sort(edges, 1), axis=0)
    n = len(verts)
    deg = np.bincount(edges.ravel(), minlength=n).astype(float)[:, None]
    for _ in range(rounds):
        for lam in (0.5, -0.53):
            acc = np.zeros_like(verts)
            np.add.at(acc, edges[:, 0], verts[edges[:, 1]])
            np.add.at(acc, edges[:, 1], verts[edges[:, 0]])
            step = lam * (acc / np.maximum(deg, 1) - verts)
            step[fixed] = 0
            verts = verts + step
    return verts


def build(front, side, height=1.0, rows=96, colours=6, facing="left", prefix="ref", symmetric=False):
    need()
    frgb, fmask = front
    srgb, smask = side
    if symmetric:
        fmask = fmask | fmask[:, ::-1]
    fh, fw = fmask.shape
    sh, sw = smask.shape
    fs, ss = height / fh, height / sh  # metres per pixel; both views share the height
    step = fh / rows
    cols = int(fw / step) + 1
    # Node grid in front pixels, row 0 at the feet.
    py = np.clip(fh - 1 - np.arange(rows + 1) * step, 0, fh - 1).round().astype(int)
    px = np.clip(np.arange(cols + 1) * step, 0, fw - 1).round().astype(int)
    inside = fmask[py][:, px]
    inside[:, [0, -1]] = inside[[0, -1]] = False
    cells, used, shared, d = inflate(inside)
    if not cells.any():
        raise Issue("ref", "silhueta fina demais para a grade; aumente rows")

    # Profile: depth and centre of the largest run in the side view at each height.
    half = np.zeros(rows + 1)
    centre = np.full(rows + 1, np.nan)
    srow = np.clip(np.round((1 - (np.arange(rows + 1) * step) / fh) * (sh - 1)), 0, sh - 1).astype(int)
    for j, r in enumerate(srow):
        lab, n = ndimage.label(smask[r])
        if n:
            k = np.argmax(ndimage.sum(np.ones(sw), lab, range(1, n + 1))) + 1
            xs = np.nonzero(lab == k)[0]
            half[j] = (xs.max() - xs.min() + 1) / 2 * ss
            centre[j] = ((xs.min() + xs.max()) / 2 - sw / 2) * ss
    sign = 1 if facing == "left" else -1  # image left -> -Y (front) when the profile faces left
    centre = np.nan_to_num(centre * sign, nan=0.0)
    dmax = d.max(1) * step * fs
    ok = (dmax > 0) & (half > 0)
    k = np.where(ok, half / np.where(dmax > 0, dmax, 1), np.nan)
    base = np.nanmedian(k) if ok.any() else 1.0
    k = ndimage.median_filter(np.nan_to_num(k, nan=base), size=5)
    k = np.clip(k, base / 4, base * 4)
    depth = d * step * fs * k[:, None]

    # Vertices: shared rim, front sheet (-Y), back sheet (+Y).
    X = (np.arange(cols + 1) * step - fw / 2) * fs
    Z = np.arange(rows + 1) * step * fs
    index = -np.ones((2,) + inside.shape, int)
    verts, side_of = [], []
    for sheet, sgn in ((0, -1), (1, 1)):
        for j, i in zip(*np.nonzero(used)):
            if sheet == 1 and shared[j, i]:
                index[1, j, i] = index[0, j, i]
                continue
            index[sheet, j, i] = len(verts)
            verts.append((X[i], centre[j] + sgn * depth[j, i], Z[j]))
            side_of.append(sheet)
    verts = np.array(verts)
    quads, qsheet, qcell = [], [], []
    for j, i in zip(*np.nonzero(cells)):
        a, b, c, e = (j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)
        f = [index[0][a], index[0][b], index[0][c], index[0][e]]  # normal -Y
        quads += [f, [index[1][e], index[1][c], index[1][b], index[1][a]]]
        qsheet += [0, 1]
        qcell += [(j, i), (j, i)]
    faces = np.array(quads)
    # Rim first (1D along the outline, the staircase lives there), then the whole surface.
    front_edges = np.sort(edges_of(faces[np.array(qsheet) == 0]), 1)
    uniq, count = np.unique(front_edges, axis=0, return_counts=True)
    rim = uniq[count == 1]
    on_rim = np.zeros(len(verts), bool)
    on_rim[rim.ravel()] = True
    verts = smooth(verts, rim, fixed=~on_rim, rounds=12)
    verts = smooth(verts, edges_of(faces), fixed=on_rim, rounds=4)

    # Colour: faces looking forward take the front image; sideways and backward faces take the
    # profile (sideways: the pixel at their Y,Z; backward: the rear outline of that row).
    # A wide median drops paper grain and ink outlines but keeps eyes, beaks and patches.
    frgb, srgb = (ndimage.median_filter(im, size=(7, 7, 1)) for im in (frgb, srgb))
    inset = max(3, int(0.06 * sw))
    pix = np.concatenate([frgb[fmask], srgb[smask]])
    centres = palette(pix, colours)
    tri = verts[faces[:, :3]]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    grid = -np.ones((2,) + cells.shape, int)
    for n, ((j, i), sheet) in enumerate(zip(qcell, qsheet)):
        yy = int(np.clip(fh - 1 - (j + 0.5) * step, 0, fh - 1))
        xx = int(np.clip((i + 0.5) * step, 0, fw - 1))
        colour, sy = frgb[yy, xx], srow[j]
        sideways = abs(normal[n, 0]) > 2 * abs(normal[n, 1])
        if sideways or sheet == 1:
            y = verts[faces[n]].mean(0)[1]
            sx = int(round(sign * y / ss + sw / 2))
            run = np.nonzero(smask[sy])[0]
            if not sideways and len(run):
                rear = run.max() if sign > 0 else run.min()
                sx = rear - sign * inset
            if 0 <= sx < sw and smask[sy, sx]:
                colour = srgb[sy, sx]
        grid[sheet, j, i] = nearest(colour[None], centres)[0]
    for sheet in (0, 1):  # majority filter: one region per patch, no speckles
        hot = np.stack([ndimage.uniform_filter((grid[sheet] == c).astype(float), 7) for c in range(colours)])
        grid[sheet] = np.where(grid[sheet] >= 0, hot.argmax(0), -1)
    labels = np.array([grid[sheet, j, i] for (j, i), sheet in zip(qcell, qsheet)])

    objects, mats = {}, {}
    for c in range(colours):
        sel = faces[labels == c]
        if not len(sel):
            continue
        ids, inv = np.unique(sel, return_inverse=True)
        name = f"{prefix}_{c}"
        mats[name] = {"color": "#%02x%02x%02x" % tuple(int(v) for v in centres[c].round())}
        objects[name] = {"type": "mesh", "mat": name, "smooth": True,
                         "vertices": np.round(verts[ids], 4).tolist(),
                         "faces": inv.reshape(sel.shape).tolist()}
    report = {"vertices": int(len(verts)), "faces": int(len(faces)), "parts": len(objects),
              "bounds": [np.round(verts.min(0), 3).tolist(), np.round(verts.max(0), 3).tolist()]}
    return {"mats": mats, "objects": objects}, (verts, faces), report


# ---------- verification ----------

def raster(verts, faces, axes, shape, scale, offset):
    """Orthographic silhouette of the mesh on the reference pixel grid."""
    img = Image.new("1", (shape[1], shape[0]), 0)
    draw = ImageDraw.Draw(img)
    u = verts[:, axes[0]] / scale + offset
    v = shape[0] - 1 - verts[:, 2] / scale
    for f in faces:
        draw.polygon(list(zip(u[f], v[f])), fill=1)
    return np.asarray(img, bool)


def compare(verts, faces, front, side, height, facing, out=None):
    fmask, smask = front[1], side[1]
    sign = 1 if facing == "left" else -1
    fv = raster(verts, faces, (0,), fmask.shape, height / fmask.shape[0], fmask.shape[1] / 2)
    sv = raster(verts * [1, sign, 1], faces, (1,), smask.shape, height / smask.shape[0], smask.shape[1] / 2)
    iou = {name: round(float((a & b).sum() / max((a | b).sum(), 1)), 3)
           for name, a, b in (("front", fmask, fv), ("side", smask, sv))}
    if out:
        panels = []
        for ref, got in ((fmask, fv), (smask, sv)):
            rgb = np.full(ref.shape + (3,), 255, np.uint8)
            rgb[ref & ~got] = (230, 60, 60)    # missing volume
            rgb[got & ~ref] = (60, 120, 230)   # extra volume
            rgb[ref & got] = (170, 170, 170)
            panels.append(rgb)
        h = max(p.shape[0] for p in panels)
        panels = [np.pad(p, ((0, h - p.shape[0]), (0, 8), (0, 0)), constant_values=255) for p in panels]
        Image.fromarray(np.concatenate(panels, 1)).save(out)
    return iou


def run(args):
    need()
    if args.sheet:
        rgb = load(args.sheet)
        mask = silhouette(rgb, args.threshold)
        boxes = blobs(mask, 2)
        views = [crop(rgb[b], mask[b]) for b in boxes]
        front, side = views if args.order == "front-side" else views[::-1]
    else:
        if not (args.front and args.side):
            raise Issue("ref", "use --sheet (frente e perfil na mesma imagem) ou --front e --side")
        front = crop(*(lambda r: (r, silhouette(r, args.threshold)))(load(args.front)))
        side = crop(*(lambda r: (r, silhouette(r, args.threshold)))(load(args.side)))
    patch, (verts, faces), report = build(front, side, args.height, args.rows, args.colors,
                                          args.facing, args.id, args.symmetric)
    check = args.check or None
    report["iou"] = compare(verts, faces, front, side, args.height, args.facing, check)
    if check:
        report["check_png"] = check
    from . import api
    result = api.edit(args.scene, patch, None)
    return {"ok": True, **result, "ref": report,
            "next": "refine the parts with edit (merge patch), then build --to stats,preview"}


def arguments(sub):
    ref = sub.add_parser("ref", help="malha inicial a partir de imagens de referência (frente + perfil)")
    ref.add_argument("scene")
    ref.add_argument("--sheet", help="uma imagem com frente e perfil lado a lado (turnaround)")
    ref.add_argument("--order", default="front-side", choices=["front-side", "side-front"])
    ref.add_argument("--front", help="imagem[@x0,y0,x1,y1]")
    ref.add_argument("--side", help="imagem[@x0,y0,x1,y1]")
    ref.add_argument("--facing", default="left", choices=["left", "right"], help="para onde o perfil olha")
    ref.add_argument("--height", type=float, default=1.0, help="altura do modelo em metros")
    ref.add_argument("--rows", type=int, default=128, help="resolução vertical da malha")
    ref.add_argument("--colors", type=int, default=7, help="regiões de cor/material")
    ref.add_argument("--threshold", type=float, default=40)
    ref.add_argument("--symmetric", action="store_true", help="espelha a silhueta frontal")
    ref.add_argument("--id", default="ref", help="prefixo dos objetos criados")
    ref.add_argument("--check", help="PNG com a sobreposição silhueta x modelo")
    return ref


def sheet(path, threshold=40, order="front-side"):
    """Front and side (rgb, mask) crops from a turnaround image."""
    need()
    rgb = load(path)
    mask = silhouette(rgb, threshold)
    views = [crop(rgb[b], mask[b]) for b in blobs(mask, 2)]
    return views if order == "front-side" else views[::-1]


def measure(view, height=1.0, facing=None, centre=None):
    """Extent of the largest run at height z (metres): returns (lo, hi) or None.

    Front views give X. Profiles give Y with the model facing -Y: pass facing='left'/'right'.
    `centre` is the pixel column taken as 0 (default: middle of the crop)."""
    _, mask = view
    h, w = mask.shape
    scale = height / h
    c = w / 2 if centre is None else centre
    sign = {None: 1, "left": 1, "right": -1}[facing]

    def at(z):
        r = int(round((1 - z / height) * (h - 1)))
        if not 0 <= r < h:
            return None
        lab, n = ndimage.label(mask[r])
        if not n:
            return None
        k = np.argmax(ndimage.sum(np.ones(w), lab, range(1, n + 1))) + 1
        xs = np.nonzero(lab == k)[0]
        a, b = sorted(((xs.min() - c) * scale * sign, (xs.max() + 1 - c) * scale * sign))
        return float(a), float(b)
    return at


def sample(view, x, z, height=1.0, facing=None, size=7):
    """Colour of the drawing at model coordinates (x or y, z), median of a small window."""
    rgb, mask = view
    h, w = mask.shape
    sign = {None: 1, "left": 1, "right": -1}[facing]
    px = int(round(x * sign / (height / h) + w / 2))
    py = int(round((1 - z / height) * (h - 1)))
    win = rgb[max(py - size, 0):py + size + 1, max(px - size, 0):px + size + 1].reshape(-1, 3)
    return "#%02x%02x%02x" % tuple(int(v) for v in np.median(win, 0)) if len(win) else None
