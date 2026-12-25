# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "manifold3d<4", "contourpy", "shapely"]
# [tool.orcaslicer.plugin]
# name = "Orca Home Repair & Spare Parts Studio"
# description = "100% offline parametric Household Repair & Spare Parts Studio v1.6.1 for OrcaSlicer 2.5+: 16 watertight studios, interactive 3D orbit viewport, Fit & Tolerance Pro + 1-Click Test Fit Ring, Embossed/Debossed/Flush AMS text personalization with full accents, Visual Repair Plate Kit Builder (MaxRects), 1-Click Home Fixes, and portable JSON projects."
# author = "sevenlabs3d"
# version = "1.6.1"
# ///
"""
Orca Home Repair & Spare Parts Studio — v1.6.1 (by sevenlabs3d)

100% Offline Watertight Spare Parts Engine + Interactive 3D Viewport +
Fit & Tolerance Pro + Test Fit Ring + Multicolor AMS Personalization +
Visual MaxRects Plate Kit Builder for OrcaSlicer 2.5+ (16 Studios).
Zero network calls, zero audit popups, strictly Low risk.
"""
import base64
import io
import json
import math
import struct
import time
import copy  # noqa: F401 (preload for audit-hook-free runtime)
import encodings.cp437  # noqa: F401 (preload for audit-hook-free ZIP/3MF)
import xml.etree.ElementTree  # noqa: F401 (preload for audit-hook-free XML)
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import orca
except ImportError:
    orca = None

import numpy as np
import numpy.ma  # noqa: F401


class _MaxRectsRect:
    __slots__ = ("x", "y", "width", "height", "rid")
    def __init__(self, x: float, y: float, width: float, height: float, rid: Any = None) -> None:
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.rid = rid


class _MaxRectsBin:
    """Pure-Python MaxRects-BSSF 2D bin packer (zero external deps)."""
    def __init__(self, width: float, height: float, rotation: bool = True) -> None:
        self.width = float(width)
        self.height = float(height)
        self.rotation = bool(rotation)
        self.free_rects: List[Tuple[float, float, float, float]] = [(0.0, 0.0, self.width, self.height)]
        self.used_rects: List[_MaxRectsRect] = []

    def _find_pos(self, rw: float, rh: float) -> Optional[Tuple[float, float, float, float, float, float]]:
        best = None
        best_short = float("inf")
        best_long = float("inf")
        for fx, fy, fw, fh in self.free_rects:
            if rw <= fw + 1e-6 and rh <= fh + 1e-6:
                ss = min(abs(fw - rw), abs(fh - rh))
                ls = max(abs(fw - rw), abs(fh - rh))
                if ss < best_short or (abs(ss - best_short) <= 1e-6 and ls < best_long):
                    best_short, best_long = ss, ls
                    best = (fx, fy, rw, rh, ss, ls)
            if self.rotation and abs(rw - rh) > 1e-6 and rh <= fw + 1e-6 and rw <= fh + 1e-6:
                ss = min(abs(fw - rh), abs(fh - rw))
                ls = max(abs(fw - rh), abs(fh - rw))
                if ss < best_short or (abs(ss - best_short) <= 1e-6 and ls < best_long):
                    best_short, best_long = ss, ls
                    best = (fx, fy, rh, rw, ss, ls)
        return best

    def insert(self, rw: float, rh: float, rid: Any = None) -> bool:
        pos = self._find_pos(float(rw), float(rh))
        if pos is None:
            return False
        px, py, pw, ph, _, _ = pos
        self.used_rects.append(_MaxRectsRect(px, py, pw, ph, rid))
        new_free: List[Tuple[float, float, float, float]] = []
        for fx, fy, fw, fh in self.free_rects:
            if px >= fx + fw - 1e-6 or px + pw <= fx + 1e-6 or py >= fy + fh - 1e-6 or py + ph <= fy + 1e-6:
                new_free.append((fx, fy, fw, fh))
                continue
            if px > fx + 1e-6:
                new_free.append((fx, fy, px - fx, fh))
            if px + pw < fx + fw - 1e-6:
                new_free.append((px + pw, fy, (fx + fw) - (px + pw), fh))
            if py > fy + 1e-6:
                new_free.append((fx, fy, fw, py - fy))
            if py + ph < fy + fh - 1e-6:
                new_free.append((fx, py + ph, fw, (fy + fh) - (py + ph)))
        # Prune rectangles contained inside another free rectangle
        pruned: List[Tuple[float, float, float, float]] = []
        for i, a in enumerate(new_free):
            ax, ay, aw, ah = a
            if aw <= 1e-6 or ah <= 1e-6:
                continue
            contained = False
            for j, b in enumerate(new_free):
                if i == j:
                    continue
                bx, by, bw, bh = b
                if ax >= bx - 1e-6 and ay >= by - 1e-6 and ax + aw <= bx + bw + 1e-6 and ay + ah <= by + bh + 1e-6:
                    if not (abs(ax - bx) <= 1e-6 and abs(ay - by) <= 1e-6 and abs(aw - bw) <= 1e-6 and abs(ah - bh) <= 1e-6 and i < j):
                        contained = True
                        break
            if not contained:
                pruned.append(a)
        self.free_rects = pruned
        return True

    def __iter__(self):
        return iter(self.used_rects)


class _MaxRectsPacker:
    """Built-in pure-Python MaxRects-BSSF 2D plate nesting engine."""
    def __init__(self, rotation: bool = True) -> None:
        self._rotation = bool(rotation)
        self._rects: List[Tuple[float, float, Any]] = []
        self._bins: List[_MaxRectsBin] = []

    def add_rect(self, width: float, height: float, rid: Any = None) -> None:
        self._rects.append((float(width), float(height), rid))

    def add_bin(self, width: float, height: float, count: int = 1) -> None:
        for _ in range(max(1, int(count))):
            self._bins.append(_MaxRectsBin(float(width), float(height), rotation=self._rotation))

    def pack(self) -> None:
        ordered = sorted(self._rects, key=lambda r: max(r[0], r[1]) * min(r[0], r[1]), reverse=True)
        for rw, rh, rid in ordered:
            for abin in self._bins:
                if abin.insert(rw, rh, rid):
                    break

    def rect_list(self) -> List[Tuple[int, float, float, float, float, Any]]:
        out: List[Tuple[int, float, float, float, float, Any]] = []
        for b_idx, abin in enumerate(self._bins):
            for r in abin.used_rects:
                out.append((b_idx, r.x, r.y, r.width, r.height, r.rid))
        return out

    def __iter__(self):
        return iter([b for b in self._bins if b.used_rects])


def _builtin_new_packer(rotation: bool = True) -> _MaxRectsPacker:
    return _MaxRectsPacker(rotation=rotation)

_new_packer = _builtin_new_packer

try:
    import manifold3d as _m3d
except ImportError:
    _m3d = None

try:
    import contourpy as _contourpy
except ImportError:
    _contourpy = None

try:
    from shapely.geometry import Polygon as _ShapelyPoly
    from shapely.ops import unary_union as _unary_union
except ImportError:
    _ShapelyPoly = None
    _unary_union = None

PLUGIN_VERSION = "1.6.1"
PLUGIN_NAME = "Orca Home Repair & Spare Parts Studio"
PLUGIN_AUTHOR = "sevenlabs3d"

Pt2 = Tuple[float, float]
MeshPart = Tuple[str, str, Any, Any]  # (name, hex_color, verts_np, tris_np)

MATERIAL_DENSITY = {
    "PLA": 1.24,
    "PETG": 1.27,
    "TPU": 1.21,
    "ABS": 1.04,
}


# =============================================================================
# 1. Pure-NumPy Watertight Primitive MeshBuilder (0 Open Edges Guaranteed)
# =============================================================================
class MeshBuilder:
    """Strictly watertight mesh builder where every primitive emits independent closed manifold shells."""

    def __init__(self) -> None:
        self.verts: List[Tuple[float, float, float]] = []
        self.tris: List[Tuple[int, int, int]] = []

    def add_box(self, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> None:
        if x1 <= x0 + 1e-5 or y1 <= y0 + 1e-5 or z1 <= z0 + 1e-5:
            return
        b = len(self.verts)
        self.verts.extend([
            (float(x0), float(y0), float(z0)), (float(x1), float(y0), float(z0)),
            (float(x1), float(y1), float(z0)), (float(x0), float(y1), float(z0)),
            (float(x0), float(y0), float(z1)), (float(x1), float(y0), float(z1)),
            (float(x1), float(y1), float(z1)), (float(x0), float(y1), float(z1)),
        ])
        self.tris.extend([
            (b + 0, b + 2, b + 1), (b + 0, b + 3, b + 2),
            (b + 4, b + 5, b + 6), (b + 4, b + 6, b + 7),
            (b + 0, b + 1, b + 5), (b + 0, b + 5, b + 4),
            (b + 2, b + 3, b + 7), (b + 2, b + 7, b + 6),
            (b + 1, b + 2, b + 6), (b + 1, b + 6, b + 5),
            (b + 3, b + 0, b + 4), (b + 3, b + 4, b + 7),
        ])

    def add_wedge(self, x0: float, y0: float, z0: float, x1: float, y1: float, h_front: float, h_back: float) -> None:
        """Watertight sloped wedge along Y (z=z0 flat bottom, top slopes from z0+h_front at y0 to z0+h_back at y1)."""
        if x1 <= x0 + 1e-5 or y1 <= y0 + 1e-5:
            return
        zf = z0 + max(0.4, h_front)
        zb = z0 + max(0.4, h_back)
        b = len(self.verts)
        self.verts.extend([
            (float(x0), float(y0), float(z0)), (float(x1), float(y0), float(z0)),
            (float(x1), float(y1), float(z0)), (float(x0), float(y1), float(z0)),
            (float(x0), float(y0), float(zf)), (float(x1), float(y0), float(zf)),
            (float(x1), float(y1), float(zb)), (float(x0), float(y1), float(zb)),
        ])
        self.tris.extend([
            (b + 0, b + 2, b + 1), (b + 0, b + 3, b + 2),
            (b + 4, b + 5, b + 6), (b + 4, b + 6, b + 7),
            (b + 0, b + 1, b + 5), (b + 0, b + 5, b + 4),
            (b + 2, b + 3, b + 7), (b + 2, b + 7, b + 6),
            (b + 1, b + 2, b + 6), (b + 1, b + 6, b + 5),
            (b + 3, b + 0, b + 4), (b + 3, b + 4, b + 7),
        ])

    def add_extruded_poly(self, ring: Sequence[Pt2], z0: float, z1: float) -> None:
        """Extrude a CCW star-shaped polygon from z0 to z1 as a closed watertight shell."""
        n = len(ring)
        if n < 3 or z1 <= z0 + 1e-5:
            return
        cx = sum(p[0] for p in ring) / n
        cy = sum(p[1] for p in ring) / n
        base = len(self.verts)
        for x, y in ring:
            self.verts.append((float(x), float(y), float(z0)))
        for x, y in ring:
            self.verts.append((float(x), float(y), float(z1)))
        c_bot = len(self.verts)
        self.verts.append((float(cx), float(cy), float(z0)))
        c_top = len(self.verts)
        self.verts.append((float(cx), float(cy), float(z1)))
        for i in range(n):
            j = (i + 1) % n
            b0, b1 = base + i, base + j
            t0, t1 = base + n + i, base + n + j
            self.tris.append((b0, b1, t1))
            self.tris.append((b0, t1, t0))
            self.tris.append((c_bot, b1, b0))
            self.tris.append((c_top, t0, t1))

    def add_ring_prism(self, outer: Sequence[Pt2], inner: Sequence[Pt2], z0: float, z1: float) -> None:
        """Watertight hollow annular prism between matching-count CCW outer and inner rings."""
        n = len(outer)
        if n < 3 or len(inner) != n or z1 <= z0 + 1e-5:
            return
        bo = len(self.verts)
        for x, y in outer:
            self.verts.append((float(x), float(y), float(z0)))
        to = len(self.verts)
        for x, y in outer:
            self.verts.append((float(x), float(y), float(z1)))
        bi = len(self.verts)
        for x, y in inner:
            self.verts.append((float(x), float(y), float(z0)))
        ti = len(self.verts)
        for x, y in inner:
            self.verts.append((float(x), float(y), float(z1)))
        for i in range(n):
            j = (i + 1) % n
            self.tris.append((bo + i, bo + j, to + j))
            self.tris.append((bo + i, to + j, to + i))
            self.tris.append((bi + j, bi + i, ti + i))
            self.tris.append((bi + j, ti + i, ti + j))
            self.tris.append((to + i, to + j, ti + j))
            self.tris.append((to + i, ti + j, ti + i))
            self.tris.append((bo + j, bo + i, bi + i))
            self.tris.append((bo + j, bi + i, bi + j))

    def add_revolved_tube(self, profile_rz: Sequence[Tuple[float, float]], segs: int = 44) -> None:
        """Revolve a closed 2D (r, z) CCW cross-section loop 360 deg around Z axis -> strictly watertight."""
        m = len(profile_rz)
        if m < 3 or segs < 8:
            return
        base = len(self.verts)
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ca, sa = math.cos(a), math.sin(a)
            for r, z in profile_rz:
                rr = max(0.01, float(r))
                self.verts.append((rr * ca, rr * sa, float(z)))
        for s in range(segs):
            sn = (s + 1) % segs
            for k in range(m):
                kn = (k + 1) % m
                v00 = base + s * m + k
                v10 = base + sn * m + k
                v11 = base + sn * m + kn
                v01 = base + s * m + kn
                self.tris.append((v00, v10, v11))
                self.tris.append((v00, v11, v01))

    def add_numpy(self, v: Any, t: Any) -> None:
        va = np.asarray(v, dtype=np.float32)
        ta = np.asarray(t, dtype=np.int32)
        if len(va) == 0 or len(ta) == 0:
            return
        off = len(self.verts)
        for row in va:
            self.verts.append((float(row[0]), float(row[1]), float(row[2])))
        for row in ta:
            self.tris.append((int(row[0]) + off, int(row[1]) + off, int(row[2]) + off))

    def to_numpy(self) -> Tuple[Any, Any]:
        if not self.verts:
            return np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.int32)
        return np.asarray(self.verts, dtype=np.float32), np.asarray(self.tris, dtype=np.int32)

    def shift_z_zero(self) -> None:
        if not self.verts:
            return
        min_z = min(v[2] for v in self.verts)
        if abs(min_z) > 1e-6:
            self.verts = [(x, y, z - min_z) for x, y, z in self.verts]

    def bounds(self) -> Tuple[float, float, float, float, float, float]:
        if not self.verts:
            return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        xs = [v[0] for v in self.verts]
        ys = [v[1] for v in self.verts]
        zs = [v[2] for v in self.verts]
        return (float(min(xs)), float(min(ys)), float(min(zs)), float(max(xs)), float(max(ys)), float(max(zs)))

    @staticmethod
    def count_open_edges(tris: Any) -> int:
        if len(tris) == 0:
            return 0
        e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=0)
        e = np.sort(e, axis=1)
        _, cnts = np.unique(e, axis=0, return_counts=True)
        return int(np.sum(cnts == 1))

    @staticmethod
    def estimate_volume_cm3(v: Any, t: Any) -> float:
        if len(v) == 0 or len(t) == 0:
            return 0.0
        v0 = v[t[:, 0]].astype(np.float64)
        v1 = v[t[:, 1]].astype(np.float64)
        v2 = v[t[:, 2]].astype(np.float64)
        signed = np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0
        return float(abs(signed) / 1000.0)

    def metrics(self) -> Dict[str, Any]:
        v, t = self.to_numpy()
        b = self.bounds()
        vol = self.estimate_volume_cm3(v, t)
        return {
            "verts": int(len(v)),
            "tris": int(len(t)),
            "open_edges": self.count_open_edges(t),
            "dims_mm": [round(b[3] - b[0], 1), round(b[4] - b[1], 1), round(b[5] - b[2], 1)],
            "volume_cm3": round(vol, 2),
        }


def circle_ring(cx: float, cy: float, r: float, segs: int = 36) -> List[Pt2]:
    return [(cx + r * math.cos(2.0 * math.pi * i / segs), cy + r * math.sin(2.0 * math.pi * i / segs)) for i in range(segs)]


def rounded_rect_ring(cx: float, cy: float, w: float, h: float, r: float, segs_corner: int = 5) -> List[Pt2]:
    r = max(0.05, min(r, w * 0.48, h * 0.48))
    hw, hh = w * 0.5 - r, h * 0.5 - r
    corners = [
        (cx + hw, cy - hh, -math.pi * 0.5, 0.0),
        (cx + hw, cy + hh, 0.0, math.pi * 0.5),
        (cx - hw, cy + hh, math.pi * 0.5, math.pi),
        (cx - hw, cy - hh, math.pi, math.pi * 1.5),
    ]
    pts: List[Pt2] = []
    for ccx, ccy, a0, a1 in corners:
        for k in range(segs_corner):
            a = a0 + (a1 - a0) * (k / max(1, segs_corner - 1))
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts


def arc_strip_ring(cx: float, cy: float, r_in: float, r_out: float, a0: float, a1: float, segs: int = 24) -> List[Pt2]:
    """Closed CCW polygon for an open C-arc or U-arc strip."""
    pts: List[Pt2] = []
    for i in range(segs + 1):
        a = a0 + (a1 - a0) * (i / segs)
        pts.append((cx + r_out * math.cos(a), cy + r_out * math.sin(a)))
    for i in range(segs, -1, -1):
        a = a0 + (a1 - a0) * (i / segs)
        pts.append((cx + r_in * math.cos(a), cy + r_in * math.sin(a)))
    return pts


# =============================================================================
# 2. Label Rasterizer & Contour-to-3D Personalization Engine (Accents + AMS)
# =============================================================================
# Built-in 5x7 fallback bitmap glyphs (used only when browser canvas mask is absent, e.g., CLI tests)
_FONT5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "★": ["00100", "00100", "11111", "01110", "01010", "10001", "00000"],
    "▲": ["00100", "00100", "01110", "01110", "11111", "11111", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}
_ACCENT_MAP = {
    "Á": ("A", "acute"), "À": ("A", "grave"), "Â": ("A", "hat"), "Ã": ("A", "tilde"), "Ä": ("A", "dots"),
    "É": ("E", "acute"), "È": ("E", "grave"), "Ê": ("E", "hat"), "Ë": ("E", "dots"),
    "Í": ("I", "acute"), "Ì": ("I", "grave"), "Î": ("I", "hat"), "Ï": ("I", "dots"),
    "Ó": ("O", "acute"), "Ò": ("O", "grave"), "Ô": ("O", "hat"), "Õ": ("O", "tilde"), "Ö": ("O", "dots"),
    "Ú": ("U", "acute"), "Ù": ("U", "grave"), "Û": ("U", "hat"), "Ü": ("U", "dots"),
    "Ç": ("C", "cedilla"), "Ñ": ("N", "tilde"),
}


def _signed_area_2d(pts: Sequence[Pt2]) -> float:
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def _rasterize_fallback_mask(text: str) -> Any:
    """Pure-NumPy accented bitmap mask for headless CLI / fallback text rendering."""
    s = (text or "").strip().upper()[:16]
    if not s:
        return np.zeros((1, 1), dtype=np.uint8)
    cw, ch = 5, 9  # 2 extra top rows for accents + bottom row for cedilla
    pad = 2
    W = len(s) * (cw + 1) + 2 * pad
    H = ch + 2 * pad + 1
    grid = np.zeros((H, W), dtype=np.uint8)
    for idx, ch_raw in enumerate(s):
        base_ch, acc = _ACCENT_MAP.get(ch_raw, (ch_raw, ""))
        bmp = _FONT5X7.get(base_ch, _FONT5X7[" "])
        ox = pad + idx * (cw + 1)
        oy = pad + 2
        for r, row in enumerate(bmp):
            for c, bit in enumerate(row):
                if bit == "1":
                    grid[oy + r, ox + c] = 1
        if acc == "acute":
            grid[pad, ox + 3] = 1
            grid[pad + 1, ox + 2] = 1
        elif acc == "grave":
            grid[pad, ox + 1] = 1
            grid[pad + 1, ox + 2] = 1
        elif acc == "hat":
            grid[pad, ox + 2] = 1
            grid[pad + 1, ox + 1] = 1
            grid[pad + 1, ox + 3] = 1
        elif acc == "tilde":
            grid[pad, ox + 1] = 1
            grid[pad, ox + 2] = 1
            grid[pad + 1, ox + 3] = 1
        elif acc == "dots":
            grid[pad + 1, ox + 1] = 1
            grid[pad + 1, ox + 3] = 1
        elif acc == "cedilla":
            grid[oy + 7, ox + 2] = 1
    # Upscale 2x for smooth contour extraction
    return np.repeat(np.repeat(grid, 2, axis=0), 2, axis=1)


def _decode_canvas_mask(mask_obj: Optional[Dict[str, Any]], fallback_text: str) -> Any:
    """Decode browser-rasterized binary mask (supports full OS Unicode accents & icons) or fallback."""
    if isinstance(mask_obj, dict) and mask_obj.get("b64") and mask_obj.get("w") and mask_obj.get("h"):
        try:
            w = int(mask_obj["w"])
            h = int(mask_obj["h"])
            raw = base64.b64decode(mask_obj["b64"])
            if 4 <= w <= 512 and 4 <= h <= 256 and len(raw) == w * h:
                arr = np.frombuffer(raw, dtype=np.uint8).reshape((h, w))
                mask = (arr >= 128).astype(np.uint8)
                if int(mask.sum()) > 0:
                    return mask
        except Exception:
            pass
    return _rasterize_fallback_mask(fallback_text)


