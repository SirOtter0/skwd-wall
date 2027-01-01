#!/usr/bin/env python3
"""Draw the port's two transition preview scenes and their exact analysis maps.

Every pixel, silhouette, depth value and contour comes from the geometry below.
No photograph, third-party artwork or model output is an input. Python 3.14's
standard library is the only requirement. Zstandard output can vary with the
library version, so releases pin the committed files by SHA-256.
"""
import argparse
from compression import zstd
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib

WIDTH, HEIGHT = 640, 360
FIELD_RANGE = 32.0  # paper_control::SUBJECT_FIELD_RANGE
DEPTH, RANGE, FIELD, INK, MATTE = 1, 2, 4, 5, 6  # paper_control::MapKind
LUMA = (0.299, 0.587, 0.114)


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


def circle(x, y, cx, cy, radius):
    return math.hypot(x - cx, y - cy) - radius


def polygon(x, y, points):
    """Exact signed distance, negative inside."""
    nearest = math.inf
    inside = False
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        ex, ey, px, py = bx - ax, by - ay, x - ax, y - ay
        share = clamp((px * ex + py * ey) / (ex * ex + ey * ey))
        nearest = min(nearest, math.hypot(px - share * ex, py - share * ey))
        if (ay > y) != (by > y) and x < ax + ex * (y - ay) / ey:
            inside = not inside
    return -nearest if inside else nearest


def ridge(base, waves):
    heights = [base + sum(a * math.sin(x * f + p) for a, f, p in waves) for x in range(WIDTH)]
    slopes = [heights[min(x + 1, WIDTH - 1)] - heights[max(x - 1, 0)] for x in range(WIDTH)]
    # Vertical distance corrected by the local slope is close to the true one.
    scale = [1.0 / math.hypot(1.0, slope / 2) for slope in slopes]
    return lambda x, y: (heights[int(x)] - y) * scale[int(x)]


def balloon(x, y):
    envelope = min(circle(x, y, 232, 128, 74),
                   polygon(x, y, [(166, 161), (298, 161), (247, 222), (217, 222)]))
    ropes = min(polygon(x, y, [(218, 221), (220.4, 221), (224.4, 243), (222, 243)]),
                polygon(x, y, [(243.6, 221), (246, 221), (242, 243), (239.6, 243)]))
    return min(envelope, ropes, polygon(x, y, [(219, 241), (245, 241), (242, 261), (222, 261)]))


def balloon_colour(x, y):
    if y > 222:
        return (0.42, 0.27, 0.18)
    turn = (x - 232) / max(74 * math.sqrt(max(0.02, 1 - ((y - 128) / 100) ** 2)), 1)
    stripe = int((math.asin(clamp(turn, -1, 1)) / math.pi + 0.5) * 7)
    colour = (0.91, 0.36, 0.28) if stripe % 2 == 0 else (0.97, 0.88, 0.71)
    return mix(colour, (0.20, 0.12, 0.25), clamp(0.18 + 0.32 * turn + (y - 128) / 520))


def tree(x, y):
    canopy = min(circle(x, y, *spec) for spec in (
        (418, 128, 56), (368, 160, 44), (468, 158, 47), (394, 186, 38), (444, 188, 38), (418, 160, 50)))
    return min(canopy, polygon(x, y, [(410, 200), (427, 200), (434, 292), (403, 292)]))


def tree_colour(x, y):
    if y > 226.5 or (y > 214 and 408 < x < 429.5):
        return mix((0.45, 0.31, 0.20), (0.27, 0.18, 0.13), clamp((x - 403) / 31))
    light = clamp(0.5 - (x - 418) / 210 - (y - 150) / 190)
    return mix((0.10, 0.36, 0.25), (0.52, 0.74, 0.30), light)


def dusk_sky(_x, y):
    if y < 170:
        return mix((0.13, 0.13, 0.31), (0.62, 0.33, 0.47), y / 170)
    return mix((0.62, 0.33, 0.47), (0.98, 0.72, 0.47), clamp((y - 170) / 90))


