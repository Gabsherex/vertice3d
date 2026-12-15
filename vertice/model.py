"""The public scene contract. Nothing in this module requires Blender."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,47}$")]
Hex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Coord = Annotated[float, Field(ge=-100000, le=100000)]
Length = Annotated[float, Field(gt=0, le=10000)]
Unit = Annotated[float, Field(ge=0, le=1)]
Vec = Annotated[list[Coord], Field(min_length=3, max_length=3)]
Size = Annotated[list[Length], Field(min_length=3, max_length=3)]
Pair = Annotated[list[Coord], Field(min_length=2, max_length=2)]
Track = Annotated[
    list[Annotated[list[Coord], Field(min_length=4, max_length=4)]],
    Field(min_length=2, max_length=512),
]
Segments = Annotated[int, Field(ge=3, le=256)]
Count = Annotated[int, Field(ge=2, le=512)]
Bezier = Annotated[list[Annotated[float, Field(ge=-10, le=10)]], Field(min_length=4, max_length=4)]
Ease = Literal["linear", "smooth", "step", "back", "out-back", "in-back"] | Bezier


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True, allow_inf_nan=False)


class Material(Strict):
    color: Hex = "#b8c3cc"
    metal: Unit = 0
    rough: Unit = 0.36
    emit: float = Field(0, ge=0, le=1000)
    pattern: Literal["noise", "bands", "dots", "cracks", "wood"] | None = None
    second: Hex = "#ffffff"
    frequency: Length = 5
    bump: Unit = 0
    jitter: Unit | None = None


class Bevel(Strict):
    op: Literal["bevel"]
    width: Length
    segments: int = Field(3, ge=1, le=12)
    angle: float = Field(30, ge=0, le=180)


class Subdivision(Strict):
    op: Literal["subdiv"]
    levels: int = Field(1, ge=1, le=4)


class Shell(Strict):
    op: Literal["shell"]
    thickness: Length


class Mirror(Strict):
    op: Literal["mirror"]
    axis: Literal["x", "y", "z"] = "x"


class Boolean(Strict):
    op: Literal["subtract", "union", "intersect"]
    with_id: Id


class Array(Strict):
    op: Literal["array"]
    n: Count
    step: Vec


class Displace(Strict):
    op: Literal["displace"]
    strength: float = Field(0.05, ge=-10, le=10)
    scale: Length = 0.3


Modifier = Annotated[Bevel | Subdivision | Shell | Mirror | Boolean | Array | Displace,
                     Field(discriminator="op")]


class Repeat(Strict):
    n: Count
    step: Vec | None = None
    arc: float | None = Field(None, gt=-360, le=360)

    @model_validator(mode="after")
    def one_layout(self):
        if (self.arc is None) == (self.step is None) or self.arc == 0 or self.step == [0, 0, 0]:
            raise ValueError("use step ou arc, diferente de zero")
        return self


class Transform(Strict):
    p: Vec = [0, 0, 0]
    r: Vec = [0, 0, 0]
    s: Size | Length = 1
    parent: Id | None = None
    keys: dict[Literal["p", "r", "s"], Track] = {}
    ease: Ease = "linear"
    spin: Vec | None = None
    bone: Id | None = None  # with parent=<rig>: follow this bone rigidly, p/r/s in rig space

    @model_validator(mode="after")
    def bezier_time(self):
        bezier_time(self.ease)
        return self


def bezier_time(ease):
    if isinstance(ease, list) and not (0 <= ease[0] <= 1 and 0 <= ease[2] <= 1):
        raise ValueError("ease cubic-bezier: x1 e x2 devem estar entre 0 e 1")


class Group(Transform):
    type: Literal["group"]


class Bone(Strict):
    """Rest pose in rig space. The bone rotates around head and points to tail."""
    head: Vec
    tail: Vec
    parent: Id | None = None
    roll: float = Field(0, ge=-360, le=360)
    deform: bool = True


class Action(Strict):
    """One animation clip. Tracks are [frame, x, y, z]; close a loop with a key at frames+1.

    axes=rig: r is an XYZ rotation in rig axes (X side, Y back, Z up) around the bone head,
    carried by the parent bone; p is an offset in rig axes. axes=bone: Blender pose space."""
    frames: int = Field(48, ge=1, le=3600)
    ease: Ease = "smooth"
    axes: Literal["rig", "bone"] = "rig"
    bones: dict[Id, dict[Literal["p", "r", "s"], Track]] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def bezier_time(self):
        bezier_time(self.ease)
        return self


class Rig(Transform):
    """Skeleton (armature). Meshes bind to it with skin; rigid parts use parent + bone."""
    type: Literal["rig"]
    bones: dict[Id, Bone] = Field(min_length=1, max_length=256)
    actions: dict[Id, Action] = Field(default_factory=dict, max_length=64)
    play: list[Id] = Field(default_factory=list, max_length=64)
    fade: int = Field(6, ge=0, le=120)
    show: bool = False


class Skin(Strict):
    rig: Id
    bones: list[Id] | None = Field(None, min_length=1, max_length=256)
    weights: Literal["nearest", "auto", "envelope"] = "nearest"
    blend: Length = 0.05


class Shape(Transform):
    mat: Id | Hex | None = None
    smooth: bool | None = None
    mods: list[Modifier] = Field(default_factory=list, max_length=8)
    repeat: Repeat | None = None
    role: Literal["model", "stage", "tool"] = "model"
    texture: Literal[128, 256, 512, 1024] | None = None
    skin: Skin | None = None


class Box(Shape):
    type: Literal["box"]
    size: Size = [1, 1, 1]


class Sphere(Shape):
    type: Literal["sphere"]
    radius: Length = 1
    segments: Segments = 48


class Ico(Shape):
    type: Literal["ico"]
    radius: Length = 1
    levels: int = Field(2, ge=1, le=6)


class Cylinder(Shape):
    type: Literal["cylinder"]
    radius: Length = 1
    height: Length = 2
    segments: Segments = 48


class Cone(Shape):
    type: Literal["cone"]
    radius: Length = 1
    top: float = Field(0, ge=0, le=10000)
    height: Length = 2
    segments: Segments = 48


class Torus(Shape):
    type: Literal["torus"]
    radius: Length = 1
    tube: Length = 0.1
    segments: Segments = 64
    sides: Segments = 12


class Plane(Shape):
    type: Literal["plane"]
    size: Annotated[list[Length], Field(min_length=2, max_length=2)] = [2, 2]


class Lathe(Shape):
    type: Literal["lathe"]
    profile: list[Pair] = Field(min_length=2, max_length=512)
    segments: Segments = 64
    closed: bool = False


class Extrude(Shape):
    type: Literal["extrude"]
    points: list[Pair] = Field(min_length=3, max_length=1024)
    height: Length


class Tube(Shape):
    type: Literal["tube"]
    points: list[Vec] = Field(min_length=2, max_length=1024)
    radius: Length = 0.05
    closed: bool = False
    curved: bool = True
    resolution: int = Field(6, ge=1, le=24)


class Mesh(Shape):
    type: Literal["mesh"]
    vertices: list[Vec] = Field(min_length=3, max_length=50000)
    faces: list[Annotated[list[int], Field(min_length=3, max_length=256)]] = Field(
        min_length=1, max_length=50000
    )


class Horn(Shape):
    """Tapered tube along a circular arc, bending towards local +X."""
    type: Literal["horn"]
    radius: Length = 0.1
    top: float = Field(0, ge=0, le=10000)
    length: Length = 1
    curve: float = Field(60, ge=-720, le=720)
    segments: Segments = 24
    rings: int = Field(12, ge=1, le=256)


class Instance(Transform):
    type: Literal["instance"]
    of: Id
    mat: Id | Hex | None = None
    repeat: Repeat | None = None


class Particles(Transform):
    type: Literal["particles"]
    mat: Id | Hex = "#ffffff"
    n: int = Field(24, ge=1, le=256)
    spread: Vec = [2, 2, 2]
    velocity: Vec = [0, 0, 0.5]
    gravity: Coord = 0
    radius: Length = 0.025
    life: int | None = Field(None, ge=4, le=10000)


Node = Annotated[
    Group | Rig | Box | Sphere | Ico | Cylinder | Cone | Torus | Plane | Lathe | Extrude
    | Tube | Mesh | Horn | Instance | Particles,
    Field(discriminator="type"),
]


class Camera(Strict):
    p: Vec = [5, -7, 4]
    look: Vec | Id = [0, 0, 0]
    lens: float = Field(50, ge=1, le=1000)
    ortho: Length | None = None
    fstop: float | None = Field(None, ge=0.1, le=128)
    path: Track | None = None


class Light(Strict):
    kind: Literal["area", "point", "sun"] = "area"
    p: Vec
    look: Vec = [0, 0, 0]
    power: float = Field(500, ge=0, le=1e6)
    size: Length = 3
    color: Hex = "#ffffff"


class Effects(Strict):
    glow: float | None = Field(None, ge=0.01, le=10000)
    mist: float = Field(0, ge=0, le=1)
    blur: float = Field(0, ge=0, le=2)


class Render(Strict):
    size: Annotated[list[Annotated[int, Field(ge=16, le=4096)]], Field(min_length=2, max_length=2)] = [1280, 960]
    samples: int = Field(48, ge=1, le=1024)
    transparent: bool = False


class Scene(Strict):
    v: Literal[1] = 1
    frames: int = Field(48, ge=1, le=3600)
    fps: int = Field(24, ge=1, le=120)
    seed: int = Field(7, ge=0, le=2147483647)
    world: Hex = "#455367"
    ambient: float = Field(0.5, ge=0, le=100)
    camera: Camera = Camera()
    lights: dict[Id, Light] = Field(default_factory=lambda: {
        "key": Light(p=[-4, -4, 6], power=900, size=4),
        "fill": Light(p=[4, -2, 3], power=450),
        "rim": Light(p=[1, 4, 4], power=750, color="#bddbff"),
    }, max_length=32)
    mats: dict[Id, Material | Hex] = Field(default_factory=dict, max_length=256)
    objects: dict[Id, Node] = Field(min_length=1, max_length=1024)
    fx: Effects = Effects()
    render: Render = Render()
    style: Literal["pbr", "toon"] = "pbr"
    outline: float = Field(0, ge=0, le=10)
    lowpoly: bool = False
