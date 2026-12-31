"""Generate logo.png + SISTMAWY.ico from the brand symbol, stdlib only.

Why this exists: the GitHub repo carries text files only, so the binary
logo.png / SISTMAWY.ico are NOT in a fresh clone -- and PyInstaller
failed looking for them. This script redraws the exact geometry of
brand/symbol.svg (rounded squares + S stroke) with a tiny rasterizer
and writes real PNG/ICO files. No Pillow, no PySide6, no network.

Run automatically by build_exe.bat and by SISTMAWY.spec; can also be
run by hand:  python tools/make_assets.py [--force]
Existing files are kept unless --force is given.
"""
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DARK = (0x17, 0x23, 0x2B)
LIME = (0xC8, 0xD4, 0x63)
WHITE = (0xFF, 0xFF, 0xFF)

# Geometry copied from brand/symbol.svg (viewBox 300x300, group offset
# translate(35 25) already applied).
BG = (0, 0, 300, 300, 64, DARK)
SQUARES = [
    (35, 80, 104, 104, 28, WHITE),
    (161, 25, 104, 104, 28, LIME),
    (161, 190, 104, 104, 28, WHITE),
]
# (points, stroke width, color) -- polylines approximating the SVG paths.
def _cubic(p0, p1, p2, p3, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts

STROKES = [
    ([(122, 132), (161, 132)], 20, WHITE),          # M87 107H126
    ([(213, 129), (213, 190)], 20, WHITE),          # M178 104V165
    (_cubic((87, 132), (87, 197), (213, 127), (213, 242)), 18, DARK),
]
CIRCLE = (213, 70, 10, DARK)


def _in_rounded_rect(x, y, rx, ry, w, h, r):
    cx = min(max(x, rx + r), rx + w - r)
    cy = min(max(y, ry + r), ry + h - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _seg_dist2(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return (px - ax) ** 2 + (py - ay) ** 2
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2


def _bbox(pts, pad):
    xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
    return (min(xs)-pad, min(ys)-pad, max(xs)+pad, max(ys)+pad)

_STROKE_BOXES=[(_bbox(pts,width/2),pts,width,col) for pts,width,col in STROKES]

def _color_at(x, y):
    """Topmost shape color at SVG-space point, or None (transparent)."""
    cx, cy, r, col = CIRCLE
    if abs(x-cx)<=r and abs(y-cy)<=r and (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
        return col
    for (x0,y0,x1,y1), pts, width, col in reversed(_STROKE_BOXES):
        if not (x0<=x<=x1 and y0<=y<=y1):
            continue
        half = width / 2
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if _seg_dist2(x, y, ax, ay, bx, by) <= half * half:
                return col
    for rx, ry, w, h, rad, col in reversed(SQUARES):
        if rx<=x<=rx+w and ry<=y<=ry+h and _in_rounded_rect(x, y, rx, ry, w, h, rad):
            return col
    rx, ry, w, h, rad, col = BG
    if _in_rounded_rect(x, y, rx, ry, w, h, rad):
        return col
    return None


def render_rgba(size, supersample=4):
    """RGBA rows (list of bytes) at size x size, anti-aliased."""
    scale = 300.0 / size
    rows = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            r = g = b = a = 0
            for sy in range(supersample):
                for sx in range(supersample):
                    x = (px + (sx + 0.5) / supersample) * scale
                    y = (py + (sy + 0.5) / supersample) * scale
                    col = _color_at(x, y)
                    if col:
                        r += col[0]; g += col[1]; b += col[2]; a += 255
            n = supersample * supersample
            if a:
                # un-premultiply so edges keep their color
                row += bytes((r * 255 // a, g * 255 // a, b * 255 // a, a // n))
            else:
                row += b"\x00\x00\x00\x00"
        rows.append(bytes(row))
    return rows


_MASTER = {}

def _downscale(rows, src, dst):
    if src == dst:
        return rows
    out = []
    for py in range(dst):
        y0, y1 = py * src // dst, max(py * src // dst + 1, (py + 1) * src // dst)
        row = bytearray()
        for px in range(dst):
            x0, x1 = px * src // dst, max(px * src // dst + 1, (px + 1) * src // dst)
            r = g = b = a = 0
            for yy in range(y0, y1):
                base = rows[yy]
                for xx in range(x0, x1):
                    i = xx * 4
                    alpha = base[i + 3]
                    r += base[i] * alpha; g += base[i + 1] * alpha
                    b += base[i + 2] * alpha; a += alpha
            n = (x1 - x0) * (y1 - y0)
            if a:
                row += bytes((r // a, g // a, b // a, a // n))
            else:
                row += b"\x00\x00\x00\x00"
        out.append(bytes(row))
    return out

def png_bytes(size):
    if size <= 256:
        if 256 not in _MASTER:
            _MASTER[256] = render_rgba(256, supersample=3)
        rows = _downscale(_MASTER[256], 256, size)
    else:
        rows = render_rgba(size, supersample=2)
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico_bytes(sizes=(16, 24, 32, 48, 64, 128, 256)):
    """Vista-style ICO with PNG-compressed entries (Windows Vista+)."""
    images = [png_bytes(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries = b""
    for size, img in zip(sizes, images):
        entries += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
            len(img), offset)
        offset += len(img)
    return header + entries + b"".join(images)


def ensure_assets(root=ROOT, force=False):
    """Create any missing logo.png / assets/logo.png / SISTMAWY.ico.

    Returns list of paths written. Safe to call on every build.
    """
    targets = {
        os.path.join(root, "logo.png"): lambda: png_bytes(256),
        os.path.join(root, "assets", "logo.png"): lambda: png_bytes(256),
        os.path.join(root, "SISTMAWY.ico"): ico_bytes,
    }
    written = []
    for path, make in targets.items():
        if force or not os.path.isfile(path) or os.path.getsize(path) == 0:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(make())
            written.append(path)
    return written


if __name__ == "__main__":
    done = ensure_assets(force="--force" in sys.argv)
    print("Generated: " + ", ".join(done) if done else "Assets already present.")
