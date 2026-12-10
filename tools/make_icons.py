#!/usr/bin/env python3
"""Erzeugt Logo und Icons von NAS Owl aus einer einzigen Formbeschreibung, nur mit der Standardbibliothek.

Motiv: eine Eule als NAS. Die Augen sind Festplatten mit einer gruenen Status-LED,
der Bauch zeigt zwei Laufwerksschlitze. Keine fremden Logos.
Ausgabe:
  custom_components/nas_owl/brand/icon.png, icon@2x.png            256 / 512 (Home Assistant, helles Design)
  custom_components/nas_owl/brand/dark_icon.png, dark_icon@2x.png  256 / 512 (Home Assistant, dunkles Design)
  nas-app/nas_owl/web/nas_owl.png                                    128 (WD-Dashboard)
  docs/images/logo.svg, docs/images/logo-dark.svg                    Vektor (README, hell / dunkel)
Aufruf: python3 tools/make_icons.py   (aus dem Projektordner)
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Formen im Raster 0..100: (Art, Parameter, Farbrolle). Reihenfolge = Zeichenreihenfolge.
SHAPES: list[tuple[str, tuple, str]] = [
    ("poly", ((11, 5), (38, 21), (14, 37)), "body"),  # Federohren
    ("poly", ((89, 5), (62, 21), (86, 37)), "body"),
    ("rrect", (12, 16, 76, 80, 16), "body"),  # Koerper = Gehaeuse
    ("circle", (34, 44, 18.5), "disc"),  # Gesichtsschleier
    ("circle", (66, 44, 18.5), "disc"),
    ("circle", (34, 44, 14), "eye"),  # Augen = Platten
    ("circle", (66, 44, 14), "eye"),
    ("ring", (34, 44, 10.2, 1.3), "track"),
    ("ring", (66, 44, 10.2, 1.3), "track"),
    ("circle", (34, 44, 6.5), "pupil"),
    ("circle", (66, 44, 6.5), "pupil"),
    ("circle", (36.5, 41.5, 2.4), "led"),  # Status-LED
    ("circle", (68.5, 41.5, 2.4), "led"),
    ("poly", ((45, 56), (55, 56), (50, 65)), "beak"),
    ("rrect", (30, 75, 40, 3.6, 1.8), "slot"),  # Laufwerksschlitze
    ("rrect", (30, 84, 40, 3.6, 1.8), "slot"),
]

PALETTES: dict[str, dict[str, str]] = {
    "light": {"body": "#1E3A5F", "disc": "#2B5283", "eye": "#E3EEF8", "track": "#C3D4E6", "pupil": "#1E3A5F",
              "led": "#2EA043", "beak": "#F2A33A", "slot": "#5B7FA8"},
    "dark": {"body": "#4A78AC", "disc": "#5F8DC0", "eye": "#E3EEF8", "track": "#C3D4E6", "pupil": "#1E3A5F",
             "led": "#2EA043", "beak": "#F2A33A", "slot": "#A9C3DF"},
}


def _rgb(hexcolor: str) -> tuple[int, int, int]:
    return int(hexcolor[1:3], 16), int(hexcolor[3:5], 16), int(hexcolor[5:7], 16)


# ---------- Abstandsfunktionen (negativ = innen), Einheiten des 0..100-Rasters ----------

def _sdf(kind: str, p: tuple, x: float, y: float) -> float:
    if kind == "circle":
        cx, cy, r = p
        return math.hypot(x - cx, y - cy) - r
    if kind == "ring":
        cx, cy, r, w = p
        return abs(math.hypot(x - cx, y - cy) - r) - w / 2
    if kind == "rrect":
        rx, ry, w, h, r = p
        qx = abs(x - (rx + w / 2)) - (w / 2 - r)
        qy = abs(y - (ry + h / 2)) - (h / 2 - r)
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
    # Polygon (Inigo Quilez): Abstand zur naechsten Kante, Vorzeichen per Kreuzungszahl
    pts = p
    d = (x - pts[0][0]) ** 2 + (y - pts[0][1]) ** 2
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        (xi, yi), (xj, yj) = pts[i], pts[j]
        ex, ey = xj - xi, yj - yi
        wx, wy = x - xi, y - yi
        t = max(0.0, min(1.0, (wx * ex + wy * ey) / (ex * ex + ey * ey)))
        d = min(d, (wx - ex * t) ** 2 + (wy - ey * t) ** 2)
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return -math.sqrt(d) if inside else math.sqrt(d)


def _bbox(kind: str, p: tuple) -> tuple[float, float, float, float]:
    if kind == "circle":
        cx, cy, r = p
        return cx - r, cy - r, cx + r, cy + r
    if kind == "ring":
        cx, cy, r, w = p
        return cx - r - w, cy - r - w, cx + r + w, cy + r + w
    if kind == "rrect":
        rx, ry, w, h, _ = p
        return rx, ry, rx + w, ry + h
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def render_png(size: int, palette: dict[str, str]) -> bytes:
    unit = size / 100.0  # Pixel pro Rastereinheit
    shapes = [(k, p, _rgb(palette[role]), _bbox(k, p)) for k, p, role in SHAPES]
    rows = []
    for py in range(size):
        row = bytearray([0])  # PNG-Filter "None"
        y = (py + 0.5) / unit
        for px in range(size):
            x = (px + 0.5) / unit
            r = g = b = a = 0.0
            for kind, p, color, (x0, y0, x1, y1) in shapes:
                m = 1.0 / unit
                if x < x0 - m or x > x1 + m or y < y0 - m or y > y1 + m:
                    continue
                cov = min(1.0, max(0.0, 0.5 - _sdf(kind, p, x, y) * unit))  # 1 Pixel weiche Kante
                if cov <= 0.0:
                    continue
                oa = cov + a * (1.0 - cov)
                r = (color[0] * cov + r * a * (1.0 - cov)) / oa
                g = (color[1] * cov + g * a * (1.0 - cov)) / oa
                b = (color[2] * cov + b * a * (1.0 - cov)) / oa
                a = oa
            row.extend((round(r), round(g), round(b), round(a * 255)))
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


def render_svg(palette: dict[str, str]) -> str:
    def num(v: float) -> str:
        return f"{v:g}"

    head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="256" height="256" role="img" aria-label="NAS Owl">'
    out = [head]
    for kind, p, role in SHAPES:
        c = palette[role]
        if kind == "circle":
            out.append(f'  <circle cx="{num(p[0])}" cy="{num(p[1])}" r="{num(p[2])}" fill="{c}"/>')
        elif kind == "ring":
            out.append(f'  <circle cx="{num(p[0])}" cy="{num(p[1])}" r="{num(p[2])}" fill="none" stroke="{c}" '
                       f'stroke-width="{num(p[3])}"/>')
        elif kind == "rrect":
            out.append(f'  <rect x="{num(p[0])}" y="{num(p[1])}" width="{num(p[2])}" height="{num(p[3])}" '
                       f'rx="{num(p[4])}" fill="{c}"/>')
        else:
            d = "M" + " L".join(f"{num(px)} {num(py)}" for px, py in p) + " Z"
            out.append(f'  <path d="{d}" fill="{c}"/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    pngs = {
        "custom_components/nas_owl/brand/icon.png": (256, "light"),
        "custom_components/nas_owl/brand/icon@2x.png": (512, "light"),
        "custom_components/nas_owl/brand/dark_icon.png": (256, "dark"),
        "custom_components/nas_owl/brand/dark_icon@2x.png": (512, "dark"),
        "nas-app/nas_owl/web/nas_owl.png": (128, "light"),
    }
    for rel, (size, palette) in pngs.items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render_png(size, PALETTES[palette]))
        print(f"{rel}: {size}x{size}, {path.stat().st_size} Byte")
    for rel, palette in (("docs/images/logo.svg", "light"), ("docs/images/logo-dark.svg", "dark")):
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_svg(PALETTES[palette]), encoding="utf-8")
        print(f"{rel}: {path.stat().st_size} Byte")


if __name__ == "__main__":
    main()
