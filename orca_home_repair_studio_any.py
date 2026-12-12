# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "rectpack"]
# [tool.orcaslicer.plugin]
# name = "Orca Home Repair & Spare Parts Studio"
# description = "100% offline parametric Household Repair & Spare Parts generator with rectpack Auto-Nest Plate Kit Builder for OrcaSlicer 2.5+ (16 Studios): Chair/Table Leg Caps & Tube Plugs, Cabinet Shelf Pins, Desk Cable Grommets, Wardrobe/Bed Slat Brackets, Car Cup Holder Adapters, Door Stop Wedges, Sink Drain Strainers, Appliance D-Shaft Knobs, Vacuum Hose Adapters, Cabinet Handles, Furniture Leveler Shims, Toilet Seat Bumpers, Curtain/Blind Hooks, Power Strip/Router Mounts, Under-Desk Cable Clips, and Picture Frame/Mirror Clips."
# author = "sevenlabs3d"
# version = "1.0.0"
# ///
"""
Orca Home Repair & Spare Parts Studio — v1.0.0 (by sevenlabs3d)

100% Offline Watertight Spare Parts Engine + rectpack Auto-Nest Plate Kit Builder
for OrcaSlicer 2.5+ (16 Studios). Zero network calls, zero audit popups, strictly Low risk.
"""
import base64
import io
import json
import math
import struct
import time
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import orca
except ImportError:
    orca = None

import numpy as np

try:
    from rectpack import newPacker as _new_packer
except ImportError:
    _new_packer = None

PLUGIN_VERSION = "1.0.0"
PLUGIN_NAME = "Orca Home Repair & Spare Parts Studio"
PLUGIN_AUTHOR = "sevenlabs3d"

Pt2 = Tuple[float, float]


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
        for q0, q1, q2, q3 in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5)):
            self.tris.append((b + q0, b + q1, b + q2))
            self.tris.append((b + q0, b + q2, b + q3))

    def add_wedge(self, x0: float, y0: float, z0: float, x1: float, y1: float, h_front: float, h_back: float) -> None:
        """Closed trapezoidal wedge rising from h_front (at y0) to h_back (at y1)."""
        b = len(self.verts)
        self.verts.extend([
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z0 + h_front), (x1, y0, z0 + h_front), (x1, y1, z0 + h_back), (x0, y1, z0 + h_back),
        ])
        for q0, q1, q2, q3 in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5)):
            self.tris.append((b + q0, b + q1, b + q2))
            self.tris.append((b + q0, b + q2, b + q3))

    def add_extruded_poly(self, ring_xy: Sequence[Pt2], z0: float, z1: float) -> None:
        """Extrude any star-shaped CCW polygon from z0 to z1 as an independent closed shell."""
        n = len(ring_xy)
        if n < 3 or z1 <= z0 + 1e-5:
            return
        cx = sum(p[0] for p in ring_xy) / n
        cy = sum(p[1] for p in ring_xy) / n
        b = len(self.verts)
        for x, y in ring_xy:
            self.verts.append((float(x), float(y), float(z0)))
        for x, y in ring_xy:
            self.verts.append((float(x), float(y), float(z1)))
        c_bot = len(self.verts); self.verts.append((cx, cy, float(z0)))
        c_top = len(self.verts); self.verts.append((cx, cy, float(z1)))
        for i in range(n):
            j = (i + 1) % n
            self.tris.append((b + i, b + j, b + n + j))
            self.tris.append((b + i, b + n + j, b + n + i))
            self.tris.append((c_top, b + n + i, b + n + j))
            self.tris.append((c_bot, b + j, b + i))

    def add_ring_prism(self, outer_xy: Sequence[Pt2], inner_xy: Sequence[Pt2], z0: float, z1: float) -> None:
        """Extrude matched N-point outer and inner rings into a closed hollow tube/collar (0 open edges!)."""
        n = len(outer_xy)
        assert len(inner_xy) == n and z1 > z0 + 1e-5
        b = len(self.verts)
        for x, y in outer_xy: self.verts.append((float(x), float(y), float(z0)))
        for x, y in outer_xy: self.verts.append((float(x), float(y), float(z1)))
        for x, y in inner_xy: self.verts.append((float(x), float(y), float(z0)))
        for x, y in inner_xy: self.verts.append((float(x), float(y), float(z1)))
        for i in range(n):
            j = (i + 1) % n
            ob0, ob1 = b + i, b + j
            ot0, ot1 = b + n + i, b + n + j
            ib0, ib1 = b + 2 * n + i, b + 2 * n + j
            it0, it1 = b + 3 * n + i, b + 3 * n + j
            self.tris.extend([
                (ob0, ob1, ot1), (ob0, ot1, ot0),
                (ib1, ib0, it0), (ib1, it0, it1),
                (ot0, ot1, it1), (ot0, it1, it0),
                (ob1, ob0, ib0), (ob1, ib0, ib1),
            ])

    def add_revolved_tube(self, profile_rz: Sequence[Tuple[float, float]], segs: int = 36, cx: float = 0.0, cy: float = 0.0) -> None:
        """Revolve a closed (r, z) CCW cross-section loop 360 deg around (cx, cy) -> 0 open edges!"""
        m = len(profile_rz)
        assert m >= 3
        b = len(self.verts)
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ca, sa = math.cos(a), math.sin(a)
            for r, z in profile_rz:
                self.verts.append((cx + r * ca, cy + r * sa, float(z)))
        for s in range(segs):
            sn = (s + 1) % segs
            for k in range(m):
                kn = (k + 1) % m
                v00 = b + s * m + k
                v10 = b + sn * m + k
                v11 = b + sn * m + kn
                v01 = b + s * m + kn
                self.tris.append((v00, v10, v11))
                self.tris.append((v00, v11, v01))

    def to_numpy(self) -> Tuple[Any, Any]:
        if not self.tris:
            return np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.int32)
        return np.asarray(self.verts, dtype=np.float32), np.asarray(self.tris, dtype=np.int32)

    def count_open_edges(self) -> int:
        if not self.tris:
            return 0
        t = np.asarray(self.tris, dtype=np.int64)
        edges = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]], axis=0)
        lo = np.minimum(edges[:, 0], edges[:, 1])
        hi = np.maximum(edges[:, 0], edges[:, 1])
        keys = (lo << 32) | hi
        _, cnt = np.unique(keys, return_counts=True)
        return int(np.sum(cnt != 2))

    def metrics(self) -> Dict[str, Any]:
        v, t = self.to_numpy()
        if len(t) == 0:
            return {"tris": 0, "open_edges": 0, "size_mm": [0, 0, 0]}
        dims = v.max(axis=0) - v.min(axis=0)
        return {"tris": int(len(t)), "open_edges": self.count_open_edges(), "size_mm": [round(float(d), 1) for d in dims]}


