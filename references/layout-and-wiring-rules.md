# Layout, Sheet Bounds & Wire-First Rules (布局、图框与连线规范)

---

## 1. Grid & Coordinate Standards (网格与坐标)

- **Schematic Grid & Exact Pin Alignment**: Align component anchors to **`10 mil`** integer increments, **but NEVER `snap()` or round real pin coordinates `(p.x, p.y)` read from `SCH_SourcePin.getGeometry()`** — wire endpoints connecting to pins MUST match the exact pin `(x, y)` (avoiding 5-mil/half-grid misalignment).
- **Component Occupied BBox**:
  - Read real `bodyBBox` + pin extents from the EDA tool (in EasyEDA Pro: `SCH_SourcePin.getGeometry()`).
  - Add mandatory padding around the symbol body + pins to reserve space for designators (`R1`, `C1`), values (`10k`, `100nF`), and routing clearance:
    - Passives (R/C/L/D): minimum **`15–20 mil`** clearance between occupied boxes.
    - Active ICs / Connectors: minimum **`30–50 mil`** clearance around pin tips for wire fan-out and labels.

---

## 2. Sheet Bounds & Title Block Exclusion (图框安全区)

- Always query the active sheet frame's actual bounding box `[x_min, y_min, x_max, y_max]` and title block box from the EDA document first.
- If creating a new sheet from standard templates (typical EasyEDA / IEEE 10-mil coordinate scale, adjust to actual queried frame):
  - **A4 Landscape**: approx `1169 × 827` (or `1100 × 850` mil scale depending on template); reserve inner margin `≥ 30` units on all sides and exclude the bottom-right title block (`~350 × 120` units).
  - **A3 Landscape**: approx `1654 × 1169` (recommended default for medium boards like MCU + Motor Driver).
  - **A2 Landscape**: approx `2339 × 1654` (for complex single-sheet designs; prefer splitting into multi-sheet A3 instead).
- **Density Cap**: Keep total component occupied area ≤ **70%** of the safe canvas area (excluding title block). If > 70%, upgrade sheet size or split into multiple sheets.

---

## 3. Functional Zoning / Floorplanning (功能分区规范)

- **Signal Flow**:
  - Horizontal: **Left → Right** (Power Input / Connectors → Power Conversion → MCU / Control → Driver / Power Stage → Output Terminals).
  - Vertical: **Top → Bottom** (High Voltage / VCC rails on top; Signal path in middle; GND return at bottom).
- **Visual Frames (分格框强制规范)**:
  - Draw each zone frame using a **polyline (`折线`, e.g., `SCH_PrimitivePolygon.create(line, color, 'none', 3, lineType)` in EasyEDA Pro)** with **`lineWidth = 3` (线宽为 3)** and `fillColor = 'none'`. Do NOT use default-width rectangles (`SCH_SourcePrimitiveRectangle`).
  - Leave a **gutter (channel)** of at least `40–60` units between adjacent zones for clean readability and inter-zone routing.
  - Place a numbered title in the top-left inner corner of each zone (e.g., `1. 12V 电源输入与保护`).
- **Containment**: Every component belonging to a zone MUST sit completely inside that zone's rectangle.

---

## 4. Wire-First Routing Rules (分级连线铁律)

| 连接场景 | 强制方式 | 禁止行为 |
| --- | --- | --- |
| **同功能区内相邻器件**（退耦电容、上下拉、分压、RC滤波、LED+电阻、晶振+负载电容、驱动+MOS管） | **实际正交导线 (`Wire`) 直连** | 禁止用 `NetFlag` 代替短距离直连 |
| **电源与地** (`VCC`, `5V`, `3V3`, `GND`, `PGND`) | 标准电源/地符号（电源朝上，GND 朝下，`rot=0`）；夹在芯片信号引脚之间时**必须水平往外拉出信号引线区 ≥ 25 mil** 再接符号 | 禁止把电源符号倒置、禁止在密集信号引脚旁就地折弯或横放（`rot=90/270`）导致遮挡相邻信号线与标号 |
| **跨功能区 / 跨页信号**（总线、控制信号、远距离连接） | 引脚拉出满足电气与可读性所需的短导线 + 规范命名的 `NetFlag` / `NetPort`；**MCU 或多引脚芯片（≥ 8 脚）同侧仅连接网络标识的所有引线长度必须统一对齐**（端头齐平，不要有长有短）；确定标注位置时使用渲染器实际 bbox | 禁止按字符数猜字宽、把网络标号贴在芯片本体上、多引脚芯片同侧网络标号引线参差不齐，或让标号相撞 |
| **走线几何** | 严格水平/垂直（90°拐角），尽量少拐弯、少交叉 | 禁止斜线、禁止导线穿过元件本体、禁止四线十字直接交汇（应用 T 型节点） |

