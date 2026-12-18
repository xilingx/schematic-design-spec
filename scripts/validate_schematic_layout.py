#!/usr/bin/env python3
"""
Deterministic Schematic Layout & Wire-First Validator.

Checks a schematic geometry snapshot JSON against hard engineering constraints:
1. Sheet safe-area containment (no out-of-bounds elements)
2. Title-block exclusion (no collisions with bottom-right title block)
3. Functional zone non-overlap, titles, and component containment
4. Component AABB zero-overlap (including pin/label padding)
5. Grid alignment for anchors and wire vertices
6. Orthogonal wire segments (no diagonals) & wire-through-body check
7. Wire-First policy (no pure-NetFlag islands, stub-wire requirement)
8. Complete visible-object geometry and zero annotation/symbol/wire collisions
9. Sheet density / utilization cap (default <= 70%)

Exit codes:
  0 - Pass (0 errors; warnings may be present)
  1 - Fail (one or more errors found)
  2 - Invalid CLI usage or malformed JSON input
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Rect:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Rect":
        x1, x2 = float(d["x_min"]), float(d["x_max"])
        y1, y2 = float(d["y_min"]), float(d["y_max"])
        return cls(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))

    def expanded(self, pad: float) -> "Rect":
        return Rect(
            self.x_min - pad,
            self.y_min - pad,
            self.x_max + pad,
            self.y_max + pad,
        )

    @property
    def width(self) -> float:
        return max(0.0, self.x_max - self.x_min)

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)

    @property
    def area(self) -> float:
        return self.width * self.height

    def contains_rect(self, other: "Rect", eps: float = 1e-6) -> bool:
        return (
            other.x_min >= self.x_min - eps
            and other.y_min >= self.y_min - eps
            and other.x_max <= self.x_max + eps
            and other.y_max <= self.y_max + eps
        )

    def contains_point(self, x: float, y: float, eps: float = 1e-6) -> bool:
        return (
            self.x_min - eps <= x <= self.x_max + eps
            and self.y_min - eps <= y <= self.y_max + eps
        )

    def overlap_dims(self, other: "Rect", eps: float = 1e-6) -> Optional[Tuple[float, float]]:
        dx = min(self.x_max, other.x_max) - max(self.x_min, other.x_min)
        dy = min(self.y_max, other.y_max) - max(self.y_min, other.y_min)
        if dx > eps and dy > eps:
            return (round(dx, 3), round(dy, 3))
        return None


@dataclass
class Issue:
    severity: str  # "ERROR" or "WARNING"
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
        }
        if self.details:
            out["details"] = self.details
        return out


def is_on_grid(value: float, grid: float, eps: float = 1e-6) -> bool:
    if grid <= 0:
        return True
    rem = abs(value / grid - round(value / grid)) * grid
    return rem <= eps


def segment_intersects_rect_interior(
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    rect: Rect,
    eps: float = 1e-6,
) -> bool:
    """Return True if an orthogonal segment passes strictly through the interior of rect."""
    x1, y1 = p1
    x2, y2 = p2
    if abs(y1 - y2) <= eps:  # Horizontal segment
        y = y1
        if rect.y_min + eps < y < rect.y_max - eps:
            sx_min, sx_max = min(x1, x2), max(x1, x2)
            # Passes strictly across interior (not merely terminating on boundary)
            if sx_min < rect.x_max - eps and sx_max > rect.x_min + eps:
                return True
    elif abs(x1 - x2) <= eps:  # Vertical segment
        x = x1
        if rect.x_min + eps < x < rect.x_max - eps:
            sy_min, sy_max = min(y1, y2), max(y1, y2)
            if sy_min < rect.y_max - eps and sy_max > rect.y_min + eps:
                return True
    return False


def validate_snapshot(data: Dict[str, Any]) -> Dict[str, Any]:
    issues: List[Issue] = []

    grid = float(data.get("grid", 10))
    max_util = float(data.get("max_utilization", 0.70))
    max_nf_ratio = float(data.get("max_netflag_to_wire_ratio", 0.60))

    sheet = data.get("sheet", {})
    sheet_name = sheet.get("name", "UnnamedSheet")
    if "safe_area" not in sheet:
        raise ValueError("Missing required field: sheet.safe_area")

    safe_area = Rect.from_dict(sheet["safe_area"])
    title_block: Optional[Rect] = (
        Rect.from_dict(sheet["title_block"]) if sheet.get("title_block") else None
    )

    zones_raw = data.get("zones", [])
    components_raw = data.get("components", [])
    wires_raw = data.get("wires", [])
    net_flags_raw = data.get("net_flags", [])
    visual_items_raw = data.get("visual_items", [])

    if data.get("visual_geometry_complete") is not True:
        issues.append(
            Issue(
                "ERROR",
                "VISUAL_GEOMETRY_INCOMPLETE",
                "Snapshot must declare visual_geometry_complete=true after enumerating every visible text and symbol bbox.",
            )
        )
    if not isinstance(visual_items_raw, list):
        issues.append(
            Issue("ERROR", "INVALID_VISUAL_ITEMS", "visual_items must be a JSON array.")
        )
        visual_items_raw = []

    # 1. Validate functional zones
    zones: Dict[str, Rect] = {}
    zone_list: List[Tuple[str, Rect]] = []
    if not zones_raw and len(components_raw) >= 4:
        issues.append(
            Issue(
                "WARNING",
                "NO_ZONES_DEFINED",
                f"Sheet '{sheet_name}' has {len(components_raw)} components but 0 functional zones defined.",
            )
        )

    for z in zones_raw:
        zid = str(z.get("id", "UNKNOWN"))
        title = str(z.get("title", "")).strip()
        zrect = Rect.from_dict(z["rect"])
        zones[zid] = zrect
        zone_list.append((zid, zrect))

        if "frame_type" in z and str(z["frame_type"]).lower() != "polyline":
            issues.append(
                Issue(
                    "ERROR",
                    "ZONE_FRAME_NOT_POLYLINE",
                    f"Zone '{zid}' frame_type is '{z['frame_type']}' (must be 'polyline').",
                    {"zone_id": zid, "frame_type": z["frame_type"]},
                )
            )
        if "line_width" in z and float(z["line_width"]) != 3.0:
            issues.append(
                Issue(
                    "ERROR",
                    "ZONE_FRAME_LINE_WIDTH",
                    f"Zone '{zid}' line_width is {z['line_width']} (must be 3).",
                    {"zone_id": zid, "line_width": z["line_width"]},
                )
            )

        if not title:
            issues.append(
                Issue("WARNING", "ZONE_MISSING_TITLE", f"Zone '{zid}' is missing a descriptive title.")
            )
        if not safe_area.contains_rect(zrect):
            issues.append(
                Issue(
                    "ERROR",
                    "ZONE_OUT_OF_BOUNDS",
                    f"Zone '{zid}' ({title}) extends outside sheet safe_area.",
                    {"zone_id": zid, "rect": z["rect"]},
                )
            )
        if title_block and zrect.overlap_dims(title_block):
            issues.append(
                Issue(
                    "ERROR",
                    "ZONE_TITLE_BLOCK_COLLISION",
                    f"Zone '{zid}' overlaps the sheet title block.",
                    {"zone_id": zid, "overlap": zrect.overlap_dims(title_block)},
                )
            )

    for i in range(len(zone_list)):
        zid_a, rect_a = zone_list[i]
        for j in range(i + 1, len(zone_list)):
            zid_b, rect_b = zone_list[j]
            ov = rect_a.overlap_dims(rect_b)
            if ov:
                issues.append(
                    Issue(
                        "ERROR",
                        "ZONE_OVERLAP",
                        f"Zones '{zid_a}' and '{zid_b}' overlap by dx={ov[0]}, dy={ov[1]}.",
                        {"zone_a": zid_a, "zone_b": zid_b, "overlap": ov},
                    )
                )

    # 2. Validate components (bounds, title block, zone containment, grid, overlaps)
    comp_entries: List[Tuple[str, Rect, Rect, Optional[str]]] = []
    zone_comp_counts: Dict[str, int] = {zid: 0 for zid in zones}
    total_occupied_area = 0.0

    for c in components_raw:
        des = str(c.get("designator", "UNKNOWN"))
        if not re.match(r"^[A-Za-z]+[0-9]+$", des):
            issues.append(
                Issue(
                    "ERROR",
                    "INVALID_DESIGNATOR_FORMAT",
                    f"Component designator '{des}' violates EasyEDA standard format (must be letters + digits only, e.g. D2, Q9, LED1, R27; no underscores or trailing letters).",
                    {"designator": des},
                )
            )
        zid = c.get("zone_id")
        body = Rect.from_dict(c["bbox"])
        pad = float(c.get("padding", 15))
        occupied = body.expanded(pad)
        total_occupied_area += occupied.area
        comp_entries.append((des, body, occupied, zid))

        if "anchor" in c and isinstance(c["anchor"], list) and len(c["anchor"]) == 2:
            ax, ay = float(c["anchor"][0]), float(c["anchor"][1])
            if not (is_on_grid(ax, grid) and is_on_grid(ay, grid)):
                issues.append(
                    Issue(
                        "ERROR",
                        "OFF_GRID_COMPONENT",
                        f"Component '{des}' anchor ({ax}, {ay}) is not aligned to {grid}-unit grid.",
                        {"designator": des, "anchor": [ax, ay]},
                    )
                )

        if not safe_area.contains_rect(occupied):
            issues.append(
                Issue(
                    "ERROR",
                    "OUT_OF_BOUNDS",
                    f"Component '{des}' (with padding={pad}) extends outside sheet safe_area.",
                    {"designator": des, "occupied_bbox": occupied.__dict__},
                )
            )

        if title_block and occupied.overlap_dims(title_block):
            ov = occupied.overlap_dims(title_block)
            issues.append(
                Issue(
                    "ERROR",
                    "TITLE_BLOCK_COLLISION",
                    f"Component '{des}' collides with title block (dx={ov[0]}, dy={ov[1]}).",
                    {"designator": des, "overlap": ov},
                )
            )

        if zid is not None:
            if zid not in zones:
                issues.append(
                    Issue(
                        "ERROR",
                        "UNKNOWN_ZONE",
                        f"Component '{des}' references unknown zone_id '{zid}'.",
                    )
                )
            else:
                zone_comp_counts[zid] = zone_comp_counts.get(zid, 0) + 1
                if not zones[zid].contains_rect(occupied):
                    issues.append(
                        Issue(
                            "ERROR",
                            "ZONE_OUTSIDE",
                            f"Component '{des}' (with padding={pad}) spills outside its assigned zone '{zid}'.",
                            {"designator": des, "zone_id": zid},
                        )
                    )

    # Pairwise AABB collision check
    for i in range(len(comp_entries)):
        des_a, _, occ_a, _ = comp_entries[i]
        for j in range(i + 1, len(comp_entries)):
            des_b, _, occ_b, _ = comp_entries[j]
            ov = occ_a.overlap_dims(occ_b)
            if ov:
                issues.append(
                    Issue(
                        "ERROR",
                        "COMPONENT_OVERLAP",
                        f"Components '{des_a}' and '{des_b}' overlap by dx={ov[0]}, dy={ov[1]} (including padding).",
                        {"comp_a": des_a, "comp_b": des_b, "overlap": ov},
                    )
                )

    # Collect all real pin coordinates for exact pin-to-wire & short-through-pin checks
    all_pins: List[Dict[str, Any]] = []
    pin_coord_set = set()
    for c in components_raw:
        des = str(c.get("designator", "UNKNOWN"))
        for p in c.get("pins", []) or []:
            px, py = round(float(p["x"]), 3), round(float(p["y"]), 3)
            all_pins.append({
                "des": des,
                "num": str(p.get("num", "")),
                "name": str(p.get("name", "")),
                "x": px,
                "y": py,
                "nc": bool(p.get("nc", False)),
            })
            pin_coord_set.add((px, py))

    # 3. Validate wires (bounds, title block, grid, orthogonal, body crossing, pin pass-through)
    total_wire_segments = 0
    zone_wire_counts: Dict[str, int] = {zid: 0 for zid in zones}
    wire_endpoint_set = set()
    wire_segments_list: List[Tuple[Tuple[float, float], Tuple[float, float], Optional[str]]] = []
    wire_segment_owner: List[int] = []

    for idx, w in enumerate(wires_raw):
        pts = w.get("points", [])
        zid = w.get("zone_id")
        wnet = w.get("net")
        if len(pts) < 2:
            issues.append(Issue("WARNING", "DEGENERATE_WIRE", f"Wire #{idx} has fewer than 2 points."))
            continue

        seg_count = len(pts) - 1
        total_wire_segments += seg_count
        if zid and zid in zone_wire_counts:
            zone_wire_counts[zid] += seg_count

        wire_pts_set = {(round(float(pt[0]), 3), round(float(pt[1]), 3)) for pt in pts}
        attached_pins = [p for p in all_pins if (p["x"], p["y"]) in wire_pts_set]
        for p_idx, pt in enumerate(pts):
            px, py = round(float(pt[0]), 3), round(float(pt[1]), 3)
            wire_endpoint_set.add((px, py))
            on_real_pin = (px, py) in pin_coord_set
            x_ok = is_on_grid(px, grid) or any(abs(px - ap["x"]) < 1e-3 for ap in attached_pins)
            y_ok = is_on_grid(py, grid) or any(abs(py - ap["y"]) < 1e-3 for ap in attached_pins)
            if not on_real_pin and not (x_ok and y_ok):
                issues.append(
                    Issue(
                        "ERROR",
                        "OFF_GRID_WIRE",
                        f"Wire #{idx} vertex {p_idx} ({px}, {py}) is not aligned to {grid}-unit grid.",
                    )
                )
            if not safe_area.contains_point(px, py):
                issues.append(
                    Issue(
                        "ERROR",
                        "WIRE_OUT_OF_BOUNDS",
                        f"Wire #{idx} vertex {p_idx} ({px}, {py}) lies outside sheet safe_area.",
                    )
                )
            if title_block and title_block.contains_point(px, py):
                issues.append(
                    Issue(
                        "ERROR",
                        "WIRE_TITLE_BLOCK_COLLISION",
                        f"Wire #{idx} vertex {p_idx} ({px}, {py}) enters the title block.",
                    )
                )

        for s_idx in range(seg_count):
            p1 = (round(float(pts[s_idx][0]), 3), round(float(pts[s_idx][1]), 3))
            p2 = (round(float(pts[s_idx + 1][0]), 3), round(float(pts[s_idx + 1][1]), 3))
            wire_segments_list.append((p1, p2, wnet))
            wire_segment_owner.append(idx)
            if abs(p1[0] - p2[0]) > 1e-6 and abs(p1[1] - p2[1]) > 1e-6:
                issues.append(
                    Issue(
                        "ERROR",
                        "NON_ORTHOGONAL_WIRE",
                        f"Wire #{idx} segment {s_idx} from {p1} to {p2} is diagonal (must be horizontal or vertical).",
                    )
                )
            else:
                for des, body, _, _ in comp_entries:
                    if segment_intersects_rect_interior(p1, p2, body):
                        issues.append(
                            Issue(
                                "ERROR",
                                "WIRE_THROUGH_COMPONENT",
                                f"Wire #{idx} segment {s_idx} ({p1}->{p2}) passes through component '{des}' body.",
                                {"wire_index": idx, "designator": des},
                            )
                        )
                # Check if wire segment passes strictly through any pin interior (causes unintended short!)
                # Exception: tying parallel same-name pins of the same component (e.g. MOSFET D,D,D,D or S,S,S)
                end_pins = [p for p in all_pins if (p["x"], p["y"]) in (p1, p2)]
                for pin in all_pins:
                    px, py = pin["x"], pin["y"]
                    if (px, py) == p1 or (px, py) == p2:
                        continue
                    same_parallel = any(ep["des"] == pin["des"] and ep["name"] == pin["name"] and pin["name"] for ep in end_pins)
                    if same_parallel:
                        continue
                    if abs(p1[1] - p2[1]) <= 1e-6 and abs(py - p1[1]) <= 1e-6:
                        if min(p1[0], p2[0]) + 1e-6 < px < max(p1[0], p2[0]) - 1e-6:
                            issues.append(
                                Issue(
                                    "ERROR",
                                    "WIRE_SHORT_THROUGH_PIN",
                                    f"Wire #{idx} ({p1}->{p2}) passes straight through pin {pin['des']}.{pin['num']}({pin['name']}) at ({px},{py}).",
                                    {"wire_index": idx, "pin": f"{pin['des']}.{pin['num']}"},
                                )
                            )
                    elif abs(p1[0] - p2[0]) <= 1e-6 and abs(px - p1[0]) <= 1e-6:
                        if min(p1[1], p2[1]) + 1e-6 < py < max(p1[1], p2[1]) - 1e-6:
                            issues.append(
                                Issue(
                                    "ERROR",
                                    "WIRE_SHORT_THROUGH_PIN",
                                    f"Wire #{idx} ({p1}->{p2}) passes straight through pin {pin['des']}.{pin['num']}({pin['name']}) at ({px},{py}).",
                                    {"wire_index": idx, "pin": f"{pin['des']}.{pin['num']}"},
                                )
                            )

    # 4. Validate NetFlags & Wire-First policy
    non_power_netflags = 0
    for idx, nf in enumerate(net_flags_raw):
        name = str(nf.get("name", f"NF_{idx}"))
        is_power = bool(nf.get("is_power", False))
        has_stub = nf.get("has_stub_wire", True)
        pos = nf.get("pos")

        if pos and len(pos) == 2:
            nx, ny = float(pos[0]), float(pos[1])
            if not safe_area.contains_point(nx, ny):
                issues.append(
                    Issue(
                        "ERROR",
                        "NETFLAG_OUT_OF_BOUNDS",
                        f"NetFlag '{name}' at ({nx}, {ny}) lies outside sheet safe_area.",
                    )
                )
            if title_block and title_block.contains_point(nx, ny):
                issues.append(
                    Issue(
                        "ERROR",
                        "NETFLAG_TITLE_BLOCK_COLLISION",
                        f"NetFlag '{name}' at ({nx}, {ny}) collides with title block.",
                    )
                )

        if not is_power:
            non_power_netflags += 1
            if not has_stub:
                issues.append(
                    Issue(
                        "ERROR",
                        "NETFLAG_NO_STUB",
                        f"Signal NetFlag '{name}' has no lead-out stub wire (must pull a 20-30 mil wire from pin first).",
                    )
                )

    for zid, c_count in zone_comp_counts.items():
        if c_count >= 3 and zone_wire_counts.get(zid, 0) == 0:
            issues.append(
                Issue(
                    "ERROR",
                    "ZONE_NO_WIRES",
                    f"Zone '{zid}' has {c_count} components but 0 local wire segments (violates Wire-First policy).",
                    {"zone_id": zid, "components": c_count},
                )
            )

    nf_ratio = non_power_netflags / max(1, total_wire_segments)
    if len(components_raw) >= 6 and (total_wire_segments == 0 or nf_ratio > max_nf_ratio):
        issues.append(
            Issue(
                "ERROR",
                "EXCESSIVE_NETFLAGS",
                (
                    f"Non-power NetFlag-to-wire ratio is {nf_ratio:.2f} "
                    f"({non_power_netflags} signal NetFlags vs {total_wire_segments} wire segments; "
                    f"max allowed {max_nf_ratio:.2f}). Use real orthogonal wires for local connections."
                ),
                {
                    "non_power_netflags": non_power_netflags,
                    "wire_segments": total_wire_segments,
                    "ratio": round(nf_ratio, 3),
                },
            )
        )

    # 4b. Exact pin alignment, Label/Power-Flag Occlusion Checks & Electrical Power/GND Short Graph Check
    # Build wire endpoint degree map for dead-end stub detection
    endpoint_degree: Dict[Tuple[float, float], int] = {}
    for p1, p2, _ in wire_segments_list:
        endpoint_degree[p1] = endpoint_degree.get(p1, 0) + 1
        endpoint_degree[p2] = endpoint_degree.get(p2, 0) + 1

    def is_gnd_name(n: str) -> bool:
        nu = n.upper()
        return nu in ("GND", "AGND", "PGND", "DGND", "VSS", "GNDA", "GNDD") or nu.endswith("_GND")

    def is_pos_power_name(n: str) -> bool:
        nu = n.upper()
        if is_gnd_name(nu):
            return False
        return nu.startswith("+") or nu.startswith("VCC") or nu.startswith("VDD") or nu.startswith("VBUS") or nu.startswith("VM") or nu in ("5V", "3V3", "12V", "24V", "VIN")

    # Use exported rendered bboxes; guessed text width and wire-midpoint placement
    # cannot reliably detect collisions in a real EDA renderer.
    visual_entries: List[Tuple[str, str, Rect, Dict[str, Any]]] = []
    visual_ids = set()
    designator_items = set()
    component_names = {des for des, _, _, _ in comp_entries}
    text_kinds = {"designator", "value", "net_label", "power_label", "netflag_text", "pin_name", "pin_number", "text", "zone_title"}

    for item_index, item in enumerate(visual_items_raw):
        if not isinstance(item, dict):
            issues.append(Issue("ERROR", "INVALID_VISUAL_ITEM", f"visual_items[{item_index}] must be an object."))
            continue
        item_id = str(item.get("id", "")).strip()
        kind = str(item.get("kind", "")).strip().lower()
        if not item_id or item_id in visual_ids:
            issues.append(Issue("ERROR", "VISUAL_ITEM_ID_INVALID", f"visual_items[{item_index}] needs a unique non-empty id."))
        visual_ids.add(item_id)
        if kind not in text_kinds | {"power_symbol", "netflag_symbol", "junction", "no_connect", "other_symbol"}:
            issues.append(Issue("ERROR", "VISUAL_ITEM_KIND_INVALID", f"Visual item '{item_id}' has unsupported kind '{kind}'."))
            continue
        if kind in text_kinds and not str(item.get("text", "")).strip():
            issues.append(Issue("ERROR", "VISUAL_ITEM_TEXT_MISSING", f"Text visual item '{item_id}' must include its rendered text."))
        try:
            rect = Rect.from_dict(item["bbox"])
        except (KeyError, TypeError, ValueError):
            issues.append(Issue("ERROR", "VISUAL_ITEM_BBOX_MISSING", f"Visual item '{item_id}' must provide its actual rendered bbox."))
            continue

        owner = str(item.get("owner", "")).strip()
        if kind in {"designator", "value"}:
            if owner not in component_names:
                issues.append(Issue("ERROR", "COMPONENT_LABEL_OWNER_UNKNOWN", f"Component label '{item_id}' ({kind}) has unknown owner '{owner}'."))
            if kind == "designator":
                if str(item.get("text", "")).strip() != owner:
                    issues.append(Issue("ERROR", "DESIGNATOR_TEXT_MISMATCH", f"Designator item '{item_id}' text must match its owner '{owner}'."))
                designator_items.add(owner)
        elif owner and owner not in component_names:
            issues.append(Issue("ERROR", "VISUAL_ITEM_OWNER_UNKNOWN", f"Visual item '{item_id}' has unknown owner '{owner}'."))

        flag_index = item.get("net_flag_index")
        flag_kinds = {"power_symbol", "netflag_symbol", "power_label", "netflag_text"}
        if kind in flag_kinds and (not isinstance(flag_index, int) or not 0 <= flag_index < len(net_flags_raw)):
            issues.append(Issue("ERROR", "NETFLAG_VISUAL_REFERENCE_INVALID", f"Visual item '{item_id}' needs a valid net_flag_index."))
        elif kind in {"power_symbol", "netflag_symbol"}:
            flag_pos = net_flags_raw[flag_index].get("pos")
            if isinstance(flag_pos, list) and len(flag_pos) == 2:
                flag_point = (float(flag_pos[0]), float(flag_pos[1]))
                symbol_bbox = Rect.from_dict(item["bbox"]) if isinstance(item.get("bbox"), dict) else None
                if symbol_bbox is not None and not symbol_bbox.expanded(float(item.get("clearance", 2.0))).contains_point(*flag_point):
                    issues.append(Issue("ERROR", "NETFLAG_SYMBOL_POSITION_MISMATCH", f"NetFlag symbol '{item_id}' bbox does not contain its declared position {flag_point}."))

        clearance = float(item.get("clearance", 2.0))
        if clearance < 0:
            issues.append(Issue("ERROR", "VISUAL_ITEM_CLEARANCE_INVALID", f"Visual item '{item_id}' has negative clearance."))
            clearance = 0.0
        protected = rect.expanded(clearance)
        if not safe_area.contains_rect(protected):
            issues.append(Issue("ERROR", "VISUAL_ITEM_OUT_OF_BOUNDS", f"Visual item '{item_id}' ({kind}) extends outside sheet safe_area."))
        if title_block and protected.overlap_dims(title_block):
            issues.append(Issue("ERROR", "VISUAL_ITEM_TITLE_BLOCK_COLLISION", f"Visual item '{item_id}' ({kind}) overlaps the title block."))

        zid = item.get("zone_id")
        if zid is not None and (zid not in zones or not zones[zid].contains_rect(protected)):
            issues.append(Issue("ERROR", "VISUAL_ITEM_ZONE_OUTSIDE", f"Visual item '{item_id}' is outside or references an unknown zone '{zid}'."))

        visual_entries.append((item_id, kind, rect, item))
        attached_wire = item.get("attached_wire")
        attached_segment_indices = set()
        if attached_wire is not None:
            try:
                wire_index = attached_wire["wire_index"]
                point = attached_wire["point"]
                if (
                    not isinstance(wire_index, int)
                    or not 0 <= wire_index < len(wires_raw)
                    or not isinstance(point, list)
                    or len(point) != 2
                ):
                    raise ValueError
                attachment_point = (round(float(point[0]), 3), round(float(point[1]), 3))
                if not protected.contains_point(*attachment_point):
                    issues.append(Issue("ERROR", "VISUAL_ITEM_ATTACHMENT_TOO_FAR", f"Visual item '{item_id}' rendered bbox is not near its declared wire anchor {attachment_point}."))
                wire_points = wires_raw[wire_index].get("points", [])
                if attachment_point not in {
                    (round(float(p[0]), 3), round(float(p[1]), 3)) for p in wire_points
                }:
                    issues.append(Issue("ERROR", "VISUAL_ITEM_ATTACHMENT_NOT_ON_WIRE", f"Visual item '{item_id}' attachment point {attachment_point} is not a vertex of wire #{wire_index}."))
                else:
                    attached_segment_indices = {
                        segment_index
                        for segment_index, (p1, p2, _) in enumerate(wire_segments_list)
                        if wire_segment_owner[segment_index] == wire_index
                        and attachment_point in (p1, p2)
                    }
                    if not attached_segment_indices:
                        issues.append(Issue("ERROR", "VISUAL_ITEM_ATTACHMENT_NOT_ON_WIRE", f"Visual item '{item_id}' references wire #{wire_index}, but no segment terminates at {attachment_point}."))
            except (KeyError, TypeError, ValueError, IndexError):
                issues.append(Issue("ERROR", "VISUAL_ITEM_ATTACHMENT_INVALID", f"Visual item '{item_id}' attached_wire must contain a valid wire_index and a two-coordinate point."))

        if kind == "net_label":
            label_text = str(item.get("text", item.get("name", ""))).strip()
            if not label_text or attached_wire is None:
                issues.append(Issue("ERROR", "NET_LABEL_WIRE_REFERENCE_MISSING", f"Net label '{item_id}' needs text and one explicit attached_wire (wire_index plus exact anchor point)."))
            elif isinstance(attached_wire, dict):
                label_wire_index = attached_wire.get("wire_index")
                if isinstance(label_wire_index, int) and 0 <= label_wire_index < len(wires_raw):
                    wire_net = str(wires_raw[label_wire_index].get("net") or "").strip()
                    if wire_net and wire_net != label_text:
                        issues.append(Issue("ERROR", "NET_LABEL_NAME_MISMATCH", f"Net label '{item_id}' text '{label_text}' does not match wire #{label_wire_index} net '{wire_net}'."))

        for des, _, occupied, _ in comp_entries:
            component = next(c for c in components_raw if str(c.get("designator", "UNKNOWN")) == des)
            body = Rect.from_dict(component["bbox"])
            if des == owner and kind in {"designator", "value"}:
                comparison_rect = body.expanded(clearance)
            elif des == owner and kind in {"pin_name", "pin_number"}:
                continue
            else:
                comparison_rect = occupied
            ov = rect.overlap_dims(comparison_rect)
            if ov:
                code = "LABEL_OVERLAPS_COMPONENT" if kind in text_kinds else "SYMBOL_OVERLAPS_COMPONENT"
                issues.append(Issue("ERROR", code, f"Visual item '{item_id}' ({kind}) overlaps component '{des}' occupied area (dx={ov[0]}, dy={ov[1]}).", {"visual_item": item_id, "designator": des, "overlap": ov}))

        for segment_index, (p1, p2, _) in enumerate(wire_segments_list):
            wire_index = wire_segment_owner[segment_index]
            # Only the wire segment(s) terminating at the declared anchor may
            # use the small clearance margin. No wire may cross rendered ink.
            check_rect = rect if segment_index in attached_segment_indices else protected
            if segment_intersects_rect_interior(p1, p2, check_rect):
                issues.append(Issue("ERROR", "VISUAL_ITEM_OVERLAPS_WIRE", f"Visual item '{item_id}' ({kind}) is crossed by unrelated wire #{wire_index} ({p1}->{p2}).", {"visual_item": item_id, "wire_index": wire_index}))

        for pin in all_pins:
            if pin["des"] == owner and kind in {"pin_name", "pin_number"}:
                continue
            if protected.contains_point(pin["x"], pin["y"]):
                issues.append(Issue("ERROR", "VISUAL_ITEM_OVERLAPS_PIN", f"Visual item '{item_id}' ({kind}) covers pin {pin['des']}.{pin['num']} at ({pin['x']},{pin['y']}).", {"visual_item": item_id, "pin": f"{pin['des']}.{pin['num']}"}))

    for des, _, _, _ in comp_entries:
        if des not in designator_items:
            issues.append(Issue("ERROR", "DESIGNATOR_GEOMETRY_MISSING", f"Component '{des}' is missing its visible designator bbox in visual_items."))

    for des, _, _, _ in comp_entries:
        component = next(c for c in components_raw if str(c.get("designator", "UNKNOWN")) == des)
        if bool(component.get("value_visible", True)) and not any(kind == "value" and item.get("owner") == des for _, kind, _, item in visual_entries):
            issues.append(Issue("ERROR", "VALUE_GEOMETRY_MISSING", f"Component '{des}' has a visible value but no value bbox in visual_items."))

    for flag_index, _ in enumerate(net_flags_raw):
        flag_items = [
            (kind, item)
            for _, kind, _, item in visual_entries
            if item.get("net_flag_index") == flag_index
        ]
        if not flag_items:
            issues.append(Issue("ERROR", "NETFLAG_GEOMETRY_MISSING", f"NetFlag #{flag_index} is missing visible geometry in visual_items."))
        elif not any(kind in {"power_symbol", "netflag_symbol"} for kind, _ in flag_items):
            issues.append(Issue("ERROR", "NETFLAG_SYMBOL_GEOMETRY_MISSING", f"NetFlag #{flag_index} is missing its actual rendered symbol bbox in visual_items."))

    for zone in zones_raw:
        zid = str(zone.get("id", "UNKNOWN"))
        if str(zone.get("title", "")).strip() and not any(kind == "zone_title" and item.get("zone_id") == zid for _, kind, _, item in visual_entries):
            issues.append(Issue("ERROR", "ZONE_TITLE_GEOMETRY_MISSING", f"Zone '{zid}' is missing its visible title bbox in visual_items."))

    for i, (id_a, kind_a, rect_a, item_a) in enumerate(visual_entries):
        padded_a = rect_a.expanded(float(item_a.get("clearance", 2.0)))
        for id_b, kind_b, rect_b, item_b in visual_entries[i + 1:]:
            padded_b = rect_b.expanded(float(item_b.get("clearance", 2.0)))
            ov = padded_a.overlap_dims(padded_b)
            if ov:
                issues.append(Issue("ERROR", "VISUAL_ITEMS_OVERLAP", f"Visual items '{id_a}' ({kind_a}) and '{id_b}' ({kind_b}) overlap (dx={ov[0]}, dy={ov[1]}).", {"visual_a": id_a, "visual_b": id_b, "overlap": ov}))

    # Keep the compact-stub advisory, but do not infer label placement from a wire midpoint.
    for idx, w in enumerate(wires_raw):
        pts = w.get("points", [])
        wnet = str(w.get("net") or "").strip()
        if not wnet or len(pts) != 2:
            continue
        p1 = (round(float(pts[0][0]), 3), round(float(pts[0][1]), 3))
        p2 = (round(float(pts[1][0]), 3), round(float(pts[1][1]), 3))
        seg_len = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
        p2_is_dead_end = endpoint_degree.get(p2, 0) == 1 and p2 not in pin_coord_set
        p1_is_dead_end = endpoint_degree.get(p1, 0) == 1 and p1 not in pin_coord_set
        if (p1_is_dead_end or p2_is_dead_end) and seg_len > max(95.0, len(wnet) * 7.5 + 35.0):
            issues.append(Issue("WARNING", "EXCESSIVE_STUB_LENGTH", f"Wire #{idx} signal stub '{wnet}' is {round(seg_len,1)} mil long; keep stubs compact and move annotations to clear space.", {"wire_index": idx, "net": wnet, "length": round(seg_len, 1)}))

    # Enforce uniform stub length on each side of any multi-pin IC (>= 8 pins) for net-label-only lead-out wires
    multi_pin_lookup: Dict[Tuple[float, float], str] = {}
    for c in components_raw:
        c_pins = c.get("pins", []) or []
        if len(c_pins) >= 8:
            cdes = str(c.get("designator", "UNKNOWN"))
            for p in c_pins:
                multi_pin_lookup[(round(float(p["x"]), 3), round(float(p["y"]), 3))] = cdes

    ic_side_stubs: Dict[Tuple[str, str], List[Tuple[int, str, float]]] = {}
    for idx, w in enumerate(wires_raw):
        pts = w.get("points", [])
        wnet = str(w.get("net") or "").strip()
        if not wnet or len(pts) < 2:
            continue
        p_start = (round(float(pts[0][0]), 3), round(float(pts[0][1]), 3))
        p_end = (round(float(pts[-1][0]), 3), round(float(pts[-1][1]), 3))
        # Must be a single straight axis-aligned wire (may have collinear intermediate vertices)
        xs = [round(float(pt[0]), 3) for pt in pts]
        ys = [round(float(pt[1]), 3) for pt in pts]
        is_horiz = (max(ys) - min(ys) <= 1e-6)
        is_vert = (max(xs) - min(xs) <= 1e-6)
        if not (is_horiz or is_vert):
            continue
        if p_start in multi_pin_lookup and endpoint_degree.get(p_end, 0) == 1 and p_end not in pin_coord_set:
            pin_pt, tip_pt = p_start, p_end
        elif p_end in multi_pin_lookup and endpoint_degree.get(p_start, 0) == 1 and p_start not in pin_coord_set:
            pin_pt, tip_pt = p_end, p_start
        else:
            continue
        if is_gnd_name(wnet) or is_pos_power_name(wnet):
            continue
        ic_des = multi_pin_lookup[pin_pt]
        if is_horiz:
            side = "left" if tip_pt[0] < pin_pt[0] else "right"
            length = round(abs(tip_pt[0] - pin_pt[0]), 3)
        else:
            side = "bottom" if tip_pt[1] < pin_pt[1] else "top"
            length = round(abs(tip_pt[1] - pin_pt[1]), 3)
        ic_side_stubs.setdefault((ic_des, side), []).append((idx, wnet, length))

    for (ic_des, side), stubs in sorted(ic_side_stubs.items()):
        if len(stubs) < 2:
            continue
        lengths = sorted({s[2] for s in stubs})
        if max(lengths) - min(lengths) > 1e-3:
            issues.append(
                Issue(
                    "ERROR",
                    "UNEVEN_IC_STUB_LENGTH",
                    f"Multi-pin IC '{ic_des}' {side}-side net-label-only stubs have uneven lengths {lengths} mil (must be uniform across all {len(stubs)} stubs on that side).",
                    {"designator": ic_des, "side": side, "lengths": lengths, "stubs": [{"wire_index": s[0], "net": s[1], "length": s[2]} for s in stubs]},
                )
            )

    # Check canvas spread: zones should distribute evenly across the sheet's safe area (avoid cramping into one corner)
    if zone_list:
        zx_min = min(r.x_min for _, r in zone_list)
        zx_max = max(r.x_max for _, r in zone_list)
        zy_min = min(r.y_min for _, r in zone_list)
        zy_max = max(r.y_max for _, r in zone_list)
        w_cov = (zx_max - zx_min) / max(1.0, safe_area.width)
        h_cov = (zy_max - zy_min) / max(1.0, safe_area.height)
        if w_cov < 0.70 or h_cov < 0.60:
            issues.append(
                Issue(
                    "ERROR",
                    "CRAMPED_CANVAS_LAYOUT",
                    f"Zones only cover {w_cov*100:.0f}% of sheet width and {h_cov*100:.0f}% of sheet height (min 70% W x 60% H). Spread zones evenly across the sheet.",
                    {"width_coverage": round(w_cov, 2), "height_coverage": round(h_cov, 2)},
                )
            )

    nf_coord_set = set()
    for nf in net_flags_raw:
        pos = nf.get("pos")
        if pos and len(pos) == 2:
            nf_coord_set.add((round(float(pos[0]), 3), round(float(pos[1]), 3)))

    for pin in all_pins:
        if pin["nc"]:
            continue
        pt = (pin["x"], pin["y"])
        on_seg_parallel = False
        if pt not in wire_endpoint_set and pt not in nf_coord_set:
            # Check if pin lies on a bus tying parallel same-name pins of the same component
            for p1, p2, _ in wire_segments_list:
                if (abs(p1[0] - p2[0]) <= 1e-6 and abs(pt[0] - p1[0]) <= 1e-6 and min(p1[1], p2[1]) <= pt[1] <= max(p1[1], p2[1])) or \
                   (abs(p1[1] - p2[1]) <= 1e-6 and abs(pt[1] - p1[1]) <= 1e-6 and min(p1[0], p2[0]) <= pt[0] <= max(p1[0], p2[0])):
                    end_pins = [p for p in all_pins if (p["x"], p["y"]) in (p1, p2)]
                    if any(ep["des"] == pin["des"] and ep["name"] == pin["name"] and pin["name"] for ep in end_pins):
                        on_seg_parallel = True
                        break
        if pt not in wire_endpoint_set and pt not in nf_coord_set and not on_seg_parallel:
            issues.append(
                Issue(
                    "ERROR",
                    "PIN_WIRE_MISALIGNED",
                    f"Pin {pin['des']}.{pin['num']}({pin['name']}) at {pt} has no wire endpoint or net flag attached.",
                    {"pin": f"{pin['des']}.{pin['num']}", "pos": list(pt)},
                )
            )

    # Union-Find over wire vertices + netflag labels to detect Power-to-GND or Rail-to-Rail shorts
    parent: Dict[Any, Any] = {}
    def uf_find(x: Any) -> Any:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x
    def uf_union(a: Any, b: Any) -> None:
        ra, rb = uf_find(a), uf_find(b)
        if ra != rb:
            parent[ra] = rb

    for p1, p2, wnet in wire_segments_list:
        uf_union(p1, p2)
        if wnet:
            uf_union(p1, ("NET", str(wnet).upper()))

    power_rails_by_root: Dict[Any, set] = {}

    for nf in net_flags_raw:
        name = str(nf.get("name", "")).strip()
        pos = nf.get("pos")
        if pos and len(pos) == 2 and name:
            pt = (round(float(pos[0]), 3), round(float(pos[1]), 3))
            uf_union(pt, ("NET", name.upper()))

    for nf in net_flags_raw:
        name = str(nf.get("name", "")).strip()
        pos = nf.get("pos")
        if pos and len(pos) == 2 and name and (is_gnd_name(name) or is_pos_power_name(name)):
            pt = (round(float(pos[0]), 3), round(float(pos[1]), 3))
            r = uf_find(pt)
            power_rails_by_root.setdefault(r, set()).add(name.upper())

    for root, rails in power_rails_by_root.items():
        gnds = {r for r in rails if is_gnd_name(r)}
        pows = {r for r in rails if is_pos_power_name(r)}
        if gnds and pows:
            issues.append(
                Issue(
                    "ERROR",
                    "POWER_GND_SHORT",
                    f"Electrical SHORT detected between positive power rail(s) {sorted(pows)} and ground {sorted(gnds)}!",
                    {"power_rails": sorted(pows), "grounds": sorted(gnds)},
                )
            )
        elif len(pows) > 1:
            issues.append(
                Issue(
                    "ERROR",
                    "POWER_RAIL_SHORT",
                    f"Electrical SHORT detected between distinct power rails: {sorted(pows)}!",
                    {"power_rails": sorted(pows)},
                )
            )

    # 5. Sheet utilization / density cap
    usable_area = safe_area.area
    if title_block:
        tb_ov = safe_area.overlap_dims(title_block)
        if tb_ov:
            usable_area = max(1.0, usable_area - tb_ov[0] * tb_ov[1])

    utilization = total_occupied_area / max(1.0, usable_area)
    if utilization > max_util:
        issues.append(
            Issue(
                "ERROR",
                "DENSITY_EXCEEDED",
                (
                    f"Sheet '{sheet_name}' utilization is {utilization * 100:.1f}% "
                    f"(cap {max_util * 100:.0f}%). Upgrade sheet size (e.g., A4 -> A3) or split into multiple sheets."
                ),
                {"utilization": round(utilization, 4), "max_utilization": max_util},
            )
        )

    errors = [i for i in issues if i.severity == "ERROR"]
    warnings = [i for i in issues if i.severity == "WARNING"]

    return {
        "sheet": sheet_name,
        "passed": len(errors) == 0,
        "summary": {
            "components": len(components_raw),
            "zones": len(zones_raw),
            "wire_segments": total_wire_segments,
            "non_power_netflags": non_power_netflags,
            "netflag_to_wire_ratio": round(nf_ratio, 3),
            "utilization_pct": round(utilization * 100.0, 1),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "issues": [i.to_dict() for i in issues],
    }


def print_human_report(report: Dict[str, Any]) -> None:
    s = report["summary"]
    status = "PASS" if report["passed"] else "FAIL"
    print(f"=== Schematic Layout Validation [{status}] : {report['sheet']} ===")
    print(
        f"Components: {s['components']} | Zones: {s['zones']} | "
        f"Wire Segments: {s['wire_segments']} | Signal NetFlags: {s['non_power_netflags']} "
        f"(ratio={s['netflag_to_wire_ratio']}) | Utilization: {s['utilization_pct']}%"
    )
    print(f"Errors: {s['errors']} | Warnings: {s['warnings']}")
    if report["issues"]:
        print("-" * 72)
        for item in report["issues"]:
            print(f"[{item['severity']}] {item['code']}: {item['message']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate schematic layout and Wire-First rules.")
    parser.add_argument("snapshot_json", type=Path, help="Path to exported schematic geometry JSON")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    args = parser.parse_args()

    if not args.snapshot_json.is_file():
        print(f"Error: File not found: {args.snapshot_json}", file=sys.stderr)
        return 2

    try:
        data = json.loads(args.snapshot_json.read_text(encoding="utf-8"))
        report = validate_snapshot(data)
    except Exception as exc:
        print(f"Error parsing/validating snapshot: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human_report(report)

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