def day_sky(_x, y):
    return mix((0.29, 0.58, 0.83), (0.86, 0.94, 0.97), clamp(y / 270))


def flat(colour):
    return lambda _x, _y: colour


def clouds(x, y):
    return min(circle(x, y, *spec) for spec in (
        (120, 88, 24), (150, 78, 31), (184, 90, 22), (545, 62, 18), (568, 55, 24), (594, 65, 17)))


# Layers run from far to near: distance function, colour, depth (0 is near), contour strength.
SCENES = {
    "Void-Dusk": {
        "sky": dusk_sky, "focus": (232, 150), "subject": balloon,
        "layers": [
            (lambda x, y: circle(x, y, 470, 214, 30), flat((1.0, 0.90, 0.66)), 0.98, 0.5),
            (ridge(236, [(18, 0.011, 0.4), (7, 0.037, 1.9)]), flat((0.60, 0.36, 0.50)), 0.82, 0.55),
            (ridge(264, [(20, 0.009, 2.6), (6, 0.041, 0.3)]), flat((0.41, 0.25, 0.43)), 0.64, 0.65),
            (ridge(296, [(17, 0.013, 4.1), (5, 0.052, 2.2)]), flat((0.25, 0.17, 0.34)), 0.45, 0.75),
            (ridge(330, [(12, 0.010, 1.2), (4, 0.047, 5.0)]), flat((0.12, 0.10, 0.22)), 0.26, 0.85),
            (balloon, balloon_colour, 0.05, 1.0),
        ],
    },
    "Void-Meadow": {
        "sky": day_sky, "focus": (418, 160), "subject": tree,
        "layers": [
            (clouds, flat((0.98, 0.99, 1.0)), 0.96, 0.45),
            (ridge(226, [(20, 0.010, 5.1), (6, 0.034, 0.8)]), flat((0.50, 0.68, 0.74)), 0.80, 0.55),
            (ridge(252, [(15, 0.012, 1.0), (5, 0.039, 3.3)]), flat((0.38, 0.62, 0.52)), 0.60, 0.65),
            (ridge(286, [(10, 0.011, 3.9), (3, 0.043, 1.4)]),
             lambda _x, y: mix((0.55, 0.76, 0.36), (0.25, 0.50, 0.24), clamp((y - 272) / 88)), 0.24, 0.8),
            (tree, tree_colour, 0.06, 1.0),
        ],
    },
}


def draw(scene):
    pixels, depth, ink, matte, field = bytearray(), [], bytearray(), bytearray(), []
    for row in range(HEIGHT):
        for column in range(WIDTH):
            x, y = column + 0.5, row + 0.5
            colour, far, line = scene["sky"](x, y), 1.0, 0.0
            for distance, paint, level, contour in scene["layers"]:
                signed = distance(x, y)
                cover = clamp(0.5 - signed)
                if cover > 0:
                    colour = mix(colour, paint(x, y), cover)
                    line *= 1 - cover
                    if cover >= 0.5:
                        far = level
                line = max(line, contour * clamp(1.4 - abs(signed)) * 0.9)
            pixels += bytes(round(clamp(channel) * 255) for channel in colour)
            depth.append(round(far * 65535))
            ink.append(round(line * 255) if line >= 0.1 else 0)
            signed = scene["subject"](x, y)
            matte.append(round(clamp(0.5 - signed) * 255))
            field.append(round(clamp(0.5 - signed / (2 * FIELD_RANGE)) * 65535))
    return pixels, depth, ink, matte, field