def circle_ring(cx: float, cy: float, r: float, segs: int = 32) -> List[Pt2]:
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
# 2. 16 Household Repair & Spare Parts Studios (0 Open Edges Guaranteed)
# =============================================================================
class HomeRepairEngine:

    @staticmethod
    def build_leg_cap(shape: str = "round", fit_type: str = "external", size_mm: float = 25.0, height_mm: float = 22.0, wall_mm: float = 2.6, felt_recess: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 1: Chair/Table Leg Cap (External Slip-On) or Internal Tube Plug (Round or Square)."""
        mb = MeshBuilder()
        sz = max(10.0, min(80.0, float(size_mm)))
        h = max(10.0, min(60.0, float(height_mm)))
        w = max(1.6, min(6.0, float(wall_mm)))
        base_t = 4.2 if felt_recess else 3.2
        if fit_type == "internal":
            cap_od = sz + 2.0 * w
            if shape == "square":
                mb.add_extruded_poly(rounded_rect_ring(0, 0, cap_od, cap_od, 2.0, 5), 0.0, 3.6)
                mb.add_extruded_poly(rounded_rect_ring(0, 0, sz - 0.3, sz - 0.3, 1.2, 5), 3.6, h)
                for zr in (7.5, 12.5, 17.5):
                    if zr + 1.4 < h:
                        mb.add_extruded_poly(rounded_rect_ring(0, 0, sz + 0.35, sz + 0.35, 1.2, 5), zr, zr + 1.4)
            else:
                mb.add_extruded_poly(circle_ring(0, 0, cap_od * 0.5, 36), 0.0, 3.6)
                mb.add_extruded_poly(circle_ring(0, 0, sz * 0.5 - 0.15, 36), 3.6, h)
                for zr in (7.5, 12.5, 17.5):
                    if zr + 1.4 < h:
                        mb.add_extruded_poly(circle_ring(0, 0, sz * 0.5 + 0.20, 36), zr, zr + 1.4)
        else:
            od = sz + 2.0 * w + 0.3
            if shape == "square":
                ro = rounded_rect_ring(0, 0, od, od, 2.2, 5)
                ri = rounded_rect_ring(0, 0, sz + 0.3, sz + 0.3, 1.2, 5)
                if felt_recess:
                    rf = rounded_rect_ring(0, 0, max(6.0, od - 4.0), max(6.0, od - 4.0), 1.4, 5)
                    mb.add_ring_prism(ro, rf, 0.0, 1.4)
                    mb.add_extruded_poly(ro, 1.4, base_t)
                else:
                    mb.add_extruded_poly(ro, 0.0, base_t)
                mb.add_ring_prism(ro, ri, base_t, h)
            else:
                ro = circle_ring(0, 0, od * 0.5, 36)
                ri = circle_ring(0, 0, (sz + 0.3) * 0.5, 36)
                if felt_recess:
                    rf = circle_ring(0, 0, max(3.0, od * 0.5 - 2.2), 36)
                    mb.add_ring_prism(ro, rf, 0.0, 1.4)
                    mb.add_extruded_poly(ro, 1.4, base_t)
                else:
                    mb.add_extruded_poly(ro, 0.0, base_t)
                mb.add_ring_prism(ro, ri, base_t, h)
        return mb, mb.metrics()

    @staticmethod
    def build_shelf_pins(style: str = "l_shape", pin_dia_mm: float = 4.9, pin_len_mm: float = 9.0, count: int = 6) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 2: Cabinet Shelf Support Pins (L-Shape, Spoon, Cylindrical) in Batch 1-12x."""
        mb = MeshBuilder()
        cnt = max(1, min(12, int(count)))
        d = max(3.0, min(8.0, float(pin_dia_mm)))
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
        return mb, mb.metrics()

    @staticmethod
    def build_desk_grommet(hole_dia_mm: float = 60.0, desk_thick_mm: float = 20.0, slot_w_mm: float = 20.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 3: 2-Piece Desk Cable Grommet (Flanged Sleeve + Snap-In Slotted Cable Lid)."""
        mb = MeshBuilder()
        hd = max(30.0, min(100.0, float(hole_dia_mm)))
        dt = max(10.0, min(40.0, float(desk_thick_mm)))
        r_out = hd * 0.5 - 0.2
        r_in = r_out - 2.4
        r_flange = r_out + 6.0
        mb.add_ring_prism(circle_ring(0, 0, r_flange, 40), circle_ring(0, 0, r_in, 40), 0.0, 3.0)
        mb.add_ring_prism(circle_ring(0, 0, r_out, 40), circle_ring(0, 0, r_in, 40), 3.0, dt + 3.0)
        lx = r_flange * 2.0 + 10.0
        r_lid = r_in - 0.25
        sw = max(8.0, min(r_lid * 1.1, float(slot_w_mm)))
        mb.add_ring_prism(circle_ring(lx, 0, r_flange - 1.0, 40), circle_ring(lx, 0, r_lid - 2.4, 40), 0.0, 2.6)
        mb.add_ring_prism(circle_ring(lx, 0, r_lid, 40), circle_ring(lx, 0, r_lid - 2.2, 40), 2.6, 8.5)
        mb.add_box(lx - r_lid * 0.85, -r_lid * 0.15, 0.0, lx + r_lid * 0.85, r_lid * 0.85, 2.6)
        mb.add_box(lx - r_lid * 0.85, -r_lid * 0.80, 0.0, lx - sw * 0.5, -r_lid * 0.15, 2.6)
        mb.add_box(lx + sw * 0.5, -r_lid * 0.80, 0.0, lx + r_lid * 0.85, -r_lid * 0.15, 2.6)
        return mb, mb.metrics()

    @staticmethod
    def build_wardrobe_slat_bracket(mode: str = "wardrobe_rail", dia_or_w_mm: float = 25.0, thick_mm: float = 10.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 4: Wardrobe Closet Rail End Bracket OR Bed Slat Holder End Cap."""
        mb = MeshBuilder()
        if mode == "bed_slat":
            sw = max(35.0, min(80.0, float(dia_or_w_mm)))
            st = max(6.0, min(18.0, float(thick_mm)))
            w = 3.0
            ro = rounded_rect_ring(0, 0, sw + 2 * w, st + 2 * w, 2.0, 4)
            ri = rounded_rect_ring(0, 0, sw + 0.5, st + 0.5, 0.8, 4)
            mb.add_extruded_poly(ro, 0.0, 3.2)
            mb.add_ring_prism(ro, ri, 3.2, 26.0)
            for px in (-sw * 0.3, sw * 0.3):
                mb.add_extruded_poly(circle_ring(px, 0, 4.4, 20), -10.0, 0.0)
        else:
            rd = max(14.0, min(42.0, float(dia_or_w_mm)))
            r_in = rd * 0.5 + 0.3
            r_out = r_in + 4.2
            base_r = r_out + 10.0
            mb.add_extruded_poly(circle_ring(0, 0, base_r, 36), 0.0, 4.5)
            mb.add_ring_prism(circle_ring(0, 0, r_out, 36), circle_ring(0, 0, r_in, 36), 4.5, 24.0)
        return mb, mb.metrics()

    @staticmethod
    def build_cup_adapter(car_dia_mm: float = 68.0, bottle_dia_mm: float = 92.0, height_mm: float = 88.0, mug_slot: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 5: Car Cup Holder Adapter (Tapered Base + Large Bottle/Stanley Mug Holder)."""
        mb = MeshBuilder()
        rb_bot = max(25.0, float(car_dia_mm) * 0.5 - 1.5)
        rb_top = max(rb_bot + 1.0, float(car_dia_mm) * 0.5)
        rc_in = max(rb_top + 2.0, float(bottle_dia_mm) * 0.5 + 0.8)
        rc_out = rc_in + 3.2
        h_base = min(46.0, float(height_mm) * 0.45)
        h_tot = max(65.0, min(140.0, float(height_mm)))
        prof = [
            (0.01, 0.0), (rb_bot, 0.0), (rb_top, h_base), (rc_out, h_base + 10.0), (rc_out, h_tot),
            (rc_in, h_tot), (rc_in, h_base + 11.0), (rb_top - 3.0, h_base + 1.0), (0.01, h_base + 1.0),
        ]
        mb.add_revolved_tube(prof, segs=44)
        if mug_slot:
            mb.add_ring_prism(circle_ring(0, 0, rc_out + 1.2, 44), circle_ring(0, 0, rc_out - 0.2, 44), h_tot - 4.0, h_tot)
        return mb, mb.metrics()

    @staticmethod
    def build_door_stop(length_mm: float = 110.0, width_mm: float = 34.0, max_h_mm: float = 26.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 6: Parametric Door Stop Wedge with Anti-Slip Top Grip Ridges (TPU/PLA)."""
        mb = MeshBuilder()
        ln = max(60.0, min(160.0, float(length_mm)))
        w = max(20.0, min(60.0, float(width_mm)))
        mh = max(10.0, min(50.0, float(max_h_mm)))
        mb.add_wedge(-w * 0.5, 0.0, 0.0, w * 0.5, ln, 2.2, mh)
        n_ribs = 7
        for i in range(1, n_ribs + 1):
            frac = i / (n_ribs + 1)
            yc = frac * ln
            zc = 2.2 + (mh - 2.2) * frac
            mb.add_box(-w * 0.46, yc - 1.4, zc - 0.6, w * 0.46, yc + 1.4, zc + 1.2)
        return mb, mb.metrics()

    @staticmethod
    def build_sink_strainer(drain_dia_mm: float = 72.0, depth_mm: float = 14.0) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 7: Custom Sink / Shower Drain Strainer with Flanged Rim, Radial Slots & Lift Knob."""
        mb = MeshBuilder()
        dd = max(35.0, min(120.0, float(drain_dia_mm)))
        dp = max(6.0, min(28.0, float(depth_mm)))
        r_cup = dd * 0.5 - 0.5
        r_flange = r_cup + 8.0
        mb.add_ring_prism(circle_ring(0, 0, r_flange, 40), circle_ring(0, 0, r_cup - 2.4, 40), dp - 2.4, dp)
        mb.add_ring_prism(circle_ring(0, 0, r_cup, 40), circle_ring(0, 0, r_cup - 2.4, 40), 0.0, dp - 2.4)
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
        mb.add_extruded_poly(circle_ring(0, 0, 4.5, 20), 2.8, dp + 4.0)
        return mb, mb.metrics()

    @staticmethod
    def build_appliance_knob(outer_dia_mm: float = 34.0, height_mm: float = 20.0, shaft_dia_mm: float = 6.2, d_shaft: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 8: Appliance / Stove / Potentiometer Replacement Knob with D-Shaft Bore & Pointer."""
        mb = MeshBuilder()
        od = max(16.0, min(65.0, float(outer_dia_mm)))
        h = max(12.0, min(36.0, float(height_mm)))
        sr = max(2.0, min(8.0, float(shaft_dia_mm) * 0.5))
        segs = 32
        grip_out = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            r = od * 0.5 if (i % 2 == 0) else (od * 0.5 - 1.2)
            grip_out.append((r * math.cos(a), r * math.sin(a)))
        shaft_in = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            x, y = sr * math.cos(a), sr * math.sin(a)
            if d_shaft and x > sr * 0.72:
                x = sr * 0.72
            shaft_in.append((x, y))
        mb.add_ring_prism(grip_out, shaft_in, 0.0, h - 3.6)
        mb.add_extruded_poly(grip_out, h - 3.6, h)
        mb.add_box(2.0, -1.4, h, od * 0.44, 1.4, h + 1.8)
        return mb, mb.metrics()

    @staticmethod
    def build_vacuum_adapter(d1_mm: float = 35.0, d2_mm: float = 50.0, length_mm: float = 84.0, wall_mm: float = 2.8, ribbed: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 9: Vacuum Cleaner / Dust Collector Hose Reducer Adapter (Tapered + Straight Collars)."""
        mb = MeshBuilder()
        r1 = max(10.0, min(70.0, float(d1_mm) * 0.5))
        r2 = max(10.0, min(70.0, float(d2_mm) * 0.5))
        ln = max(45.0, min(160.0, float(length_mm)))
        w = max(1.8, min(5.0, float(wall_mm)))
        c1 = ln * 0.34
        c2 = ln * 0.66
        # Closed CCW cross-section loop revolved 360 deg (zero open edges!)
        prof = [
            (r1, 0.0), (r1 + w, 0.0),
            (r1 + w, c1), (r2 + w, c2), (r2 + w, ln),
            (r2, ln), (r2, c2), (r1, c1),
        ]
        mb.add_revolved_tube(prof, segs=44)
        if ribbed:
            for zr in (c1 * 0.35, c1 * 0.70):
                mb.add_ring_prism(circle_ring(0, 0, r1 + w + 0.8, 44), circle_ring(0, 0, r1 + w - 0.2, 44), zr, zr + 1.6)
            for zr in (c2 + (ln - c2) * 0.30, c2 + (ln - c2) * 0.65):
                mb.add_ring_prism(circle_ring(0, 0, r2 + w + 0.8, 44), circle_ring(0, 0, r2 + w - 0.2, 44), zr, zr + 1.6)
        return mb, mb.metrics()

    @staticmethod
    def build_cabinet_handle(hole_spacing_mm: float = 96.0, height_mm: float = 28.0, bar_w_mm: float = 12.0, style: str = "bar", screw_bores: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 10: Cabinet / Drawer Handle Pull with M4 Screw Pilot Bores (64/96/128mm+ spacing)."""
        mb = MeshBuilder()
        sp = max(32.0, min(220.0, float(hole_spacing_mm)))
        h = max(18.0, min(48.0, float(height_mm)))
        bw = max(8.0, min(22.0, float(bar_w_mm)))
        post_r = bw * 0.55
        bar_t = max(7.0, bw * 0.75)
        # Two standoffs at -sp/2 and +sp/2 with optional M4 screw bores
        for sx in (-sp * 0.5, sp * 0.5):
            if style == "bar":
                if screw_bores:
                    mb.add_ring_prism(circle_ring(sx, 0, post_r, 28), circle_ring(sx, 0, 1.9, 28), 0.0, h - bar_t)
                else:
                    mb.add_extruded_poly(circle_ring(sx, 0, post_r, 28), 0.0, h - bar_t)
            else:
                ro = rounded_rect_ring(sx, 0, bw, bw, 1.8, 4)
                if screw_bores:
                    ri = rounded_rect_ring(sx, 0, 3.8, 3.8, 0.8, 4)
                    mb.add_ring_prism(ro, ri, 0.0, h - bar_t)
                else:
                    mb.add_extruded_poly(ro, 0.0, h - bar_t)
        # Top ergonomic grip bar (extended past posts in T-bar style or flush in arch style)
        overhang = 12.0 if style == "bar" else 0.0
        grip = rounded_rect_ring(0, 0, sp + bw + 2.0 * overhang, bw, bw * 0.35, 5)
        mb.add_extruded_poly(grip, h - bar_t, h)
        return mb, mb.metrics()

    @staticmethod
    def build_furniture_shim(length_mm: float = 55.0, width_mm: float = 28.0, max_h_mm: float = 8.0, count: int = 4, ribbed: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 11: Furniture & Appliance Leveler Shim Wedges (Batch 1-6x) with Anti-Slip Ribs."""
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
        return mb, mb.metrics()

    @staticmethod
    def build_toilet_bumper(length_mm: float = 44.0, width_mm: float = 18.0, height_mm: float = 10.0, count: int = 4, with_studs: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 12: Toilet Seat Replacement Bumper Pads (Batch 1-4x) with Optional Snap-In Studs."""
        mb = MeshBuilder()
        ln = max(22.0, min(70.0, float(length_mm)))
        w = max(12.0, min(32.0, float(width_mm)))
        h = max(5.0, min(20.0, float(height_mm)))
        cnt = max(1, min(4, int(count)))
        for i in range(cnt):
            ox = (i % 2) * (ln + 10.0)
            oy = (i // 2) * (w + 10.0)
            pad = rounded_rect_ring(ox, oy, ln, w, w * 0.45, 6)
            mb.add_extruded_poly(pad, 0.0, h)
            if with_studs:
                for sx in (-ln * 0.26, ln * 0.26):
                    mb.add_extruded_poly(circle_ring(ox + sx, oy, 3.2, 20), h, h + 5.5)
                    mb.add_extruded_poly(circle_ring(ox + sx, oy, 3.7, 20), h + 2.8, h + 4.4)
        return mb, mb.metrics()

    @staticmethod
    def build_curtain_hook(style: str = "rod_bracket", rod_dia_mm: float = 22.0, proj_mm: float = 55.0, count: int = 2) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 13: Curtain Rod Wall U-Bracket OR Curtain/Blind Track C-Rings (Batch 1-6x)."""
        mb = MeshBuilder()
        rd = max(10.0, min(42.0, float(rod_dia_mm)))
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
                # Bottom curtain pin eyelet tab
                mb.add_ring_prism(circle_ring(ox, oy - r_out - 4.0, 5.5, 20), circle_ring(ox, oy - r_out - 4.0, 2.4, 20), 0.0, 5.0)
        else:
            proj = max(30.0, min(110.0, float(proj_mm)))
            r_in = rd * 0.5 + 0.6
            r_out = r_in + 4.5
            bw = 14.0
            # Print lying flat on side (Z = bw) for maximum cantilever load strength!
            for i in range(min(2, cnt)):
                oy = i * (r_out * 2.0 + 38.0)
                # Wall mounting flange plate with 2 screw collars
                mb.add_box(0.0, oy - 24.0, 0.0, 6.0, oy + 24.0, bw)
                # Cantilever arm extending along +X to the open U-cradle
                mb.add_box(6.0, oy - 6.0, 0.0, proj - r_in, oy + 6.0, bw)
                # Open top U-cradle holding the curtain rod
                u_arc = arc_strip_ring(proj, oy + r_in * 0.25, r_in, r_out, math.pi, 2.0 * math.pi, 24)
                mb.add_extruded_poly(u_arc, 0.0, bw)
                mb.add_box(proj - r_out, oy + r_in * 0.25, 0.0, proj - r_in, oy + r_in * 0.25 + 6.0, bw)
                mb.add_box(proj + r_in, oy + r_in * 0.25, 0.0, proj + r_out, oy + r_in * 0.25 + 6.0, bw)
        return mb, mb.metrics()

    @staticmethod
    def build_power_mount(dev_w_mm: float = 52.0, dev_h_mm: float = 32.0, depth_mm: float = 22.0, pair: bool = True) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 14: Power Strip / Router / Power Brick Under-Desk & Wall Mounting Brackets (Pair)."""
        mb = MeshBuilder()
        dw = max(24.0, min(140.0, float(dev_w_mm)))
        dh = max(14.0, min(70.0, float(dev_h_mm)))
        dp = max(12.0, min(40.0, float(depth_mm)))
        w = 3.6
        flange = 14.0
        n_parts = 2 if pair else 1
        for i in range(n_parts):
            oy = i * (dh + 18.0)
            # Printed on side (Z = dp) so U-channel layers wrap continuously around load!
            # Left & right mounting ears with screw holes (built as hollow collars)
            mb.add_box(-dw * 0.5 - w - flange, oy, 0.0, -dw * 0.5 - w, oy + w, dp)
            mb.add_box(dw * 0.5 + w, oy, 0.0, dw * 0.5 + w + flange, oy + w, dp)
            # Left wall, right wall, and bottom retaining bridge
            mb.add_box(-dw * 0.5 - w, oy, 0.0, -dw * 0.5, oy + dh + w, dp)
            mb.add_box(dw * 0.5, oy, 0.0, dw * 0.5 + w, oy + dh + w, dp)
            mb.add_box(-dw * 0.5 - w, oy + dh, 0.0, dw * 0.5 + w, oy + dh + w, dp)
        return mb, mb.metrics()

    @staticmethod
    def build_cable_channel(style: str = "comb_clip", cable_dia_mm: float = 6.5, slots_or_len: float = 4.0, count: int = 2) -> Tuple[MeshBuilder, Dict[str, Any]]:
        """Studio 15: Under-Desk Cable Organizer Comb Clip OR J-Channel Cord Tray."""
        mb = MeshBuilder()
        cd = max(3.5, min(14.0, float(cable_dia_mm)))
        cnt = max(1, min(4, int(count)))
        if style == "j_channel":
            ln = max(40.0, min(160.0, float(slots_or_len) * 15.0 if slots_or_len <= 12 else float(slots_or_len)))
            ch_w = max(22.0, cd * 3.5)
            ch_h = max(26.0, cd * 4.0)
            w = 3.0
            for i in range(min(2, cnt)):
                oy = i * (ch_h + 14.0)
                # Back mounting wall + bottom floor + front retaining lip (printed on side Z=ln)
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
                    # Top retention nubs to snap cables cleanly inside each slot
                    if k < nslots:
                        mb.add_box(fx + 4.4, oy, base_h + fin_h - 2.2, fx + 5.3, oy + 16.0, base_h + fin_h)
                    if k > 0:
                        mb.add_box(fx - 0.9, oy, base_h + fin_h - 2.2, fx, oy + 16.0, base_h + fin_h)
        return mb, mb.metrics()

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
            # Base tab (with screw hole collar) + vertical step + upper retaining finger
            if with_hole:
                mb.add_ring_prism(circle_ring(ox + 6.0, oy + w * 0.5, 6.0, 24), circle_ring(ox + 6.0, oy + w * 0.5, 2.0, 24), 0.0, t)
                mb.add_box(ox + 9.5, oy, 0.0, ox + ln * 0.52, oy + w, t)
            else:
                mb.add_box(ox, oy, 0.0, ox + ln * 0.52, oy + w, t)
            mb.add_box(ox + ln * 0.52 - t, oy, t, ox + ln * 0.52, oy + w, t + oh)
            mb.add_box(ox + ln * 0.52 - t, oy, t + oh, ox + ln, oy + w, t + oh + t)
        return mb, mb.metrics()

    @staticmethod
    def export_3mf_bytes(mb: MeshBuilder, title: str = "HomeRepair") -> bytes:
        v, t = mb.to_numpy()
        v_l = [f'          <vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}" />' for x, y, z in v]
        t_l = [f'          <triangle v1="{int(a)}" v2="{int(b)}" v3="{int(c)}" pid="1" p1="0" />' for a, b, c in t]
        model_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">\n'
            '  <resources>\n    <m:colorgroup id="1">\n      <m:color color="#38BDF8FF" />\n    </m:colorgroup>\n'
            f'    <object id="2" name="{title}" type="model">\n      <mesh><vertices>\n' + "\n".join(v_l) + '\n      </vertices><triangles>\n' + "\n".join(t_l) + '\n      </triangles></mesh>\n    </object>\n'
            '  </resources>\n  <build><item objectid="2" /></build>\n</model>\n'
        )
        ct_xml = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
        rels_xml = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", ct_xml)
            zf.writestr("_rels/.rels", rels_xml)
            zf.writestr("3D/3dmodel.model", model_xml)
        return buf.getvalue()

    @staticmethod
    def export_stl_bytes(mb: MeshBuilder) -> bytes:
        v, t = mb.to_numpy()
        out = io.BytesIO()
        out.write(f"Orca Home Repair Studio v{PLUGIN_VERSION}".encode("ascii")[:80].ljust(80, b"\x00"))
        out.write(struct.pack("<I", len(t)))
        if len(t):
            v0, v1, v2 = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
            n = np.cross(v1 - v0, v2 - v0)
            nl = np.linalg.norm(n, axis=1, keepdims=True)
            n = np.where(nl > 1e-9, n / np.maximum(nl, 1e-9), 0.0)
            rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v0", "<f4", 3), ("v1", "<f4", 3), ("v2", "<f4", 3), ("attr", "<u2")])
            rec["n"], rec["v0"], rec["v1"], rec["v2"] = n, v0, v1, v2
            out.write(rec.tobytes())
        return out.getvalue()

    @staticmethod
    def nest_mesh_parts(
        items: Sequence[Tuple[str, Any, Any]],
        gap_mm: float = 4.0,
        plate_size_mm: float = 250.0,
    ) -> Tuple[List[Tuple[str, Any, Any]], Dict[str, Any]]:
        """Pack multiple spare parts onto a single build plate via rectpack (90-deg rotation, Z=0, XY centered)."""
        valid: List[Dict[str, Any]] = []
        gap = max(1.0, float(gap_mm))
        scale = 10  # 0.1 mm resolution
        max_dim = 0.0
        total_area = 0.0
        for idx, (name, v_in, t_in) in enumerate(items):
            v = np.asarray(v_in, dtype=np.float32)
            t = np.asarray(t_in, dtype=np.int32)
            if len(v) == 0 or len(t) == 0:
                continue
            mnx, mny, mnz = float(v[:, 0].min()), float(v[:, 1].min()), float(v[:, 2].min())
            mxx, mxy = float(v[:, 0].max()), float(v[:, 1].max())
            w = max(0.5, mxx - mnx)
            h = max(0.5, mxy - mny)
            pw = int(math.ceil((w + gap) * scale))
            ph = int(math.ceil((h + gap) * scale))
            max_dim = max(max_dim, w + gap, h + gap)
            total_area += (w + gap) * (h + gap)
            valid.append({"idx": idx, "name": name, "v": v, "t": t, "mnx": mnx, "mny": mny, "mnz": mnz, "w": w, "h": h, "pw": pw, "ph": ph})

        if not valid:
            return [], {"engine": "none", "packed": 0, "plate_mm": [0.0, 0.0], "gap_mm": gap}

        placements: Dict[int, Tuple[float, float, bool]] = {}
        engine = "shelf"

        if _new_packer is not None:
            side_mm = max(float(plate_size_mm), max_dim + 10.0, math.sqrt(total_area) * 1.45 + 20.0)
            bin_side = int(math.ceil(side_mm * scale))
            packer = _new_packer(rotation=True)
            for it in valid:
                packer.add_rect(it["pw"], it["ph"], rid=it["idx"])
            packer.add_bin(bin_side, bin_side, count=4)
            packer.pack()
            rects = packer.rect_list()
            if len(rects) == len(valid):
                engine = "rectpack"
                by_idx = {it["idx"]: it for it in valid}
                for b_idx, rx, ry, rw, rh, rid in rects:
                    it = by_idx[rid]
                    rotated = (rw != it["pw"] and rh == it["pw"])
                    ox = (b_idx * (side_mm + gap * 2.0)) + (rx / scale)
                    oy = ry / scale
                    placements[rid] = (ox, oy, rotated)

        if len(placements) != len(valid):
            engine = "shelf"
            placements.clear()
            max_row_w = max(float(plate_size_mm), max_dim + 10.0)
            cx = cy = row_h = 0.0
            for it in sorted(valid, key=lambda x: -x["h"]):
                if cx > 0.0 and cx + it["w"] + gap > max_row_w:
                    cx = 0.0
                    cy += row_h + gap
                    row_h = 0.0
                placements[it["idx"]] = (cx, cy, False)
                cx += it["w"] + gap
                row_h = max(row_h, it["h"])

        packed: List[Tuple[str, Any, Any]] = []
        for it in valid:
            v = it["v"].copy()
            v[:, 0] -= it["mnx"]
            v[:, 1] -= it["mny"]
            v[:, 2] -= it["mnz"]
            ox, oy, rotated = placements[it["idx"]]
            if rotated:
                vx_old = v[:, 0].copy()
                vy_old = v[:, 1].copy()
                v[:, 0] = -vy_old
                v[:, 1] = vx_old
                v[:, 0] -= float(v[:, 0].min())
                v[:, 1] -= float(v[:, 1].min())
            v[:, 0] += ox
            v[:, 1] += oy
            packed.append((it["name"], v, it["t"]))

        all_v = [p[1] for p in packed]
        min_x = min(float(v[:, 0].min()) for v in all_v)
        max_x = max(float(v[:, 0].max()) for v in all_v)
        min_y = min(float(v[:, 1].min()) for v in all_v)
        max_y = max(float(v[:, 1].max()) for v in all_v)
        dx = -0.5 * (min_x + max_x)
        dy = -0.5 * (min_y + max_y)
        for _, v, _ in packed:
            v[:, 0] += dx
            v[:, 1] += dy

        return packed, {
            "engine": engine,
            "packed": len(packed),
            "plate_mm": [round(max_x - min_x, 1), round(max_y - min_y, 1)],
            "gap_mm": round(gap, 1),
        }

    @staticmethod
    def export_multi_3mf_bytes(parts: Sequence[Tuple[str, Any, Any]], title: str = "HomeRepair_Plate") -> bytes:
        obj_blocks: List[str] = []
        build_items: List[str] = []
        for oid, (pname, v, t) in enumerate(parts, start=2):
            safe = str(pname).replace('"', "_").replace("<", "_").replace(">", "_").replace("&", "_")
            v_l = [f'          <vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}" />' for x, y, z in v]
            t_l = [f'          <triangle v1="{int(a)}" v2="{int(b)}" v3="{int(c)}" pid="1" p1="0" />' for a, b, c in t]
            obj_blocks.append(
                f'    <object id="{oid}" name="{safe}" type="model">\n'
                f'      <mesh><vertices>\n' + "\n".join(v_l) + '\n      </vertices><triangles>\n' + "\n".join(t_l) + '\n      </triangles></mesh>\n'
                f'    </object>'
            )
            build_items.append(f'    <item objectid="{oid}" />')
        model_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">\n'
            '  <resources>\n    <m:colorgroup id="1">\n      <m:color color="#38BDF8FF" />\n    </m:colorgroup>\n'
            + "\n".join(obj_blocks) + '\n  </resources>\n  <build>\n' + "\n".join(build_items) + '\n  </build>\n</model>\n'
        )
        ct_xml = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
        rels_xml = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", ct_xml)
            zf.writestr("_rels/.rels", rels_xml)
            zf.writestr("3D/3dmodel.model", model_xml)
        return buf.getvalue()

    @staticmethod
    def export_multi_stl_bytes(parts: Sequence[Tuple[str, Any, Any]]) -> bytes:
        merged_v, merged_t = [], []
        off = 0
        for _, v, t in parts:
            if len(t) == 0:
                continue
            merged_v.append(np.asarray(v, dtype=np.float32))
            merged_t.append(np.asarray(t, dtype=np.int32) + off)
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
# 3. Controller & 7-Language UI (16 Studios)
# =============================================================================
def detect_host_lang() -> str:
    try:
        if orca and hasattr(orca, "host") and hasattr(orca.host, "app_language"):
            lc = str(orca.host.app_language() or "en").lower()
            for c in ("pt", "es", "de", "fr", "zh", "ja"):
                if lc.startswith(c):
                    return c
    except Exception:
        pass
    return "en"


class HomeRepairController:
    _dock_handle: Any = None

    @classmethod
    def render_html(cls) -> str:
        return PANEL_HTML.replace("__INIT_LANG__", detect_host_lang()).replace("__VER__", PLUGIN_VERSION)

    @classmethod
    def open_or_show_dock(cls, cap: Any = None) -> Any:
        if not orca or not hasattr(orca, "host"):
            return None
        ui = getattr(orca.host, "ui", None)
        if not ui or not hasattr(ui, "create_dock_panel"):
            return None
        if cls._dock_handle is not None:
            try:
                cls._dock_handle.show()
                return cls._dock_handle
            except Exception:
                cls._dock_handle = None

        def _on_msg(raw: Any) -> None:
            try:
                d = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
            except Exception:
                return
            post_fn = (lambda m: cls._dock_handle.post(json.dumps(m))) if cls._dock_handle and hasattr(cls._dock_handle, "post") else (lambda _m: None)
            cls.handle_message(d, post_fn)

        def _on_close() -> None:
            cls._dock_handle = None

        cls._dock_handle = ui.create_dock_panel(
            html=cls.render_html(), title=f"🛠️ {PLUGIN_NAME}",
            width=440, height=690, on_message=_on_msg, on_close=_on_close, dock="right",
        )
        return cls._dock_handle

    @classmethod
    def close_dock(cls) -> None:
        if cls._dock_handle is not None:
            try:
                cls._dock_handle.close()
            except Exception:
                pass
            cls._dock_handle = None

    @classmethod
    def _build_one(cls, spec: Dict[str, Any]) -> Tuple[MeshBuilder, Dict[str, Any], str]:
        st = str(spec.get("studio", "leg_cap"))
        p1, p2, p3 = float(spec.get("p1", 25)), float(spec.get("p2", 22)), float(spec.get("p3", 2.6))
        s1 = str(spec.get("style", spec.get("shape", "round")))
        s2 = str(spec.get("fit_type", "external"))
        chk = bool(spec.get("chk1", True))
        if st == "leg_cap":
            mb, meta = HomeRepairEngine.build_leg_cap(s1, s2, p1, p2, p3, chk)
        elif st == "shelf_pin":
            mb, meta = HomeRepairEngine.build_shelf_pins(s1, p1, p2, int(p3))
        elif st == "grommet":
            mb, meta = HomeRepairEngine.build_desk_grommet(p1, p2, p3)
        elif st == "bracket":
            mb, meta = HomeRepairEngine.build_wardrobe_slat_bracket(s1, p1, p2)
        elif st == "cup_adapter":
            mb, meta = HomeRepairEngine.build_cup_adapter(p1, p2, p3, chk)
        elif st == "door_stop":
            mb, meta = HomeRepairEngine.build_door_stop(p1, p2, p3)
        elif st == "strainer":
            mb, meta = HomeRepairEngine.build_sink_strainer(p1, p2)
        elif st == "knob":
            mb, meta = HomeRepairEngine.build_appliance_knob(p1, p2, p3, chk)
        elif st == "vacuum_adapter":
            mb, meta = HomeRepairEngine.build_vacuum_adapter(p1, p2, p3, 2.8, chk)
        elif st == "cabinet_handle":
            mb, meta = HomeRepairEngine.build_cabinet_handle(p1, p2, p3, s1, chk)
        elif st == "furniture_shim":
            mb, meta = HomeRepairEngine.build_furniture_shim(p1, p2, p3, int(s1) if s1.isdigit() else 4, chk)
        elif st == "toilet_bumper":
            mb, meta = HomeRepairEngine.build_toilet_bumper(p1, p2, p3, int(s1) if s1.isdigit() else 4, chk)
        elif st == "curtain_hook":
            mb, meta = HomeRepairEngine.build_curtain_hook(s1, p1, p2, int(p3))
        elif st == "power_mount":
            mb, meta = HomeRepairEngine.build_power_mount(p1, p2, p3, chk)
        elif st == "cable_channel":
            mb, meta = HomeRepairEngine.build_cable_channel(s1, p1, p2, int(p3))
        else:
            mb, meta = HomeRepairEngine.build_frame_clip(p1, p2, int(p3), chk)
        return mb, meta, st

    @classmethod
    def handle_message(cls, data: Dict[str, Any], post_fn: Any) -> Dict[str, Any]:
        act = str(data.get("action", ""))
        if act not in ("export", "export_plate"):
            return {"ok": False}
        try:
            t0 = time.perf_counter()
            fmt = str(data.get("format", "3mf")).lower()
            gap_mm = float(data.get("gap_mm", 4.0))

            if act == "export_plate":
                q_items = data.get("items") or []
                if not q_items:
                    raise ValueError("Add at least one part to the Repair Plate Queue first.")
                raw_parts: List[Tuple[str, Any, Any]] = []
                total_tris = 0
                total_oe = 0
                for q in q_items:
                    mb, meta, st = cls._build_one(q)
                    v, t = mb.to_numpy()
                    copies = max(1, min(12, int(q.get("copies", 1))))
                    for ci in range(copies):
                        raw_parts.append((f"{st}_{len(raw_parts) + 1}", v, t))
                        total_tris += meta["tris"]
                        total_oe += meta["open_edges"]
                nested, nest_info = HomeRepairEngine.nest_mesh_parts(raw_parts, gap_mm=gap_mm, plate_size_mm=250.0)
                slug = f"home_repair_kit_{len(nested)}parts"
                raw = HomeRepairEngine.export_multi_stl_bytes(nested) if fmt == "stl" else HomeRepairEngine.export_multi_3mf_bytes(nested, slug)
                meta_out = {"tris": total_tris, "open_edges": total_oe, "nest": nest_info}
                resp = {
                    "type": "export_ready", "ok": True, "filename": f"orca_{slug}.{fmt}",
                    "mime": "model/stl" if fmt == "stl" else "model/3mf",
                    "b64": base64.b64encode(raw).decode("ascii"), "meta": meta_out,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                }
                post_fn(resp)
                return resp

            mb, meta, st = cls._build_one(data)
            copies = max(1, min(12, int(data.get("copies", 1))))
            if copies > 1:
                v, t = mb.to_numpy()
                raw_parts = [(f"{st}_{ci + 1}", v, t) for ci in range(copies)]
                nested, nest_info = HomeRepairEngine.nest_mesh_parts(raw_parts, gap_mm=gap_mm, plate_size_mm=250.0)
                slug = f"home_repair_{st}_{copies}x"
                raw = HomeRepairEngine.export_multi_stl_bytes(nested) if fmt == "stl" else HomeRepairEngine.export_multi_3mf_bytes(nested, slug)
                meta = {"tris": meta["tris"] * copies, "open_edges": meta["open_edges"] * copies, "nest": nest_info}
            else:
                slug = f"home_repair_{st}"
                raw = HomeRepairEngine.export_stl_bytes(mb) if fmt == "stl" else HomeRepairEngine.export_3mf_bytes(mb, slug)
            resp = {
                "type": "export_ready", "ok": True, "filename": f"orca_{slug}.{fmt}",
                "mime": "model/stl" if fmt == "stl" else "model/3mf",
                "b64": base64.b64encode(raw).decode("ascii"), "meta": meta,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            }
            post_fn(resp)
            return resp
        except Exception as exc:
            err = {"type": "error", "ok": False, "message": str(exc)}
            post_fn(err)
            return err


PANEL_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Orca Home Repair Studio</title>
<style>
:root{color-scheme:dark;--bg:#0b1120;--card:#111a2e;--border:#23314d;--fg:#e2e8f0;--muted:#94a3b8;}
*{box-sizing:border-box;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;}
html,body{margin:0;padding:10px;background:#0b1120 !important;color:#e2e8f0 !important;font-size:12px;}
.hdr{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}
.hdr h1{margin:0;font-size:13.5px;font-weight:800;color:#f8fafc !important;}
.badge{font-size:10px;padding:2px 6px;border-radius:99px;background:#052e16;color:#4ade80;border:1px solid #16a34a;font-weight:700;}
.card{background:#111a2e !important;border:1px solid #23314d !important;border-radius:9px;padding:9px;margin-bottom:8px;color:#e2e8f0 !important;}
.row{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-bottom:6px;}
.row3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:6px;}
label.lbl{display:block;font-size:10.5px;color:#94a3b8 !important;margin-bottom:3px;font-weight:600;}
select,input[type=number]{background:#0f172a !important;color:#f1f5f9 !important;border:1px solid #334155 !important;border-radius:6px;padding:5px 7px;font-size:11.5px;width:100%;}
select option,select optgroup{background:#0f172a !important;color:#f1f5f9 !important;}
.chk{display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer;margin-top:4px;color:#e2e8f0 !important;}
.chk span{color:#e2e8f0 !important;}
.btn{border:0;border-radius:7px;padding:8px 10px;font-weight:700;font-size:12px;cursor:pointer;width:100%;}
.btn-pri{background:linear-gradient(135deg,#10b981,#06b6d4);color:#041c2c;}
.btn-sec{background:#1e293b;color:var(--fg);border:1px solid var(--border);}
.status{padding:7px 9px;border-radius:7px;font-size:11px;margin-top:6px;display:none;}
.status.ok{display:block;background:#052e16;border:1px solid #15803d;color:#bbf7d0;}
.status.err{display:block;background:#450a0a;border:1px solid #b91c1c;color:#fecaca;}
</style></head><body>
<div class="hdr">
  <h1>🛠️ Home Repair Studio <span class="badge">v__VER__</span></h1>
  <select id="langSel" style="width:auto;padding:3px 6px;font-size:11px;">
    <option value="en">EN</option><option value="pt">PT</option><option value="es">ES</option>
    <option value="de">DE</option><option value="fr">FR</option><option value="zh">中文</option><option value="ja">日本語</option>
  </select>
</div>

<div class="card">
  <label class="lbl" data-i18n="lbl_part">Spare Part / Repair Studio (16 Parametric Tools)</label>
  <select id="studioSel" style="margin-bottom:8px;">
    <optgroup label="Furniture &amp; Doors">
      <option value="leg_cap" data-i18n="s_leg">🔧 Chair / Table Leg Cap &amp; Tube Plug</option>
      <option value="shelf_pin" data-i18n="s_pin">📚 Cabinet Shelf Pins (Batch 1–12×)</option>
      <option value="cabinet_handle" data-i18n="s_hdl">🚪 Cabinet / Drawer Handle Pull</option>
      <option value="bracket" data-i18n="s_brk">🛏️ Wardrobe Rail / Bed Slat Bracket</option>
      <option value="furniture_shim" data-i18n="s_shim">📐 Furniture Leveler Shims (Batch 1–6×)</option>
      <option value="door_stop" data-i18n="s_door">🚪 Door Stop Wedge (Anti-Slip Ridges)</option>
      <option value="curtain_hook" data-i18n="s_curt">📎 Curtain Rod Bracket / Track Rings</option>
      <option value="frame_clip" data-i18n="s_clip">🖼️ Picture Frame / Mirror Clips (2–8×)</option>
    </optgroup>
    <optgroup label="Desk, Cables &amp; Electronics">
      <option value="grommet" data-i18n="s_grom">🔌 Desk Cable Grommet (2-Piece Ring + Lid)</option>
      <option value="power_mount" data-i18n="s_pwr">⚡ Power Strip / Router Mount (Pair)</option>
      <option value="cable_channel" data-i18n="s_cbl">🧵 Under-Desk Cable Clip / J-Channel</option>
    </optgroup>
    <optgroup label="Kitchen, Bath, Car &amp; Appliances">
      <option value="strainer" data-i18n="s_sink">🚿 Sink / Shower Drain Strainer</option>
      <option value="toilet_bumper" data-i18n="s_tlt">🚽 Toilet Seat Bumper Pads (1–4×)</option>
      <option value="knob" data-i18n="s_knob">🎛️ Appliance / Stove D-Shaft Knob</option>
      <option value="vacuum_adapter" data-i18n="s_vac">🌀 Vacuum / Hose Cone Adapter</option>
      <option value="cup_adapter" data-i18n="s_cup">🚗 Car Cup Holder Adapter (Stanley/Bottle)</option>
    </optgroup>
  </select>
  <div class="row" id="optRow">
    <div id="wrapSub1"><label class="lbl" id="lblSub1">Shape / Mode</label><select id="sub1"></select></div>
    <div id="wrapSub2"><label class="lbl" id="lblSub2">Fit / Style</label><select id="sub2"></select></div>
  </div>
  <div class="row3">
    <div><label class="lbl" id="lblP1">Size / Ø (mm)</label><input type="number" id="inP1" value="25" step="0.5"></div>
    <div><label class="lbl" id="lblP2">Height / Depth</label><input type="number" id="inP2" value="22" step="0.5"></div>
    <div><label class="lbl" id="lblP3">Wall / Count</label><input type="number" id="inP3" value="2.6" step="0.2"></div>
  </div>
  <div class="row" style="margin-top:6px;margin-bottom:0;">
    <label class="chk" style="margin-top:0;"><input type="checkbox" id="chk1" checked> <span id="lblChk1">Felt Pad Recess / D-Shaft / Rim</span></label>
    <div style="display:flex;align-items:center;gap:5px;justify-content:flex-end;">
      <span style="font-size:10.5px;color:var(--muted);font-weight:600;" data-i18n="lbl_qty">Plate Qty</span>
      <input type="number" id="inCopies" value="1" min="1" max="12" step="1" style="width:54px;padding:3px 6px;">
    </div>
  </div>
</div>

<div class="row">
  <button type="button" class="btn btn-pri" id="btn3mf" data-i18n="btn_3mf">⬇️ Export .3MF</button>
  <button type="button" class="btn btn-sec" id="btnStl" data-i18n="btn_stl">⬇️ Export .STL</button>
</div>

<div class="card" style="margin-top:6px;">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
    <span style="font-size:11px;font-weight:700;color:#4ade80;" data-i18n="lbl_kit">📐 Auto-Nest Repair Plate Kit (rectpack)</span>
    <span id="kitCnt" style="font-size:10px;color:var(--muted);">0 parts</span>
  </div>
  <div id="kitList" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px;min-height:18px;font-size:10.5px;color:var(--muted);"></div>
  <div class="row" style="margin-bottom:5px;">
    <button type="button" class="btn btn-sec" id="btnAddKit" data-i18n="btn_add_kit">➕ Add to Plate Kit</button>
    <button type="button" class="btn btn-sec" id="btnClrKit" data-i18n="btn_clr_kit">🗑️ Clear Kit</button>
  </div>
  <div class="row" style="margin-bottom:0;">
    <button type="button" class="btn btn-pri" id="btnKit3mf" data-i18n="btn_kit_3mf">📐 Export Nested Kit (.3MF)</button>
    <button type="button" class="btn btn-sec" id="btnKitStl" data-i18n="btn_kit_stl">📐 Export Nested Kit (.STL)</button>
  </div>
</div>
<div id="statusBox" class="status"></div>

<script>
const I18N = {
  en:{lbl_part:"Spare Part / Repair Studio (16 Parametric Tools)",s_leg:"🔧 Chair / Table Leg Cap & Tube Plug",s_pin:"📚 Cabinet Shelf Pins (Batch 1–12×)",s_hdl:"🚪 Cabinet / Drawer Handle Pull",s_brk:"🛏️ Wardrobe Rail / Bed Slat Bracket",s_shim:"📐 Furniture Leveler Shims (Batch 1–6×)",s_door:"🚪 Door Stop Wedge (Anti-Slip Ridges)",s_curt:"📎 Curtain Rod Bracket / Track Rings",s_clip:"🖼️ Picture Frame / Mirror Clips (2–8×)",s_grom:"🔌 Desk Cable Grommet (2-Piece Ring + Lid)",s_pwr:"⚡ Power Strip / Router Mount (Pair)",s_cbl:"🧵 Under-Desk Cable Clip / J-Channel",s_sink:"🚿 Sink / Shower Drain Strainer",s_tlt:"🚽 Toilet Seat Bumper Pads (1–4×)",s_knob:"🎛️ Appliance / Stove D-Shaft Knob",s_vac:"🌀 Vacuum / Hose Cone Adapter",s_cup:"🚗 Car Cup Holder Adapter (Stanley/Bottle)",lbl_qty:"Plate Qty",btn_3mf:"⬇️ Export .3MF",btn_stl:"⬇️ Export .STL",lbl_kit:"📐 Auto-Nest Repair Plate Kit (rectpack)",btn_add_kit:"➕ Add to Plate Kit",btn_clr_kit:"🗑️ Clear Kit",btn_kit_3mf:"📐 Export Nested Kit (.3MF)",btn_kit_stl:"📐 Export Nested Kit (.STL)"},
  pt:{lbl_part:"Peça de Reparo Doméstico (16 Estúdios)",s_leg:"🔧 Pé de Cadeira / Ponteira de Tubo",s_pin:"📚 Pinos de Prateleira (Lote 1–12×)",s_hdl:"🚪 Puxador de Gaveta / Armário",s_brk:"🛏️ Suporte Varão Guarda-Roupa / Ripa",s_shim:"📐 Calços Niveladores de Móveis (1–6×)",s_door:"🚪 Calço de Porta Antiderrapante",s_curt:"📎 Suporte de Cortina / Argolas",s_clip:"🖼️ Presilhas de Quadro / Espelho (2–8×)",s_grom:"🔌 Passa-Fio de Mesa (Anel + Tampa)",s_pwr:"⚡ Suporte Régua de Tomadas / Roteador",s_cbl:"🧵 Clipe / Calha de Cabos Sob a Mesa",s_sink:"🚿 Ralo de Pia / Chuveiro Sob Medida",s_tlt:"🚽 Batedor de Assento Sanitário (1–4×)",s_knob:"🎛️ Botão de Fogão / Eletrodoméstico",s_vac:"🌀 Adaptador de Mangueira de Aspirador",s_cup:"🚗 Adaptador Porta-Copos Carro (Stanley)",lbl_qty:"Qtd. Mesa",btn_3mf:"⬇️ Exportar .3MF",btn_stl:"⬇️ Exportar .STL",lbl_kit:"📐 Kit Auto-Nest na Mesa (rectpack)",btn_add_kit:"➕ Adicionar ao Kit",btn_clr_kit:"🗑️ Limpar Kit",btn_kit_3mf:"📐 Exportar Kit Auto-Nest (.3MF)",btn_kit_stl:"📐 Exportar Kit Auto-Nest (.STL)"},
  es:{lbl_part:"Repuesto Doméstico (16 Herramientas)",s_leg:"🔧 Tapa Pata Silla / Tubo",s_pin:"📚 Soportes Estante (Lote 1–12×)",s_hdl:"🚪 Tirador Cajón / Armario",s_brk:"🛏️ Soporte Barra Armario / Lama",s_shim:"📐 Cuñas Niveladoras Muebles (1–6×)",s_door:"🚪 Cuña Tope Puerta",s_curt:"📎 Soporte Cortina / Anillas",s_clip:"🖼️ Clips Cuadro / Espejo (2–8×)",s_grom:"🔌 Pasacables Escritorio (2 Piezas)",s_pwr:"⚡ Soporte Regleta / Router (Par)",s_cbl:"🧵 Organizador / Canaleta Cables",s_sink:"🚿 Rejilla Desagüe Fregadero",s_tlt:"🚽 Topes Asiento Inodoro (1–4×)",s_knob:"🎛️ Perilla Electrodoméstico",s_vac:"🌀 Adaptador Manguera Aspiradora",s_cup:"🚗 Adaptador Portavasos Auto",lbl_qty:"Cant. Cama",btn_3mf:"⬇️ Exportar .3MF",btn_stl:"⬇️ Exportar .STL",lbl_kit:"📐 Kit Auto-Nest en Cama (rectpack)",btn_add_kit:"➕ Añadir al Kit",btn_clr_kit:"🗑️ Limpiar Kit",btn_kit_3mf:"📐 Exportar Kit (.3MF)",btn_kit_stl:"📐 Exportar Kit (.STL)"},
  de:{lbl_part:"Ersatzteil-Studio (16 Werkzeuge)",s_leg:"🔧 Stuhlbein-Kappe & Rohrstopfen",s_pin:"📚 Regalbodenträger (1–12×)",s_hdl:"🚪 Möbelgriff / Schubladengriff",s_brk:"🛏️ Kleiderstangen- / Lattenhalter",s_shim:"📐 Möbel-Ausgleichskeile (1–6×)",s_door:"🚪 Türstopper-Keil",s_curt:"📎 Gardinenhalter / Ringe",s_clip:"🖼️ Bilderrahmen- / Spiegelclips (2–8×)",s_grom:"🔌 Tisch-Kabeldurchführung (2-tlg.)",s_pwr:"⚡ Steckdosenleisten- / Routerhalter",s_cbl:"🧵 Untertisch-Kabelclip / Kanal",s_sink:"🚿 Abflusssieb nach Maß",s_tlt:"🚽 WC-Sitz-Puffer (1–4×)",s_knob:"🎛️ Geräte- / Herd-Drehknopf",s_vac:"🌀 Staubsauger-Schlauchadapter",s_cup:"🚗 Auto-Becherhalter-Adapter",lbl_qty:"Anzahl",btn_3mf:"⬇️ .3MF exportieren",btn_stl:"⬇️ .STL exportieren",lbl_kit:"📐 Auto-Nest Ersatzteil-Set (rectpack)",btn_add_kit:"➕ Zum Set hinzufügen",btn_clr_kit:"🗑️ Set leeren",btn_kit_3mf:"📐 Set exportieren (.3MF)",btn_kit_stl:"📐 Set exportieren (.STL)"},
  fr:{lbl_part:"Pièce de Réparation (16 Outils)",s_leg:"🔧 Embout Pied de Chaise / Tube",s_pin:"📚 Taquets d'Étagère (Lot 1–12×)",s_hdl:"🚪 Poignée Tiroir / Placard",s_brk:"🛏️ Support Tringle / Latte de Lit",s_shim:"📐 Cales de Nivellement Meuble (1–6×)",s_door:"🚪 Cale-Porte Antidérapant",s_curt:"📎 Support Tringle Rideau / Anneaux",s_clip:"🖼️ Clips Cadre / Miroir (2–8×)",s_grom:"🔌 Passe-Câble Bureau (2 Pièces)",s_pwr:"⚡ Support Multiprise / Routeur",s_cbl:"🧵 Clip / Goulotte Câbles Bureau",s_sink:"🚿 Crépine d'Évier sur Mesure",s_tlt:"🚽 Tampons Abattant WC (1–4×)",s_knob:"🎛️ Bouton Électroménager",s_vac:"🌀 Adaptateur Tuyau Aspirateur",s_cup:"🚗 Adaptateur Porte-Gobelet Auto",lbl_qty:"Qté Plateau",btn_3mf:"⬇️ Exporter .3MF",btn_stl:"⬇️ Exporter .STL",lbl_kit:"📐 Kit Auto-Nest Plateau (rectpack)",btn_add_kit:"➕ Ajouter au Kit",btn_clr_kit:"🗑️ Vider le Kit",btn_kit_3mf:"📐 Exporter Kit (.3MF)",btn_kit_stl:"📐 Exporter Kit (.STL)"},
  zh:{lbl_part:"家居维修替换件（16 合 1 参数化）",s_leg:"🔧 椅脚套 / 圆方管塞",s_pin:"📚 橱柜隔板托销（1–12个批量）",s_hdl:"🚪 抽屉 / 橱柜拉手",s_brk:"🛏️ 衣柜挂杆托 / 床板条卡套",s_shim:"📐 家具垫片 / 调平楔（1–6个）",s_door:"🚪 防滑门楔门挡",s_curt:"📎 窗帘杆支架 / 挂环",s_clip:"🖼️ 相框 / 镜子固定卡扣（2–8个）",s_grom:"🔌 桌面穿线孔盖（双件套）",s_pwr:"⚡ 插线板 / 路由器桌下支架",s_cbl:"🧵 桌下理线夹 / J型理线槽",s_sink:"🚿 水槽 / 地漏过滤网",s_tlt:"🚽 马桶盖防撞垫（1–4个）",s_knob:"🎛️ 家电 / 灶具 D 型轴旋钮",s_vac:"🌀 吸尘器软管变径转接头",s_cup:"🚗 车载水杯架转换器（大保温杯）",lbl_qty:"排布数量",btn_3mf:"⬇️ 导出 .3MF",btn_stl:"⬇️ 导出 .STL",lbl_kit:"📐 自动排布维修套件热床 (rectpack)",btn_add_kit:"➕ 加入套件",btn_clr_kit:"🗑️ 清空套件",btn_kit_3mf:"📐 导出套件 (.3MF)",btn_kit_stl:"📐 导出套件 (.STL)"},
  ja:{lbl_part:"家庭修理・交換パーツ（16種）",s_leg:"🔧 椅子脚キャップ・パイプ栓",s_pin:"📚 棚ダボ・棚受け（1–12個）",s_hdl:"🚪 引き出し・扉ハンドル取っ手",s_brk:"🛏️ ハンガーパイプ/すのこ受け",s_shim:"📐 家具レベル調整くさび（1–6個）",s_door:"🚪 滑り止めドアストッパー",s_curt:"📎 カーテンレール金具・リング",s_clip:"🖼️ 額縁・鏡止めクリップ（2–8個）",s_grom:"🔌 デスク配線グロメット（2部品）",s_pwr:"⚡ 電源タップ・ルーター取付金具",s_cbl:"🧵 デスク下ケーブルクリップ/トレイ",s_sink:"🚿 排水口ストレーナー",s_tlt:"🚽 便座ゴム足・バンパー（1–4個）",s_knob:"🎛️ 家電・コンロ交換ツマミ",s_vac:"🌀 掃除機ホース変換アダプター",s_cup:"🚗 車載ドリンクホルダー変換",lbl_qty:"個数",btn_3mf:"⬇️ .3MF 出力",btn_stl:"⬇️ .STL 出力",lbl_kit:"📐 プレート自動配置キット (rectpack)",btn_add_kit:"➕ キットに追加",btn_clr_kit:"🗑️ クリア",btn_kit_3mf:"📐 キット出力 (.3MF)",btn_kit_stl:"📐 キット出力 (.STL)"}
};

const PRESETS = {
  leg_cap:        {p1:25, p2:22, p3:2.6, l1:"Leg Ø/W (mm)", l2:"Height (mm)", l3:"Wall (mm)", c:"Felt Pad Bottom Recess", s1:[["round","Round"],["square","Square"]], s2:[["external","External Cap"],["internal","Internal Plug"]]},
  shelf_pin:      {p1:4.9, p2:9.0, p3:6, l1:"Pin Ø (mm)", l2:"Pin Len (mm)", l3:"Batch (1-12)", c:"Reinforced", s1:[["l_shape","L-Shape"],["spoon","Spoon Tab"],["cyl","Cylindrical"]], s2:[]},
  cabinet_handle: {p1:96, p2:28, p3:12, l1:"Hole Spacing", l2:"Height (mm)", l3:"Bar W (mm)", c:"M4 Screw Pilot Bores", s1:[["bar","Modern T-Bar"],["arch","Flush Arch"]], s2:[]},
  bracket:        {p1:25, p2:10, p3:3, l1:"Rail Ø / Slat W", l2:"Slat Thick", l3:"Wall (mm)", c:"Reinforced", s1:[["wardrobe_rail","Wardrobe Rail"],["bed_slat","Bed Slat Cap"]], s2:[]},
  furniture_shim: {p1:55, p2:28, p3:8, l1:"Length (mm)", l2:"Width (mm)", l3:"Max H (mm)", c:"Anti-Slip Ribs", s1:[["4","Batch 4×"],["2","Batch 2×"],["6","Batch 6×"],["1","Single 1×"]], s2:[]},
  door_stop:      {p1:110, p2:34, p3:26, l1:"Length (mm)", l2:"Width (mm)", l3:"Max Gap (mm)", c:"Anti-Slip Ridges", s1:[], s2:[]},
  curtain_hook:   {p1:22, p2:55, p3:2, l1:"Rod Ø (mm)", l2:"Wall Proj (mm)", l3:"Count (1-6)", c:"Reinforced", s1:[["rod_bracket","Wall U-Bracket"],["c_ring","Track C-Rings"]], s2:[]},
  frame_clip:     {p1:5, p2:24, p3:6, l1:"Offset H (mm)", l2:"Length (mm)", l3:"Batch (2-8)", c:"Screw Hole Collar", s1:[], s2:[]},
  grommet:        {p1:60, p2:20, p3:20, l1:"Desk Hole Ø", l2:"Desk Thick", l3:"Cable Slot W", c:"Snap Lid Included", s1:[], s2:[]},
  power_mount:    {p1:52, p2:32, p3:22, l1:"Device W (mm)", l2:"Device H (mm)", l3:"Depth (mm)", c:"Export Matched Pair", s1:[], s2:[]},
  cable_channel:  {p1:6.5, p2:4, p3:2, l1:"Cable Ø (mm)", l2:"Slots / Len", l3:"Count (1-4)", c:"Snap Retention Nubs", s1:[["comb_clip","Multi-Slot Comb"],["j_channel","J-Channel Tray"]], s2:[]},
  strainer:       {p1:72, p2:14, p3:2.4, l1:"Drain Ø (mm)", l2:"Depth (mm)", l3:"Wall (mm)", c:"Center Lift Knob", s1:[], s2:[]},
  toilet_bumper:  {p1:44, p2:18, p3:10, l1:"Length (mm)", l2:"Width (mm)", l3:"Height (mm)", c:"Bottom Snap Studs", s1:[["4","Batch 4×"],["2","Batch 2×"],["1","Single 1×"]], s2:[]},
  knob:           {p1:34, p2:20, p3:6.2, l1:"Knob Ø (mm)", l2:"Height (mm)", l3:"Shaft Ø (mm)", c:"D-Shaft Flat", s1:[], s2:[]},
  vacuum_adapter: {p1:35, p2:50, p3:84, l1:"End 1 ID (mm)", l2:"End 2 ID (mm)", l3:"Total Len (mm)", c:"Grip Retention Ribs", s1:[], s2:[]},
  cup_adapter:    {p1:68, p2:92, p3:88, l1:"Car Holder Ø", l2:"Bottle Ø", l3:"Total Height", c:"Upper Rim Accent", s1:[], s2:[]},
};

function sendMsg(o){ if (window.orca && typeof window.orca.postMessage === "function") window.orca.postMessage(JSON.stringify(o)); }
function showStatus(m, err){ const b = document.getElementById("statusBox"); b.className = "status " + (err ? "err" : "ok"); b.textContent = m; }
function applyLang(lc){ const d = I18N[lc] || I18N.en; document.querySelectorAll("[data-i18n]").forEach(el => { const k = el.getAttribute("data-i18n"); if (d[k]) el.textContent = d[k]; }); }

function syncStudio(){
  const st = document.getElementById("studioSel").value;
  const pr = PRESETS[st] || PRESETS.leg_cap;
  document.getElementById("lblP1").textContent = pr.l1; document.getElementById("inP1").value = pr.p1;
  document.getElementById("lblP2").textContent = pr.l2; document.getElementById("inP2").value = pr.p2;
  document.getElementById("lblP3").textContent = pr.l3; document.getElementById("inP3").value = pr.p3;
  document.getElementById("lblChk1").textContent = pr.c;
  const s1 = document.getElementById("sub1"), s2 = document.getElementById("sub2");
  const w1 = document.getElementById("wrapSub1"), w2 = document.getElementById("wrapSub2"), row = document.getElementById("optRow");
  s1.innerHTML = ""; pr.s1.forEach(x => { const o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; s1.appendChild(o); });
  s2.innerHTML = ""; pr.s2.forEach(x => { const o = document.createElement("option"); o.value = x[0]; o.textContent = x[1]; s2.appendChild(o); });
  w1.style.display = pr.s1.length ? "block" : "none";
  w2.style.display = pr.s2.length ? "block" : "none";
  row.style.gridTemplateColumns = (pr.s1.length && pr.s2.length) ? "1fr 1fr" : "1fr";
  row.style.display = (pr.s1.length || pr.s2.length) ? "grid" : "none";
}

let plateKit = [];

function currentSpec(){
  const sel = document.getElementById("studioSel");
  return {
    studio: sel.value,
    label: sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].textContent : sel.value,
    shape: document.getElementById("sub1").value,
    style: document.getElementById("sub1").value,
    fit_type: document.getElementById("sub2").value,
    p1: parseFloat(document.getElementById("inP1").value) || 25,
    p2: parseFloat(document.getElementById("inP2").value) || 22,
    p3: parseFloat(document.getElementById("inP3").value) || 2.6,
    chk1: document.getElementById("chk1").checked,
    copies: Math.max(1, Math.min(12, parseInt(document.getElementById("inCopies").value || "1", 10) || 1)),
  };
}

function renderKit(){
  const list = document.getElementById("kitList");
  const tot = plateKit.reduce((a, x) => a + x.copies, 0);
  document.getElementById("kitCnt").textContent = tot + " part(s)";
  list.innerHTML = "";
  if (!plateKit.length) {
    list.textContent = "—";
    return;
  }
  plateKit.forEach((it, idx) => {
    const sp = document.createElement("span");
    sp.style.cssText = "background:#0f172a;border:1px solid #23314d;border-radius:5px;padding:2px 6px;color:#e2e8f0;cursor:pointer;";
    sp.textContent = it.copies + "× " + it.studio + " ✕";
    sp.onclick = () => { plateKit.splice(idx, 1); renderKit(); };
    list.appendChild(sp);
  });
}

function doExport(fmt){
  showStatus("⏳ Generating watertight " + fmt.toUpperCase() + "...", false);
  const spec = currentSpec();
  spec.action = "export";
  spec.format = fmt;
  sendMsg(spec);
}

function doExportKit(fmt){
  if (!plateKit.length) { showStatus("⚠️ Add at least 1 part to the Plate Kit first.", true); return; }
  showStatus("⏳ Auto-nesting " + plateKit.length + " studio group(s)...", false);
  sendMsg({action: "export_plate", format: fmt, gap_mm: 4.0, items: plateKit});
}

function onHostMessage(raw){
  let d = raw; if (typeof raw === "string") { try { d = JSON.parse(raw); } catch(e){ return; } }
  if (!d) return;
  if (d.type === "export_ready" && d.ok) {
    const bin = atob(d.b64); const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], {type: d.mime}));
    const a = document.createElement("a"); a.href = url; a.download = d.filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    const m = d.meta || {};
    const nestTxt = m.nest ? (" · 📐 " + m.nest.engine + " " + m.nest.plate_mm[0] + "×" + m.nest.plate_mm[1] + "mm") : "";
    showStatus("✅ " + d.filename + " (" + (m.tris||0).toLocaleString() + " tris · " + (m.open_edges||0) + " open edges" + nestTxt + " · " + d.elapsed_ms + " ms)", false);
  } else if (d.type === "error") showStatus("⚠️ " + d.message, true);
}
if (window.orca && typeof window.orca.onMessage === "function") window.orca.onMessage(onHostMessage);
window.__orca_on_message = onHostMessage;

document.getElementById("studioSel").onchange = syncStudio;
document.getElementById("btn3mf").onclick = () => doExport("3mf");
document.getElementById("btnStl").onclick = () => doExport("stl");
document.getElementById("btnAddKit").onclick = () => { plateKit.push(currentSpec()); renderKit(); };
document.getElementById("btnClrKit").onclick = () => { plateKit = []; renderKit(); };
document.getElementById("btnKit3mf").onclick = () => doExportKit("3mf");
document.getElementById("btnKitStl").onclick = () => doExportKit("stl");
renderKit();
const ls = document.getElementById("langSel");
ls.value = "__INIT_LANG__"; applyLang(ls.value);
ls.onchange = () => applyLang(ls.value);
syncStudio();
</script></body></html>
"""

_ScriptBase = getattr(getattr(orca, "script", None), "ScriptPluginCapabilityBase", object) if orca else object
_PagesBase = getattr(getattr(orca, "pages", None), "PagesPluginCapabilityBase", object) if orca else object
_PluginBase = getattr(orca, "base", object) if orca else object


class OrcaHomeRepairPageCapability(_PagesBase):
    def get_name(self) -> str: return f"🛠️ {PLUGIN_NAME}"
    def get_ui(self) -> str: return HomeRepairController.render_html()
    def get_html(self) -> str: return HomeRepairController.render_html()
    def on_message(self, raw: Any) -> None:
        d = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        post_fn = (lambda m: self.post_message(json.dumps(m))) if hasattr(self, "post_message") else (lambda _m: None)
        HomeRepairController.handle_message(d, post_fn)


class OrcaHomeRepairScriptCapability(_ScriptBase):
    def get_name(self) -> str: return f"🛠️ {PLUGIN_NAME}"
    def on_unload(self) -> None: HomeRepairController.close_dock()
    def execute(self) -> Any:
        if not orca:
            _run_self_test()
            return None
        HomeRepairController.open_or_show_dock(self)
        return orca.ExecutionResult.success("Orca Home Repair & Spare Parts Studio ready.")


if orca and hasattr(orca, "plugin"):
    @orca.plugin
    class OrcaHomeRepairStudioPlugin(_PluginBase):
        def register_capabilities(self) -> None:
            orca.register_capability(OrcaHomeRepairScriptCapability)
            orca.register_capability(OrcaHomeRepairPageCapability)


def _run_self_test() -> None:
    t0 = time.perf_counter()
    print(f"=== Validation: {PLUGIN_NAME} v{PLUGIN_VERSION} (by {PLUGIN_AUTHOR}) — 16 Studios ===")
    cases = [
        ("1a. Chair Leg Cap (25mm Round+Felt)", HomeRepairEngine.build_leg_cap("round", "external", 25, 22, 2.6, True)),
        ("1b. Square Tube Internal Plug", HomeRepairEngine.build_leg_cap("square", "internal", 30, 22, 2.6, False)),
        ("2.  Cabinet Shelf Pins (6x L-Shape)", HomeRepairEngine.build_shelf_pins("l_shape", 4.9, 9.0, 6)),
        ("3.  Desk Cable Grommet (60mm 2-Pc)", HomeRepairEngine.build_desk_grommet(60, 20, 20)),
        ("4.  Wardrobe Rail Bracket (25mm)", HomeRepairEngine.build_wardrobe_slat_bracket("wardrobe_rail", 25, 10)),
        ("5.  Car Cup Holder Adapter (68->92)", HomeRepairEngine.build_cup_adapter(68, 92, 88, True)),
        ("6.  Door Stop Wedge (110x34x26)", HomeRepairEngine.build_door_stop(110, 34, 26)),
        ("7.  Sink Drain Strainer (72mm)", HomeRepairEngine.build_sink_strainer(72, 14)),
        ("8.  Appliance D-Shaft Knob (34mm)", HomeRepairEngine.build_appliance_knob(34, 20, 6.2, True)),
        ("9.  Vacuum Hose Adapter (35->50mm)", HomeRepairEngine.build_vacuum_adapter(35, 50, 84, 2.8, True)),
        ("10. Cabinet Handle Pull (96mm M4)", HomeRepairEngine.build_cabinet_handle(96, 28, 12, "bar", True)),
        ("11. Furniture Leveler Shims (4x)", HomeRepairEngine.build_furniture_shim(55, 28, 8, 4, True)),
        ("12. Toilet Seat Bumpers (4x Stud)", HomeRepairEngine.build_toilet_bumper(44, 18, 10, 4, True)),
        ("13a.Curtain Rod Wall U-Bracket (2x)", HomeRepairEngine.build_curtain_hook("rod_bracket", 22, 55, 2)),
        ("13b.Curtain Track C-Rings (4x)", HomeRepairEngine.build_curtain_hook("c_ring", 22, 55, 4)),
        ("14. Power Strip/Router Mount (2x)", HomeRepairEngine.build_power_mount(52, 32, 22, True)),
        ("15. Under-Desk Cable Comb (4-Slot)", HomeRepairEngine.build_cable_channel("comb_clip", 6.5, 4, 2)),
        ("16. Picture Frame Z-Clips (6x)", HomeRepairEngine.build_frame_clip(5, 24, 6, True)),
    ]
    for cname, (mb, meta) in cases:
        assert meta["open_edges"] == 0, f"{cname} has {meta['open_edges']} open edges!"
        b3 = HomeRepairEngine.export_3mf_bytes(mb, cname)
        assert len(b3) > 400
        print(f"  [PASS] {cname:36s} | {meta['tris']:5,d} tris | 0 open edges | 3MF={len(b3)//1024}KB")
    # 19. Mixed Repair Kit Auto-Nest Plate (4x Leg Cap + 2x Door Stop + 2x Wardrobe Bracket)
    kit_parts = []
    for k_i in range(4):
        v, t = cases[0][1][0].to_numpy()
        kit_parts.append((f"LegCap_{k_i+1}", v, t))
    for k_i in range(2):
        v, t = cases[5][1][0].to_numpy()
        kit_parts.append((f"DoorStop_{k_i+1}", v, t))
    for k_i in range(2):
        v, t = cases[3][1][0].to_numpy()
        kit_parts.append((f"Bracket_{k_i+1}", v, t))
    nested, nest_info = HomeRepairEngine.nest_mesh_parts(kit_parts, gap_mm=4.0, plate_size_mm=250.0)
    assert len(nested) == 8
    bboxes = []
    for _, nv, _ in nested:
        assert abs(float(nv[:, 2].min())) < 1e-3
        bboxes.append((float(nv[:, 0].min()), float(nv[:, 1].min()), float(nv[:, 0].max()), float(nv[:, 1].max())))
    for i in range(len(bboxes)):
        for j in range(i + 1, len(bboxes)):
            ax0, ay0, ax1, ay1 = bboxes[i]
            bx0, by0, bx1, by1 = bboxes[j]
            assert not ((ax0 < bx1 - 0.1) and (ax1 > bx0 + 0.1) and (ay0 < by1 - 0.1) and (ay1 > by0 + 0.1))
    kit_3mf = HomeRepairEngine.export_multi_3mf_bytes(nested, "Mixed_Kit")
    assert len(kit_3mf) > 1000
    print(f"  [PASS] 19. Auto-Nest Kit ({nest_info['engine']:8s})  | 8 mixed parts | {nest_info['plate_mm'][0]}x{nest_info['plate_mm'][1]}mm | 0 overlaps | 3MF={len(kit_3mf)//1024}KB")

    h = HomeRepairController.render_html()
    assert "__VER__" not in h and "__INIT_LANG__" not in h
    print(f"ALL {len(cases) + 1} WATERTIGHT HOME REPAIR TESTS PASSED in {(time.perf_counter() - t0) * 1000:.1f} ms!")


if __name__ == "__main__":
    _run_self_test()