- **Validator Threshold**: By default, if a schematic has **≥ 6 components** and the ratio of non-power `NetFlag` connections to total `Wire` segments exceeds **`0.60`** (or any functional zone has `0` wires while having `≥ 3` components), `validate_schematic_layout.py` flags a Wire-First violation.
- **Standard Designators & In-Place Edits**: All component designators MUST match `^[A-Za-z]+[0-9]+$` (letters + digits, e.g., `D2`, `Q9`, `LED1`, `SW1`, `R27`; no underscores or trailing English words). For localized fixes (renaming designators, tweaking values, rotating a part), modify existing primitives in-place instead of redrawing the entire sheet.

---

## 5. Rendered Annotation Geometry (真实渲染标注几何)

- Place annotations after routing; do not estimate text boxes from character counts or wire midpoints.
- Export an axis-aligned rendered bbox for every visible text and symbol: designators, visible values, pin names/numbers, net labels, power/GND glyphs and visible names, zone titles, and any other drawing text/symbols. Set `visual_geometry_complete: true` only after this inventory is complete; otherwise validation must fail.
- Each visual item has a stable unique `id`, supported `kind`, actual `bbox`, and optional `clearance` (default `2 mil`). Its clearance-expanded bbox must remain in the safe area, outside the title block, and within its zone when `zone_id` is supplied.
- Component `designator` and visible `value` items require `owner` to match the component's `designator`. Designator text must equal the owner. Each component requires designator geometry and, unless `value_visible: false`, value geometry.
- Every NetFlag requires an actual symbol bbox (`power_symbol` or `netflag_symbol`) keyed by its zero-based `net_flag_index`. Enumerate its visible name separately as `power_label` or `netflag_text` when the renderer shows one.
- Every `net_label` requires `text` and `attached_wire: {"wire_index": N, "point": [x, y]}`. The point must be an exact wire vertex within the rendered bbox plus its declared clearance. Only the segment(s) terminating at this declared attachment may touch the rendered bbox; unrelated wires must remain outside its clearance-expanded bbox.
- Zero overlap is required between rendered items, component bodies/occupied clearances, unrelated pins, and unrelated wires. If geometry does not fit, rearrange the drawing or increase page area; do not omit geometry to make validation pass.
- The validator cannot infer whether an EDA export omitted an object. Compare the `visual_items` inventory against a full-page screenshot at page-fit and readable zoom before sign-off.

### Geometry Snapshot Units and Finding Triage (坐标单位与误报复核)

- Record the source export's native coordinate unit and scale, then convert the entire snapshot exactly once to the declared JSON `unit`. Keep non-grid-aligned pin coordinates exact; do not round them to make the validator pass. Verify known sheet dimensions and several known pin positions after conversion.
- Inventory visible NC markers and junction dots as `no_connect` and `junction` visual items when their rendered geometry is available; include labels and symbol artwork that can obscure nearby wires. Compare the inventory to a full-sheet render and readable close-ups.
- A geometric collision is a review candidate, not by itself proof of an electrical short. Cross-check the exact netlist connectivity and screenshot. Consider intended junction contact, wire continuation, label anchor semantics, font/render padding, NC markers, and coordinate conversion before classifying a hit.
- Keep confirmed defects, unresolved candidates, and likely false positives distinct in the review log. A false-positive explanation must identify the specific geometry/net evidence; do not waive a finding merely because the page looks acceptable or ERC is clean.

