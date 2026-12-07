#!/usr/bin/env python3
"""Build the Jolicraft block gallery data.

The gallery is a static page.  This script reads the two editable pack trees
in the repository and the 26.3 vanilla client jar, resolves every
blockstate/model into triangles, packs the textures used by those models into
one atlas per pack, and writes ``public/data/<pack>.js``.

Run from the repository root:

    .venv/bin/python block-preview/build.py

The vanilla jars are cached in ``block-preview/.cache``.  They are downloaded
on the first run (or after ``--refresh-jars``); the gallery itself only needs
the generated ``data/*.js`` and the vendored three.js files.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import shutil
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = HERE / ".cache"
DATA = HERE / "public" / "data"

PACKS = {
    "jolicraft": {
        "root": ROOT / "jolicraft",
        "version": "26.3",
        "title": "Jolicraft",
        "subtitle": "Minecraft 26.3 · 16×",
        "accent": "#e2b45c",
        "url": "https://piston-data.mojang.com/v1/objects/e877b6a07acd633fb3bb475002175cec036e7b87/client.jar",
    },
    "spooky": {
        "root": ROOT / "spookyjolicraft",
        "version": "26.3",
        "title": "Spooky Jolicraft",
        "subtitle": "Minecraft 26.3 · 16×",
        "accent": "#ef8a4c",
        "url": "https://piston-data.mojang.com/v1/objects/e877b6a07acd633fb3bb475002175cec036e7b87/client.jar",
    },
}

# Block names are read from the official 26.3 language assets.  en_us ships in
# the client jar; every other locale is an object in the asset index.
LANGUAGES = [
    ("zh_cn", "简体中文"),
    ("zh_tw", "繁體中文"),
    ("en_us", "English"),
    ("ja_jp", "日本語"),
    ("ko_kr", "한국어"),
    ("de_de", "Deutsch"),
    ("fr_fr", "Français"),
    ("es_es", "Español"),
    ("ru_ru", "Русский"),
    ("pt_br", "Português (BR)"),
]
MC263_META_URL = "https://piston-meta.mojang.com/v1/packages/1b9e8c024b5f63994b6fe842d1adec0ea25bc264/26.3.json"
LANG_DIR = CACHE / "lang"

# Blocks whose appearance is not described by a plain JSON model, or that are
# not interesting as a standalone exhibit.
SPECIAL_LABELS = {
    "tnt": "TNT",
}

BLACKLIST = {
    "air",
    "barrier",
    "bubble_column",
    "cave_air",
    "end_gateway",
    "end_portal",
    "light",
    "lava",
    "moving_piston",
    "nether_portal",
    "structure_void",
    "void_air",
    "water",
}

# Blocks made of two vertical halves.  Both halves are drawn, the upper one
# translated by one block.
TALL_BLOCKS = {
    "large_fern",
    "lilac",
    "peony",
    "rose_bush",
    "small_dripleaf",
    "sunflower",
    "tall_grass",
    "tall_seagrass",
}

# Preferred enum values when a blockstate has many variants.  Earlier values
# score higher.  Boolean true/false and numeric properties are handled in
# score_state().
PREFERRED = {
    "type": ["single", "bottom", "top", "double"],
    "half": ["bottom", "top", "lower", "upper"],
    "axis": ["y", "x", "z"],
    "shape": ["straight", "north_south", "east_west", "outer_left", "outer_right", "inner_left", "inner_right"],
    "facing": ["north", "south", "east", "west", "up", "down"],
    "hinge": ["left", "right"],
    "open": ["false", "true"],
    "lit": ["true", "false"],
    "powered": ["true", "false"],
    "extended": ["true", "false"],
    "snowy": ["false", "true"],
    "stage": ["0", "1"],
    "rotation": ["0", "8", "16", "24"],
    "bites": ["0", "1", "2", "3", "4", "5", "6"],
    "leaves": ["large", "small", "none"],
    "attachment": ["floor", "single_wall", "wall", "ceiling", "double_wall"],
    "face": ["floor", "wall", "ceiling"],
    "part": ["foot", "head"],
    "eye": ["true", "false"],
    "occupied": ["false", "true"],
    "waterlogged": ["false", "true"],
    "in_wall": ["false", "true"],
    "attached": ["false", "true"],
    "disarmed": ["false", "true"],
    "has_record": ["false", "true"],
    "has_book": ["false", "true"],
    "triggered": ["false", "true"],
    "unstable": ["false", "true"],
    "east": ["true", "false"],
    "west": ["true", "false"],
    "north": ["tall", "true", "low", "false"],
    "south": ["tall", "true", "low", "false"],
    "up": ["true", "false"],
    "down": ["true", "false"],
}

NUMERIC_MAX = {
    "age",
    "charges",
    "delay",
    "distance",
    "exposure",
    "hatch",
    "layers",
    "level",
    "moisture",
    "pickles",
    "power",
    "candles",
    "eggs",
    "petals",
    "flower_amount",
}

# Multipart properties that should be true when picking a display state.
MULTIPART_TRUE = {"north", "south", "east", "west", "up", "down", "connected", "powered", "lit", "enabled", "extended", "attached"}


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  downloading {dest.name} …")
    with urllib.request.urlopen(url, timeout=120) as src, tmp.open("wb") as out:
        shutil.copyfileobj(src, out, length=1 << 20)
    tmp.replace(dest)


class Assets:
    """Pack files override vanilla files of the same path."""

    def __init__(self, pack_root: Path, jar_path: Path):
        self.pack_root = pack_root / "assets" / "minecraft"
        self.jar_path = jar_path
        self.zip = zipfile.ZipFile(jar_path)
        self._json_cache: dict[str, dict | None] = {}
        self._png_cache: dict[str, tuple[bytes | None, bool]] = {}

    def close(self) -> None:
        self.zip.close()

    def _pack_path(self, rel: str) -> Path:
        return self.pack_root / rel

    def json(self, rel: str) -> dict | None:
        if rel in self._json_cache:
            return self._json_cache[rel]
        path = self._pack_path(rel)
        data = None
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = None
        if data is None:
            try:
                data = json.loads(self.zip.read("assets/minecraft/" + rel))
            except (KeyError, json.JSONDecodeError):
                data = None
        self._json_cache[rel] = data
        return data

    def png(self, rel: str) -> tuple[bytes | None, bool]:
        """Return (bytes, from_pack)."""
        if rel in self._png_cache:
            return self._png_cache[rel]
        path = self._pack_path(rel)
        if path.is_file():
            result = (path.read_bytes(), True)
        else:
            try:
                result = (self.zip.read("assets/minecraft/" + rel), False)
            except KeyError:
                result = (None, False)
        self._png_cache[rel] = result
        return result

    def mcmeta(self, rel: str) -> dict | None:
        path = self._pack_path(rel)
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
        try:
            return json.loads(self.zip.read("assets/minecraft/" + rel))
        except (KeyError, json.JSONDecodeError):
            return None


def normalize_id(value: str) -> str:
    return value.removeprefix("minecraft:")


def parse_state(key: str) -> dict[str, str]:
    state: dict[str, str] = {}
    if not key:
        return state
    for item in key.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            state[k] = v
    return state


def score_state(state: dict[str, str]) -> float:
    score = 0.0
    for key, value in state.items():
        if key in NUMERIC_MAX:
            try:
                score += int(value)
            except ValueError:
                pass
        elif key in PREFERRED:
            pref = PREFERRED[key]
            if value in pref:
                score += (len(pref) - pref.index(value)) * 10
        elif value == "true":
            score += 1
    return score


def variant_score(item: tuple[dict[str, str], dict]) -> float:
    state, spec = item
    try:
        rotation = (int(spec.get("x", 0) or 0) % 360) + (int(spec.get("y", 0) or 0) % 360)
    except (TypeError, ValueError):
        rotation = 0
    # An unrotated model keeps the texture art upright and is usually the
    # block's default placement.  Rotation only breaks ties/overrides facing.
    score = score_state(state) - rotation * 0.6
    # Closed doors/trapdoors/fence gates read much better in a gallery than
    # the rotated open variants.
    if state.get("open") == "false":
        score += 200
    elif state.get("open") == "true":
        score -= 200
    return score


def variant_specs(blockstate: dict) -> list[tuple[dict[str, str], dict]]:
    """Return (state, variant) pairs, first spec for weighted lists."""
    variants = blockstate.get("variants")
    if isinstance(variants, dict):
        out = []
        for key, value in variants.items():
            specs = value if isinstance(value, list) else [value]
            if specs and isinstance(specs[0], dict):
                out.append((parse_state(key), specs[0]))
        return out
    return []


def axis_connection_block(block_id: str) -> bool:
    return (
        block_id.endswith("_fence")
        or block_id.endswith("_wall")
        or block_id.endswith("_pane")
        or block_id.endswith("_bars")
        or block_id in {"iron_bars", "vine", "glow_lichen", "sculk_vein"}
    )


def keep_axis_part(block_id: str, when) -> bool:
    if not axis_connection_block(block_id) or not isinstance(when, dict):
        return True
    if "OR" in when or "AND" in when:
        return True
    # A straight north/south run reads much better than a four-way plus.
    return "east" not in when and "west" not in when


def choose_variants(block_id: str, blockstate: dict) -> list[tuple[dict, int]]:
    """Pick one or two variant specs plus a vertical offset in model units."""
    specs = variant_specs(blockstate)
    if specs:
        if block_id.endswith("_door") or block_id in TALL_BLOCKS:
            # Draw a complete door / tall plant from its two halves.
            halves = [(state, spec) for state, spec in specs if state.get("half") in ("lower", "upper")]
            if halves:
                lower = [(s, v) for s, v in halves if s.get("half") == "lower"]
                if lower:
                    best_state = max(lower, key=variant_score)[0]
                    other = dict(best_state)
                    other["half"] = "upper"
                    out = []
                    for state, spec in specs:
                        if state.get("half") in ("lower", "upper") and all(
                            state.get(k) == v for k, v in other.items() if k != "half"
                        ) and state.get("half") in ("lower", "upper"):
                            # Keep the chosen lower state and its matching upper state.
                            if state.get("half") == "lower" and state != best_state:
                                continue
                            out.append((spec, 16 if state.get("half") == "upper" else 0))
                    if out:
                        return out
        best = max(specs, key=variant_score)
        return [(best[1], 0)]

    multipart = blockstate.get("multipart")
    if isinstance(multipart, list):
        state = choose_multipart_state(multipart)
        out = []
        for part in multipart:
            if not isinstance(part, dict):
                continue
            when = part.get("when")
            if not keep_axis_part(block_id, when):
                continue
            if not matches_when(when, state):
                continue
            apply = part.get("apply")
            specs = apply if isinstance(apply, list) else [apply]
            for spec in specs:
                if isinstance(spec, dict) and spec.get("model"):
                    out.append((spec, 0))
        return out
    return []


def iter_when(when) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if isinstance(when, dict):
        for key, value in when.items():
            if key in ("OR", "AND"):
                children = value if isinstance(value, list) else [value]
                for child in children:
                    pairs.extend(iter_when(child))
            else:
                values = value if isinstance(value, list) else [value]
                for item in values:
                    pairs.append((key, str(item).lower()))
    return pairs


def choose_multipart_state(multipart: list) -> dict[str, str]:
    allowed: dict[str, set[str]] = {}
    for part in multipart:
        if isinstance(part, dict):
            for key, value in iter_when(part.get("when")):
                allowed.setdefault(key, set()).add(value)
    state: dict[str, str] = {}
    for key, values in allowed.items():
        if key in MULTIPART_TRUE and "true" in values:
            state[key] = "true"
            continue
        if key in NUMERIC_MAX:
            numeric = [int(v) for v in values if v.lstrip("-").isdigit()]
            if numeric:
                state[key] = str(max(numeric))
                continue
        if key in PREFERRED:
            for value in PREFERRED[key]:
                if value in values:
                    state[key] = value
                    break
            else:
                state[key] = sorted(values)[0]
            continue
        state[key] = sorted(values)[0]
    return state


def matches_when(when, state: dict[str, str]) -> bool:
    if when is None:
        return True
    if not isinstance(when, dict):
        return True
    for key, value in when.items():
        if key == "OR":
            children = value if isinstance(value, list) else [value]
            if not any(matches_when(child, state) for child in children):
                return False
        elif key == "AND":
            children = value if isinstance(value, list) else [value]
            if not all(matches_when(child, state) for child in children):
                return False
        else:
            values = value if isinstance(value, list) else [value]
            wanted = {str(v).lower() for v in values}
            if state.get(key) not in wanted:
                return False
    return True


def resolve_model(assets: Assets, model_path: str) -> tuple[dict[str, str], list | None] | None:
    model_path = normalize_id(model_path)
    textures: dict[str, str] = {}
    elements = None
    seen: set[str] = set()
    chain = []
    while model_path:
        if model_path in seen:
            return None
        seen.add(model_path)
        data = assets.json(f"models/{model_path}.json")
        if not isinstance(data, dict):
            return None
        chain.append(data)
        parent = data.get("parent")
        model_path = normalize_id(parent) if isinstance(parent, str) else ""
    for data in reversed(chain):
        for key, value in (data.get("textures") or {}).items():
            if isinstance(value, str):
                textures[key] = value
        if isinstance(data.get("elements"), list):
            elements = data["elements"]
    return textures, elements


def resolve_texture(textures: dict[str, str], ref: str) -> str | None:
    seen: set[str] = set()
    while isinstance(ref, str) and ref.startswith("#"):
        key = ref[1:]
        if key in seen or key not in textures:
            return None
        seen.add(key)
        ref = textures[key]
    if not isinstance(ref, str):
        return None
    return normalize_id(ref)


def auto_uv(face: str, frm: list[float], to: list[float]) -> list[float]:
    x1, y1, z1 = frm
    x2, y2, z2 = to
    if face == "down":
        return [x1, 16 - z2, x2, 16 - z1]
    if face == "up":
        return [x1, z1, x2, z2]
    if face == "north":
        return [16 - x2, 16 - y2, 16 - x1, 16 - y1]
    if face == "south":
        return [x1, 16 - y2, x2, 16 - y1]
    if face == "west":
        return [z1, 16 - y2, z2, 16 - y1]
    if face == "east":
        return [16 - z2, 16 - y2, 16 - z1, 16 - y1]
    return [0, 0, 16, 16]


FACE_CORNERS = {
    "down": lambda f, t: [
        (f[0], f[1], t[2]),
        (t[0], f[1], t[2]),
        (t[0], f[1], f[2]),
        (f[0], f[1], f[2]),
    ],
    "up": lambda f, t: [
        (f[0], t[1], f[2]),
        (t[0], t[1], f[2]),
        (t[0], t[1], t[2]),
        (f[0], t[1], t[2]),
    ],
    "north": lambda f, t: [
        (t[0], t[1], f[2]),
        (f[0], t[1], f[2]),
        (f[0], f[1], f[2]),
        (t[0], f[1], f[2]),
    ],
    "south": lambda f, t: [
        (f[0], t[1], t[2]),
        (t[0], t[1], t[2]),
        (t[0], f[1], t[2]),
        (f[0], f[1], t[2]),
    ],
    "west": lambda f, t: [
        (f[0], t[1], f[2]),
        (f[0], t[1], t[2]),
        (f[0], f[1], t[2]),
        (f[0], f[1], f[2]),
    ],
    "east": lambda f, t: [
        (t[0], t[1], t[2]),
        (t[0], t[1], f[2]),
        (t[0], f[1], f[2]),
        (t[0], f[1], t[2]),
    ],
}

FACE_NORMAL = {
    "down": (0, -1, 0),
    "up": (0, 1, 0),
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "west": (-1, 0, 0),
    "east": (1, 0, 0),
}


def rotate_point(point: tuple[float, float, float], axis: str, angle: float, origin: tuple[float, float, float], rescale: bool) -> tuple[float, float, float]:
    x, y, z = point[0] - origin[0], point[1] - origin[1], point[2] - origin[2]
    if rescale and angle % 90:
        factor = 1.0 / abs(math.cos(math.radians(angle)))
        if axis == "x":
            y *= factor
            z *= factor
        elif axis == "y":
            x *= factor
            z *= factor
        else:
            x *= factor
            y *= factor
    rad = math.radians(angle)
    c, s = math.cos(rad), math.sin(rad)
    if axis == "x":
        y, z = y * c - z * s, y * s + z * c
    elif axis == "y":
        x, z = x * c + z * s, -x * s + z * c
    else:
        x, y = x * c - y * s, x * s + y * c
    return x + origin[0], y + origin[1], z + origin[2]


def rotate_block(point: tuple[float, float, float], x_rot: int, y_rot: int) -> tuple[float, float, float]:
    x, y, z = point[0] - 8, point[1] - 8, point[2] - 8
    rad = math.radians(y_rot)
    c, s = math.cos(rad), math.sin(rad)
    x, z = x * c + z * s, -x * s + z * c
    rad = math.radians(x_rot)
    c, s = math.cos(rad), math.sin(rad)
    y, z = y * c - z * s, y * s + z * c
    return x + 8, y + 8, z + 8


def rotate_normal(normal: tuple[float, float, float], x_rot: int, y_rot: int) -> tuple[float, float, float]:
    x, y, z = normal
    rad = math.radians(y_rot)
    c, s = math.cos(rad), math.sin(rad)
    x, z = x * c + z * s, -x * s + z * c
    rad = math.radians(x_rot)
    c, s = math.cos(rad), math.sin(rad)
    y, z = y * c - z * s, y * s + z * c
    return x, y, z


def shade_for(normal: tuple[float, float, float]) -> float:
    nx, ny, nz = normal
    if ny > 0.5:
        return 1.0
    if ny < -0.5:
        return 0.5
    if abs(nz) > 0.5:
        return 0.8
    return 0.6


@dataclass
class TextureInfo:
    image: Image.Image
    from_pack: bool
    transparent: bool
    avg: tuple[int, int, int]


@dataclass
class Atlas:
    images: dict[str, TextureInfo] = field(default_factory=dict)
    keys: dict[str, str] = field(default_factory=dict)  # texture path -> hash
    positions: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    cell: int = 0
    cols: int = 0
    rows: int = 0
    image: Image.Image | None = None

    def add(self, path: str, info: TextureInfo) -> str:
        raw = info.image.tobytes()
        digest = hashlib.sha1(raw + str(info.image.size).encode()).hexdigest()
        if digest not in self.images:
            self.images[digest] = info
        self.keys[path] = digest
        return digest

    def build(self) -> None:
        digests = list(self.images)
        sizes = [self.images[d].image.size for d in digests]
        max_dim = max(max(w, h) for w, h in sizes)
        self.cell = max_dim + 2
        self.cols = max(1, math.ceil(math.sqrt(len(digests))))
        self.rows = max(1, math.ceil(len(digests) / self.cols))
        atlas = Image.new("RGBA", (self.cols * self.cell, self.rows * self.cell), (0, 0, 0, 0))
        for index, digest in enumerate(digests):
            col, row = index % self.cols, index // self.cols
            x, y = col * self.cell + 1, row * self.cell + 1
            image = self.images[digest].image
            atlas.paste(image, (x, y))
            self.positions[digest] = (x, y, image.width, image.height)
        self.image = atlas

    def uv(self, path: str, u: float, v: float) -> tuple[float, float] | None:
        digest = self.keys.get(path)
        if digest is None or digest not in self.positions or self.image is None:
            return None
        x0, y0, w, h = self.positions[digest]
        u = min(max(u, 0.0), 16.0)
        v = min(max(v, 0.0), 16.0)
        # Keep the far edge inside the tile; 1 px padding separates tiles.
        px = x0 + (u / 16.0) * w
        py = y0 + (v / 16.0) * h
        if u >= 16.0:
            px = x0 + w - 0.001
        if v >= 16.0:
            py = y0 + h - 0.001
        return px / self.image.width, py / self.image.height


def load_texture(assets: Assets, path: str) -> TextureInfo | None:
    data, from_pack = assets.png(f"textures/{path}.png")
    if not data:
        return None
    try:
        image = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        return None
    meta = assets.mcmeta(f"textures/{path}.png.mcmeta")
    if isinstance(meta, dict) and isinstance(meta.get("animation"), dict):
        animation = meta["animation"]
        frames = animation.get("frames")
        first = 0
        if isinstance(frames, list) and frames:
            first = frames[0].get("index", 0) if isinstance(frames[0], dict) else int(frames[0])
        frame_h = int(animation.get("height", image.width))
        if frame_h > 0 and image.height >= frame_h * (first + 1):
            top = first * frame_h
            image = image.crop((0, top, image.width, top + frame_h))
    histogram = image.getchannel("A").histogram()
    # A single stray semi-transparent pixel is usually anti-aliasing or a
    # packing artifact, not glass-like translucency.  Blending such a block
    # turns off depth writes for the whole mesh and makes it render through
    # itself (e.g. cherry doors).  Only textures with a real semi-transparent
    # area use the blend material; the rest are alpha-tested cutouts.
    visible_pixels = image.width * image.height - histogram[0]
    partial_pixels = sum(histogram[1:255])
    transparent = visible_pixels > 0 and partial_pixels * 4 >= visible_pixels
    pixels = image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
    visible = [pixel for pixel in pixels if pixel[3] >= 32]
    if visible:
        avg = tuple(sum(pixel[channel] for pixel in visible) // len(visible) for channel in range(3))
    else:
        avg = (128, 128, 128)
    return TextureInfo(image=image, from_pack=from_pack, transparent=transparent, avg=avg)


MISSING = object()


def face_normal(face: dict) -> tuple[float, float, float]:
    p = face["positions"]
    ax = (p[3] - p[0], p[4] - p[1], p[5] - p[2])
    bx = (p[6] - p[0], p[7] - p[1], p[8] - p[2])
    normal = (
        ax[1] * bx[2] - ax[2] * bx[1],
        ax[2] * bx[0] - ax[0] * bx[2],
        ax[0] * bx[1] - ax[1] * bx[0],
    )
    length = math.sqrt(sum(value * value for value in normal))
    if not length:
        return (0.0, 0.0, 0.0)
    return tuple(value / length for value in normal)


def dedupe_coplanar_faces(faces: list[dict]) -> list[dict]:
    """Drop the back face of a two-sided coplanar plane.

    Flat models such as rails contain an up and a down face at exactly the same
    depth.  Both are kept in the data and z-fight while the camera moves.  With
    DoubleSide one face already renders both sides, so keep the brighter one.
    """
    groups: dict[tuple, list[dict]] = {}
    for face in faces:
        p = face["positions"]
        corners = tuple(
            sorted(
                tuple(round(p[index + axis], 2) for axis in range(3))
                for index in (0, 3, 6, 9)
            )
        )
        groups.setdefault((face["texture"], corners), []).append(face)

    dropped: set[int] = set()
    for group in groups.values():
        if len(group) != 2:
            continue
        a, b = group
        na = tuple(a.get("normal") or face_normal(a))
        nb = tuple(b.get("normal") or face_normal(b))
        if sum(x * y for x, y in zip(na, nb)) > -0.5:
            continue
        dropped.add(id(min(group, key=lambda face: face["shade"])))
    return [face for face in faces if id(face) not in dropped]


COPLANAR_EPSILON = 0.001


def offset_coplanar_faces(faces: list[dict]) -> list[dict]:
    """Nudge same-plane faces apart along their normal.

    Walls (post + side pieces) and overlays can put several faces on the exact
    same plane with the same normal.  Depth writing alone cannot order them;
    a tiny outward offset per face breaks the tie without a visible change.
    """
    groups: dict[tuple, list[dict]] = {}
    for face in faces:
        normal = tuple(face.get("normal") or face_normal(face))
        position = face["positions"]
        distance = round(
            normal[0] * position[0] + normal[1] * position[1] + normal[2] * position[2],
            3,
        )
        key = (tuple(round(value, 3) for value in normal), distance)
        groups.setdefault(key, []).append(face)

    for group in groups.values():
        if len(group) < 2:
            continue
        for index, face in enumerate(group[1:], start=1):
            normal = tuple(face.get("normal") or face_normal(face))
            shift = index * COPLANAR_EPSILON
            positions = face["positions"]
            for offset in range(0, 12, 3):
                positions[offset] += normal[0] * shift
                positions[offset + 1] += normal[1] * shift
                positions[offset + 2] += normal[2] * shift
    return faces


def build_block(
    assets: Assets,
    block_id: str,
    blockstate: dict,
    atlas: Atlas,
    use_pack_textures: bool,
    texture_cache: dict[str, TextureInfo | None],
) -> dict | None:
    chosen = choose_variants(block_id, blockstate)
    if not chosen:
        return None
    faces_out: list[dict] = []
    transparent = False
    used_pack = False
    strict_ok = True
    color_sum = [0, 0, 0]
    color_count = 0

    for spec, y_offset in chosen:
        model_path = spec.get("model")
        if not isinstance(model_path, str):
            continue
        resolved = resolve_model(assets, model_path)
        if resolved is None:
            continue
        textures, elements = resolved
        if not elements:
            continue
        x_rot = int(spec.get("x", 0) or 0) % 360
        y_rot = int(spec.get("y", 0) or 0) % 360
        for element in elements:
            if not isinstance(element, dict):
                continue
            if "from" not in element or "to" not in element:
                continue
            frm = [float(v) for v in element["from"]]
            to = [float(v) for v in element["to"]]
            el_rotation = element.get("rotation")
            el_shade = element.get("shade", True)
            shade_override = element.get("shade_direction_override")
            faces = element.get("faces") or {}
            for face_name, face in faces.items():
                if face_name not in FACE_CORNERS or not isinstance(face, dict):
                    continue
                texture_ref = face.get("texture")
                if not isinstance(texture_ref, str):
                    continue
                texture_path = resolve_texture(textures, texture_ref)
                if not texture_path:
                    strict_ok = False
                    continue
                tex = texture_cache.get(texture_path, MISSING)
                if tex is MISSING:
                    tex = load_texture(assets, texture_path)
                    texture_cache[texture_path] = tex
                if tex is None:
                    strict_ok = False
                    continue
                if use_pack_textures and not tex.from_pack:
                    # Display only the pack's own art; a block with even one
                    # vanilla face is skipped rather than shown with holes.
                    strict_ok = False
                    continue
                if tex.from_pack:
                    used_pack = True
                if tex.transparent:
                    transparent = True
                for channel in range(3):
                    color_sum[channel] += tex.avg[channel]
                color_count += 1
                atlas.add(texture_path, tex)

                uv = face.get("uv")
                if not (isinstance(uv, list) and len(uv) == 4):
                    uv = auto_uv(face_name, frm, to)
                u1, v1, u2, v2 = [float(v) for v in uv]
                corners = FACE_CORNERS[face_name](frm, to)
                uv_corners = [(u1, v1), (u2, v1), (u2, v2), (u1, v2)]
                face_rotation = int(face.get("rotation", 0) or 0) % 360
                if face_rotation == 90:
                    uv_corners = [uv_corners[3], uv_corners[0], uv_corners[1], uv_corners[2]]
                elif face_rotation == 180:
                    uv_corners = [uv_corners[2], uv_corners[3], uv_corners[0], uv_corners[1]]
                elif face_rotation == 270:
                    uv_corners = [uv_corners[1], uv_corners[2], uv_corners[3], uv_corners[0]]
                normal = FACE_NORMAL[face_name]
                if isinstance(el_rotation, dict):
                    axis = el_rotation.get("axis", "y")
                    angle = float(el_rotation.get("angle", 0))
                    origin = tuple(float(v) for v in el_rotation.get("origin", [8, 8, 8]))
                    rescale = bool(el_rotation.get("rescale", False))
                    corners = [rotate_point(p, axis, angle, origin, rescale) for p in corners]
                    normal = rotate_point(normal, axis, angle, (0, 0, 0), False)
                if x_rot or y_rot:
                    # Vanilla blockstate rotations use the opposite handedness
                    # from the element-space rotations used above.
                    corners = [rotate_block(p, -x_rot, -y_rot) for p in corners]
                    normal = rotate_normal(normal, -x_rot, -y_rot)
                if not el_shade:
                    shade = 1.0
                elif isinstance(shade_override, str) and shade_override in FACE_NORMAL:
                    shade = shade_for(FACE_NORMAL[shade_override])
                else:
                    shade = shade_for(normal)
                face_positions: list[float] = []
                face_uvs: list[float] = []
                for index, point in enumerate(corners):
                    face_positions.extend((point[0] - 8, point[1] + y_offset, point[2] - 8))
                    face_uvs.extend(uv_corners[index])
                faces_out.append(
                    {
                        "texture": texture_path,
                        "positions": face_positions,
                        "uvs": face_uvs,
                        "shade": shade,
                        "normal": normal,
                    }
                )

    faces_out = dedupe_coplanar_faces(faces_out)
    faces_out = offset_coplanar_faces(faces_out)
    if not faces_out or not strict_ok or not used_pack:
        return None

    return {
        "id": block_id,
        "label": SPECIAL_LABELS.get(block_id, block_id.replace("_", " ").title()),
        "transparent": transparent,
        "color": [round(value / color_count) for value in color_sum],
        "faces": faces_out,
    }


def finalize_block(raw: dict, atlas: Atlas) -> dict | None:
    positions: list[float] = []
    uvs: list[float] = []
    shades: list[float] = []
    for face in raw["faces"]:
        for index in range(4):
            uv = atlas.uv(face["texture"], face["uvs"][index * 2], face["uvs"][index * 2 + 1])
            if uv is None:
                return None
            uvs.extend(uv)
        positions.extend(face["positions"])
        shades.append(face["shade"])
    vertices = len(positions) // 3
    if vertices != len(uvs) // 2 or vertices != len(shades) * 4:
        raise RuntimeError(f"{raw['id']}: inconsistent geometry")
    if not all(math.isfinite(value) for value in positions + uvs + shades):
        raise RuntimeError(f"{raw['id']}: non-finite geometry")
    return {
        "id": raw["id"],
        "label": raw["label"],
        "transparent": raw["transparent"],
        "color": raw["color"],
        "positions": [round(value, 3) for value in positions],
        "uvs": [round(value, 5) for value in uvs],
        "shades": [round(value, 3) for value in shades],
    }


def load_asset_index() -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / "assets-26.3.json"
    if cache.is_file():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    try:
        meta = json.loads(urllib.request.urlopen(MC263_META_URL, timeout=60).read())
        index = json.loads(urllib.request.urlopen(meta["assetIndex"]["url"], timeout=120).read())
        cache.write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
        return index
    except Exception as error:  # network / malformed metadata
        print(f"   ! language index unavailable: {error}")
        return None


def load_languages(assets: Assets) -> dict[str, dict]:
    languages: dict[str, dict] = {}
    try:
        languages["en_us"] = json.loads(assets.zip.read("assets/minecraft/lang/en_us.json"))
    except (KeyError, json.JSONDecodeError):
        pass

    LANG_DIR.mkdir(parents=True, exist_ok=True)
    index = None
    for code, _label in LANGUAGES:
        if code == "en_us":
            continue
        path = LANG_DIR / f"{code}.json"
        if not path.is_file():
            if index is None:
                index = load_asset_index()
            entry = (index or {}).get("objects", {}).get(f"minecraft/lang/{code}.json")
            if not entry:
                continue
            url = f"https://resources.download.minecraft.net/{entry['hash'][:2]}/{entry['hash']}"
            try:
                download(url, path)
            except Exception as error:
                print(f"   ! language {code} unavailable: {error}")
                continue
        try:
            languages[code] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            path.unlink(missing_ok=True)
    return languages


def build_pack(pack_id: str, config: dict, args: argparse.Namespace) -> dict:
    root: Path = config["root"]
    jar = CACHE / f"client-{config['version']}.jar"
    if args.refresh_jars or not jar.is_file():
        download(config["url"], jar)
    print(f"== {config['title']} ({config['version']})")
    assets = Assets(root, jar)
    try:
        language_data = load_languages(assets)
        names = {
            name[len("assets/minecraft/blockstates/"):-len(".json")]
            for name in assets.zip.namelist()
            if name.startswith("assets/minecraft/blockstates/") and name.endswith(".json")
        }
        pack_blockstates = root / "assets" / "minecraft" / "blockstates"
        if pack_blockstates.is_dir():
            names.update(path.stem for path in pack_blockstates.glob("*.json"))
        blockstate_names = sorted(names)
        atlas = Atlas()
        texture_cache: dict[str, TextureInfo | None] = {}
        raw_blocks = []
        skipped_black = skipped_no_geometry = 0
        for block_id in blockstate_names:
            if block_id in BLACKLIST:
                skipped_black += 1
                continue
            blockstate = assets.json(f"blockstates/{block_id}.json")
            if not isinstance(blockstate, dict):
                continue
            block = build_block(assets, block_id, blockstate, atlas, args.pack_textures, texture_cache)
            if block is None:
                skipped_no_geometry += 1
                continue
            raw_blocks.append(block)
        atlas.build()
        if atlas.image is None:
            raise RuntimeError("atlas is empty")
        blocks = []
        for raw in raw_blocks:
            block = finalize_block(raw, atlas)
            if block is not None:
                blocks.append(block)
        for block in blocks:
            translation_keys = [
                f"block.minecraft.{block['id']}",
                f"entity.minecraft.{block['id']}",
                f"item.minecraft.{block['id']}",
            ]
            translated: dict[str, str] = {}
            for code, language in language_data.items():
                value = next((language[key] for key in translation_keys if key in language), None)
                if isinstance(value, str) and value.strip():
                    translated[code] = value.strip()
            if translated:
                block["names"] = translated
                if "en_us" in translated:
                    block["label"] = translated["en_us"]
        blocks.sort(key=lambda block: block["label"])
        available_languages = [
            {"code": code, "label": label}
            for code, label in LANGUAGES
            if code in language_data
        ]
        buf = io.BytesIO()
        atlas.image.save(buf, format="PNG", optimize=True)
        atlas_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        data = {
            "id": pack_id,
            "title": config["title"],
            "subtitle": config["subtitle"],
            "accent": config["accent"],
            "atlas": "data:image/png;base64," + atlas_b64,
            "atlasSize": [atlas.image.width, atlas.image.height],
            "languages": available_languages,
            "blocks": blocks,
        }
        DATA.mkdir(parents=True, exist_ok=True)
        out = DATA / f"{pack_id}.js"
        payload = "window.BLOCK_PACKS = window.BLOCK_PACKS || {};\nwindow.BLOCK_PACKS[" + json.dumps(pack_id) + "] = " + json.dumps(
            data, ensure_ascii=False, separators=(",", ":")
        ) + ";\n"
        out.write_text(payload, encoding="utf-8")
        print(
            f"   {len(blocks)} blocks  ·  {len(atlas.images)} textures  ·  "
            f"atlas {atlas.image.width}×{atlas.image.height}  ·  "
            f"{len(available_languages)} languages  ·  {out.stat().st_size / 1024:.0f} KiB"
        )
        print(f"   skipped: {skipped_black} blacklisted, {skipped_no_geometry} without usable geometry")
        return data
    finally:
        assets.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-jars", action="store_true", help="re-download the vanilla client jars")
    parser.add_argument(
        "--pack",
        choices=["jolicraft", "spooky"],
        action="append",
        help="build only this pack (repeatable)",
    )
    parser.add_argument(
        "--allow-vanilla-textures",
        dest="pack_textures",
        action="store_false",
        help="allow faces to fall back to vanilla textures instead of requiring pack art",
    )
    parser.set_defaults(pack_textures=True)
    args = parser.parse_args()
    ids = args.pack or ["jolicraft", "spooky"]
    for pack_id in ids:
        build_pack(pack_id, PACKS[pack_id], args)


if __name__ == "__main__":
    main()