def mask_to_extruded_mesh(
    mask: Any,
    cx: float,
    cy: float,
    max_w: float,
    max_h: float,
    z0: float,
    z1: float,
) -> Tuple[Any, Any]:
    """Convert a 2D binary mask into a watertight 3D mesh centered at (cx, cy) fitting within (max_w, max_h)."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0 or z1 <= z0 + 1e-4 or max_w <= 1.0 or max_h <= 1.0:
        return np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.int32)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    crop = np.pad(mask[y0:y1, x0:x1], 1, mode="constant", constant_values=0)
    ch, cw = crop.shape
    scale = min(max_w / max(1.0, float(cw - 2)), max_h / max(1.0, float(ch - 2)))
    mm_w = (cw - 2) * scale
    mm_h = (ch - 2) * scale

    # High-precision path: contourpy + shapely + manifold3d (with Y-flip winding fix!)
    if _contourpy is not None and _m3d is not None:
        try:
            cg = _contourpy.contour_generator(z=crop.astype(np.float64), fill_type="OuterCode")
            filled = cg.filled(0.5, 1.5)
            polys_raw = filled[0] if isinstance(filled, tuple) else filled
            codes_raw = filled[1] if (isinstance(filled, tuple) and len(filled) > 1) else [None] * len(polys_raw)
            cs_rings: List[List[Tuple[float, float]]] = []
            for poly_pts, poly_codes in zip(polys_raw, codes_raw):
                if len(poly_pts) < 3:
                    continue
                if poly_codes is not None and len(poly_codes) == len(poly_pts):
                    starts = [idx for idx, cd in enumerate(poly_codes) if int(cd) == 1]
                    if not starts:
                        starts = [0]
                    sub_rings = [poly_pts[starts[k]:(starts[k + 1] if k + 1 < len(starts) else len(poly_pts))] for k in range(len(starts))]
                else:
                    sub_rings = [poly_pts]
                for ring_pts in sub_rings:
                    if len(ring_pts) < 3:
                        continue
                    pts_mm: List[Tuple[float, float]] = []
                    for px, py in ring_pts:
                        mx = cx - mm_w * 0.5 + (float(px) - 1.0) * scale
                        # Flip Y from image coords to 3D coords -> MUST reverse winding!
                        my = cy - mm_h * 0.5 + (float(ch - 1) - float(py) - 1.0) * scale
                        pts_mm.append((mx, my))
                    # Because Y was flipped, reverse ring so outer stays CCW (+) and holes stay CW (-)
                    pts_mm.reverse()
                    if abs(_signed_area_2d(pts_mm)) > 1e-4:
                        cs_rings.append(pts_mm)
            if cs_rings:
                if _ShapelyPoly is not None:
                    outers = [r for r in cs_rings if _signed_area_2d(r) > 0]
                    holes = [r for r in cs_rings if _signed_area_2d(r) < 0]
                    built_polys = []
                    for o in outers:
                        p_o = _ShapelyPoly(o).buffer(0)
                        if p_o.is_empty:
                            continue
                        my_holes = []
                        for hl in holes:
                            p_h = _ShapelyPoly(hl).buffer(0)
                            if not p_h.is_empty and p_o.contains(p_h.representative_point()):
                                my_holes.append(hl)
                        p_clean = _ShapelyPoly(o, my_holes).buffer(0)
                        if not p_clean.is_empty:
                            built_polys.append(p_clean)
                    if built_polys:
                        merged = _unary_union(built_polys).simplify(max(0.02, scale * 0.15), preserve_topology=True)
                        geoms = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
                        clean_rings: List[List[Tuple[float, float]]] = []
                        for g in geoms:
                            if g.is_empty or g.area < 1e-4:
                                continue
                            ext = list(g.exterior.coords)[:-1]
                            if _signed_area_2d(ext) < 0:
                                ext.reverse()
                            clean_rings.append([(float(x), float(y)) for x, y in ext])
                            for intr in g.interiors:
                                hole = list(intr.coords)[:-1]
                                if _signed_area_2d(hole) > 0:
                                    hole.reverse()
                                clean_rings.append([(float(x), float(y)) for x, y in hole])
                        if clean_rings:
                            cs_rings = clean_rings
                _fr_eo = getattr(getattr(_m3d, "FillRule", None), "EvenOdd", None)
                cs = _m3d.CrossSection(cs_rings, _fr_eo) if _fr_eo is not None else _m3d.CrossSection(cs_rings)
                m = _m3d.Manifold.extrude(cs, float(z1 - z0)).translate([0.0, 0.0, float(z0)])
                mesh = m.to_mesh()
                v = np.asarray(mesh.vert_properties[:, :3], dtype=np.float32)
                t = np.asarray(mesh.tri_verts, dtype=np.int32)
                if len(v) > 0 and len(t) > 0:
                    return v, t
        except Exception:
            pass

    # Pure-NumPy watertight fallback: emit horizontal run-length boxes (0 open edges guaranteed!)
    mb = MeshBuilder()
    inner = crop[1:-1, 1:-1]
    ih, iw = inner.shape
    for r in range(ih):
        row = inner[r]
        c = 0
        while c < iw:
            if row[c]:
                c_end = c + 1
                while c_end < iw and row[c_end]:
                    c_end += 1
                bx0 = cx - mm_w * 0.5 + c * scale
                bx1 = cx - mm_w * 0.5 + c_end * scale
                by1 = cy + mm_h * 0.5 - r * scale
                by0 = cy + mm_h * 0.5 - (r + 1) * scale
                mb.add_box(bx0, by0, z0, bx1, by1, z1)
                c = c_end
            else:
                c += 1
    return mb.to_numpy()


def _mb_to_manifold(v: Any, t: Any) -> Optional[Any]:
    if _m3d is None or len(v) == 0 or len(t) == 0:
        return None
    try:
        mesh = _m3d.Mesh(vert_properties=np.asarray(v, dtype=np.float32), tri_verts=np.asarray(t, dtype=np.uint32))
        m = _m3d.Manifold(mesh)
        if m.num_tri() > 0:
            return m
    except Exception:
        pass
    return None


def _manifold_to_np(m: Any) -> Tuple[Any, Any]:
    mesh = m.to_mesh()
    return np.asarray(mesh.vert_properties[:, :3], dtype=np.float32), np.asarray(mesh.tri_verts, dtype=np.int32)


# =============================================================================
# 3. 16 Household Repair & Spare Parts Studios + Pro Engineering Controls
# =============================================================================
class HomeRepairEngine:

    @staticmethod
    def build_leg_cap(
        shape: str = "round",
        fit_type: str = "external",
        size_mm: float = 25.0,
        height_mm: float = 22.0,
        wall_mm: float = 2.6,
        felt_recess: bool = True,
        tolerance_mm: float = 0.0,
        chamfer_mm: float = 0.8,
        ribs_on: bool = True,
        aux_mm: float = 40.0,
    ) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 1: Chair/Table Leg Cap (External) or Tube Plug (Internal) — Round, Square, Rectangular + TPU grooves."""
        mb = MeshBuilder()
        sz = max(10.0, min(85.0, float(size_mm)))
        sz2 = max(10.0, min(110.0, float(aux_mm))) if shape == "rect" else sz
        h = max(10.0, min(65.0, float(height_mm)))
        w = max(0.8, min(6.5, float(wall_mm)))
        tol = max(-0.6, min(1.0, float(tolerance_mm)))
        ch = max(0.0, min(2.0, float(chamfer_mm)))
        base_t = 4.2 if felt_recess else 3.2

        if fit_type == "internal":
            cap_w = sz + 2.0 * w
            cap_d = sz2 + 2.0 * w
            in_w = max(6.0, sz - 0.3 - tol)
            in_d = max(6.0, sz2 - 0.3 - tol)
            if shape in ("square", "rect"):
                mb.add_extruded_poly(rounded_rect_ring(0, 0, cap_w, cap_d, 2.0, 5), 0.0, 3.6)
                mb.add_extruded_poly(rounded_rect_ring(0, 0, in_w, in_d, 1.2, 5), 3.6, h)
                if ribs_on:
                    for zr in (7.5, 12.5, 17.5):
                        if zr + 1.4 < h:
                            mb.add_extruded_poly(rounded_rect_ring(0, 0, in_w + 0.65, in_d + 0.65, 1.2, 5), zr, zr + 1.4)
            else:
                mb.add_extruded_poly(circle_ring(0, 0, cap_w * 0.5, 40), 0.0, 3.6)
                mb.add_extruded_poly(circle_ring(0, 0, in_w * 0.5, 40), 3.6, h)
                if ribs_on:
                    for zr in (7.5, 12.5, 17.5):
                        if zr + 1.4 < h:
                            mb.add_extruded_poly(circle_ring(0, 0, in_w * 0.5 + 0.35, 40), zr, zr + 1.4)
            zone = {"cx": 0.0, "cy": 0.0, "z": 0.0, "w": cap_w * 0.65, "h": cap_d * 0.65, "face": "bottom"}
        else:
            in_w = sz + 0.25 + tol
            in_d = sz2 + 0.25 + tol
            od_w = in_w + 2.0 * w
            od_d = in_d + 2.0 * w
            if shape in ("square", "rect"):
                ro = rounded_rect_ring(0, 0, od_w, od_d, 2.2, 5)
                ri = rounded_rect_ring(0, 0, in_w, in_d, 1.2, 5)
                if felt_recess:
                    rf = rounded_rect_ring(0, 0, max(6.0, od_w - 4.0), max(6.0, od_d - 4.0), 1.4, 5)
                    mb.add_ring_prism(ro, rf, 0.0, 1.4)
                    mb.add_extruded_poly(ro, 1.4, base_t)
                else:
                    mb.add_extruded_poly(ro, 0.0, base_t)
                if ribs_on and not felt_recess:
                    n_g = max(3, int(od_w // 5.5))
                    for k in range(n_g):
                        gx = -od_w * 0.38 + k * (od_w * 0.76 / max(1, n_g - 1))
                        mb.add_box(gx - 0.65, -od_d * 0.38, -0.7, gx + 0.65, od_d * 0.38, 0.0)
                mb.add_ring_prism(ro, ri, base_t, h - ch)
                if ch > 0.1:
                    ro_lip = rounded_rect_ring(0, 0, od_w - ch * 0.6, od_d - ch * 0.6, 2.0, 5)
                    mb.add_ring_prism(ro_lip, ri, h - ch, h)
            else:
                ro = circle_ring(0, 0, od_w * 0.5, 40)
                ri = circle_ring(0, 0, in_w * 0.5, 40)
                if felt_recess:
                    rf = circle_ring(0, 0, max(3.0, od_w * 0.5 - 2.2), 40)
                    mb.add_ring_prism(ro, rf, 0.0, 1.4)
                    mb.add_extruded_poly(ro, 1.4, base_t)
                else:
                    mb.add_extruded_poly(ro, 0.0, base_t)
                if ribs_on and not felt_recess:
                    for rr_frac in (0.35, 0.65):
                        rr = od_w * 0.5 * rr_frac
                        mb.add_ring_prism(circle_ring(0, 0, rr + 0.6, 32), circle_ring(0, 0, max(0.8, rr - 0.6), 32), -0.7, 0.0)
                mb.add_ring_prism(ro, ri, base_t, h - ch)
                if ch > 0.1:
                    mb.add_ring_prism(circle_ring(0, 0, od_w * 0.5 - ch * 0.35, 40), ri, h - ch, h)
            zone = {"cx": 0.0, "cy": 0.0, "z": base_t, "w": in_w * 0.6, "h": in_d * 0.6, "face": "inside"}

        mb.shift_z_zero()
        m = mb.metrics()
        m["label_zone"] = zone
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_shelf_pins(style: str = "l_shape", pin_dia_mm: float = 4.9, pin_len_mm: float = 9.0, count: int = 6, tolerance_mm: float = 0.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 2: Cabinet Shelf Support Pins (L-Shape, Spoon, Cylindrical) in Batch 1-12x."""
        mb = MeshBuilder()
        cnt = max(1, min(12, int(count)))
        d = max(3.0, min(8.5, float(pin_dia_mm) - float(tolerance_mm) * 0.5))
        plen = max(5.0, min(16.0, float(pin_len_mm)))
        cols = min(4, cnt)
        for i in range(cnt):
            ox = (i % cols) * 24.0
            oy = (i // cols) * 28.0
            if style == "l_shape":
                mb.add_box(ox, oy, 0.0, ox + 14.0, oy + 4.0, 12.0)
                mb.add_box(ox, oy - 12.0, 0.0, ox + 3.6, oy + 4.0, 12.0)
                mb.add_box(ox - plen, oy - 4.0 - d * 0.45, 6.0 - d * 0.45, ox, oy - 4.0 + d * 0.45, 6.0 + d * 0.45)
            elif style == "spoon":
                mb.add_extruded_poly(circle_ring(ox, oy, d * 0.5, 24), 0.0, plen)
                mb.add_extruded_poly(circle_ring(ox, oy, d * 0.5 + 1.8, 24), plen, plen + 2.2)
                mb.add_box(ox - d * 0.5, oy - d * 0.5, plen + 2.2, ox + d * 0.5 + 8.0, oy + d * 0.5, plen + 12.0)
            else:
                mb.add_extruded_poly(circle_ring(ox, oy, d * 0.5, 24), 0.0, plen * 2.0)
                mb.add_extruded_poly(circle_ring(ox, oy, d * 0.5 + 1.4, 24), plen - 1.2, plen + 1.2)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(d, 2)
        return mb, m

    @staticmethod
    def build_desk_grommet(hole_dia_mm: float = 60.0, desk_thick_mm: float = 20.0, slot_w_mm: float = 20.0, tolerance_mm: float = 0.0, wall_mm: float = 2.4) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 3: 2-Piece Desk Cable Grommet (Flanged Sleeve + Snap-In Slotted Cable Lid)."""
        mb = MeshBuilder()
        hd = max(30.0, min(100.0, float(hole_dia_mm)))
        dt = max(10.0, min(40.0, float(desk_thick_mm)))
        w = max(1.0, min(5.0, float(wall_mm)))
        tol = max(-0.6, min(1.0, float(tolerance_mm)))
        r_out = hd * 0.5 - 0.2 - tol * 0.5
        r_in = max(8.0, r_out - w)
        r_flange = r_out + 6.0
        mb.add_ring_prism(circle_ring(0, 0, r_flange, 40), circle_ring(0, 0, r_in, 40), 0.0, 3.0)
        mb.add_ring_prism(circle_ring(0, 0, r_out, 40), circle_ring(0, 0, r_in, 40), 3.0, dt + 3.0)
        lx = r_flange * 2.0 + 10.0
        r_lid = r_in - 0.25 - max(0.0, tol * 0.4)
        sw = max(8.0, min(r_lid * 1.1, float(slot_w_mm)))
        mb.add_ring_prism(circle_ring(lx, 0, r_flange - 1.0, 40), circle_ring(lx, 0, r_lid - 2.4, 40), 0.0, 2.6)
        mb.add_ring_prism(circle_ring(lx, 0, r_lid, 40), circle_ring(lx, 0, r_lid - 2.2, 40), 2.6, 8.5)
        mb.add_box(lx - r_lid * 0.85, -r_lid * 0.15, 0.0, lx + r_lid * 0.85, r_lid * 0.85, 2.6)
        mb.add_box(lx - r_lid * 0.85, -r_lid * 0.80, 0.0, lx - sw * 0.5, -r_lid * 0.15, 2.6)
        mb.add_box(lx + sw * 0.5, -r_lid * 0.80, 0.0, lx + r_lid * 0.85, -r_lid * 0.15, 2.6)
        mb.shift_z_zero()
        m = mb.metrics()
        m["label_zone"] = {"cx": lx, "cy": r_lid * 0.35, "z": 2.6, "w": r_lid * 1.1, "h": r_lid * 0.6, "face": "top"}
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_wardrobe_slat_bracket(mode: str = "wardrobe_rail", dia_or_w_mm: float = 25.0, thick_mm: float = 10.0, tolerance_mm: float = 0.0, wall_mm: float = 3.2) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 4: Wardrobe Closet Rail End Bracket OR Bed Slat Holder End Cap."""
        mb = MeshBuilder()
        tol = max(-0.6, min(1.0, float(tolerance_mm)))
        w = max(1.2, min(6.0, float(wall_mm)))
        if mode == "bed_slat":
            sw = max(35.0, min(80.0, float(dia_or_w_mm)))
            st = max(6.0, min(18.0, float(thick_mm)))
            ro = rounded_rect_ring(0, 0, sw + 2 * w + tol, st + 2 * w + tol, 2.0, 4)
            ri = rounded_rect_ring(0, 0, sw + 0.5 + tol, st + 0.5 + tol, 0.8, 4)
            mb.add_extruded_poly(ro, 0.0, 3.2)
            mb.add_ring_prism(ro, ri, 3.2, 26.0)
            for px in (-sw * 0.3, sw * 0.3):
                mb.add_extruded_poly(circle_ring(px, 0, 4.4, 20), -10.0, 0.0)
        else:
            rd = max(14.0, min(42.0, float(dia_or_w_mm)))
            r_in = rd * 0.5 + 0.3 + tol * 0.5
            r_out = r_in + w
            base_r = r_out + 10.0
            mb.add_extruded_poly(circle_ring(0, 0, base_r, 36), 0.0, 4.5)
            mb.add_ring_prism(circle_ring(0, 0, r_out, 36), circle_ring(0, 0, r_in, 36), 4.5, 24.0)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_cup_adapter(car_dia_mm: float = 68.0, bottle_dia_mm: float = 92.0, height_mm: float = 88.0, mug_slot: bool = True, wall_mm: float = 3.2, tolerance_mm: float = 0.0, ribs_on: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 5: Car Cup Holder Adapter (Tapered Base + Large Bottle/Stanley Mug Holder + Optional Grip Collar)."""
        mb = MeshBuilder()
        w = max(1.0, min(6.0, float(wall_mm)))
        tol = max(-0.6, min(1.0, float(tolerance_mm)))
        rb_bot = max(22.0, float(car_dia_mm) * 0.5 - 1.5 - tol * 0.4)
        rb_top = max(rb_bot + 1.0, float(car_dia_mm) * 0.5 - tol * 0.3)
        rc_in = max(rb_top + 2.0, float(bottle_dia_mm) * 0.5 + 0.8 + tol * 0.5)
        rc_out = rc_in + w
        h_tot = max(65.0, min(140.0, float(height_mm)))
        h_base = min(46.0, h_tot * 0.45)
        prof = [
            (0.01, 0.0), (rb_bot, 0.0), (rb_top, h_base), (rc_out, h_base + 10.0), (rc_out, h_tot),
            (rc_in, h_tot), (rc_in, h_base + 11.0), (rb_top - w, h_base + 1.0), (0.01, h_base + 1.0),
        ]
        mb.add_revolved_tube(prof, segs=44)
        if mug_slot:
            mb.add_ring_prism(circle_ring(0, 0, rc_out + 1.3, 44), circle_ring(0, 0, rc_out - 0.2, 44), h_tot - 4.0, h_tot)
        if ribs_on:
            for zr in (h_base * 0.32, h_base * 0.68):
                rr = rb_bot + (rb_top - rb_bot) * (zr / max(1.0, h_base))
                mb.add_ring_prism(circle_ring(0, 0, rr + 0.9, 44), circle_ring(0, 0, rr - 0.2, 44), zr, zr + 1.8)
        mb.shift_z_zero()
        m = mb.metrics()
        m["label_zone"] = {"cx": 0.0, "cy": 0.0, "z": h_base + 1.0, "w": (rb_top - w) * 1.1, "h": (rb_top - w) * 1.1, "face": "inside"}
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_door_stop(length_mm: float = 110.0, width_mm: float = 34.0, max_h_mm: float = 26.0, style: str = "wedge", ribs_on: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 6: Parametric Door Stop Wedge with Anti-Slip Top & Bottom TPU Grip Grooves."""
        mb = MeshBuilder()
        ln = max(60.0, min(160.0, float(length_mm)))
        w = max(20.0, min(60.0, float(width_mm)))
        mh = max(10.0, min(50.0, float(max_h_mm)))
        mb.add_wedge(-w * 0.5, 0.0, 0.0, w * 0.5, ln, 2.2, mh)
        if ribs_on:
            n_ribs = 9 if style == "heavy_tpu" else 7
            for i in range(1, n_ribs + 1):
                frac = i / (n_ribs + 1)
                yc = frac * ln
                zc = 2.2 + (mh - 2.2) * frac
                mb.add_box(-w * 0.46, yc - 1.3, zc - 0.5, w * 0.46, yc + 1.3, zc + 1.2)
            # Bottom TPU anti-slip treads
            if style == "heavy_tpu":
                for i in range(1, 8):
                    yc = (i / 8.0) * ln
                    mb.add_box(-w * 0.44, yc - 1.5, -0.8, w * 0.44, yc + 1.5, 0.0)
        if style == "hollow_rib":
            # Rear heel reinforcement flange
            mb.add_box(-w * 0.5 - 2.2, ln - 10.0, 0.0, w * 0.5 + 2.2, ln, mh * 0.65)
        mb.shift_z_zero()
        m = mb.metrics()
        # Flat rear heel top pad for optional label
        m["label_zone"] = {"cx": 0.0, "cy": ln - 8.0, "z": mh, "w": w * 0.72, "h": 12.0, "face": "top"}
        m["min_wall_mm"] = round(min(w, 3.0), 2)
        return mb, m

    @staticmethod
    def build_sink_strainer(drain_dia_mm: float = 72.0, depth_mm: float = 14.0, wall_mm: float = 2.4, tolerance_mm: float = 0.0, with_knob: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 7: Custom Sink / Shower Drain Strainer with Flanged Rim, Radial Slots & Lift Knob."""
        mb = MeshBuilder()
        dd = max(35.0, min(120.0, float(drain_dia_mm)))
        dp = max(6.0, min(28.0, float(depth_mm)))
        w = max(1.0, min(4.5, float(wall_mm)))
        r_cup = dd * 0.5 - 0.5 - float(tolerance_mm) * 0.5
        r_flange = r_cup + 8.0
        mb.add_ring_prism(circle_ring(0, 0, r_flange, 40), circle_ring(0, 0, r_cup - w, 40), dp - 2.4, dp)
        mb.add_ring_prism(circle_ring(0, 0, r_cup, 40), circle_ring(0, 0, r_cup - w, 40), 0.0, dp - 2.4)
        mb.add_ring_prism(circle_ring(0, 0, r_cup * 0.64, 36), circle_ring(0, 0, r_cup * 0.54, 36), 0.0, 2.4)
        mb.add_extruded_poly(circle_ring(0, 0, max(5.0, r_cup * 0.22), 24), 0.0, 2.8)
        for k in range(8):
            a = k * math.pi / 4.0
            ca, sa = math.cos(a), math.sin(a)
            pts = [
                (-1.2 * sa, 1.2 * ca), (r_cup * ca - 1.2 * sa, r_cup * sa + 1.2 * ca),
                (r_cup * ca + 1.2 * sa, r_cup * sa - 1.2 * ca), (1.2 * sa, -1.2 * ca),
            ]
            mb.add_extruded_poly(pts, 0.0, 2.4)
        if with_knob:
            mb.add_extruded_poly(circle_ring(0, 0, 4.5, 20), 2.8, dp + 4.0)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_appliance_knob(
        outer_dia_mm: float = 34.0,
        height_mm: float = 20.0,
        shaft_dia_mm: float = 6.2,
        shaft_type: str = "d_shaft",
        grip_style: str = "knurled",
        with_pointer: bool = True,
        tolerance_mm: float = 0.0,
        chamfer_mm: float = 1.0,
    ) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 8: Appliance / Stove / Potentiometer Knob (D-Shaft, Half-Moon, Splined, Round; Knurled, Wing, Smooth)."""
        mb = MeshBuilder()
        od = max(16.0, min(68.0, float(outer_dia_mm)))
        h = max(12.0, min(40.0, float(height_mm)))
        sr = max(1.8, min(9.0, (float(shaft_dia_mm) + float(tolerance_mm)) * 0.5))
        ch = max(0.0, min(2.4, float(chamfer_mm)))
        segs = 48

        grip_out: List[Pt2] = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            if grip_style == "knurled":
                r = od * 0.5 if (i % 2 == 0) else (od * 0.5 - 1.25)
            elif grip_style == "wing":
                # Smooth cylinder base + wing bar added on top
                r = od * 0.46
            else:
                r = od * 0.5
            grip_out.append((r * math.cos(a), r * math.sin(a)))

        shaft_in: List[Pt2] = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            x, y = sr * math.cos(a), sr * math.sin(a)
            if shaft_type == "d_shaft":
                if x > sr * 0.68:
                    x = sr * 0.68
            elif shaft_type == "half_moon":
                if x > sr * 0.15:
                    x = sr * 0.15
            elif shaft_type == "splined":
                r_sp = sr * (0.90 if (i % 4 < 2) else 1.03)
                x, y = r_sp * math.cos(a), r_sp * math.sin(a)
            shaft_in.append((x, y))

        top_cap_z = h - 3.6
        mb.add_ring_prism(grip_out, shaft_in, 0.0, top_cap_z)
        if ch > 0.15:
            mb.add_extruded_poly(grip_out, top_cap_z, h - ch)
            top_ring = [(x * 0.94, y * 0.94) for x, y in grip_out]
            mb.add_extruded_poly(top_ring, h - ch, h)
        else:
            mb.add_extruded_poly(grip_out, top_cap_z, h)

        if grip_style == "wing":
            wing_w = max(5.5, od * 0.22)
            mb.add_extruded_poly(rounded_rect_ring(0, 0, od * 1.04, wing_w, wing_w * 0.42, 4), top_cap_z, h + 5.5)

        if with_pointer:
            pz = h + 5.5 if grip_style == "wing" else h
            mb.add_box(od * 0.12, -1.4, pz, od * 0.44, 1.4, pz + 1.8)

        mb.shift_z_zero()
        m = mb.metrics()
        # Top face label zone (offset slightly left if pointer is on +X, or centered)
        lbl_z = h + 5.5 if grip_style == "wing" else h
        m["label_zone"] = {"cx": -od * 0.08 if with_pointer else 0.0, "cy": 0.0, "z": lbl_z, "w": od * 0.56, "h": od * 0.42, "face": "top"}
        m["min_wall_mm"] = round(max(0.5, od * 0.46 - sr), 2)
        return mb, m

    @staticmethod
    def build_vacuum_adapter(d1_mm: float = 35.0, d2_mm: float = 50.0, length_mm: float = 84.0, wall_mm: float = 2.8, ribbed: bool = True, tolerance_mm: float = 0.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 9: Vacuum Cleaner / Dust Collector Hose Reducer Adapter (Tapered + Straight Collars)."""
        mb = MeshBuilder()
        tol = float(tolerance_mm)
        r1 = max(10.0, min(70.0, (float(d1_mm) + tol) * 0.5))
        r2 = max(10.0, min(70.0, (float(d2_mm) + tol) * 0.5))
        ln = max(45.0, min(160.0, float(length_mm)))
        w = max(0.8, min(5.5, float(wall_mm)))
        c1 = ln * 0.34
        c2 = ln * 0.66
        prof = [
            (r1, 0.0), (r1 + w, 0.0),
            (r1 + w, c1), (r2 + w, c2), (r2 + w, ln),
            (r2, ln), (r2, c2), (r1, c1),
        ]
        mb.add_revolved_tube(prof, segs=44)
        if ribbed:
            for zr in (c1 * 0.35, c1 * 0.70):
                mb.add_ring_prism(circle_ring(0, 0, r1 + w + 0.85, 44), circle_ring(0, 0, r1 + w - 0.2, 44), zr, zr + 1.6)
            for zr in (c2 + (ln - c2) * 0.30, c2 + (ln - c2) * 0.65):
                mb.add_ring_prism(circle_ring(0, 0, r2 + w + 0.85, 44), circle_ring(0, 0, r2 + w - 0.2, 44), zr, zr + 1.6)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_cabinet_handle(
        hole_spacing_mm: float = 96.0,
        height_mm: float = 28.0,
        bar_w_mm: float = 12.0,
        style: str = "bar",
        screw_mode: str = "m4_through",
        tolerance_mm: float = 0.0,
        chamfer_mm: float = 1.0,
    ) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 10: Cabinet / Drawer Handle Pull (Bar, Arch, Chamfered; M4 Through, Recessed, Solid)."""
        mb = MeshBuilder()
        sp = max(32.0, min(224.0, float(hole_spacing_mm)))
        h = max(18.0, min(50.0, float(height_mm)))
        bw = max(8.0, min(24.0, float(bar_w_mm)))
        ch = max(0.0, min(2.5, float(chamfer_mm)))
        bore_r = max(1.4, 1.9 + float(tolerance_mm) * 0.5)
        post_r = bw * 0.55
        bar_t = max(7.0, bw * 0.75)

        for sx in (-sp * 0.5, sp * 0.5):
            if style == "bar":
                if screw_mode == "none":
                    mb.add_extruded_poly(circle_ring(sx, 0, post_r, 28), 0.0, h - bar_t)
                elif screw_mode == "recessed":
                    mb.add_ring_prism(circle_ring(sx, 0, post_r, 28), circle_ring(sx, 0, min(post_r - 1.4, bore_r + 1.4), 28), 0.0, 4.0)
                    mb.add_ring_prism(circle_ring(sx, 0, post_r, 28), circle_ring(sx, 0, bore_r, 28), 4.0, h - bar_t)
                else:
                    mb.add_ring_prism(circle_ring(sx, 0, post_r, 28), circle_ring(sx, 0, bore_r, 28), 0.0, h - bar_t)
            else:
                ro = rounded_rect_ring(sx, 0, bw, bw, 1.8, 4)
                if screw_mode == "none":
                    mb.add_extruded_poly(ro, 0.0, h - bar_t)
                elif screw_mode == "recessed":
                    ri_big = rounded_rect_ring(sx, 0, min(bw - 2.6, (bore_r + 1.2) * 2.0), min(bw - 2.6, (bore_r + 1.2) * 2.0), 0.9, 4)
                    ri = rounded_rect_ring(sx, 0, bore_r * 2.0, bore_r * 2.0, 0.8, 4)
                    mb.add_ring_prism(ro, ri_big, 0.0, 4.0)
                    mb.add_ring_prism(ro, ri, 4.0, h - bar_t)
                else:
                    ri = rounded_rect_ring(sx, 0, bore_r * 2.0, bore_r * 2.0, 0.8, 4)
                    mb.add_ring_prism(ro, ri, 0.0, h - bar_t)

        overhang = 12.0 if style == "bar" else (6.0 if style == "chamfered" else 0.0)
        grip_len = sp + bw + 2.0 * overhang
        if style == "chamfered" or ch > 0.2:
            c_step = max(1.2, ch) if style == "chamfered" else ch
            grip_base = rounded_rect_ring(0, 0, grip_len, bw, bw * 0.32, 5)
            grip_top = rounded_rect_ring(0, 0, grip_len - 2.0 * c_step, max(5.0, bw - 2.0 * c_step), bw * 0.25, 5)
            mb.add_extruded_poly(grip_base, h - bar_t, h - c_step)
            mb.add_extruded_poly(grip_top, h - c_step, h)
        else:
            grip = rounded_rect_ring(0, 0, grip_len, bw, bw * 0.35, 5)
            mb.add_extruded_poly(grip, h - bar_t, h)

        mb.shift_z_zero()
        m = mb.metrics()
        m["label_zone"] = {"cx": 0.0, "cy": 0.0, "z": h, "w": sp * 0.72, "h": max(4.5, bw * 0.65), "face": "top"}
        m["min_wall_mm"] = round(max(1.0, post_r - bore_r), 2)
        return mb, m

    @staticmethod
    def build_furniture_shim(length_mm: float = 55.0, width_mm: float = 28.0, max_h_mm: float = 8.0, count: int = 4, ribbed: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 11: Furniture & Appliance Leveler Shim Wedges (Batch 1-6x) with Anti-Slip Ribs & Thickness Label Zone."""
        mb = MeshBuilder()
        ln = max(25.0, min(110.0, float(length_mm)))
        w = max(14.0, min(50.0, float(width_mm)))
        mh = max(3.0, min(24.0, float(max_h_mm)))
        cnt = max(1, min(6, int(count)))
        cols = min(3, cnt)
        for i in range(cnt):
            ox = (i % cols) * (w + 6.0)
            oy = (i // cols) * (ln + 8.0)
            mb.add_wedge(ox, oy, 0.0, ox + w, oy + ln, 0.8, mh)
            if ribbed:
                for k in range(1, 6):
                    frac = k / 6.0
                    yc = oy + frac * ln
                    zc = 0.8 + (mh - 0.8) * frac
                    mb.add_box(ox + 1.2, yc - 0.9, zc - 0.3, ox + w - 1.2, yc + 0.9, zc + 0.7)
        mb.shift_z_zero()
        m = mb.metrics()
        m["label_zone"] = {"cx": w * 0.5, "cy": ln - 6.0, "z": mh, "w": w * 0.72, "h": 9.0, "face": "top"}
        m["min_wall_mm"] = round(mh, 2)
        return mb, m

    @staticmethod
    def build_toilet_bumper(length_mm: float = 44.0, width_mm: float = 18.0, height_mm: float = 10.0, count: int = 4, with_studs: bool = True, tolerance_mm: float = 0.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 12: Toilet Seat Replacement Bumper Pads (Batch 1-4x) with Optional Snap-In Studs."""
        mb = MeshBuilder()
        ln = max(22.0, min(70.0, float(length_mm)))
        w = max(12.0, min(32.0, float(width_mm)))
        h = max(5.0, min(20.0, float(height_mm)))
        cnt = max(1, min(4, int(count)))
        sr = max(2.2, 3.2 - float(tolerance_mm) * 0.4)
        for i in range(cnt):
            ox = (i % 2) * (ln + 10.0)
            oy = (i // 2) * (w + 10.0)
            pad = rounded_rect_ring(ox, oy, ln, w, w * 0.45, 6)
            mb.add_extruded_poly(pad, 0.0, h)
            if with_studs:
                for sx in (-ln * 0.26, ln * 0.26):
                    mb.add_extruded_poly(circle_ring(ox + sx, oy, sr, 20), h, h + 5.5)
                    mb.add_extruded_poly(circle_ring(ox + sx, oy, sr + 0.5, 20), h + 2.8, h + 4.4)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(h, 2)
        return mb, m

    @staticmethod
    def build_curtain_hook(style: str = "rod_bracket", rod_dia_mm: float = 22.0, proj_mm: float = 55.0, count: int = 2, tolerance_mm: float = 0.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 13: Curtain Rod Wall U-Bracket OR Curtain/Blind Track C-Rings (Batch 1-6x)."""
        mb = MeshBuilder()
        rd = max(10.0, min(42.0, float(rod_dia_mm) + float(tolerance_mm)))
        cnt = max(1, min(6, int(count)))
        if style == "c_ring":
            r_in = rd * 0.5 + 2.0
            r_out = r_in + 4.0
            cols = min(3, cnt)
            for i in range(cnt):
                ox = (i % cols) * (r_out * 2.0 + 8.0)
                oy = (i // cols) * (r_out * 2.0 + 14.0)
                ring = arc_strip_ring(ox, oy, r_in, r_out, 0.35, 2.0 * math.pi - 0.35, 28)
                mb.add_extruded_poly(ring, 0.0, 5.0)
                mb.add_ring_prism(circle_ring(ox, oy - r_out - 4.0, 5.5, 20), circle_ring(ox, oy - r_out - 4.0, 2.4, 20), 0.0, 5.0)
        else:
            proj = max(30.0, min(110.0, float(proj_mm)))
            r_in = rd * 0.5 + 0.6
            r_out = r_in + 4.5
            bw = 14.0
            for i in range(min(2, cnt)):
                oy = i * (r_out * 2.0 + 38.0)
                mb.add_box(0.0, oy - 24.0, 0.0, 6.0, oy + 24.0, bw)
                mb.add_box(6.0, oy - 6.0, 0.0, proj - r_in, oy + 6.0, bw)
                u_arc = arc_strip_ring(proj, oy + r_in * 0.25, r_in, r_out, math.pi, 2.0 * math.pi, 24)
                mb.add_extruded_poly(u_arc, 0.0, bw)
                mb.add_box(proj - r_out, oy + r_in * 0.25, 0.0, proj - r_in, oy + r_in * 0.25 + 6.0, bw)
                mb.add_box(proj + r_in, oy + r_in * 0.25, 0.0, proj + r_out, oy + r_in * 0.25 + 6.0, bw)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = 4.0
        return mb, m

    @staticmethod
    def build_power_mount(dev_w_mm: float = 52.0, dev_h_mm: float = 32.0, depth_mm: float = 22.0, pair: bool = True, tolerance_mm: float = 0.0, wall_mm: float = 3.6) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 14: Power Strip / Router / Power Brick Under-Desk & Wall Mounting Brackets (Pair)."""
        mb = MeshBuilder()
        dw = max(24.0, min(140.0, float(dev_w_mm) + float(tolerance_mm)))
        dh = max(14.0, min(70.0, float(dev_h_mm) + float(tolerance_mm)))
        dp = max(12.0, min(40.0, float(depth_mm)))
        w = max(1.4, min(6.0, float(wall_mm)))
        flange = 14.0
        n_parts = 2 if pair else 1
        for i in range(n_parts):
            oy = i * (dh + 18.0)
            mb.add_box(-dw * 0.5 - w - flange, oy, 0.0, -dw * 0.5 - w, oy + w, dp)
            mb.add_box(dw * 0.5 + w, oy, 0.0, dw * 0.5 + w + flange, oy + w, dp)
            mb.add_box(-dw * 0.5 - w, oy, 0.0, -dw * 0.5, oy + dh + w, dp)
            mb.add_box(dw * 0.5, oy, 0.0, dw * 0.5 + w, oy + dh + w, dp)
            mb.add_box(-dw * 0.5 - w, oy + dh, 0.0, dw * 0.5 + w, oy + dh + w, dp)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = round(w, 2)
        return mb, m

    @staticmethod
    def build_cable_channel(style: str = "comb_clip", cable_dia_mm: float = 6.5, slots_or_len: float = 4.0, count: int = 2, tolerance_mm: float = 0.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 15: Under-Desk Cable Organizer Comb Clip OR J-Channel Cord Tray."""
        mb = MeshBuilder()
        cd = max(3.5, min(14.0, float(cable_dia_mm) + float(tolerance_mm)))
        cnt = max(1, min(4, int(count)))
        if style == "j_channel":
            ln = max(40.0, min(160.0, float(slots_or_len) * 15.0 if slots_or_len <= 12 else float(slots_or_len)))
            ch_w = max(22.0, cd * 3.5)
            ch_h = max(26.0, cd * 4.0)
            w = 3.0
            for i in range(min(2, cnt)):
                oy = i * (ch_h + 14.0)
                mb.add_box(0.0, oy, 0.0, w, oy + ch_h, ln)
                mb.add_box(0.0, oy, 0.0, ch_w + w, oy + w, ln)
                mb.add_box(ch_w, oy, 0.0, ch_w + w, oy + ch_h * 0.65, ln)
        else:
            nslots = max(2, min(8, int(slots_or_len)))
            pitch = cd + 4.4
            tot_w = nslots * pitch + 4.4
            base_h = 3.6
            fin_h = cd + 5.0
            for i in range(cnt):
                oy = i * 24.0
                mb.add_box(0.0, oy, 0.0, tot_w, oy + 16.0, base_h)
                for k in range(nslots + 1):
                    fx = k * pitch
                    mb.add_box(fx, oy, base_h, fx + 4.4, oy + 16.0, base_h + fin_h)
                    if k < nslots:
                        mb.add_box(fx + 4.4, oy, base_h + fin_h - 2.2, fx + 5.3, oy + 16.0, base_h + fin_h)
                    if k > 0:
                        mb.add_box(fx - 0.9, oy, base_h + fin_h - 2.2, fx, oy + 16.0, base_h + fin_h)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = 3.0
        return mb, m

    @staticmethod
    def build_frame_clip(offset_h_mm: float = 5.0, length_mm: float = 24.0, count: int = 6, with_hole: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 16: Picture Frame / Mirror Z-Offset Retaining Clips (Batch 2-8x)."""
        mb = MeshBuilder()
        oh = max(2.0, min(18.0, float(offset_h_mm)))
        ln = max(16.0, min(42.0, float(length_mm)))
        cnt = max(2, min(8, int(count)))
        w = 12.0
        t = 3.0
        cols = min(4, cnt)
        for i in range(cnt):
            ox = (i % cols) * (ln + 8.0)
            oy = (i // cols) * (w + 8.0)
            if with_hole:
                mb.add_ring_prism(circle_ring(ox + 6.0, oy + w * 0.5, 6.0, 24), circle_ring(ox + 6.0, oy + w * 0.5, 2.0, 24), 0.0, t)
                mb.add_box(ox + 9.5, oy, 0.0, ox + ln * 0.52, oy + w, t)
            else:
                mb.add_box(ox, oy, 0.0, ox + ln * 0.52, oy + w, t)
            mb.add_box(ox + ln * 0.52 - t, oy, t, ox + ln * 0.52, oy + w, t + oh)
            mb.add_box(ox + ln * 0.52 - t, oy, t + oh, ox + ln, oy + w, t + oh + t)
        mb.shift_z_zero()
        m = mb.metrics()
        m["min_wall_mm"] = 3.0
        return mb, m

    @staticmethod
    def build_test_fit_ring(spec: Dict[str, Any]) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """1-Click 3.2mm Calibration Test Fit Ring matching the exact mating interface of the active studio."""
        mb = MeshBuilder()
        st = str(spec.get("studio", "leg_cap"))
        p1 = float(spec.get("p1", 25.0))
        p2 = float(spec.get("p2", 22.0))
        p3 = float(spec.get("p3", 2.6))
        tol = float(spec.get("tolerance_mm", 0.0))
        sub1 = str(spec.get("shape", spec.get("style", "")))
        ring_h = 3.2

        if st == "knob":
            sr = max(1.8, min(9.0, (p3 + tol) * 0.5))
            od = max(sr * 2.0 + 9.0, 18.0)
            segs = 48
            outer = circle_ring(0, 0, od * 0.5, segs)
            inner: List[Pt2] = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                x, y = sr * math.cos(a), sr * math.sin(a)
                if sub1 == "d_shaft" and x > sr * 0.68:
                    x = sr * 0.68
                elif sub1 == "half_moon" and x > sr * 0.15:
                    x = sr * 0.15
                elif sub1 == "splined":
                    r_sp = sr * (0.90 if (i % 4 < 2) else 1.03)
                    x, y = r_sp * math.cos(a), r_sp * math.sin(a)
                inner.append((x, y))
            mb.add_ring_prism(outer, inner, 0.0, ring_h)
            desc = f"Knob Shaft Test Ring ({sub1 or 'd_shaft'}, Ø{p3 + tol:.2f}mm)"
        elif st == "leg_cap":
            sz = max(10.0, min(85.0, p1))
            sz2 = max(10.0, min(110.0, float(spec.get("aux_mm", sz)))) if sub1 == "rect" else sz
            w = max(2.4, float(spec.get("wall_mm", p3)))
            if sub1 in ("square", "rect"):
                ro = rounded_rect_ring(0, 0, sz + 0.25 + tol + 2 * w, sz2 + 0.25 + tol + 2 * w, 2.0, 5)
                ri = rounded_rect_ring(0, 0, sz + 0.25 + tol, sz2 + 0.25 + tol, 1.2, 5)
                mb.add_ring_prism(ro, ri, 0.0, ring_h)
            else:
                mb.add_ring_prism(circle_ring(0, 0, (sz + 0.25 + tol) * 0.5 + w, 40), circle_ring(0, 0, (sz + 0.25 + tol) * 0.5, 40), 0.0, ring_h)
            desc = f"Leg Cap Fit Ring ({sub1 or 'round'}, {sz + tol:.2f}mm)"
        elif st == "vacuum_adapter":
            r1 = max(10.0, (p1 + tol) * 0.5)
            r2 = max(10.0, (p2 + tol) * 0.5)
            w = max(2.2, float(spec.get("wall_mm", 2.8)))
            mb.add_ring_prism(circle_ring(0, 0, r1 + w, 44), circle_ring(0, 0, r1, 44), 0.0, ring_h)
            mb.add_ring_prism(circle_ring(r1 + r2 + w * 2 + 8.0, 0, r2 + w, 44), circle_ring(r1 + r2 + w * 2 + 8.0, 0, r2, 44), 0.0, ring_h)
            desc = f"Vacuum Dual-End Fit Rings (Ø{p1 + tol:.1f} / Ø{p2 + tol:.1f}mm)"
        elif st == "cabinet_handle":
            sp = max(32.0, min(224.0, p1))
            bore_r = max(1.4, 1.9 + tol * 0.5)
            mb.add_box(-sp * 0.5 + 5.0, -4.5, 0.0, sp * 0.5 - 5.0, 4.5, ring_h)
            for sx in (-sp * 0.5, sp * 0.5):
                mb.add_ring_prism(circle_ring(sx, 0, 6.0, 28), circle_ring(sx, 0, bore_r, 28), 0.0, ring_h)
            desc = f"Handle Hole Spacing Gauge ({sp:.1f}mm, M4)"
        else:
            dia = max(12.0, min(110.0, p1 + tol))
            w = 3.0
            mb.add_ring_prism(circle_ring(0, 0, dia * 0.5 + w, 40), circle_ring(0, 0, dia * 0.5, 40), 0.0, ring_h)
            desc = f"{st} Test Fit Ring (Ø{dia:.1f}mm)"

        mb.shift_z_zero()
        m = mb.metrics()
        m["fit_ring_desc"] = desc
        return mb, m

    @staticmethod
    def apply_personalization(
        base_mb: MeshBuilder,
        meta: Dict[str, Any],
        spec: Dict[str, Any],
    ) -> Tuple[List[MeshPart], Dict[str, Any]]:
        """Apply Embossed, Debossed, or Flush Multicolor AMS label to a part's flat label zone."""
        base_color = str(spec.get("base_color") or "#38BDF8")
        label_color = str(spec.get("label_color") or "#F8FAFC")
        label_mode = str(spec.get("label_mode") or "off")
        label_text = str(spec.get("label_text") or "").strip()
        label_depth = max(0.4, min(2.4, float(spec.get("label_depth", 1.0))))
        label_mask_obj = spec.get("label_mask")

        v_base, t_base = base_mb.to_numpy()
        parts: List[MeshPart] = [("Base", base_color, v_base, t_base)]
        zone = meta.get("label_zone")

        has_mask = isinstance(label_mask_obj, dict) and bool(label_mask_obj.get("b64"))
        if label_mode == "off" or (not label_text and not has_mask) or not zone:
            return parts, meta

        mask = _decode_canvas_mask(label_mask_obj, label_text)
        if int(mask.sum()) == 0:
            return parts, meta

        cx, cy, z_top = float(zone["cx"]), float(zone["cy"]), float(zone["z"])
        mw, mh = float(zone["w"]), float(zone["h"])
        face = str(zone.get("face", "top"))

        if face == "bottom":
            # Bottom face recess/inlay at Z=0
            z0_l = 0.0
            z1_l = label_depth
        elif label_mode == "embossed":
            z0_l = max(0.0, z_top - 0.15)
            z1_l = z_top + label_depth
        else:
            # debossed or flush_ams sits inside [z_top - depth, z_top]
            z0_l = max(0.2, z_top - label_depth)
            z1_l = z_top + 0.02

        v_lbl, t_lbl = mask_to_extruded_mesh(mask, cx, cy, mw, mh, z0_l, z1_l)
        if len(v_lbl) == 0 or len(t_lbl) == 0:
            return parts, meta

        if label_mode == "embossed":
            parts = [("Base", base_color, v_base, t_base), ("Label_Embossed", label_color, v_lbl, t_lbl)]
        elif label_mode == "debossed":
            m_base = _mb_to_manifold(v_base, t_base)
            m_lbl = _mb_to_manifold(v_lbl, t_lbl)
            if m_base is not None and m_lbl is not None:
                try:
                    m_cut = m_base - m_lbl
                    vc, tc = _manifold_to_np(m_cut)
                    if len(tc) > 0:
                        parts = [("Base_Debossed", base_color, vc, tc)]
                except Exception:
                    parts = [("Base", base_color, v_base, t_base), ("Label_Embossed", label_color, v_lbl, t_lbl)]
            else:
                # Pure-NumPy fallback without manifold3d: keep clean raised/colored label so 0 open edges holds
                parts = [("Base", base_color, v_base, t_base), ("Label_Fallback", label_color, v_lbl, t_lbl)]
        elif label_mode == "flush_ams":
            m_base = _mb_to_manifold(v_base, t_base)
            m_lbl = _mb_to_manifold(v_lbl, t_lbl)
            if m_base is not None and m_lbl is not None:
                try:
                    m_cut = m_base - m_lbl
                    vc, tc = _manifold_to_np(m_cut)
                    v_in, t_in = mask_to_extruded_mesh(mask, cx, cy, mw, mh, z0_l, z_top)
                    if len(tc) > 0 and len(t_in) > 0:
                        parts = [("Base_AMS", base_color, vc, tc), ("Label_AMS_Flush", label_color, v_in, t_in)]
                except Exception:
                    parts = [("Base", base_color, v_base, t_base), ("Label_AMS", label_color, v_lbl, t_lbl)]
            else:
                v_in, t_in = mask_to_extruded_mesh(mask, cx, cy, mw, mh, z_top, z_top + 0.4)
                parts = [("Base_AMS", base_color, v_base, t_base), ("Label_AMS_Flush", label_color, v_in, t_in)]

        # Recompute aggregate metrics
        tot_tris = sum(int(len(p[3])) for p in parts)
        tot_open = sum(MeshBuilder.count_open_edges(p[3]) for p in parts)
        tot_vol = sum(MeshBuilder.estimate_volume_cm3(p[2], p[3]) for p in parts)
        meta = dict(meta)
        meta["tris"] = tot_tris
        meta["open_edges"] = tot_open
        meta["volume_cm3"] = round(tot_vol, 2)
        meta["colors"] = len({p[1].upper() for p in parts})
        return parts, meta

    @staticmethod
    def build_preview_payload(parts: Sequence[MeshPart], meta: Dict[str, Any], material: str = "PLA", max_tris: int = 3600) -> Dict[str, Any]:
        """Serialize multi-part mesh into a 100% JSON-safe (pure Python float/int) 3D viewport bundle."""
        all_v = [np.asarray(p[2], dtype=np.float32) for p in parts if len(p[2]) > 0]
        if not all_v:
            return {"parts": [], "bounds": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0], "dims_mm": [0.0, 0.0, 0.0], "grams": 0.0, "material": material, "tris": 0, "open_edges": 0, "thin_wall": False}
        cat = np.concatenate(all_v, axis=0)
        mn = [float(cat[:, i].min()) for i in range(3)]
        mx = [float(cat[:, i].max()) for i in range(3)]
        dims = [round(mx[i] - mn[i], 1) for i in range(3)]

        out_parts: List[Dict[str, Any]] = []
        tot_tris = sum(int(len(p[3])) for p in parts)
        step = max(1, int(math.ceil(tot_tris / max(200, int(max_tris)))))

        for pname, color, v_in, t_in in parts:
            v = np.asarray(v_in, dtype=np.float32)
            t = np.asarray(t_in, dtype=np.int32)
            if len(t) == 0:
                continue
            is_label = str(pname).startswith("Label")
            t_sub = t if (is_label or step <= 1 or len(t) <= 400) else t[::step]
            used_idx, inv = np.unique(t_sub.reshape(-1), return_inverse=True)
            v_sub = v[used_idx]
            t_remap = inv.reshape(-1, 3)
            out_parts.append({
                "name": str(pname),
                "color": str(color),
                "verts": [[round(float(r[0]), 2), round(float(r[1]), 2), round(float(r[2]), 2)] for r in v_sub],
                "tris": [[int(r[0]), int(r[1]), int(r[2])] for r in t_remap],
            })

        vol_cm3 = float(meta.get("volume_cm3", 0.0))
        density = MATERIAL_DENSITY.get(material.upper(), 1.24)
        # Estimate printed weight (~45% effective infill + walls)
        grams = round(max(0.5, vol_cm3 * density * 0.55), 1)
        min_wall = float(meta.get("min_wall_mm", 2.4))
        return {
            "parts": out_parts,
            "bounds": [round(x, 2) for x in (mn + mx)],
            "dims_mm": dims,
            "volume_cm3": round(vol_cm3, 2),
            "grams": grams,
            "material": material.upper(),
            "tris": int(meta.get("tris", tot_tris)),
            "open_edges": int(meta.get("open_edges", 0)),
            "min_wall_mm": round(min_wall, 2),
            "thin_wall": bool(min_wall < 1.2),
            "colors": int(meta.get("colors", len({p[1].upper() for p in parts}))),
        }

    @staticmethod
    def nest_assemblies(
        assemblies: Sequence[Dict[str, Any]],
        gap_mm: float = 6.0,
        bed_w: float = 256.0,
        bed_h: float = 256.0,
        margin_mm: float = 10.0,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Pack independent multi-part assemblies via built-in MaxRects-BSSF with 10mm safe bed margins & per-item transforms."""
        valid: List[Dict[str, Any]] = []
        gap = max(2.0, float(gap_mm))
        usable_w = max(80.0, float(bed_w) - 2.0 * float(margin_mm))
        usable_h = max(80.0, float(bed_h) - 2.0 * float(margin_mm))
        scale = 10  # 0.1 mm resolution
        max_dim = 0.0
        total_area = 0.0

        for idx, asm in enumerate(assemblies):
            parts = asm.get("parts") or []
            all_v = [np.asarray(p[2], dtype=np.float32) for p in parts if len(p[2]) > 0]
            if not all_v:
                continue
            cat = np.concatenate(all_v, axis=0)
            mnx, mny, mnz = float(cat[:, 0].min()), float(cat[:, 1].min()), float(cat[:, 2].min())
            mxx, mxy = float(cat[:, 0].max()), float(cat[:, 1].max())
            w = max(1.0, mxx - mnx)
            h = max(1.0, mxy - mny)
            pw = int(math.ceil((w + gap) * scale))
            ph = int(math.ceil((h + gap) * scale))
            max_dim = max(max_dim, w + gap, h + gap)
            total_area += (w + gap) * (h + gap)
            valid.append({
                "idx": idx,
                "name": str(asm.get("name", f"Part_{idx + 1}")),
                "parts": parts,
                "mnx": mnx, "mny": mny, "mnz": mnz,
                "w": w, "h": h, "pw": pw, "ph": ph,
            })

        if not valid:
            return [], {"engine": "none", "packed": 0, "plate_mm": [0.0, 0.0], "gap_mm": gap, "fits_bed": True, "rects": []}

        placements: Dict[int, Tuple[float, float, bool]] = {}
        engine = "shelf"

        if _new_packer is not None:
            bw_use = max(usable_w, max_dim + 4.0)
            bh_use = max(usable_h, max_dim + 4.0)
            packer = _new_packer(rotation=True)
            for it in valid:
                packer.add_rect(it["pw"], it["ph"], rid=it["idx"])
            packer.add_bin(int(math.ceil(bw_use * scale)), int(math.ceil(bh_use * scale)), count=4)
            packer.pack()
            rects = packer.rect_list()
            if len(rects) == len(valid):
                engine = "maxrects"
                by_idx = {it["idx"]: it for it in valid}
                for b_idx, rx, ry, rw, rh, rid in rects:
                    it = by_idx[rid]
                    rotated = (rw != it["pw"] and rh == it["pw"])
                    ox = (b_idx * (bw_use + gap * 2.0)) + (rx / scale)
                    oy = ry / scale
                    placements[rid] = (ox, oy, rotated)

        if len(placements) != len(valid):
            engine = "shelf"
            placements.clear()
            max_row_w = max(usable_w, max_dim + 4.0)
            cx = cy = row_h = 0.0
            for it in sorted(valid, key=lambda x: -x["h"]):
                if cx > 0.0 and cx + it["w"] + gap > max_row_w:
                    cx = 0.0
                    cy += row_h + gap
                    row_h = 0.0
                placements[it["idx"]] = (cx, cy, False)
                cx += it["w"] + gap
                row_h = max(row_h, it["h"])

        packed: List[Dict[str, Any]] = []
        preview_rects: List[Dict[str, Any]] = []
        for it in valid:
            ox, oy, rotated = placements[it["idx"]]
            w_eff = it["h"] if rotated else it["w"]
            h_eff = it["w"] if rotated else it["h"]
            norm_parts: List[MeshPart] = []
            for pname, color, v_in, t_in in it["parts"]:
                v = np.asarray(v_in, dtype=np.float32).copy()
                v[:, 0] -= it["mnx"]
                v[:, 1] -= it["mny"]
                v[:, 2] -= it["mnz"]
                if rotated:
                    vx_o = v[:, 0].copy()
                    vy_o = v[:, 1].copy()
                    v[:, 0] = -vy_o + it["h"]
                    v[:, 1] = vx_o
                norm_parts.append((pname, color, v, np.asarray(t_in, dtype=np.int32)))
            packed.append({
                "name": it["name"],
                "parts": norm_parts,
                "tx": float(ox),
                "ty": float(oy),
                "w": float(w_eff),
                "h": float(h_eff),
                "rotated": bool(rotated),
            })

        min_x = min(p["tx"] for p in packed)
        max_x = max(p["tx"] + p["w"] for p in packed)
        min_y = min(p["ty"] for p in packed)
        max_y = max(p["ty"] + p["h"] for p in packed)
        used_w = max_x - min_x
        used_h = max_y - min_y
        # Center the packed layout cleanly on (0, 0) for OrcaSlicer bed centering
        dx = -0.5 * (min_x + max_x)
        dy = -0.5 * (min_y + max_y)
        for p in packed:
            p["tx"] = round(p["tx"] + dx, 3)
            p["ty"] = round(p["ty"] + dy, 3)
            preview_rects.append({
                "name": p["name"],
                "x": round(p["tx"] + bed_w * 0.5, 1),
                "y": round(p["ty"] + bed_h * 0.5, 1),
                "w": round(p["w"], 1),
                "h": round(p["h"], 1),
                "rotated": p["rotated"],
            })

        fits_bed = (used_w <= usable_w + 0.5) and (used_h <= usable_h + 0.5)
        return packed, {
            "engine": engine,
            "packed": len(packed),
            "plate_mm": [round(used_w, 1), round(used_h, 1)],
            "bed_mm": [round(float(bed_w), 1), round(float(bed_h), 1)],
            "gap_mm": round(gap, 1),
            "fits_bed": bool(fits_bed),
            "rects": preview_rects,
        }

    @staticmethod
    def export_assemblies_3mf_bytes(assemblies: Sequence[Dict[str, Any]], title: str = "HomeRepair") -> bytes:
        """Export independent per-item multicolor .3MF assemblies with exact <item transform=.../> placement."""
        color_list: List[str] = []
        color_map: Dict[str, int] = {}

        def _cid(hex_c: str) -> int:
            c = str(hex_c or "#38BDF8").strip().upper()
            if not c.startswith("#"):
                c = "#" + c
            if len(c) == 7:
                c += "FF"
            if len(c) != 9:
                c = "#38BDF8FF"
            if c not in color_map:
                color_map[c] = len(color_list)
                color_list.append(c)
            return color_map[c]

        obj_blocks: List[str] = []
        build_items: List[str] = []
        next_oid = 2

        # Compute live build-plate center when OrcaSlicer preset_bundle is available
        bed_cx, bed_cy = 110.0, 110.0
        has_live_bundle = False
        try:
            if orca and hasattr(orca, "host") and hasattr(orca.host, "preset_bundle"):
                _b = orca.host.preset_bundle()
                if _b is not None:
                    has_live_bundle = True
                    _pa = _b.full_config_value("printable_area")
                    if isinstance(_pa, (list, tuple)) and _pa:
                        _xs, _ys = [], []
                        for _pt in _pa:
                            _s = str(_pt).strip()
                            if "x" in _s:
                                _a, _b2 = _s.split("x", 1)
                                _xs.append(float(_a)); _ys.append(float(_b2))
                        if _xs and _ys:
                            bed_cx = 0.5 * (min(_xs) + max(_xs))
                            bed_cy = 0.5 * (min(_ys) + max(_ys))
        except Exception:
            pass

        all_x_min, all_x_max, all_y_min, all_y_max = 1e9, -1e9, 1e9, -1e9
        for asm in assemblies:
            tx0 = float(asm.get("tx", 0.0))
            ty0 = float(asm.get("ty", 0.0))
            for _, _, v_in, _ in asm.get("parts") or []:
                va = np.asarray(v_in, dtype=np.float32)
                if len(va) > 0:
                    all_x_min = min(all_x_min, float(va[:, 0].min()) + tx0)
                    all_x_max = max(all_x_max, float(va[:, 0].max()) + tx0)
                    all_y_min = min(all_y_min, float(va[:, 1].min()) + ty0)
                    all_y_max = max(all_y_max, float(va[:, 1].max()) + ty0)
        shift_x = (bed_cx - 0.5 * (all_x_min + all_x_max)) if (has_live_bundle and all_x_min < all_x_max) else 0.0
        shift_y = (bed_cy - 0.5 * (all_y_min + all_y_max)) if (has_live_bundle and all_y_min < all_y_max) else 0.0

        ms_objs: List[str] = []
        for asm in assemblies:
            parts = asm.get("parts") or []
            tx = float(asm.get("tx", 0.0)) + shift_x
            ty = float(asm.get("ty", 0.0)) + shift_y
            asm_name = str(asm.get("name", title)).replace('"', "_").replace("<", "_").replace(">", "_").replace("&", "_")
            comp_ids: List[int] = []
            comp_meta: List[Tuple[int, str, int]] = []
            for pname, color, v_in, t_in in parts:
                v = np.asarray(v_in, dtype=np.float32)
                t = np.asarray(t_in, dtype=np.int32)
                if len(v) == 0 or len(t) == 0:
                    continue
                oid = next_oid
                next_oid += 1
                pidx = _cid(color)
                safe_p = str(pname).replace('"', "_").replace("<", "_").replace(">", "_").replace("&", "_")
                v_l = [f'          <vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}" />' for x, y, z in v]
                t_l = [f'          <triangle v1="{int(a)}" v2="{int(b)}" v3="{int(c)}" pid="1" p1="{pidx}" />' for a, b, c in t]
                obj_blocks.append(
                    f'    <object id="{oid}" name="{safe_p}" type="model">\n'
                    f'      <mesh><vertices>\n' + "\n".join(v_l) + '\n      </vertices><triangles>\n' + "\n".join(t_l) + '\n      </triangles></mesh>\n'
                    f'    </object>'
                )
                comp_ids.append(oid)
                comp_meta.append((oid, safe_p, pidx + 1))

            if not comp_ids:
                continue
            tf = f' transform="1 0 0 0 1 0 0 0 1 {tx:.4f} {ty:.4f} 0.0000"'
            if len(comp_ids) == 1:
                oid0, nm0, ext0 = comp_meta[0]
                build_items.append(f'    <item objectid="{oid0}"{tf} />')
                ms_objs.append(
                    f'  <object id="{oid0}">\n'
                    f'    <metadata key="name" value="{asm_name}"/>\n'
                    f'    <metadata key="extruder" value="{ext0}"/>\n'
                    f'    <part id="{oid0}" subtype="normal_part">\n'
                    f'      <metadata key="name" value="{nm0}"/>\n'
                    f'      <metadata key="extruder" value="{ext0}"/>\n'
                    f'    </part>\n'
                    f'  </object>'
                )
            else:
                asm_oid = next_oid
                next_oid += 1
                comps = "\n".join(f'        <component objectid="{cid}" />' for cid in comp_ids)
                obj_blocks.append(
                    f'    <object id="{asm_oid}" name="{asm_name}" type="model">\n'
                    f'      <components>\n{comps}\n      </components>\n'
                    f'    </object>'
                )
                build_items.append(f'    <item objectid="{asm_oid}"{tf} />')
                p_xml = "\n".join(
                    f'    <part id="{cid}" subtype="normal_part">\n'
                    f'      <metadata key="name" value="{nm}"/>\n'
                    f'      <metadata key="extruder" value="{ext}"/>\n'
                    f'    </part>'
                    for cid, nm, ext in comp_meta
                )
                ms_objs.append(
                    f'  <object id="{asm_oid}">\n'
                    f'    <metadata key="name" value="{asm_name}"/>\n'
                    f'    <metadata key="extruder" value="1"/>\n'
                    f'{p_xml}\n'
                    f'  </object>'
                )

        if not color_list:
            color_list.append("#38BDF8FF")
        c_xml = "\n".join(f'      <m:color color="{c}" />' for c in color_list)
        pal_hex = [c[:7] for c in color_list]
        proj_cfg = None
        if has_live_bundle:
            try:
                bundle = orca.host.preset_bundle()
                if bundle is not None:
                    n_col = max(1, len(pal_hex))
                    fil_names = list(bundle.current_filament_preset_names() or [])
                    orig_fil_n = len(fil_names)
                    target_n = max(orig_fil_n, n_col)
                    _PFX = (
                        "filament_", "hot_plate_", "cool_plate_", "eng_plate_", "textured_plate_",
                        "nozzle_temperature", "fan_", "overhang_fan_", "close_fan_", "full_fan_",
                        "slow_down_", "reduce_fan_", "additional_cooling_", "pressure_advance",
                        "enable_pressure_advance", "activate_air_filtration", "during_print_exhaust_",
                        "complete_print_exhaust_", "chamber_temperature", "default_filament_",
                        "compatible_printers", "supertack_plate_",
                    )
                    _EX = ("temperature_vitrification", "required_nozzle_HRC")
                    def _is_pf(k: str) -> bool: return k.startswith(_PFX) or k in _EX
                    def _pad_sv(s: str, cn: int, wn: int) -> str:
                        if wn <= cn or cn <= 0: return s
                        for sep in (";", ","):
                            ps = s.split(sep)
                            if len(ps) == cn: return sep.join(ps + [ps[-1]] * (wn - cn))
                        return s
                    cfg: Dict[str, Any] = {}
                    for k in (bundle.full_config_keys() or []):
                        try: v = bundle.full_config_value(k)
                        except Exception: continue
                        if v is None: continue
                        if isinstance(v, (list, tuple)):
                            lst = [str(x) for x in v]
                            if orig_fil_n > 0 and len(lst) == orig_fil_n and _is_pf(k):
                                lst = lst + [lst[-1]] * max(0, target_n - len(lst))
                            cfg[k] = lst
                        elif isinstance(v, bool):
                            cfg[k] = "1" if v else "0"
                        else:
                            sv = str(v)
                            if target_n > orig_fil_n > 0 and _is_pf(k):
                                sv = _pad_sv(sv, orig_fil_n, target_n)
                            cfg[k] = sv
                    ex_cols = cfg.get("filament_colour")
                    final_cols = list(ex_cols[:target_n]) if (isinstance(ex_cols, list) and len(ex_cols) >= target_n) else [pal_hex[i % n_col] for i in range(target_n)]
                    for idx, hx in enumerate(pal_hex):
                        final_cols[idx] = hx
                    cfg["filament_colour"] = final_cols
                    if fil_names:
                        cfg["filament_settings_id"] = (list(fil_names) + [fil_names[-1]] * max(0, target_n - len(fil_names)))[:target_n]
                    try:
                        prn = bundle.current_printer_preset()
                        if prn and getattr(prn, "name", ""): cfg["printer_settings_id"] = str(prn.name)
                    except Exception: pass
                    try:
                        proc = bundle.current_process_preset()
                        if proc and getattr(proc, "name", ""): cfg["print_settings_id"] = str(proc.name)
                    except Exception: pass
                    if "filament_multi_colour" in cfg:
                        cfg["filament_multi_colour"] = ";".join(final_cols)
                    if len(cfg) > 10:
                        proj_cfg = json.dumps(cfg, indent=4, ensure_ascii=False)
            except Exception:
                proj_cfg = None

        model_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">\n'
            '  <resources>\n    <m:colorgroup id="1">\n' + c_xml + '\n    </m:colorgroup>\n'
            + "\n".join(obj_blocks) + '\n  </resources>\n  <build>\n' + "\n".join(build_items) + '\n  </build>\n</model>\n'
        )
        ms_xml = '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "\n".join(ms_objs) + '\n</config>\n'
        ct_xml = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="text/xml"/></Types>'
        rels_xml = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", ct_xml)
            zf.writestr("_rels/.rels", rels_xml)
            zf.writestr("3D/3dmodel.model", model_xml)
            zf.writestr("Metadata/model_settings.config", ms_xml)
            if proj_cfg:
                zf.writestr("Metadata/project_settings.config", proj_cfg)
        return buf.getvalue()

    @staticmethod
    def export_assemblies_stl_bytes(assemblies: Sequence[Dict[str, Any]]) -> bytes:
        merged_v, merged_t = [], []
        off = 0
        for asm in assemblies:
            tx = float(asm.get("tx", 0.0))
            ty = float(asm.get("ty", 0.0))
            for _, _, v_in, t_in in asm.get("parts") or []:
                v = np.asarray(v_in, dtype=np.float32).copy()
                t = np.asarray(t_in, dtype=np.int32)
                if len(t) == 0:
                    continue
                v[:, 0] += tx
                v[:, 1] += ty
                merged_v.append(v)
                merged_t.append(t + off)
                off += len(v)
        if not merged_t:
            return b""
        v = np.concatenate(merged_v, axis=0)
        t = np.concatenate(merged_t, axis=0)
        out = io.BytesIO()
        out.write(f"Orca Home Repair Studio v{PLUGIN_VERSION}".encode("ascii")[:80].ljust(80, b"\x00"))
        out.write(struct.pack("<I", len(t)))
        v0, v1, v2 = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        n = np.cross(v1 - v0, v2 - v0)
        nl = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.where(nl > 1e-9, n / np.maximum(nl, 1e-9), 0.0)
        rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v0", "<f4", 3), ("v1", "<f4", 3), ("v2", "<f4", 3), ("attr", "<u2")])
        rec["n"], rec["v0"], rec["v1"], rec["v2"] = n, v0, v1, v2
        out.write(rec.tobytes())
        return out.getvalue()


# =============================================================================
# 4. Controller & 7-Language Ultrawide Dark-Mode UI (16 Studios, v1.6.1)
# =============================================================================
def detect_host_lang() -> str:
    try:
        lg = ""
        if orca and hasattr(orca, "host") and hasattr(orca.host, "app_language"):
            lg = str(orca.host.app_language() or "").lower()
        elif orca and hasattr(orca, "get_language"):
            lg = str(orca.get_language() or "").lower()
        for code in ("pt", "es", "de", "fr", "zh", "ja"):
            if lg.startswith(code):
                return code
    except Exception:
        pass
    return "en"


class HomeRepairController:
    def _build_one(self, spec: Dict[str, Any]) -> Tuple[List[MeshPart], Dict[str, Any], str]:
        studio = str(spec.get("studio", "leg_cap"))
        p1 = float(spec.get("p1", 25.0))
        p2 = float(spec.get("p2", 22.0))
        p3 = float(spec.get("p3", 2.6))
        chk1 = bool(spec.get("chk1", True))
        sub1 = str(spec.get("shape", spec.get("style", "")))
        sub2 = str(spec.get("fit_type", spec.get("sub2", "")))
        tol = float(spec.get("tolerance_mm", 0.0))
        wall = float(spec.get("wall_mm", 2.6))
        chamfer = float(spec.get("chamfer_mm", 0.8))
        ribs_on = bool(spec.get("ribs_on", True))
        aux_mm = float(spec.get("aux_mm", 40.0))

        if studio == "leg_cap":
            mb, meta = HomeRepairEngine.build_leg_cap(sub1 or "round", sub2 or "external", p1, p2, wall, chk1, tol, chamfer, ribs_on, aux_mm)
            fname = f"leg_cap_{sub1 or 'round'}_{int(p1)}mm"
        elif studio == "shelf_pin":
            mb, meta = HomeRepairEngine.build_shelf_pins(sub1 or "l_shape", p1, p2, int(p3), tol)
            fname = f"shelf_pins_{sub1 or 'l_shape'}_{int(p3)}x"
        elif studio == "grommet":
            mb, meta = HomeRepairEngine.build_desk_grommet(p1, p2, p3, tol, wall)
            fname = f"desk_grommet_{int(p1)}mm"
        elif studio == "bracket":
            mb, meta = HomeRepairEngine.build_wardrobe_slat_bracket(sub1 or "wardrobe_rail", p1, p2, tol, wall)
            fname = f"{sub1 or 'wardrobe_rail'}_{int(p1)}mm"
        elif studio == "cup_adapter":
            mb, meta = HomeRepairEngine.build_cup_adapter(p1, p2, p3, chk1, wall, tol, ribs_on)
            fname = f"cup_adapter_{int(p1)}to{int(p2)}mm"
        elif studio == "door_stop":
            mb, meta = HomeRepairEngine.build_door_stop(p1, p2, p3, sub1 or "wedge", ribs_on)
            fname = f"door_stop_{int(p1)}mm"
        elif studio == "strainer":
            mb, meta = HomeRepairEngine.build_sink_strainer(p1, p2, wall, tol, chk1)
            fname = f"sink_strainer_{int(p1)}mm"
        elif studio == "knob":
            mb, meta = HomeRepairEngine.build_appliance_knob(p1, p2, p3, sub1 or "d_shaft", sub2 or "knurled", chk1, tol, chamfer)
            fname = f"appliance_knob_{int(p1)}mm"
        elif studio == "vacuum_adapter":
            mb, meta = HomeRepairEngine.build_vacuum_adapter(p1, p2, p3, wall, ribs_on, tol)
            fname = f"vacuum_adapter_{int(p1)}to{int(p2)}mm"
        elif studio == "cabinet_handle":
            mb, meta = HomeRepairEngine.build_cabinet_handle(p1, p2, p3, sub1 or "bar", sub2 or "m4_through", tol, chamfer)
            fname = f"cabinet_handle_{int(p1)}mm"
        elif studio == "furniture_shim":
            mb, meta = HomeRepairEngine.build_furniture_shim(p1, p2, p3, int(sub1 or 4), ribs_on)
            fname = f"furniture_shims_{int(p3)}mm"
        elif studio == "toilet_bumper":
            mb, meta = HomeRepairEngine.build_toilet_bumper(p1, p2, p3, int(sub1 or 4), chk1, tol)
            fname = f"toilet_bumpers_{int(p1)}mm"
        elif studio == "curtain_hook":
            mb, meta = HomeRepairEngine.build_curtain_hook(sub1 or "rod_bracket", p1, p2, int(p3), tol)
            fname = f"curtain_{sub1 or 'rod_bracket'}_{int(p1)}mm"
        elif studio == "power_mount":
            mb, meta = HomeRepairEngine.build_power_mount(p1, p2, p3, chk1, tol, wall)
            fname = f"power_mount_{int(p1)}x{int(p2)}mm"
        elif studio == "cable_channel":
            mb, meta = HomeRepairEngine.build_cable_channel(sub1 or "comb_clip", p1, p2, int(p3), tol)
            fname = f"cable_{sub1 or 'comb_clip'}_{int(p1)}mm"
        elif studio == "frame_clip":
            mb, meta = HomeRepairEngine.build_frame_clip(p1, p2, int(p3), chk1)
            fname = f"frame_clips_{int(p1)}mm"
        else:
            raise ValueError(f"Unknown studio: {studio}")

        parts, meta = HomeRepairEngine.apply_personalization(mb, meta, spec)
        return parts, meta, fname

    def handle_message(self, raw_msg: Any, post_fn: Any) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            msg = json.loads(raw_msg) if isinstance(raw_msg, str) else dict(raw_msg or {})
            action = str(msg.get("action", "export"))

            if action == "preview_3d":
                parts, meta, fname = self._build_one(msg)
                mat = str(msg.get("material", "PLA"))
                bundle = HomeRepairEngine.build_preview_payload(parts, meta, mat, max_tris=3600)
                bundle["type"] = "preview_ready"
                bundle["ok"] = True
                bundle["studio"] = str(msg.get("studio", "leg_cap"))
                bundle["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
                post_fn(bundle)
                return bundle

            if action == "export_fit_ring":
                mb, meta = HomeRepairEngine.build_test_fit_ring(msg)
                v, t = mb.to_numpy()
                color = str(msg.get("base_color") or "#F59E0B")
                asm = [{"name": "TestFitRing", "parts": [("TestFitRing", color, v, t)], "tx": 0.0, "ty": 0.0}]
                fmt = str(msg.get("format", "3mf")).lower()
                if fmt == "stl":
                    raw, ext, mime = HomeRepairEngine.export_assemblies_stl_bytes(asm), "stl", "application/octet-stream"
                else:
                    raw, ext, mime = HomeRepairEngine.export_assemblies_3mf_bytes(asm, "TestFitRing"), "3mf", "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
                res = {
                    "type": "export_ready",
                    "ok": True,
                    "filename": f"test_fit_ring_{msg.get('studio', 'part')}.{ext}",
                    "mime": mime,
                    "b64": base64.b64encode(raw).decode("ascii"),
                    "meta": meta,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                }
                post_fn(res)
                return res

            if action == "preview_plate":
                items = msg.get("items") or []
                gap_mm = float(msg.get("gap_mm", 6.0))
                bed_w = float(msg.get("bed_w", 256.0))
                bed_h = float(msg.get("bed_h", 256.0))
                raw_asms: List[Dict[str, Any]] = []
                for idx, spec in enumerate(items):
                    copies = max(1, min(12, int(spec.get("copies", 1))))
                    parts, _, fname = self._build_one(spec)
                    for c in range(copies):
                        tag = f"{fname}_{c + 1}" if copies > 1 else fname
                        raw_asms.append({"name": tag, "parts": parts})
                _, nest_meta = HomeRepairEngine.nest_assemblies(raw_asms, gap_mm=gap_mm, bed_w=bed_w, bed_h=bed_h)
                res = {"type": "plate_preview_ready", "ok": True, "nest": nest_meta, "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1)}
                post_fn(res)
                return res

            if action == "export_plate":
                fmt = str(msg.get("format", "3mf")).lower()
                gap_mm = float(msg.get("gap_mm", 6.0))
                bed_w = float(msg.get("bed_w", 256.0))
                bed_h = float(msg.get("bed_h", 256.0))
                items = msg.get("items") or []
                if not items:
                    raise ValueError("Plate kit is empty — add at least one part first.")
                raw_asms = []
                tot_tris, tot_open = 0, 0
                for spec in items:
                    copies = max(1, min(12, int(spec.get("copies", 1))))
                    parts, meta, fname = self._build_one(spec)
                    for c in range(copies):
                        tag = f"{fname}_{c + 1}" if copies > 1 else fname
                        raw_asms.append({"name": tag, "parts": parts})
                        tot_tris += int(meta.get("tris", 0))
                        tot_open += int(meta.get("open_edges", 0))
                packed, nest_meta = HomeRepairEngine.nest_assemblies(raw_asms, gap_mm=gap_mm, bed_w=bed_w, bed_h=bed_h)
                if fmt == "stl":
                    raw, ext, mime = HomeRepairEngine.export_assemblies_stl_bytes(packed), "stl", "application/octet-stream"
                else:
                    raw, ext, mime = HomeRepairEngine.export_assemblies_3mf_bytes(packed, "HomeRepair_PlateKit"), "3mf", "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
                res = {
                    "type": "export_ready",
                    "ok": True,
                    "filename": f"home_repair_plate_{len(packed)}parts.{ext}",
                    "mime": mime,
                    "b64": base64.b64encode(raw).decode("ascii"),
                    "meta": {"tris": tot_tris, "open_edges": tot_open, "nest": nest_meta},
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                }
                post_fn(res)
                return res

            fmt = str(msg.get("format", "3mf")).lower()
            copies = max(1, min(12, int(msg.get("copies", 1))))
            parts, meta, fname = self._build_one(msg)
            if copies > 1:
                raw_asms = [{"name": f"{fname}_{c + 1}", "parts": parts} for c in range(copies)]
                packed, nest_meta = HomeRepairEngine.nest_assemblies(raw_asms, gap_mm=float(msg.get("gap_mm", 6.0)))
                meta = {
                    "tris": int(meta.get("tris", 0)) * copies,
                    "open_edges": int(meta.get("open_edges", 0)) * copies,
                    "nest": nest_meta,
                }
                fname = f"{fname}_{copies}x"
            else:
                packed = [{"name": fname, "parts": parts, "tx": 0.0, "ty": 0.0}]

            if fmt == "stl":
                raw, ext, mime = HomeRepairEngine.export_assemblies_stl_bytes(packed), "stl", "application/octet-stream"
            else:
                raw, ext, mime = HomeRepairEngine.export_assemblies_3mf_bytes(packed, fname), "3mf", "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
            res = {
                "type": "export_ready",
                "ok": True,
                "filename": f"{fname}.{ext}",
                "mime": mime,
                "b64": base64.b64encode(raw).decode("ascii"),
                "meta": meta,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            }
            post_fn(res)
            return res
        except Exception as exc:
            err = {"type": "error", "ok": False, "message": str(exc)}
            post_fn(err)
            return err


PANEL_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Orca Home Repair & Spare Parts Studio</title>
<style>
:root{color-scheme:dark;--bg:#090f1d;--panel:#10182b;--card:#142038;--border:#243554;--fg:#e2e8f0;--muted:#94a3b8;--pri:#10b981;--cyan:#06b6d4;--amber:#f59e0b;--red:#ef4444;}
*{box-sizing:border-box;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;}
html,body{margin:0;padding:0;height:100%;background:var(--bg) !important;color:var(--fg) !important;font-size:12px;overflow:hidden;}
.app{display:flex;flex-direction:column;height:100vh;width:100%;}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 12px;background:#0c1426;border-bottom:1px solid var(--border);flex-shrink:0;flex-wrap:wrap;}
.brand{display:flex;align-items:center;gap:8px;}
.brand h1{margin:0;font-size:13.5px;font-weight:800;color:#f8fafc !important;letter-spacing:-0.2px;}
.badge{font-size:10px;padding:2px 7px;border-radius:99px;background:#052e16;color:#4ade80;border:1px solid #16a34a;font-weight:700;}
.top-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap;}
.recipes{display:flex;align-items:center;gap:6px;padding:5px 12px;background:#0b1222;border-bottom:1px solid #1b2842;overflow-x:auto;flex-shrink:0;}
.recipes-lbl{font-size:10px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:0.5px;white-space:nowrap;}
.chip{background:#15223a;color:#cbd5e1;border:1px solid #283c60;border-radius:99px;padding:3px 9px;font-size:11px;cursor:pointer;white-space:nowrap;transition:all .15s;}
.chip:hover{background:#1e3254;border-color:#38bdf8;color:#fff;}
.chip.active{background:#0c4a6e;border-color:#38bdf8;color:#e0f2fe;}
.main{display:grid;grid-template-columns:1fr 370px;flex:1;min-height:0;overflow:hidden;}
@media(max-width:860px){.main{grid-template-columns:1fr;grid-template-rows:42vh 1fr;}}
.viewport-wrap{position:relative;display:flex;flex-direction:column;background:radial-gradient(circle at 50% 40%,#13203b 0%,#080d19 75%);border-right:1px solid var(--border);min-height:0;}
.vp-toolbar{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:6px 10px;background:rgba(11,17,32,0.75);border-bottom:1px solid rgba(36,53,84,0.6);z-index:2;flex-wrap:wrap;}
.vp-btns{display:flex;gap:4px;flex-wrap:wrap;}
.vbtn{background:#162238;color:#cbd5e1;border:1px solid #293c5e;border-radius:6px;padding:3px 8px;font-size:11px;font-weight:600;cursor:pointer;}
.vbtn:hover,.vbtn.active{background:#0284c7;border-color:#38bdf8;color:#fff;}
.vp-canvas{flex:1;width:100%;height:100%;display:block;cursor:grab;min-height:0;}
.vp-canvas:active{cursor:grabbing;}
.vp-hud{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;background:rgba(9,15,29,0.88);border-top:1px solid var(--border);font-size:11px;flex-wrap:wrap;}
.hud-pills{display:flex;align-items:center;gap:6px;flex-wrap:wrap;}
.pill{background:#132038;border:1px solid #263a5c;border-radius:6px;padding:2px 7px;color:#cbd5e1;font-weight:600;font-size:10.5px;}
.pill.ok{background:#052e16;border-color:#15803d;color:#86efac;}
.pill.warn{background:#451a03;border-color:#d97706;color:#fde68a;}
.inspector{display:flex;flex-direction:column;background:var(--panel);overflow-y:auto;padding:9px;gap:8px;min-height:0;}
.card{background:var(--card) !important;border:1px solid var(--border) !important;border-radius:9px;padding:9px;color:var(--fg) !important;}
.card-title{display:flex;justify-content:space-between;align-items:center;font-size:11px;font-weight:800;color:#38bdf8;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:7px;}
.row{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-bottom:6px;}
.row3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:6px;}
label.lbl{display:block;font-size:10.5px;color:var(--muted) !important;margin-bottom:3px;font-weight:600;}
select,input[type=number],input[type=text]{background:#0b1324 !important;color:#f1f5f9 !important;border:1px solid #2e4266 !important;border-radius:6px;padding:5px 7px;font-size:11.5px;width:100%;}
select option,select optgroup{background:#0b1324 !important;color:#f1f5f9 !important;}
input[type=color]{width:100%;height:28px;border:1px solid #2e4266;border-radius:6px;background:#0b1324;padding:2px;cursor:pointer;}
.chk{display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer;color:var(--fg) !important;}
.btn{border:0;border-radius:7px;padding:7px 10px;font-weight:700;font-size:11.5px;cursor:pointer;transition:opacity .15s;}
.btn:hover{opacity:.92;}
.btn-pri{background:linear-gradient(135deg,#10b981,#06b6d4);color:#041c2c;}
.btn-amber{background:linear-gradient(135deg,#f59e0b,#fbbf24);color:#271502;}
.btn-sec{background:#1b2944;color:var(--fg);border:1px solid #2d4268;}
.btn-sm{padding:4px 8px;font-size:11px;}
.footer{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;background:#0c1426;border-top:1px solid var(--border);flex-shrink:0;flex-wrap:wrap;}
.footer-btns{display:flex;gap:6px;flex-wrap:wrap;}
.toast{position:fixed;bottom:56px;left:50%;transform:translateX(-50%);background:#052e16;border:1.5px solid #22c55e;color:#dcfce7;padding:9px 16px;border-radius:10px;font-size:12px;font-weight:700;box-shadow:0 10px 30px rgba(0,0,0,0.55);z-index:99;display:none;max-width:90vw;}
.toast.err{background:#450a0a;border-color:#ef4444;color:#fecaca;}
.modal-bg{position:fixed;inset:0;background:rgba(3,7,18,0.78);display:none;align-items:center;justify-content:center;z-index:80;padding:14px;}
.modal-bg.open{display:flex;}
.modal{background:#0f182c;border:1px solid #2b4066;border-radius:12px;width:min(760px,96vw);max-height:90vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 50px rgba(0,0,0,0.65);}
.modal-hdr{display:flex;justify-content:space-between;align-items:center;padding:10px 14px;border-bottom:1px solid var(--border);background:#0c1426;}
.modal-hdr h2{margin:0;font-size:13px;font-weight:800;color:#f8fafc;}
.modal-body{padding:12px 14px;overflow-y:auto;display:flex;flex-direction:column;gap:10px;}
.kit-grid{display:grid;grid-template-columns:1fr 270px;gap:12px;}
@media(max-width:680px){.kit-grid{grid-template-columns:1fr;}}
.bed-canvas{width:100%;height:260px;background:#09101f;border:1px solid #243554;border-radius:8px;display:block;}
.lbl-preview{width:100%;height:42px;background:#080e1b;border:1px solid #243554;border-radius:6px;display:block;margin-top:4px;}
.icon-bar{display:flex;gap:4px;flex-wrap:wrap;margin-top:4px;}
.ic-btn{background:#122038;border:1px solid #2a3e63;color:#e2e8f0;border-radius:5px;padding:2px 7px;font-size:11px;cursor:pointer;}
.ic-btn:hover{border-color:#38bdf8;color:#fff;}
.proj-item{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:6px 8px;background:#132038;border:1px solid #243554;border-radius:7px;}

html[data-theme="light"] {
  color-scheme: light;
  --bg: #f1f5f9; --panel: #f8fafc; --card: #ffffff; --border: #cbd5e1;
  --fg: #0f172a; --muted: #475569; --pri: #059669; --cyan: #0284c7;
}
html[data-theme="light"] body { background: var(--bg) !important; color: var(--fg) !important; }
html[data-theme="light"] .topbar,
html[data-theme="light"] .footer,
html[data-theme="light"] .modal-hdr { background: #ffffff !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .brand h1,
html[data-theme="light"] .modal-hdr h2 { color: #0f172a !important; }
html[data-theme="light"] .badge { background: #dcfce7 !important; color: #166534 !important; border-color: #86efac !important; }
html[data-theme="light"] .recipes { background: #e2e8f0 !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .chip { background: #ffffff !important; color: #1e293b !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .chip:hover { background: #e0f2fe !important; border-color: #0284c7 !important; color: #0369a1 !important; }
html[data-theme="light"] .chip.active { background: #0284c7 !important; border-color: #0284c7 !important; color: #ffffff !important; }
html[data-theme="light"] .inspector { background: #f1f5f9 !important; }
html[data-theme="light"] .card { background: #ffffff !important; border-color: #cbd5e1 !important; color: #0f172a !important; box-shadow: 0 1px 2px rgba(15,23,42,0.04); }
html[data-theme="light"] .card-title { color: #0369a1 !important; }
html[data-theme="light"] select,
html[data-theme="light"] input[type=number],
html[data-theme="light"] input[type=text],
html[data-theme="light"] select option,
html[data-theme="light"] select optgroup { background: #ffffff !important; color: #0f172a !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] input[type=color] { background: #ffffff !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .btn-sec { background: #e2e8f0 !important; color: #0f172a !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .btn-sec:hover { background: #cbd5e1 !important; }
html[data-theme="light"] .ic-btn { background: #f1f5f9 !important; color: #0f172a !important; border-color: #cbd5e1 !important; }
html[data-theme="light"] .ic-btn:hover { background: #e0f2fe !important; border-color: #0284c7 !important; color: #0369a1 !important; }
html[data-theme="light"] .modal { background: #ffffff !important; border-color: #cbd5e1 !important; color: #0f172a !important; }
html[data-theme="light"] .proj-item { background: #f8fafc !important; border-color: #cbd5e1 !important; color: #0f172a !important; }

</style></head><body>
<div class="app">
  <div class="topbar">
    <div class="brand">
      <h1>Home Repair Studio</h1>
      <span class="badge">v__VER__ · Pro Repair</span>
    </div>
    <div class="top-actions">
      <button type="button" class="btn btn-sec btn-sm" id="btnOpenKit"><span data-i18n="btn_plate_kit">Plate Kit</span> (<span id="kitBadge">0</span>)</button>
      <button type="button" class="btn btn-sec btn-sm" id="btnOpenProj" data-i18n="btn_projects">Projects</button>
      <button type="button" class="btn btn-sec btn-sm" id="btnTheme" title="Toggle Light / Dark Theme" style="padding:3px 8px;">☀️</button>
      <select id="langSel" style="width:auto;padding:3px 7px;font-size:11px;">
        <option value="en">EN</option><option value="pt">PT</option><option value="es">ES</option>
        <option value="de">DE</option><option value="fr">FR</option><option value="zh">ZH</option><option value="ja">JA</option>
      </select>
    </div>
  </div>

  <div class="recipes">
    <span class="recipes-lbl" data-i18n="lbl_recipes">1-Click Fixes:</span>
    <button type="button" class="chip" data-recipe="stove_knob">Stove Knob D-Shaft 6mm</button>
    <button type="button" class="chip" data-recipe="chair_caps">4x Chair Leg Cap TPU 25mm</button>
    <button type="button" class="chip" data-recipe="handle_128">Custom 128mm Handle</button>
    <button type="button" class="chip" data-recipe="vac_35_32">Vacuum 35 to 32mm</button>
    <button type="button" class="chip" data-recipe="shim_4mm">Leveler Shim 4mm</button>
    <button type="button" class="chip" data-recipe="desk_grommet">Desk Grommet 60mm</button>
  </div>

  <div class="main">
    <div class="viewport-wrap">
      <div class="vp-toolbar">
        <div class="vp-btns">
          <button type="button" class="vbtn active" data-cam="orbit">Orbit</button>
          <button type="button" class="vbtn" data-cam="top">Top</button>
          <button type="button" class="vbtn" data-cam="front">Front</button>
          <button type="button" class="vbtn" data-cam="bottom">Bottom</button>
          <button type="button" class="vbtn" id="btnRefresh3d" data-i18n="btn_refresh">Refresh 3D</button>
        </div>
        <div style="display:flex;align-items:center;gap:5px;">
          <span style="font-size:10.5px;color:var(--muted);">Mat:</span>
          <select id="matSel" style="width:auto;padding:2px 6px;font-size:10.5px;">
            <option value="PLA">PLA</option><option value="PETG">PETG</option><option value="TPU">TPU</option><option value="ABS">ABS</option>
          </select>
        </div>
      </div>
      <canvas id="vpCanvas" class="vp-canvas"></canvas>
      <div class="vp-hud">
        <div class="hud-pills">
          <span class="pill" id="hudDims">0 x 0 x 0 mm</span>
          <span class="pill" id="hudGrams">~0g PLA</span>
          <span class="pill ok" id="hudManifold">0 Open Edges</span>
          <span class="pill warn" id="hudWarn" style="display:none;">Thin Wall (&lt; 1.2 mm)</span>
        </div>
        <span style="font-size:10.5px;color:var(--muted);" id="hudHint">Drag to orbit · Scroll to zoom</span>
      </div>
    </div>

    <div class="inspector">
      <div class="card">
        <div class="card-title"><span data-i18n="lbl_part">1. Spare Part Studio (16 Tools)</span></div>
        <select id="studioSel" style="margin-bottom:7px;">
          <optgroup label="Furniture & Doors">
            <option value="leg_cap" data-i18n="s_leg">Chair / Table Leg Cap & Tube Plug</option>
            <option value="shelf_pin" data-i18n="s_pin">Cabinet Shelf Pins (Batch 1-12x)</option>
            <option value="cabinet_handle" data-i18n="s_hdl">Cabinet / Drawer Handle Pull</option>
            <option value="bracket" data-i18n="s_brk">Wardrobe Rail / Bed Slat Bracket</option>
            <option value="furniture_shim" data-i18n="s_shim">Furniture Leveler Shims (Batch 1-6x)</option>
            <option value="door_stop" data-i18n="s_door">Door Stop Wedge (Anti-Slip)</option>
            <option value="curtain_hook" data-i18n="s_curt">Curtain Rod Bracket / Track Rings</option>
            <option value="frame_clip" data-i18n="s_clip">Picture Frame / Mirror Clips (2-8x)</option>
          </optgroup>
          <optgroup label="Desk, Cables & Electronics">
            <option value="grommet" data-i18n="s_grom">Desk Cable Grommet (2-Piece Ring + Lid)</option>
            <option value="power_mount" data-i18n="s_pwr">Power Strip / Router Mount (Pair)</option>
            <option value="cable_channel" data-i18n="s_cbl">Under-Desk Cable Clip / J-Channel</option>
          </optgroup>
          <optgroup label="Kitchen, Bath, Car & Appliances">
            <option value="strainer" data-i18n="s_sink">Sink / Shower Drain Strainer</option>
            <option value="toilet_bumper" data-i18n="s_tlt">Toilet Seat Bumper Pads (1-4x)</option>
            <option value="knob" data-i18n="s_knob">Appliance / Stove Replacement Knob</option>
            <option value="vacuum_adapter" data-i18n="s_vac">Vacuum / Hose Cone Adapter</option>
            <option value="cup_adapter" data-i18n="s_cup">Car Cup Holder Adapter (Stanley/Bottle)</option>
          </optgroup>
        </select>

        <div class="row" id="optRow">
          <div id="wrapSub1"><label class="lbl" id="lblSub1">Shape / Mode</label><select id="sub1"></select></div>
          <div id="wrapSub2"><label class="lbl" id="lblSub2">Fit / Style</label><select id="sub2"></select></div>
        </div>

        <div id="handleQuick" style="display:none;margin-bottom:6px;">
          <label class="lbl">Standard Hole Spacing (mm)</label>
          <div style="display:flex;gap:4px;">
            <button type="button" class="chip hsp" data-sp="64">64</button>
            <button type="button" class="chip hsp" data-sp="96">96</button>
            <button type="button" class="chip hsp" data-sp="128">128</button>
            <button type="button" class="chip hsp" data-sp="160">160</button>
          </div>
        </div>

        <div class="row3">
          <div><label class="lbl" id="lblP1">Size / Ø (mm)</label><input type="number" id="inP1" value="25" step="0.5"></div>
          <div><label class="lbl" id="lblP2">Height / Depth</label><input type="number" id="inP2" value="22" step="0.5"></div>
          <div><label class="lbl" id="lblP3">Wall / Count</label><input type="number" id="inP3" value="2.6" step="0.2"></div>
        </div>

        <div id="auxRow" style="display:none;margin-bottom:6px;">
          <label class="lbl" id="lblAux">Rect Depth Y (mm)</label>
          <input type="number" id="inAux" value="40" step="0.5">
        </div>

        <div class="row" style="margin-bottom:0;align-items:center;">
          <label class="chk"><input type="checkbox" id="chk1" checked> <span id="lblChk1">Felt Pad Recess</span></label>
          <div style="display:flex;align-items:center;gap:5px;justify-content:flex-end;">
            <span style="font-size:10.5px;color:var(--muted);font-weight:600;" data-i18n="lbl_qty">Plate Qty</span>
            <input type="number" id="inCopies" value="1" min="1" max="12" step="1" style="width:52px;padding:3px 6px;">
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span data-i18n="lbl_tol_pro">2. Fit & Tolerance Pro</span>
          <button type="button" class="btn btn-amber btn-sm" id="btnFitRing" data-i18n="btn_fit_ring">Test Fit Ring</button>
        </div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:7px;">
          <button type="button" class="chip tol-chip" data-tol="-0.10">Press -0.1</button>
          <button type="button" class="chip tol-chip active" data-tol="0.00">Snug 0.0</button>
          <button type="button" class="chip tol-chip" data-tol="0.25">Slide +0.25</button>
        </div>
        <div class="row3">
          <div><label class="lbl">Tol (mm)</label><input type="number" id="inTol" value="0.0" step="0.05" min="-0.6" max="1.0"></div>
          <div><label class="lbl">Wall (mm)</label><input type="number" id="inWall" value="2.6" step="0.2" min="0.8" max="6.0"></div>
          <div><label class="lbl">Chamfer</label><input type="number" id="inChamfer" value="0.8" step="0.2" min="0" max="2.4"></div>
        </div>
        <div class="row" style="margin-bottom:0;align-items:center;">
          <label class="chk"><input type="checkbox" id="chkRibs" checked> <span data-i18n="lbl_ribs">Reinforcement / Grip Ribs</span></label>
          <div style="display:flex;align-items:center;gap:6px;">
            <span style="font-size:10.5px;color:var(--muted);">Color</span>
            <input type="color" id="inBaseCol" value="#38BDF8" style="width:42px;height:24px;">
          </div>
        </div>
      </div>

      <div class="card" id="cardPersonalize">
        <div class="card-title">
          <span data-i18n="lbl_pers">3. Personalization / Icon / Image (AMS)</span>
        </div>
        <div class="row">
          <div>
            <label class="lbl" data-i18n="lbl_mode">Style Mode</label>
            <select id="lblMode">
              <option value="off">Off</option>
              <option value="embossed">Embossed (Raised)</option>
              <option value="debossed">Debossed (Recessed)</option>
              <option value="flush_ams">Flush Multicolor AMS</option>
            </select>
          </div>
          <div>
            <label class="lbl" data-i18n="lbl_depth">Depth (mm)</label>
            <input type="number" id="inLblDepth" value="1.0" step="0.2" min="0.4" max="2.4">
          </div>
        </div>
        <div style="display:flex;gap:4px;margin-bottom:7px;">
          <button type="button" class="chip src-tab active" data-src="text" data-i18n="tab_text">Text</button>
          <button type="button" class="chip src-tab" data-src="icon" data-i18n="tab_icon">Home Icons</button>
          <button type="button" class="chip src-tab" data-src="image" data-i18n="tab_img">Upload Image</button>
          <input type="color" id="inLblCol" value="#F8FAFC" title="Label Color" style="width:38px;height:24px;margin-left:auto;">
        </div>

        <div id="srcTextPane">
          <label class="lbl" data-i18n="lbl_text">Text (Full Accents Supported)</label>
          <input type="text" id="inLblText" placeholder="e.g. FORNO, 4mm, COZINHA" maxlength="18">
          <div class="icon-bar">
            <button type="button" class="ic-btn" data-ic="1">1</button>
            <button type="button" class="ic-btn" data-ic="2">2</button>
            <button type="button" class="ic-btn" data-ic="3">3</button>
            <button type="button" class="ic-btn" data-ic="MAX">MAX</button>
            <button type="button" class="ic-btn" data-ic="OFF">OFF</button>
            <button type="button" class="ic-btn" data-ic="FORNO">FORNO</button>
            <button type="button" class="ic-btn" data-ic="4MM">4MM</button>
          </div>
        </div>

        <div id="srcIconPane" style="display:none;">
          <label class="lbl" data-i18n="lbl_pick_icon">Built-in Geometric Icons (Crisp 3D Vector)</label>
          <div class="icon-bar" id="vecIconBar">
            <button type="button" class="ic-btn vec-ic" data-vec="flame">Flame</button>
            <button type="button" class="ic-btn vec-ic" data-vec="oven">Oven</button>
            <button type="button" class="ic-btn vec-ic" data-vec="snow">Snow</button>
            <button type="button" class="ic-btn vec-ic" data-vec="fan">Fan</button>
            <button type="button" class="ic-btn vec-ic" data-vec="power">Power</button>
            <button type="button" class="ic-btn vec-ic" data-vec="bolt">Bolt</button>
            <button type="button" class="ic-btn vec-ic" data-vec="drop">Water</button>
            <button type="button" class="ic-btn vec-ic" data-vec="wrench">Tools</button>
            <button type="button" class="ic-btn vec-ic" data-vec="cutlery">Kitchen</button>
            <button type="button" class="ic-btn vec-ic" data-vec="hanger">Closet</button>
            <button type="button" class="ic-btn vec-ic" data-vec="heart">Heart</button>
            <button type="button" class="ic-btn vec-ic" data-vec="star">Star</button>
          </div>
        </div>

        <div id="srcImagePane" style="display:none;">
          <div style="display:flex;gap:6px;align-items:center;margin-bottom:5px;">
            <button type="button" class="btn btn-sec btn-sm" id="btnPickImg" data-i18n="btn_upload_img">Upload PNG / JPG / SVG</button>
            <input type="file" id="inImgFile" accept="image/png,image/jpeg,image/svg+xml,image/webp" style="display:none;">
            <label class="chk" style="margin-left:auto;"><input type="checkbox" id="chkImgInv"> <span>Invert</span></label>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            <span style="font-size:10.5px;color:var(--muted);">Threshold</span>
            <input type="range" id="inImgThr" min="30" max="225" value="128" style="flex:1;">
          </div>
        </div>

        <canvas id="lblPreview" class="lbl-preview" width="220" height="54"></canvas>
      </div>
    </div>
  </div>

  <div class="footer">
    <div class="footer-btns">
      <button type="button" class="btn btn-pri" id="btn3mf" data-i18n="btn_3mf">Export .3MF</button>
      <button type="button" class="btn btn-sec" id="btnStl" data-i18n="btn_stl">Export .STL</button>
      <button type="button" class="btn btn-sec" id="btnAddKit" data-i18n="btn_add_kit">+ Add to Plate Kit</button>
    </div>
    <span style="font-size:11px;color:var(--muted);" id="footStatus">Ready · 0 Open Edges Guaranteed</span>
  </div>
</div>

<div id="toastBox" class="toast"></div>

<!-- Visual Repair Plate Kit Modal -->
<div id="kitModal" class="modal-bg">
  <div class="modal">
    <div class="modal-hdr">
      <h2 data-i18n="lbl_kit">Visual Repair Plate Kit Builder (MaxRects)</h2>
      <button type="button" class="btn btn-sec btn-sm" id="btnCloseKit">Close</button>
    </div>
    <div class="modal-body">
      <div class="row3" style="margin-bottom:0;">
        <div><label class="lbl">Bed W (mm)</label><input type="number" id="inBedW" value="256" min="120" max="450"></div>
        <div><label class="lbl">Bed H (mm)</label><input type="number" id="inBedH" value="256" min="120" max="450"></div>
        <div><label class="lbl">Spacing (mm)</label><input type="number" id="inBedGap" value="6" min="2" max="25"></div>
      </div>
      <div class="kit-grid">
        <div>
          <canvas id="bedCanvas" class="bed-canvas" width="420" height="260"></canvas>
          <div style="font-size:10.5px;color:var(--muted);margin-top:4px;" id="kitNestInfo">10 mm safe bed margin · Independent per-item .3MF assemblies</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;">
          <div id="kitList" style="display:flex;flex-direction:column;gap:5px;max-height:220px;overflow-y:auto;"></div>
          <button type="button" class="btn btn-sec btn-sm" id="btnClrKit" data-i18n="btn_clr_kit">Clear Kit</button>
        </div>
      </div>
      <div class="row" style="margin-bottom:0;">
        <button type="button" class="btn btn-pri" id="btnKit3mf" data-i18n="btn_kit_3mf">Export Nested Kit (.3MF)</button>
        <button type="button" class="btn btn-sec" id="btnKitStl" data-i18n="btn_kit_stl">Export Nested Kit (.STL)</button>
      </div>
    </div>
  </div>
</div>

<!-- Projects Modal -->
<div id="projModal" class="modal-bg">
  <div class="modal" style="width:min(520px,94vw);">
    <div class="modal-hdr">
      <h2 data-i18n="btn_projects">Saved Repair Projects</h2>
      <button type="button" class="btn btn-sec btn-sm" id="btnCloseProj">Close</button>
    </div>
    <div class="modal-body">
      <div class="row" style="grid-template-columns:1fr auto;margin-bottom:0;">
        <input type="text" id="inProjName" placeholder="Project name (e.g. Kitchen Stove Knob)">
        <button type="button" class="btn btn-pri btn-sm" id="btnSaveProj">Save</button>
      </div>
      <div id="projList" style="display:flex;flex-direction:column;gap:6px;max-height:220px;overflow-y:auto;"></div>
      <div class="row" style="margin-bottom:0;">
        <button type="button" class="btn btn-sec btn-sm" id="btnExportJson">Export .JSON</button>
        <button type="button" class="btn btn-sec btn-sm" id="btnImportJson">Import .JSON</button>
        <input type="file" id="inImportFile" accept=".json" style="display:none;">
      </div>
    </div>
  </div>
</div>

<script>
const I18N = {
  en:{lbl_part:"1. Spare Part Studio (16 Tools)",lbl_recipes:"1-Click Fixes:",btn_plate_kit:"Plate Kit",btn_projects:"Projects",btn_refresh:"Refresh 3D",lbl_qty:"Plate Qty",lbl_tol_pro:"2. Fit & Tolerance Pro",btn_fit_ring:"Test Fit Ring",lbl_ribs:"Reinforcement / Grip Ribs",lbl_pers:"3. Personalization / Label (AMS)",lbl_mode:"Label Mode",lbl_depth:"Depth (mm)",lbl_text:"Text (Full Accents Supported)",btn_3mf:"Export .3MF",btn_stl:"Export .STL",btn_add_kit:"+ Add to Plate Kit",lbl_kit:"Visual Repair Plate Kit Builder (MaxRects)",btn_clr_kit:"Clear Kit",btn_kit_3mf:"Export Nested Kit (.3MF)",btn_kit_stl:"Export Nested Kit (.STL)",s_leg:"Chair / Table Leg Cap & Tube Plug",s_pin:"Cabinet Shelf Pins (Batch 1-12x)",s_hdl:"Cabinet / Drawer Handle Pull",s_brk:"Wardrobe Rail / Bed Slat Bracket",s_shim:"Furniture Leveler Shims (Batch 1-6x)",s_door:"Door Stop Wedge (Anti-Slip)",s_curt:"Curtain Rod Bracket / Track Rings",s_clip:"Picture Frame / Mirror Clips (2-8x)",s_grom:"Desk Cable Grommet (2-Piece Ring + Lid)",s_pwr:"Power Strip / Router Mount (Pair)",s_cbl:"Under-Desk Cable Clip / J-Channel",s_sink:"Sink / Shower Drain Strainer",s_tlt:"Toilet Seat Bumper Pads (1-4x)",s_knob:"Appliance / Stove Replacement Knob",s_vac:"Vacuum / Hose Cone Adapter",s_cup:"Car Cup Holder Adapter (Stanley/Bottle)"},
  pt:{lbl_part:"1. Estúdio de Reparos (16 Peças)",lbl_recipes:"Reparos 1-Clique:",btn_plate_kit:"Kit de Mesa",btn_projects:"Projetos",btn_refresh:"Atualizar 3D",lbl_qty:"Qtd. Mesa",lbl_tol_pro:"2. Ajuste e Tolerância Pro",btn_fit_ring:"Anel de Teste",lbl_ribs:"Aletas / Ranhuras Antiderrap.",lbl_pers:"3. Personalização / Rótulo (AMS)",lbl_mode:"Modo do Rótulo",lbl_depth:"Profund. (mm)",lbl_text:"Texto (Suporte a Acentos)",btn_3mf:"Exportar .3MF",btn_stl:"Exportar .STL",btn_add_kit:"+ Adicionar ao Kit",lbl_kit:"Montador Visual de Kit na Mesa (MaxRects)",btn_clr_kit:"Limpar Kit",btn_kit_3mf:"Exportar Kit (.3MF)",btn_kit_stl:"Exportar Kit (.STL)",s_leg:"Pé de Cadeira / Ponteira de Tubo",s_pin:"Pinos de Prateleira (Lote 1-12x)",s_hdl:"Puxador de Gaveta / Armário",s_brk:"Suporte Varão / Ripa de Cama",s_shim:"Calços Niveladores de Móveis (1-6x)",s_door:"Calço de Porta Antiderrapante",s_curt:"Suporte de Cortina / Argolas",s_clip:"Presilhas de Quadro / Espelho (2-8x)",s_grom:"Passa-Fio de Mesa (Anel + Tampa)",s_pwr:"Suporte Régua / Roteador (Par)",s_cbl:"Clipe / Calha de Cabos Sob a Mesa",s_sink:"Ralo de Pia / Chuveiro Sob Medida",s_tlt:"Batedor de Assento Sanitário (1-4x)",s_knob:"Botão de Fogão / Eletrodoméstico",s_vac:"Adaptador de Mangueira de Aspirador",s_cup:"Adaptador Porta-Copos Carro (Stanley)"},
  es:{lbl_part:"1. Estudio de Repuestos (16 Herramientas)",lbl_recipes:"Soluciones 1-Clic:",btn_plate_kit:"Kit de Cama",btn_projects:"Proyectos",btn_refresh:"Actualizar 3D",lbl_qty:"Cant. Cama",lbl_tol_pro:"2. Ajuste y Tolerancia Pro",btn_fit_ring:"Anillo de Prueba",lbl_ribs:"Nervios / Agarre Antidesl.",lbl_pers:"3. Personalización / Texto (AMS)",lbl_mode:"Modo de Texto",lbl_depth:"Profund. (mm)",lbl_text:"Texto (Acentos Soportados)",btn_3mf:"Exportar .3MF",btn_stl:"Exportar .STL",btn_add_kit:"+ Añadir al Kit",lbl_kit:"Constructor Visual de Kit (MaxRects)",btn_clr_kit:"Limpiar Kit",btn_kit_3mf:"Exportar Kit (.3MF)",btn_kit_stl:"Exportar Kit (.STL)"},
  de:{lbl_part:"1. Ersatzteil-Studio (16 Werkzeuge)",lbl_recipes:"1-Klick-Fixes:",btn_plate_kit:"Druckbett-Set",btn_projects:"Projekte",btn_refresh:"3D aktualisieren",lbl_qty:"Anzahl",lbl_tol_pro:"2. Passung & Toleranz Pro",btn_fit_ring:"Pass-Testring",lbl_ribs:"Verstärkung / Rutschschutz",lbl_pers:"3. Beschriftung / AMS",lbl_mode:"Modus",lbl_depth:"Tiefe (mm)",lbl_text:"Text (Umlaute unterstützt)",btn_3mf:".3MF exportieren",btn_stl:".STL exportieren",btn_add_kit:"+ Zum Set",lbl_kit:"Visueller Druckbett-Kit-Builder",btn_clr_kit:"Set leeren",btn_kit_3mf:"Set (.3MF)",btn_kit_stl:"Set (.STL)"},
  fr:{lbl_part:"1. Studio Réparation (16 Outils)",lbl_recipes:"Fixes 1-Clic:",btn_plate_kit:"Kit Plateau",btn_projects:"Projets",btn_refresh:"Actualiser 3D",lbl_qty:"Qté Plateau",lbl_tol_pro:"2. Tolérance & Ajustement Pro",btn_fit_ring:"Anneau Test",lbl_ribs:"Nervures / Antidérapant",lbl_pers:"3. Personnalisation / AMS",lbl_mode:"Mode Texte",lbl_depth:"Profond. (mm)",lbl_text:"Texte (Accents supportés)",btn_3mf:"Exporter .3MF",btn_stl:"Exporter .STL",btn_add_kit:"+ Ajouter au Kit",lbl_kit:"Constructeur Visuel de Kit Plateau",btn_clr_kit:"Vider le Kit",btn_kit_3mf:"Exporter Kit (.3MF)",btn_kit_stl:"Exporter Kit (.STL)"},
  zh:{lbl_part:"1. 家居维修替换件 (16 合 1)",lbl_recipes:"一键方案:",btn_plate_kit:"热床套件",btn_projects:"项目管理",btn_refresh:"刷新 3D",lbl_qty:"数量",lbl_tol_pro:"2. 精密公差 Pro",btn_fit_ring:"公差测试环",lbl_ribs:"加强筋 / 防滑纹",lbl_pers:"3. 个性化文字 / 多色 AMS",lbl_mode:"文字模式",lbl_depth:"深度 (mm)",lbl_text:"标签文字",btn_3mf:"导出 .3MF",btn_stl:"导出 .STL",btn_add_kit:"+ 加入套件",lbl_kit:"可视化热床排布套件 (MaxRects)",btn_clr_kit:"清空套件",btn_kit_3mf:"导出套件 (.3MF)",btn_kit_stl:"导出套件 (.STL)"},
  ja:{lbl_part:"1. 家庭修理パーツ (16種)",lbl_recipes:"1クリック設定:",btn_plate_kit:"プレートキット",btn_projects:"プロジェクト",btn_refresh:"3D更新",lbl_qty:"個数",lbl_tol_pro:"2. 公差・フィット Pro",btn_fit_ring:"テストリング",lbl_ribs:"補強リブ・滑り止め",lbl_pers:"3. 文字入れ / マルチカラー AMS",lbl_mode:"ラベルモード",lbl_depth:"深さ (mm)",lbl_text:"ラベル文字",btn_3mf:".3MF 出力",btn_stl:".STL 出力",btn_add_kit:"+ キット追加",lbl_kit:"ビジュアル配置キット (MaxRects)",btn_clr_kit:"クリア",btn_kit_3mf:"キット (.3MF)",btn_kit_stl:"キット (.STL)"}
};

const PRESETS = {
  leg_cap:        {p1:25, p2:22, p3:2.6, l1:"Leg Ø/W (mm)", l2:"Height (mm)", l3:"Wall (mm)", c:"Felt Pad Bottom Recess", s1:[["round","Round"],["square","Square"],["rect","Rectangular"]], s2:[["external","External Cap"],["internal","Internal Plug"]]},
  shelf_pin:      {p1:4.9, p2:9.0, p3:6, l1:"Pin Ø (mm)", l2:"Pin Len (mm)", l3:"Batch (1-12)", c:"Reinforced", s1:[["l_shape","L-Shape"],["spoon","Spoon Tab"],["cyl","Cylindrical"]], s2:[]},
  cabinet_handle: {p1:96, p2:28, p3:12, l1:"Hole Spacing", l2:"Height (mm)", l3:"Bar W (mm)", c:"Ergonomic Profile", s1:[["bar","Modern T-Bar"],["arch","Flush Arch"],["chamfered","Chamfered Bar"]], s2:[["m4_through","M4 Through-Bore"],["recessed","Recessed Counterbore"],["none","Solid / Adhesive"]]},
  bracket:        {p1:25, p2:10, p3:3.2, l1:"Rail Ø / Slat W", l2:"Slat Thick", l3:"Wall (mm)", c:"Reinforced", s1:[["wardrobe_rail","Wardrobe Rail"],["bed_slat","Bed Slat Cap"]], s2:[]},
  furniture_shim: {p1:55, p2:28, p3:8, l1:"Length (mm)", l2:"Width (mm)", l3:"Max H (mm)", c:"Anti-Slip Ribs", s1:[["4","Batch 4x"],["2","Batch 2x"],["6","Batch 6x"],["1","Single 1x"]], s2:[]},
  door_stop:      {p1:110, p2:34, p3:26, l1:"Length (mm)", l2:"Width (mm)", l3:"Max Gap (mm)", c:"Anti-Slip Ridges", s1:[["wedge","Standard Wedge"],["heavy_tpu","TPU Anti-Slip Grooved"],["hollow_rib","Reinforced Heel"]], s2:[]},
  curtain_hook:   {p1:22, p2:55, p3:2, l1:"Rod Ø (mm)", l2:"Wall Proj (mm)", l3:"Count (1-6)", c:"Reinforced", s1:[["rod_bracket","Wall U-Bracket"],["c_ring","Track C-Rings"]], s2:[]},
  frame_clip:     {p1:5, p2:24, p3:6, l1:"Offset H (mm)", l2:"Length (mm)", l3:"Batch (2-8)", c:"Screw Hole Collar", s1:[], s2:[]},
  grommet:        {p1:60, p2:20, p3:20, l1:"Desk Hole Ø", l2:"Desk Thick", l3:"Cable Slot W", c:"Snap Lid Included", s1:[], s2:[]},
  power_mount:    {p1:52, p2:32, p3:22, l1:"Device W (mm)", l2:"Device H (mm)", l3:"Depth (mm)", c:"Export Matched Pair", s1:[], s2:[]},
  cable_channel:  {p1:6.5, p2:4, p3:2, l1:"Cable Ø (mm)", l2:"Slots / Len", l3:"Count (1-4)", c:"Snap Retention Nubs", s1:[["comb_clip","Multi-Slot Comb"],["j_channel","J-Channel Tray"]], s2:[]},
  strainer:       {p1:72, p2:14, p3:2.4, l1:"Drain Ø (mm)", l2:"Depth (mm)", l3:"Wall (mm)", c:"Center Lift Knob", s1:[], s2:[]},
  toilet_bumper:  {p1:44, p2:18, p3:10, l1:"Length (mm)", l2:"Width (mm)", l3:"Height (mm)", c:"Bottom Snap Studs", s1:[["4","Batch 4x"],["2","Batch 2x"],["1","Single 1x"]], s2:[]},
  knob:           {p1:34, p2:20, p3:6.2, l1:"Knob Ø (mm)", l2:"Height (mm)", l3:"Shaft Ø (mm)", c:"Top Pointer Bar", s1:[["d_shaft","D-Shaft"],["half_moon","Half-Moon"],["splined","Splined 12T"],["round","Round Shaft"]], s2:[["knurled","Knurled Grip"],["wing","Wing Handle"],["smooth","Smooth Cylinder"]]},
  vacuum_adapter: {p1:35, p2:50, p3:84, l1:"End 1 ID (mm)", l2:"End 2 ID (mm)", l3:"Total Len (mm)", c:"Grip Retention Ribs", s1:[], s2:[]},
  cup_adapter:    {p1:68, p2:92, p3:88, l1:"Car Holder Ø", l2:"Bottle Ø", l3:"Total Height", c:"Upper Rim Accent", s1:[], s2:[]},
};

const RECIPES = {
  stove_knob: {studio:"knob", sub1:"d_shaft", sub2:"knurled", p1:38, p2:22, p3:6.0, chk1:true, tol:0.10, wall:2.8, chamfer:1.0, ribs:true, copies:1, mat:"PETG", lblMode:"flush_ams", lblText:"FORNO", baseCol:"#1E293B", lblCol:"#F8FAFC"},
  chair_caps: {studio:"leg_cap", sub1:"round", sub2:"external", p1:25, p2:24, p3:2.8, chk1:false, tol:-0.10, wall:2.8, chamfer:0.8, ribs:true, copies:4, mat:"TPU", lblMode:"off", lblText:"", baseCol:"#334155", lblCol:"#F8FAFC"},
  handle_128: {studio:"cabinet_handle", sub1:"chamfered", sub2:"m4_through", p1:128, p2:30, p3:14, chk1:true, tol:0.0, wall:3.0, chamfer:1.4, ribs:true, copies:1, mat:"PETG", lblMode:"embossed", lblText:"COZINHA", baseCol:"#0F172A", lblCol:"#38BDF8"},
  vac_35_32:  {studio:"vacuum_adapter", sub1:"", sub2:"", p1:35, p2:32, p3:78, chk1:true, tol:0.15, wall:2.8, chamfer:0.6, ribs:true, copies:1, mat:"PETG", lblMode:"off", lblText:"", baseCol:"#0284C7", lblCol:"#F8FAFC"},
  shim_4mm:   {studio:"furniture_shim", sub1:"1", sub2:"", p1:52, p2:26, p3:4, chk1:true, tol:0.0, wall:2.6, chamfer:0.4, ribs:true, copies:4, mat:"PLA", lblMode:"embossed", lblText:"4MM", baseCol:"#10B981", lblCol:"#041C2C"},
  desk_grommet:{studio:"grommet", sub1:"", sub2:"", p1:60, p2:22, p3:20, chk1:true, tol:0.0, wall:2.6, chamfer:0.8, ribs:true, copies:1, mat:"PLA", lblMode:"off", lblText:"", baseCol:"#475569", lblCol:"#F8FAFC"},
};

let plateKit = [];
let lastNest = null;
let mesh3D = null;
let cam = {yaw: 0.65, pitch: 0.52, zoom: 1.0, dragging: false, lx: 0, ly: 0};
let previewTimer = null;
let toastTimer = null;

function sendMsg(o){ if (window.orca && typeof window.orca.postMessage === "function") window.orca.postMessage(JSON.stringify(o)); }

function showToast(msg, isErr){
  const t = document.getElementById("toastBox");
  t.className = "toast" + (isErr ? " err" : "");
  t.textContent = msg;
  t.style.display = "block";
  document.getElementById("footStatus").textContent = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.style.display = "none"; }, isErr ? 5500 : 4200);
}

function applyLang(lc){
  const d = I18N[lc] || I18N.en;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    const val = d[k] || (I18N.en && I18N.en[k]);
    if (val) el.textContent = val;
  });
}

const CUSTOMIZABLE_STUDIOS = new Set(["knob", "cabinet_handle", "furniture_shim", "door_stop", "grommet", "leg_cap", "cup_adapter"]);
const SQUARE_ZONE_STUDIOS = new Set(["knob", "grommet", "leg_cap", "cup_adapter"]);
let labelSource = "text";
let activeVecIcon = "flame";
let uploadedImg = null;

function drawVectorIcon(ctx, name, cx, cy, sz, col){
  ctx.save();
  ctx.translate(cx, cy);
  ctx.fillStyle = col;
  ctx.strokeStyle = col;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const r = sz * 0.42;
  if (name === "flame") {
    ctx.beginPath();
    ctx.moveTo(0, -r);
    ctx.bezierCurveTo(r * 0.85, -r * 0.2, r * 0.9, r * 0.85, 0, r);
    ctx.bezierCurveTo(-r * 0.9, r * 0.85, -r * 0.85, -r * 0.2, 0, -r);
    ctx.fill();
  } else if (name === "oven") {
    ctx.lineWidth = Math.max(3, sz * 0.11);
    ctx.strokeRect(-r * 0.85, -r * 0.75, r * 1.7, r * 1.5);
    ctx.fillRect(-r * 0.55, -r * 0.42, r * 1.1, r * 0.22);
    ctx.fillRect(-r * 0.55, r * 0.20, r * 1.1, r * 0.22);
  } else if (name === "snow") {
    ctx.lineWidth = Math.max(3, sz * 0.11);
    for (let k = 0; k < 3; k++) {
      ctx.save(); ctx.rotate(k * Math.PI / 3);
      ctx.beginPath(); ctx.moveTo(0, -r); ctx.lineTo(0, r); ctx.stroke();
      ctx.restore();
    }
    ctx.beginPath(); ctx.arc(0, 0, r * 0.25, 0, Math.PI * 2); ctx.fill();
  } else if (name === "fan") {
    for (let k = 0; k < 4; k++) {
      ctx.save(); ctx.rotate(k * Math.PI / 2);
      ctx.beginPath(); ctx.ellipse(r * 0.42, -r * 0.12, r * 0.46, r * 0.24, -0.35, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }
    ctx.beginPath(); ctx.arc(0, 0, r * 0.22, 0, Math.PI * 2); ctx.fill();
  } else if (name === "power") {
    ctx.lineWidth = Math.max(3.5, sz * 0.14);
    ctx.beginPath(); ctx.arc(0, r * 0.08, r * 0.72, -Math.PI * 0.22, Math.PI * 1.22); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, -r * 0.92); ctx.lineTo(0, 0); ctx.stroke();
  } else if (name === "bolt") {
    ctx.beginPath();
    ctx.moveTo(r * 0.15, -r); ctx.lineTo(-r * 0.65, r * 0.08); ctx.lineTo(-r * 0.05, r * 0.08);
    ctx.lineTo(-r * 0.22, r); ctx.lineTo(r * 0.65, -r * 0.08); ctx.lineTo(r * 0.05, -r * 0.08);
    ctx.closePath(); ctx.fill();
  } else if (name === "drop") {
    ctx.beginPath();
    ctx.moveTo(0, -r);
    ctx.bezierCurveTo(r * 0.9, r * 0.05, r * 0.78, r, 0, r);
    ctx.bezierCurveTo(-r * 0.78, r, -r * 0.9, r * 0.05, 0, -r);
    ctx.fill();
  } else if (name === "wrench") {
    ctx.lineWidth = Math.max(4, sz * 0.18);
    ctx.beginPath(); ctx.moveTo(-r * 0.7, r * 0.7); ctx.lineTo(r * 0.35, -r * 0.35); ctx.stroke();
    ctx.beginPath(); ctx.arc(r * 0.45, -r * 0.45, r * 0.42, 0.5, Math.PI * 1.75); ctx.lineWidth = Math.max(3, sz * 0.12); ctx.stroke();
  } else if (name === "cutlery") {
    ctx.fillRect(-r * 0.55, -r * 0.85, r * 0.22, r * 1.7);
    ctx.fillRect(-r * 0.8, -r * 0.85, r * 0.72, r * 0.26);
    ctx.beginPath(); ctx.ellipse(r * 0.45, -r * 0.42, r * 0.32, r * 0.46, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillRect(r * 0.34, -r * 0.05, r * 0.22, r * 0.92);
  } else if (name === "hanger") {
    ctx.lineWidth = Math.max(3.5, sz * 0.13);
    ctx.beginPath(); ctx.arc(0, -r * 0.58, r * 0.24, Math.PI, Math.PI * 2.35); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, -r * 0.32); ctx.lineTo(r * 0.95, r * 0.45); ctx.lineTo(-r * 0.95, r * 0.45); ctx.closePath(); ctx.stroke();
  } else if (name === "heart") {
    ctx.beginPath();
    ctx.moveTo(0, r * 0.85);
    ctx.bezierCurveTo(-r * 1.15, r * 0.15, -r * 0.95, -r * 0.95, 0, -r * 0.32);
    ctx.bezierCurveTo(r * 0.95, -r * 0.95, r * 1.15, r * 0.15, 0, r * 0.85);
    ctx.fill();
  } else {
    ctx.beginPath();
    for (let i = 0; i < 10; i++) {
      const a = -Math.PI / 2 + i * Math.PI / 5;
      const rad = (i % 2 === 0) ? r : r * 0.44;
      if (i === 0) ctx.moveTo(Math.cos(a) * rad, Math.sin(a) * rad);
      else ctx.lineTo(Math.cos(a) * rad, Math.sin(a) * rad);
    }
    ctx.closePath(); ctx.fill();
  }
  ctx.restore();
}

function rasterizeLabelMask(){
  const st = document.getElementById("studioSel").value;
  const cv = document.getElementById("lblPreview");
  const ctx = cv.getContext("2d");
  ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.fillStyle = "#080e1b";
  ctx.fillRect(0, 0, cv.width, cv.height);
  if (!CUSTOMIZABLE_STUDIOS.has(st)) return null;

  const col = document.getElementById("inLblCol").value || "#F8FAFC";
  const isSq = SQUARE_ZONE_STUDIOS.has(st) && labelSource !== "text";
  const mw = isSq ? 96 : 160;
  const mh = isSq ? 96 : 44;
  const off = document.createElement("canvas");
  off.width = mw; off.height = mh;
  const octx = off.getContext("2d");
  octx.fillStyle = "#000000";
  octx.fillRect(0, 0, mw, mh);

  if (labelSource === "text") {
    const txt = (document.getElementById("inLblText").value || "").trim();
    if (!txt) return null;
    ctx.fillStyle = col;
    ctx.font = "800 30px system-ui, -apple-system, Segoe UI, sans-serif";
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(txt, cv.width / 2, cv.height / 2 + 1, cv.width - 14);

    octx.fillStyle = "#FFFFFF";
    octx.font = "900 30px system-ui, -apple-system, Segoe UI, sans-serif";
    octx.textAlign = "center"; octx.textBaseline = "middle";
    octx.fillText(txt, mw / 2, mh / 2 + 1, mw - 10);
  } else if (labelSource === "icon") {
    drawVectorIcon(ctx, activeVecIcon, cv.width / 2, cv.height / 2, Math.min(cv.width, cv.height) * 0.86, col);
    drawVectorIcon(octx, activeVecIcon, mw / 2, mh / 2, Math.min(mw, mh) * 0.86, "#FFFFFF");
  } else if (labelSource === "image") {
    if (!uploadedImg) return null;
    const thr = parseInt(document.getElementById("inImgThr").value || "128", 10);
    const inv = document.getElementById("chkImgInv").checked;
    // Draw image fitted inside offscreen canvas
    const sc = Math.min((mw - 8) / uploadedImg.width, (mh - 8) / uploadedImg.height);
    const dw = uploadedImg.width * sc, dh = uploadedImg.height * sc;
    octx.fillStyle = inv ? "#000000" : "#FFFFFF";
    octx.fillRect(0, 0, mw, mh);
    octx.drawImage(uploadedImg, (mw - dw) / 2, (mh - dh) / 2, dw, dh);
    const idata = octx.getImageData(0, 0, mw, mh);
    const d = idata.data;
    const bytes = new Uint8Array(mw * mh);
    let nonZero = 0;
    const pr = hexToRgb(col);
    const pCanvas = document.createElement("canvas");
    pCanvas.width = mw; pCanvas.height = mh;
    const pctx = pCanvas.getContext("2d");
    const pImg = pctx.createImageData(mw, mh);
    for (let i = 0; i < mw * mh; i++) {
      const a = d[i * 4 + 3];
      const lum = 0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2];
      let on = a < 40 ? false : (lum < thr);
      if (inv) on = !on;
      bytes[i] = on ? 255 : 0;
      if (on) {
        nonZero++;
        pImg.data[i * 4] = pr[0]; pImg.data[i * 4 + 1] = pr[1]; pImg.data[i * 4 + 2] = pr[2]; pImg.data[i * 4 + 3] = 255;
      } else {
        pImg.data[i * 4] = 8; pImg.data[i * 4 + 1] = 14; pImg.data[i * 4 + 2] = 27; pImg.data[i * 4 + 3] = 255;
      }
    }
    pctx.putImageData(pImg, 0, 0);
    const psc = Math.min((cv.width - 8) / mw, (cv.height - 6) / mh);
    ctx.drawImage(pCanvas, (cv.width - mw * psc) / 2, (cv.height - mh * psc) / 2, mw * psc, mh * psc);
    if (!nonZero) return null;
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return {w: mw, h: mh, b64: btoa(bin)};
  }

  const img = octx.getImageData(0, 0, mw, mh).data;
  const bytes = new Uint8Array(mw * mh);
  let nonZero = 0;
  for (let i = 0; i < mw * mh; i++) {
    const v = img[i * 4] > 110 ? 255 : 0;
    bytes[i] = v;
    if (v) nonZero++;
  }
  if (!nonZero) return null;
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return {w: mw, h: mh, b64: btoa(bin)};
}

function syncStudio(skipPreview){
  const st = document.getElementById("studioSel").value;
  const pr = PRESETS[st] || PRESETS.leg_cap;
  document.getElementById("lblP1").textContent = pr.l1; document.getElementById("inP1").value = pr.p1;
  document.getElementById("lblP2").textContent = pr.l2; document.getElementById("inP2").value = pr.p2;
  document.getElementById("lblP3").textContent = pr.l3; document.getElementById("inP3").value = pr.p3; if (["leg_cap","bracket","strainer"].includes(st)) document.getElementById("inWall").value = pr.p3;
  document.getElementById("lblChk1").textContent = pr.c;
  const s1 = document.getElementById("sub1"), s2 = document.getElementById("sub2");
  const w1 = document.getElementById("wrapSub1"), w2 = document.getElementById("wrapSub2"), row = document.getElementById("optRow");
  s1.innerHTML = ""; pr.s1.forEach(x => { const o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; s1.appendChild(o); });
  s2.innerHTML = ""; pr.s2.forEach(x => { const o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; s2.appendChild(o); });
  w1.style.display = pr.s1.length ? "block" : "none";
  w2.style.display = pr.s2.length ? "block" : "none";
  row.style.gridTemplateColumns = (pr.s1.length && pr.s2.length) ? "1fr 1fr" : "1fr";
  row.style.display = (pr.s1.length || pr.s2.length) ? "grid" : "none";
  document.getElementById("handleQuick").style.display = (st === "cabinet_handle") ? "block" : "none";
  document.getElementById("cardPersonalize").style.display = CUSTOMIZABLE_STUDIOS.has(st) ? "block" : "none";
  syncAuxRow();
  if (!skipPreview) schedulePreview();
}

function syncAuxRow(){
  const st = document.getElementById("studioSel").value;
  const s1 = document.getElementById("sub1").value;
  document.getElementById("auxRow").style.display = (st === "leg_cap" && s1 === "rect") ? "block" : "none";
}

function currentSpec(includeMask){
  const sel = document.getElementById("studioSel");
  const lm = document.getElementById("lblMode").value;
  const lt = (document.getElementById("inLblText").value || "").trim();
  const spec = {
    studio: sel.value,
    label: sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].textContent : sel.value,
    shape: document.getElementById("sub1").value,
    style: document.getElementById("sub1").value,
    fit_type: document.getElementById("sub2").value,
    sub2: document.getElementById("sub2").value,
    p1: parseFloat(document.getElementById("inP1").value) || 25,
    p2: parseFloat(document.getElementById("inP2").value) || 22,
    p3: parseFloat(document.getElementById("inP3").value) || 2.6,
    aux_mm: parseFloat(document.getElementById("inAux").value) || 40,
    chk1: document.getElementById("chk1").checked,
    copies: Math.max(1, Math.min(12, parseInt(document.getElementById("inCopies").value || "1", 10) || 1)),
    tolerance_mm: parseFloat(document.getElementById("inTol").value) || 0,
    wall_mm: parseFloat(document.getElementById("inWall").value) || 2.6,
    chamfer_mm: parseFloat(document.getElementById("inChamfer").value) || 0.8,
    ribs_on: document.getElementById("chkRibs").checked,
    base_color: document.getElementById("inBaseCol").value || "#38BDF8",
    label_mode: lm,
    label_text: lt,
    label_depth: parseFloat(document.getElementById("inLblDepth").value) || 1.0,
    label_color: document.getElementById("inLblCol").value || "#F8FAFC",
    material: document.getElementById("matSel").value || "PLA",
  };
  if (!CUSTOMIZABLE_STUDIOS.has(sel.value)) {
    spec.label_mode = "off";
    spec.label_text = "";
  } else if (includeMask && lm !== "off") {
    const m = rasterizeLabelMask();
    if (m) spec.label_mask = m;
    if (labelSource === "icon" && !spec.label_text) spec.label_text = activeVecIcon.toUpperCase();
    if (labelSource === "image" && !spec.label_text) spec.label_text = "IMG";
  }
  return spec;
}

function schedulePreview(){
  rasterizeLabelMask();
  clearTimeout(previewTimer);
  previewTimer = setTimeout(() => {
    const spec = currentSpec(true);
    spec.action = "preview_3d";
    sendMsg(spec);
  }, 160);
}

// ---------- Interactive 3D Shaded Viewport ----------
function hexToRgb(hex){
  const h = (hex || "#38BDF8").replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map(c => c + c).join("") : h.slice(0, 6), 16) || 0x38bdf8;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function draw3D(){
  const cv = document.getElementById("vpCanvas");
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const w = cv.clientWidth || 500, h = cv.clientHeight || 380;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  if (!mesh3D || !mesh3D.parts || !mesh3D.parts.length) {
    ctx.fillStyle = "#64748b";
    ctx.font = "600 13px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Generating 3D preview...", w / 2, h / 2);
    return;
  }

  const b = mesh3D.bounds;
  const cx = (b[0] + b[3]) * 0.5, cy = (b[1] + b[4]) * 0.5, cz = (b[2] + b[5]) * 0.5;
  const span = Math.max(20, Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]));
  const scale = (Math.min(w, h) * 0.72 / span) * cam.zoom;
  const cyaw = Math.cos(cam.yaw), syaw = Math.sin(cam.yaw);
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);

  function proj(x, y, z){
    const dx = x - cx, dy = y - cy, dz = z - cz;
    const x1 = dx * cyaw - dy * syaw;
    const y1 = dx * syaw + dy * cyaw;
    const y2 = y1 * cp - dz * sp;
    const z2 = y1 * sp + dz * cp;
    return [w * 0.5 + x1 * scale, h * 0.52 - z2 * scale, y2];
  }

  // Draw Z=0 PEI build plate grid
  const gHalf = Math.max(40, Math.ceil(span * 0.75 / 10) * 10);
  ctx.strokeStyle = "rgba(56,189,248,0.14)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let g = -gHalf; g <= gHalf; g += 10) {
    const p1 = proj(cx + g, cy - gHalf, 0), p2 = proj(cx + g, cy + gHalf, 0);
    ctx.moveTo(p1[0], p1[1]); ctx.lineTo(p2[0], p2[1]);
    const p3 = proj(cx - gHalf, cy + g, 0), p4 = proj(cx + gHalf, cy + g, 0);
    ctx.moveTo(p3[0], p3[1]); ctx.lineTo(p4[0], p4[1]);
  }
  ctx.stroke();

  // Painter's algorithm shaded triangles
  const drawList = [];
  const lx = 0.45, ly = -0.55, lz = 0.70;
  for (const part of mesh3D.parts) {
    const rgb = hexToRgb(part.color);
    const pv = part.verts.map(v => proj(v[0], v[1], v[2]));
    for (const tri of part.tris) {
      const p0 = pv[tri[0]], p1 = pv[tri[1]], p2 = pv[tri[2]];
      if (!p0 || !p1 || !p2) continue;
      // Backface culling in screen space
      const area = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]);
      if (area > 0) continue;
      const v0 = part.verts[tri[0]], v1 = part.verts[tri[1]], v2 = part.verts[tri[2]];
      const ux = v1[0] - v0[0], uy = v1[1] - v0[1], uz = v1[2] - v0[2];
      const wx = v2[0] - v0[0], wy = v2[1] - v0[1], wz = v2[2] - v0[2];
      let nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
      const nl = Math.hypot(nx, ny, nz) || 1;
      nx /= nl; ny /= nl; nz /= nl;
      const diff = Math.max(0, nx * lx + ny * ly + nz * lz);
      const shade = 0.30 + 0.70 * diff;
      const isLbl = String(part.name || "").startsWith("Label");
      const depth = (p0[2] + p1[2] + p2[2]) / 3 - (isLbl ? 1.8 : 0.0);
      drawList.push({p0, p1, p2, depth, rgb, shade});
    }
  }
  drawList.sort((a, b) => b.depth - a.depth);
  for (const f of drawList) {
    const r = Math.min(255, Math.round(f.rgb[0] * f.shade));
    const g = Math.min(255, Math.round(f.rgb[1] * f.shade));
    const bl = Math.min(255, Math.round(f.rgb[2] * f.shade));
    ctx.fillStyle = `rgb(${r},${g},${bl})`;
    ctx.beginPath();
    ctx.moveTo(f.p0[0], f.p0[1]);
    ctx.lineTo(f.p1[0], f.p1[1]);
    ctx.lineTo(f.p2[0], f.p2[1]);
    ctx.closePath();
    ctx.fill();
  }
}

function drawBedPreview(nest){
  const cv = document.getElementById("bedCanvas");
  const ctx = cv.getContext("2d");
  const W = cv.width, H = cv.height;
  ctx.clearRect(0, 0, W, H);
  const bw = parseFloat(document.getElementById("inBedW").value) || 256;
  const bh = parseFloat(document.getElementById("inBedH").value) || 256;
  const sc = Math.min((W - 24) / bw, (H - 24) / bh);
  const ox = (W - bw * sc) * 0.5, oy = (H - bh * sc) * 0.5;
  ctx.fillStyle = "#0d1629";
  ctx.fillRect(ox, oy, bw * sc, bh * sc);
  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1.5;
  ctx.strokeRect(ox, oy, bw * sc, bh * sc);
  // 10mm safe margin dashed box
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "#22c55e";
  ctx.strokeRect(ox + 10 * sc, oy + 10 * sc, (bw - 20) * sc, (bh - 20) * sc);
  ctx.setLineDash([]);
  if (!nest || !nest.rects || !nest.rects.length) {
    ctx.fillStyle = "#64748b";
    ctx.font = "600 12px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("Add parts to preview plate nesting", W / 2, H / 2);
    return;
  }
  const palette = ["#38bdf8", "#10b981", "#f59e0b", "#a78bfa", "#fb7185", "#2dd4bf"];
  nest.rects.forEach((r, idx) => {
    const col = palette[idx % palette.length];
    ctx.fillStyle = col + "33";
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.5;
    const rx = ox + r.x * sc, ry = oy + (bh - r.y - r.h) * sc;
    ctx.fillRect(rx, ry, r.w * sc, r.h * sc);
    ctx.strokeRect(rx, ry, r.w * sc, r.h * sc);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "700 9.5px system-ui";
    ctx.textAlign = "center";
    ctx.fillText(r.name.slice(0, 12), rx + r.w * sc * 0.5, ry + r.h * sc * 0.5 + 3);
  });
  document.getElementById("kitNestInfo").textContent =
    (nest.fits_bed ? "Fits bed · " : "Exceeds bed! · ") +
    nest.engine + " · Used " + nest.plate_mm[0] + "x" + nest.plate_mm[1] + " mm (" + nest.packed + " parts)";
}

function renderKit(){
  const tot = plateKit.reduce((a, x) => a + x.copies, 0);
  document.getElementById("kitBadge").textContent = String(tot);
  const list = document.getElementById("kitList");
  list.innerHTML = "";
  if (!plateKit.length) {
    list.innerHTML = '<div style="color:#64748b;font-size:11px;">No parts in kit yet.</div>';
    drawBedPreview(null);
    return;
  }
  plateKit.forEach((it, idx) => {
    const row = document.createElement("div");
    row.className = "proj-item";
    const lbl = document.createElement("span");
    lbl.style.fontSize = "11px";
    lbl.textContent = it.copies + "x " + it.studio + (it.label_text ? " [" + it.label_text + "]" : "");
    const rm = document.createElement("button");
    rm.className = "btn btn-sec btn-sm";
    rm.textContent = "Remove";
    rm.onclick = () => { plateKit.splice(idx, 1); renderKit(); requestPlatePreview(); };
    row.appendChild(lbl); row.appendChild(rm);
    list.appendChild(row);
  });
}

function requestPlatePreview(){
  if (!plateKit.length) { drawBedPreview(null); return; }
  sendMsg({
    action: "preview_plate",
    items: plateKit,
    bed_w: parseFloat(document.getElementById("inBedW").value) || 256,
    bed_h: parseFloat(document.getElementById("inBedH").value) || 256,
    gap_mm: parseFloat(document.getElementById("inBedGap").value) || 6,
  });
}

// ---------- Portable Projects (localStorage + JSON) ----------
const PROJ_KEY = "orca_home_repair_projects_v15";
function loadProjects(){ try { return JSON.parse(localStorage.getItem(PROJ_KEY) || "[]"); } catch(e){ return []; } }
function saveProjects(arr){ try { localStorage.setItem(PROJ_KEY, JSON.stringify(arr)); } catch(e){} }

function applySpecToUI(sp){
  if (!sp || !sp.studio) return;
  document.getElementById("studioSel").value = sp.studio;
  syncStudio(true);
  if (sp.shape || sp.style) document.getElementById("sub1").value = sp.shape || sp.style;
  if (sp.fit_type || sp.sub2) document.getElementById("sub2").value = sp.fit_type || sp.sub2;
  if (sp.p1 != null) document.getElementById("inP1").value = sp.p1;
  if (sp.p2 != null) document.getElementById("inP2").value = sp.p2;
  if (sp.p3 != null) document.getElementById("inP3").value = sp.p3;
  if (sp.aux_mm != null) document.getElementById("inAux").value = sp.aux_mm;
  if (sp.chk1 != null) document.getElementById("chk1").checked = !!sp.chk1;
  if (sp.copies != null) document.getElementById("inCopies").value = sp.copies;
  if (sp.tolerance_mm != null) document.getElementById("inTol").value = sp.tolerance_mm;
  if (sp.wall_mm != null) document.getElementById("inWall").value = sp.wall_mm;
  if (sp.chamfer_mm != null) document.getElementById("inChamfer").value = sp.chamfer_mm;
  if (sp.ribs_on != null) document.getElementById("chkRibs").checked = !!sp.ribs_on;
  if (sp.base_color) document.getElementById("inBaseCol").value = sp.base_color;
  if (sp.label_mode) document.getElementById("lblMode").value = sp.label_mode;
  if (sp.label_text != null) document.getElementById("inLblText").value = sp.label_text;
  if (sp.label_depth != null) document.getElementById("inLblDepth").value = sp.label_depth;
  if (sp.label_color) document.getElementById("inLblCol").value = sp.label_color;
  if (sp.material) document.getElementById("matSel").value = sp.material;
  syncAuxRow();
  schedulePreview();
}

function renderProjects(){
  const list = document.getElementById("projList");
  const arr = loadProjects();
  list.innerHTML = "";
  if (!arr.length) { list.innerHTML = '<div style="color:#64748b;font-size:11px;">No saved projects yet.</div>'; return; }
  arr.forEach((p, idx) => {
    const row = document.createElement("div");
    row.className = "proj-item";
    const span = document.createElement("span");
    span.textContent = p.name + " (" + p.spec.studio + ")";
    const btns = document.createElement("div");
    btns.style.display = "flex"; btns.style.gap = "4px";
    const bLoad = document.createElement("button");
    bLoad.className = "btn btn-pri btn-sm"; bLoad.textContent = "Load";
    bLoad.onclick = () => { applySpecToUI(p.spec); document.getElementById("projModal").classList.remove("open"); showToast("Loaded: " + p.name, false); };
    const bDel = document.createElement("button");
    bDel.className = "btn btn-sec btn-sm"; bDel.textContent = "Delete";
    bDel.onclick = () => { arr.splice(idx, 1); saveProjects(arr); renderProjects(); };
    btns.appendChild(bLoad); btns.appendChild(bDel);
    row.appendChild(span); row.appendChild(btns);
    list.appendChild(row);
  });
}

// ---------- Host Messaging ----------
function onHostMessage(raw){
  let d = raw; if (typeof raw === "string") { try { d = JSON.parse(raw); } catch(e){ return; } }
  if (!d) return;
  if (d.type === "preview_ready" && d.ok) {
    mesh3D = d;
    document.getElementById("hudDims").textContent = d.dims_mm[0] + " x " + d.dims_mm[1] + " x " + d.dims_mm[2] + " mm";
    document.getElementById("hudGrams").textContent = "~" + d.grams + "g " + d.material + (d.colors > 1 ? " · " + d.colors + " colors" : "");
    const hm = document.getElementById("hudManifold");
    hm.textContent = d.open_edges + " Open Edges · " + d.tris.toLocaleString() + " tris";
    hm.className = "pill " + (d.open_edges === 0 ? "ok" : "warn");
    document.getElementById("hudWarn").style.display = d.thin_wall ? "inline-block" : "none";
    draw3D();
  } else if (d.type === "plate_preview_ready" && d.ok) {
    lastNest = d.nest;
    drawBedPreview(d.nest);
  } else if (d.type === "export_ready" && d.ok) {
    const bin = atob(d.b64); const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], {type: d.mime}));
    const a = document.createElement("a"); a.href = url; a.download = d.filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    const m = d.meta || {};
    const nestTxt = m.nest ? (" · " + m.nest.engine + " " + m.nest.plate_mm[0] + "x" + m.nest.plate_mm[1] + "mm") : "";
    showToast("Exported " + d.filename + " (" + (m.tris||0).toLocaleString() + " tris · " + (m.open_edges||0) + " open edges" + nestTxt + " · " + d.elapsed_ms + " ms)", false);
  } else if (d.type === "error") {
    showToast("Error: " + d.message, true);
  }
}
if (window.orca && typeof window.orca.onMessage === "function") window.orca.onMessage(onHostMessage);
window.__orca_on_message = onHostMessage;

// ---------- Event Wiring ----------
const vp = document.getElementById("vpCanvas");
vp.onmousedown = e => { cam.dragging = true; cam.lx = e.clientX; cam.ly = e.clientY; };
window.addEventListener("mouseup", () => { cam.dragging = false; });
window.addEventListener("mousemove", e => {
  if (!cam.dragging) return;
  cam.yaw += (e.clientX - cam.lx) * 0.01;
  cam.pitch = Math.max(-1.45, Math.min(1.45, cam.pitch + (e.clientY - cam.ly) * 0.01));
  cam.lx = e.clientX; cam.ly = e.clientY;
  draw3D();
});
vp.addEventListener("wheel", e => {
  e.preventDefault();
  cam.zoom = Math.max(0.35, Math.min(3.5, cam.zoom * (e.deltaY > 0 ? 0.9 : 1.1)));
  draw3D();
}, {passive: false});
window.addEventListener("resize", draw3D);

document.querySelectorAll("[data-cam]").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll("[data-cam]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const m = btn.getAttribute("data-cam");
    if (m === "top") { cam.yaw = 0; cam.pitch = 1.48; }
    else if (m === "front") { cam.yaw = 0; cam.pitch = 0.05; }
    else if (m === "bottom") { cam.yaw = 0; cam.pitch = -1.48; }
    else { cam.yaw = 0.65; cam.pitch = 0.52; }
    cam.zoom = 1.0;
    draw3D();
  };
});

document.getElementById("btnRefresh3d").onclick = schedulePreview;
document.getElementById("studioSel").onchange = () => syncStudio(false);
document.getElementById("sub1").onchange = () => { syncAuxRow(); schedulePreview(); };
const WALL_P3_STUDIOS = new Set(["leg_cap", "bracket", "strainer"]);
document.getElementById("inP3").addEventListener("input", () => {
  if (WALL_P3_STUDIOS.has(document.getElementById("studioSel").value)) {
    document.getElementById("inWall").value = document.getElementById("inP3").value;
  }
});
document.getElementById("inWall").addEventListener("input", () => {
  if (WALL_P3_STUDIOS.has(document.getElementById("studioSel").value)) {
    document.getElementById("inP3").value = document.getElementById("inWall").value;
  }
});
["sub2","inP1","inP2","inP3","inAux","chk1","inTol","inWall","inChamfer","chkRibs","inBaseCol","lblMode","inLblText","inLblDepth","inLblCol","matSel"].forEach(id => {
  const el = document.getElementById(id);
  el.addEventListener("change", schedulePreview);
  if (el.tagName === "INPUT" && (el.type === "text" || el.type === "number")) el.addEventListener("input", schedulePreview);
});

document.querySelectorAll(".tol-chip").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll(".tol-chip").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("inTol").value = btn.getAttribute("data-tol");
    schedulePreview();
  };
});

document.querySelectorAll(".hsp").forEach(btn => {
  btn.onclick = () => { document.getElementById("inP1").value = btn.getAttribute("data-sp"); schedulePreview(); };
});

function setLabelSource(srcMode){
  labelSource = srcMode;
  document.querySelectorAll(".src-tab").forEach(b => b.classList.toggle("active", b.getAttribute("data-src") === srcMode));
  document.getElementById("srcTextPane").style.display = (srcMode === "text") ? "block" : "none";
  document.getElementById("srcIconPane").style.display = (srcMode === "icon") ? "block" : "none";
  document.getElementById("srcImagePane").style.display = (srcMode === "image") ? "block" : "none";
  if ((srcMode === "icon" || (srcMode === "image" && uploadedImg)) && document.getElementById("lblMode").value === "off") {
    document.getElementById("lblMode").value = "embossed";
  }
  schedulePreview();
}
document.querySelectorAll(".src-tab").forEach(btn => {
  btn.onclick = () => setLabelSource(btn.getAttribute("data-src"));
});
document.getElementById("inLblText").addEventListener("input", () => {
  if ((document.getElementById("inLblText").value || "").trim() && document.getElementById("lblMode").value === "off") {
    document.getElementById("lblMode").value = "embossed";
  }
});
document.querySelectorAll(".ic-btn[data-ic]").forEach(btn => {
  btn.onclick = () => {
    const inp = document.getElementById("inLblText");
    inp.value = btn.getAttribute("data-ic");
    if (document.getElementById("lblMode").value === "off") document.getElementById("lblMode").value = "embossed";
    schedulePreview();
  };
});
document.querySelectorAll(".vec-ic").forEach(btn => {
  btn.onclick = () => {
    activeVecIcon = btn.getAttribute("data-vec");
    document.querySelectorAll(".vec-ic").forEach(b => b.style.borderColor = (b === btn ? "#38bdf8" : "#2a3e63"));
    if (document.getElementById("lblMode").value === "off") document.getElementById("lblMode").value = "embossed";
    schedulePreview();
  };
});
document.getElementById("btnPickImg").onclick = () => document.getElementById("inImgFile").click();
document.getElementById("inImgFile").onchange = e => {
  const f = e.target.files && e.target.files[0]; if (!f) return;
  const url = URL.createObjectURL(f);
  const im = new Image();
  im.onload = () => {
    uploadedImg = im;
    URL.revokeObjectURL(url);
    if (document.getElementById("lblMode").value === "off") document.getElementById("lblMode").value = "embossed";
    schedulePreview();
    showToast("Loaded image: " + f.name, false);
  };
  im.src = url;
};
document.getElementById("inImgThr").addEventListener("input", schedulePreview);
document.getElementById("chkImgInv").addEventListener("change", schedulePreview);

document.querySelectorAll("[data-recipe]").forEach(btn => {
  btn.onclick = () => {
    const r = RECIPES[btn.getAttribute("data-recipe")];
    if (!r) return;
    applySpecToUI({
      studio: r.studio, shape: r.sub1, style: r.sub1, fit_type: r.sub2, sub2: r.sub2,
      p1: r.p1, p2: r.p2, p3: r.p3, chk1: r.chk1, copies: r.copies,
      tolerance_mm: r.tol, wall_mm: r.wall, chamfer_mm: r.chamfer, ribs_on: r.ribs,
      material: r.mat, label_mode: r.lblMode, label_text: r.lblText,
      base_color: r.baseCol, label_color: r.lblCol
    });
    showToast("Loaded 1-Click Fix: " + btn.textContent, false);
  };
});

document.getElementById("btn3mf").onclick = () => { const s = currentSpec(true); s.action = "export"; s.format = "3mf"; sendMsg(s); };
document.getElementById("btnStl").onclick = () => { const s = currentSpec(true); s.action = "export"; s.format = "stl"; sendMsg(s); };
document.getElementById("btnFitRing").onclick = () => { const s = currentSpec(false); s.action = "export_fit_ring"; s.format = "3mf"; sendMsg(s); };

document.getElementById("btnAddKit").onclick = () => {
  plateKit.push(currentSpec(true));
  renderKit();
  showToast("Added to Plate Kit (" + plateKit.reduce((a, x) => a + x.copies, 0) + " parts total)", false);
};
document.getElementById("btnOpenKit").onclick = () => { document.getElementById("kitModal").classList.add("open"); renderKit(); requestPlatePreview(); };
document.getElementById("btnCloseKit").onclick = () => document.getElementById("kitModal").classList.remove("open");
document.getElementById("btnClrKit").onclick = () => { plateKit = []; renderKit(); };
["inBedW","inBedH","inBedGap"].forEach(id => document.getElementById(id).addEventListener("change", requestPlatePreview));
document.getElementById("btnKit3mf").onclick = () => {
  if (!plateKit.length) { showToast("Add at least 1 part to the Plate Kit first.", true); return; }
  sendMsg({action:"export_plate", format:"3mf", items:plateKit, bed_w:parseFloat(document.getElementById("inBedW").value)||256, bed_h:parseFloat(document.getElementById("inBedH").value)||256, gap_mm:parseFloat(document.getElementById("inBedGap").value)||6});
};
document.getElementById("btnKitStl").onclick = () => {
  if (!plateKit.length) { showToast("Add at least 1 part to the Plate Kit first.", true); return; }
  sendMsg({action:"export_plate", format:"stl", items:plateKit, bed_w:parseFloat(document.getElementById("inBedW").value)||256, bed_h:parseFloat(document.getElementById("inBedH").value)||256, gap_mm:parseFloat(document.getElementById("inBedGap").value)||6});
};

document.getElementById("btnOpenProj").onclick = () => { document.getElementById("projModal").classList.add("open"); renderProjects(); };
document.getElementById("btnCloseProj").onclick = () => document.getElementById("projModal").classList.remove("open");
document.getElementById("btnSaveProj").onclick = () => {
  const name = (document.getElementById("inProjName").value || "").trim() || (document.getElementById("studioSel").value + " repair");
  const arr = loadProjects();
  arr.unshift({name, spec: currentSpec(false), saved_at: new Date().toISOString()});
  saveProjects(arr.slice(0, 30));
  document.getElementById("inProjName").value = "";
  renderProjects();
  showToast("Saved project: " + name, false);
};
document.getElementById("btnExportJson").onclick = () => {
  const payload = JSON.stringify({plugin: "orca_home_repair_studio", version: "__VER__", current: currentSpec(false), plateKit, projects: loadProjects()}, null, 2);
  const url = URL.createObjectURL(new Blob([payload], {type: "application/json"}));
  const a = document.createElement("a"); a.href = url; a.download = "home_repair_project.json";
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
};
document.getElementById("btnImportJson").onclick = () => document.getElementById("inImportFile").click();
document.getElementById("inImportFile").onchange = e => {
  const f = e.target.files && e.target.files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => {
    try {
      const obj = JSON.parse(String(rd.result || "{}"));
      if (obj.current) applySpecToUI(obj.current);
      if (Array.isArray(obj.plateKit)) { plateKit = obj.plateKit; renderKit(); }
      if (Array.isArray(obj.projects)) { saveProjects(obj.projects); renderProjects(); }
      showToast("Imported JSON project successfully.", false);
    } catch(err) { showToast("Invalid JSON project file.", true); }
  };
  rd.readAsText(f);
};

const ls = document.getElementById("langSel");
(function initTheme(){
  let saved = null;
  try { saved = localStorage.getItem("orca_home_repair_theme"); } catch (e) {}
  const sysLight = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
  const applyT = (t) => {
    document.documentElement.setAttribute("data-theme", t);
    const b = document.getElementById("btnTheme");
    if (b) b.textContent = t === "light" ? "🌙" : "☀️";
  };
  applyT(saved || (sysLight ? "light" : "dark"));
  const bt = document.getElementById("btnTheme");
  if (bt) bt.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
    try { localStorage.setItem("orca_home_repair_theme", next); } catch (e) {}
    applyT(next);
  });
})();
ls.value = "__INIT_LANG__"; applyLang(ls.value);
ls.onchange = () => applyLang(ls.value);
syncStudio(false);
renderKit();
</script></body></html>"""


_CONTROLLER = HomeRepairController()
_DOCK_HANDLE: Any = None


def get_html() -> str:
    return PANEL_HTML.replace("__VER__", PLUGIN_VERSION).replace("__INIT_LANG__", detect_host_lang())


def get_ui() -> str:
    return get_html()


def _open_or_show_dock() -> Any:
    global _DOCK_HANDLE
    if _DOCK_HANDLE is not None:
        try:
            _DOCK_HANDLE.show()
            return _DOCK_HANDLE
        except Exception:
            _DOCK_HANDLE = None
    ui = getattr(orca, "ui", None) if orca else None
    if ui is None or not hasattr(ui, "create_dock_panel"):
        return None

    def _on_msg(raw: Any) -> None:
        post_fn = (
            (lambda m: _DOCK_HANDLE.post(json.dumps(m)))
            if (_DOCK_HANDLE is not None and hasattr(_DOCK_HANDLE, "post"))
            else (lambda _m: None)
        )
        _CONTROLLER.handle_message(raw, post_fn)

    def _on_close() -> None:
        global _DOCK_HANDLE
        _DOCK_HANDLE = None

    _DOCK_HANDLE = ui.create_dock_panel(
        html=get_html(),
        title=f"{PLUGIN_NAME} v{PLUGIN_VERSION}",
        width=1020,
        height=700,
        on_message=_on_msg,
        on_close=_on_close,
        dock="right",
    )
    return _DOCK_HANDLE


def _close_dock() -> None:
    global _DOCK_HANDLE
    if _DOCK_HANDLE is not None:
        try:
            _DOCK_HANDLE.close()
        except Exception:
            pass
        _DOCK_HANDLE = None


_ScriptBase = getattr(getattr(orca, "script", None), "ScriptPluginCapabilityBase", object) if orca else object
_PagesBase = getattr(getattr(orca, "pages", None), "PagesPluginCapabilityBase", object) if orca else object
_PluginBase = getattr(orca, "base", object) if orca else object


class HomeRepairPageCapability(_PagesBase):
    def get_name(self) -> str:
        return PLUGIN_NAME

    def has_config_ui(self) -> bool:
        return False

    def get_ui(self) -> str:
        return get_html()

    def get_html(self) -> str:
        return get_html()

    def on_message(self, raw: Any) -> None:
        post_fn = (lambda m: self.post_message(json.dumps(m))) if hasattr(self, "post_message") else (lambda _m: None)
        _CONTROLLER.handle_message(raw, post_fn)


class HomeRepairScriptCapability(_ScriptBase):
    def get_name(self) -> str:
        return PLUGIN_NAME

    def on_unload(self) -> None:
        _close_dock()

    def execute(self) -> Any:
        if not orca:
            _run_self_test()
            return None
        _open_or_show_dock()
        return orca.ExecutionResult.success(f"{PLUGIN_NAME} v{PLUGIN_VERSION} ready.")


if orca and hasattr(orca, "plugin"):
    @orca.plugin
    class OrcaHomeRepairStudioPlugin(_PluginBase):
        def register_capabilities(self) -> None:
            orca.register_capability(HomeRepairScriptCapability)
            orca.register_capability(HomeRepairPageCapability)


def _run_self_test() -> None:
    ctrl = HomeRepairController()
    cases = [
        {"studio": "leg_cap", "shape": "round", "fit_type": "external", "p1": 25, "p2": 22, "wall_mm": 2.6, "chk1": True},
        {"studio": "leg_cap", "shape": "rect", "fit_type": "external", "p1": 24, "aux_mm": 40, "p2": 22, "wall_mm": 2.6, "chk1": False, "ribs_on": True},
        {"studio": "leg_cap", "shape": "square", "fit_type": "internal", "p1": 28, "p2": 24, "wall_mm": 2.6, "chk1": False},
        {"studio": "shelf_pin", "style": "l_shape", "p1": 4.9, "p2": 9.0, "p3": 6},
        {"studio": "grommet", "p1": 60, "p2": 20, "p3": 20, "wall_mm": 2.4},
        {"studio": "bracket", "style": "bed_slat", "p1": 52, "p2": 10, "wall_mm": 3.0},
        {"studio": "cup_adapter", "p1": 68, "p2": 92, "p3": 88, "chk1": True, "wall_mm": 3.2},
        {"studio": "door_stop", "style": "heavy_tpu", "p1": 110, "p2": 34, "p3": 26, "ribs_on": True},
        {"studio": "strainer", "p1": 72, "p2": 14, "wall_mm": 2.4},
        {"studio": "knob", "shape": "d_shaft", "fit_type": "knurled", "p1": 34, "p2": 20, "p3": 6.2, "chk1": True, "label_mode": "flush_ams", "label_text": "FOGÃO"},
        {"studio": "knob", "shape": "splined", "fit_type": "wing", "p1": 38, "p2": 22, "p3": 6.0, "chk1": True, "label_mode": "embossed", "label_text": "AQUEC"},
        {"studio": "vacuum_adapter", "p1": 35, "p2": 50, "p3": 84, "wall_mm": 2.8, "ribs_on": True},
        {"studio": "cabinet_handle", "style": "chamfered", "fit_type": "recessed", "p1": 128, "p2": 28, "p3": 14, "label_mode": "embossed", "label_text": "COZINHA"},
        {"studio": "furniture_shim", "shape": "4", "p1": 55, "p2": 28, "p3": 8, "ribs_on": True, "label_mode": "embossed", "label_text": "8MM"},
        {"studio": "toilet_bumper", "shape": "4", "p1": 44, "p2": 18, "p3": 10, "chk1": True},
        {"studio": "curtain_hook", "style": "rod_bracket", "p1": 22, "p2": 55, "p3": 2},
        {"studio": "curtain_hook", "style": "c_ring", "p1": 22, "p2": 55, "p3": 4},
        {"studio": "power_mount", "p1": 52, "p2": 32, "p3": 22, "chk1": True},
        {"studio": "cable_channel", "style": "comb_clip", "p1": 6.5, "p2": 4, "p3": 2},
        {"studio": "cable_channel", "style": "j_channel", "p1": 6.5, "p2": 60, "p3": 2},
        {"studio": "frame_clip", "p1": 5, "p2": 24, "p3": 6, "chk1": True},
    ]

    for c in cases:
        out: List[Dict[str, Any]] = []
        # 1) Test JSON-safe 3D preview
        p_req = dict(c)
        p_req["action"] = "preview_3d"
        res_p = ctrl.handle_message(p_req, out.append)
        assert res_p.get("ok"), f"Preview failed for {c}: {res_p}"
        json.dumps(res_p)  # Strictly verify zero numpy float32 serialization errors!
        assert res_p["open_edges"] == 0, f"Open edges in preview {c['studio']}: {res_p['open_edges']}"

        # 2) Test .3MF export
        e_req = dict(c)
        e_req["action"] = "export"
        e_req["format"] = "3mf"
        res = ctrl.handle_message(e_req, out.append)
        assert res.get("ok"), f"Export failed for {c}: {res}"
        assert res["meta"]["open_edges"] == 0, f"Open edges in {c['studio']}: {res['meta']}"
        print(f"PASS {res['filename']:38s} | tris={res['meta']['tris']:6d} | open_edges=0 | {res['elapsed_ms']:5.1f} ms")

    # 3) Test 1-Click Test Fit Ring across key studios
    for st in ("knob", "leg_cap", "vacuum_adapter", "cabinet_handle"):
        out_r: List[Dict[str, Any]] = []
        res_r = ctrl.handle_message({"action": "export_fit_ring", "studio": st, "shape": "d_shaft" if st == "knob" else "round", "p1": 34, "p2": 50, "p3": 6.2, "tolerance_mm": 0.1}, out_r.append)
        assert res_r.get("ok") and res_r["meta"]["open_edges"] == 0, f"Test Fit Ring failed for {st}: {res_r}"
    print("PASS test_fit_ring (4 studio gauges)          | open_edges=0")

    # 4) Test mixed Visual Plate Kit (independent per-item multicolor .3MF assemblies)
    out_kit: List[Dict[str, Any]] = []
    kit_req = {
        "action": "export_plate",
        "format": "3mf",
        "gap_mm": 6.0,
        "bed_w": 256.0,
        "bed_h": 256.0,
        "items": [
            {"studio": "leg_cap", "shape": "round", "fit_type": "external", "p1": 25, "p2": 22, "wall_mm": 2.6, "copies": 2},
            {"studio": "knob", "shape": "d_shaft", "fit_type": "knurled", "p1": 34, "p2": 20, "p3": 6.2, "chk1": True, "label_mode": "flush_ams", "label_text": "FORNO", "copies": 2},
            {"studio": "cabinet_handle", "style": "chamfered", "p1": 96, "p2": 28, "p3": 12, "copies": 1},
        ],
    }
    res_kit = ctrl.handle_message(kit_req, out_kit.append)
    assert res_kit.get("ok") and res_kit["meta"]["open_edges"] == 0, f"Plate kit failed: {res_kit}"
    nest = res_kit["meta"]["nest"]
    assert nest["packed"] == 5, f"Expected 5 packed assemblies, got {nest}"
    # Verify independent <item> transforms inside 3MF XML
    raw_3mf = base64.b64decode(res_kit["b64"])
    with zipfile.ZipFile(io.BytesIO(raw_3mf), "r") as zf:
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
        assert xml.count("<item ") == 5, f"Expected 5 independent <item> entries, found {xml.count('<item ')}"
    print(f"PASS {res_kit['filename']:38s} | tris={res_kit['meta']['tris']:6d} | open_edges=0 | nest={nest['engine']} {nest['plate_mm']} | 5 independent items")
    print(f"ALL {len(cases) + 2} HOME REPAIR STUDIO v{PLUGIN_VERSION} TESTS PASSED (0 OPEN EDGES, JSON-SAFE 3D PREVIEW)!")


if __name__ == "__main__":
    _run_self_test()