## 6. Validator Input JSON Schema

Export the sheet snapshot to JSON with this structure before running `scripts/validate_schematic_layout.py`:

```json
{
  "unit": "mil",
  "grid": 10,
  "visual_geometry_complete": true,
  "max_utilization": 0.70,
  "max_netflag_to_wire_ratio": 0.60,
  "sheet": {
    "name": "Sheet1",
    "safe_area": { "x_min": 30, "y_min": 30, "x_max": 1620, "y_max": 1140 },
    "title_block": { "x_min": 1220, "y_min": 30, "x_max": 1620, "y_max": 180 }
  },
  "zones": [
    {
      "id": "Z1",
      "title": "1. Power Supply",
      "rect": { "x_min": 50, "y_min": 250, "x_max": 1200, "y_max": 1100 }
    }
  ],
  "components": [
    {
      "designator": "U1",
      "zone_id": "Z1",
      "anchor": [150, 850],
      "bbox": { "x_min": 110, "y_min": 790, "x_max": 230, "y_max": 910 },
      "padding": 15,
      "value_visible": true,
      "pins": [
        { "num": "1", "name": "OUT", "x": 230, "y": 850 }
      ]
    }
  ],
  "wires": [
    {
      "zone_id": "Z1",
      "points": [[230, 850], [280, 850], [280, 810]]
    }
  ],
  "net_flags": [
    {
      "name": "3V3",
      "zone_id": "Z1",
      "pos": [400, 970],
      "is_power": true,
      "has_stub_wire": true
    },
    {
      "name": "SPI_SCK",
      "zone_id": "Z1",
      "pos": [450, 850],
      "is_power": false,
      "has_stub_wire": true
    }
  ],
  "visual_items": [
    {
      "id": "U1-designator",
      "kind": "designator",
      "owner": "U1",
      "text": "U1",
      "zone_id": "Z1",
      "bbox": { "x_min": 145, "y_min": 930, "x_max": 175, "y_max": 945 }
    },
    {
      "id": "U1-value",
      "kind": "value",
      "owner": "U1",
      "text": "Driver",
      "zone_id": "Z1",
      "bbox": { "x_min": 145, "y_min": 960, "x_max": 195, "y_max": 975 }
    },
    {
      "id": "SPI-SCK-label",
      "kind": "net_label",
      "text": "SPI_SCK",
      "zone_id": "Z1",
      "attached_wire": { "wire_index": 0, "point": [280, 810] },
      "bbox": { "x_min": 280, "y_min": 795, "x_max": 340, "y_max": 810 }
    },
    {
      "id": "3V3-symbol",
      "kind": "power_symbol",
      "net_flag_index": 0,
      "zone_id": "Z1",
      "bbox": { "x_min": 390, "y_min": 970, "x_max": 410, "y_max": 1000 }
    },
    {
      "id": "3V3-name",
      "kind": "power_label",
      "net_flag_index": 0,
      "text": "3V3",
      "zone_id": "Z1",
      "bbox": { "x_min": 390, "y_min": 1005, "x_max": 420, "y_max": 1020 }
    },
    {
      "id": "SPI-SCK-symbol",
      "kind": "netflag_symbol",
      "net_flag_index": 1,
      "zone_id": "Z1",
      "bbox": { "x_min": 450, "y_min": 835, "x_max": 470, "y_max": 865 }
    },
    {
      "id": "SPI-SCK-name",
      "kind": "netflag_text",
      "net_flag_index": 1,
      "text": "SPI_SCK",
      "zone_id": "Z1",
      "bbox": { "x_min": 430, "y_min": 840, "x_max": 445, "y_max": 855 }
    },
    {
      "id": "zone-Z1-title",
      "kind": "zone_title",
      "zone_id": "Z1",
      "text": "1. Power Supply",
      "bbox": { "x_min": 60, "y_min": 1060, "x_max": 160, "y_max": 1080 }
    }
  ]
}
```