def png(pixels):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    stride = WIDTH * 3
    rows, previous = bytearray(), bytes(stride)
    for start in range(0, len(pixels), stride):
        line = pixels[start:start + stride]
        options = (
            (0, bytes(line)),
            (1, bytes((line[i] - (line[i - 3] if i > 2 else 0)) & 255 for i in range(stride))),
            (2, bytes((line[i] - previous[i]) & 255 for i in range(stride))),
        )
        kind, data = min(options, key=lambda item: sum(min(b, 256 - b) for b in item[1]))
        rows += bytes([kind]) + data
        previous = line
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def planar(words):
    """The reader's gradient filter: zigzag residuals split into low and high bytes."""
    low, high = bytearray(), bytearray()
    for index, value in enumerate(words):
        column = index % WIDTH
        up = words[index - WIDTH] if index >= WIDTH else 0
        left = words[index - 1] if column else 0
        corner = words[index - WIDTH - 1] if index >= WIDTH and column else 0
        residual = (value - (left + up - corner)) & 0xFFFF
        zigzag = ((residual << 1) & 0xFFFF) ^ (0xFFFF if residual >> 15 else 0)
        low.append(zigzag & 255)
        high.append(zigzag >> 8)
    return bytes(low + high)


def maps(depth, ink, matte, field):
    spread = struct.pack("<ffIIff", 0.0, 1.0, WIDTH, HEIGHT, 0.0, 1.0)
    size = (WIDTH, HEIGHT)
    sections = [(INK, size, bytes(ink)), (MATTE, size, bytes(matte)), (DEPTH, size, planar(depth)),
                (RANGE, (len(spread), 1), spread), (FIELD, size, planar(field))]
    offset = 12 + 60 * len(sections)
    table, payload = b"SKWM" + struct.pack("<II", 1, len(sections)), b""
    for kind, (width, height), data in sections:
        packed = zstd.compress(data, level=19)
        stage = hashlib.sha256(b"void-preview-1" + data).digest()
        table += struct.pack("<IIIQQ", kind, width, height, offset + len(payload), len(packed)) + stage
        payload += packed
    return table + payload


def light(pixels):
    """Follow skwd-wall-draw: mean of the brightest saturated eighth-percent share."""
    ranked = []
    for index in range(0, len(pixels), 12):
        rgb = [value / 255 for value in pixels[index:index + 3]]
        ranked.append((max(rgb) * (0.35 + max(rgb) - min(rgb)), rgb))
    ranked.sort(key=lambda item: item[0], reverse=True)
    top = [rgb for _, rgb in ranked[:int(len(ranked) * 0.08)]]
    mean = [sum(rgb[channel] for rgb in top) / len(top) for channel in range(3)]
    luma = sum(value * weight for value, weight in zip(mean, LUMA))
    if luma >= 0.6:
        return mean
    lift = (0.6 - luma) / (1 - luma)
    return [value + (1 - value) * lift for value in mean]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory")
    output = parser.parse_args().output
    output.mkdir()
    digests = {}
    for name, scene in SCENES.items():
        pixels, depth, ink, matte, field = draw(scene)
        picture = png(pixels)
        inside = [value for value, cover in zip(depth, matte) if cover > 127]
        manifest = {
            "version": 3,
            # Wall replaces path, size and mtime when it writes the picture to its cache.
            "source": {"path": f"/{name}.png", "size": len(picture), "mtime_ns": 0,
                       "sha256": hashlib.sha256(picture).hexdigest(),
                       "media": {"video": [WIDTH, HEIGHT]}},
            "width": WIDTH, "height": HEIGHT, "maps": "maps.skm",
            "focus": [round(scene["focus"][0] / WIDTH, 6), round(scene["focus"][1] / HEIGHT, 6)],
            "subject_depth": round(sum(inside) / len(inside) / 65535, 6),
            "coverage": round(len(inside) / len(matte), 6),
            "light": [round(value, 6) for value in light(pixels)],
        }
        (output / name).mkdir()
        for relative, data in ((f"{name}.png", picture),
                               (f"{name}/analysis.json", (json.dumps(manifest) + "\n").encode()),
                               (f"{name}/maps.skm", maps(depth, ink, matte, field))):
            (output / relative).write_bytes(data)
            digests[relative] = hashlib.sha256(data).hexdigest()
    (output / "SHA256SUMS").write_text("".join(f"{sha}  {name}\n" for name, sha in sorted(digests.items())))


if __name__ == "__main__":
    main()
