---
name: schematic-design-spec
description: >-
  Enforce engineering-grade schematic design constraints, clean floorplanning,
  zero component overlap, Wire-First orthogonal routing, sheet-boundary safety,
  and evidence-based pinout verification. Use BEFORE and DURING any schematic
  drawing, editing, or review task — especially with EasyEDA Pro (嘉立创EDA专业版,
  via easyeda-cli / easyeda-api) as well as KiCad or Altium.
  Trigger on: "画原理图", "设计原理图", "原理图布局", "原理图连线", "原理图规范",
  "整理原理图", "schematic design", "draw schematic", "schematic layout",
  "fix schematic overlap", "原理图审查", "原理图重构".
---

# Schematic Design Spec (原理图工程化硬约束规范)

This skill replaces vague "draw neatly" guidance with **8 hard engineering constraints**, a **6-phase SOP**, and a **deterministic Python validator** (`scripts/validate_schematic_layout.py`).

When working with **EasyEDA Pro (嘉立创EDA专业版)**, pair this skill with `easyeda-cli` or `easyeda-api` for actual EDA operations, while using THIS skill as the mandatory design, layout, wiring, and QA governor.

---

## 8 Hard Constraints (Non-Negotiable)

1. **No Assumptions, Native-Peripheral First & Reference-Circuit Fidelity (先审后画 + 优先核对芯片内置能力 + 尊重成熟参考电路)**
   - Every topology, component value, and pin connection MUST cite a verified source: user spec document, official datasheet reference circuit, or actual symbol pinout read from the EDA library.
   - **Native-Peripheral First**: Before adding external bridge/support ICs (e.g., USB-UART chips, external crystals, external pull-ups/downs), verify the target IC's built-in peripherals and internal stages from its official datasheet (e.g., whether the MCU has native hardware USB-HID/USB-CDC, or whether a gate driver IC already integrates active gate pull-downs).
   - **Reference-Circuit Fidelity (禁止凭分立习惯“画蛇添足”)**: When a proven reference schematic or official datasheet application circuit exists (especially for specialized power/gate-driver/charge-pump/bootstrap/USB circuits), **DO NOT** blindly add generic discrete habits (such as adding external 100kΩ G-S pull-down resistors onto a charge-pump bootstrap high-side MOSFET, which drains the bootstrap capacitor during static hold!). Any addition, deletion, or topology change relative to the proven reference MUST be explicitly justified with physics calculations in the Pre-Draw Manifest.
   - **4-State Circuit-Physics Audit (四工况稳态推演，绝不以 ERC 代替原理正确)**: For every power switch (`PMOS`/`NMOS`), reset/boot/download control, cross-domain IO, and bootstrap/charge-pump loop, explicitly calculate node voltages and currents across 4 states before sign-off: (1) **Idle / Normal Running** (verify exact active-LOW/HIGH idle levels such as `RTS#`/`DTR#` and resulting $V_{GS}$), (2) **Single- vs Dual-Supply Boundaries** (check for ghost back-powering through IO ESD diodes when only USB or only main power is present), (3) **Static / Worst-Case Hold** (check bootstrap/charge-pump leakage paths), and (4) **Factory-Fresh Default State** (check factory pin defaults like `P5.4` reset vs GPIO and boot-strap pins like `P3.2`).
   - Never hardcode IC pin numbers from memory. Always query the real symbol's `Pin Number ↔ Pin Name` table first.
   - Mark any unverified detail as `[待确认]` and ask the user before drawing.

2. **Safe Canvas & Title Block Exclusion (严守图框安全区)**
   - Before placing any component, determine the sheet frame bounds `[X_min, Y_min, X_max, Y_max]` and the bottom-right **Title Block exclusion rectangle**.
   - Every component bbox (including padding), wire, label, and zone frame MUST stay 100% inside the safe canvas area and outside the title block.
   - If safe-area utilization exceeds **70%**, DO NOT cram or overflow — upgrade the sheet size (e.g., A4 → A3) or split into multi-sheet schematics.

3. **Floorplan First & Visual Zoning (先分区再画图)**
   - Partition the sheet into non-overlapping functional zone rectangles BEFORE placing parts.
   - Follow standard engineering signal flow: **Left → Right** (Power/Input → MCU/Logic → Driver/Output) and **Top → Bottom** (High Voltage/VCC on top, GND on bottom).
   - Draw each functional zone frame (**分格框**) using a **polyline (`折线`, e.g., `SCH_PrimitivePolygon` / polyline with `fillColor: 'none'`) with `lineWidth = 3` (线宽为 3)** and dashed/clean border — **DO NOT** use default-width rectangles (`SCH_SourcePrimitiveRectangle`). Place a uniform numbered title at its top-left corner (e.g., `1. 电源管理模块 (12V -> 5V / 3.3V)`).

4. **Real Geometry, Exact Pin Alignment & Zero Overlap (真实包围盒 + 严禁引脚错位 + 零重叠)**
   - Never guess component dimensions or pin coordinates. After placing parts, read real geometry (`bodyBBox`, exact pin `(x, y)` endpoints and directions — e.g., `SCH_SourcePin.getGeometry()` in EasyEDA Pro).
   - **NEVER `snap()` or round real pin coordinates `(p.x, p.y)`**: wire endpoints connecting to a component pin MUST use the **exact** `(p.x, p.y)` returned by `getGeometry()`, and any orthogonal bus/turn must align to that exact coordinate (eliminates 5-mil / half-grid pin-to-wire misalignment).
   - Expand each component's body by mandatory padding (covering pins + designator/value text) to form its **Occupied BBox**, and run AABB collision detection until **0 overlaps**.
   - Snap component anchors to the schematic grid (`10 mil`), while preserving exact pin coordinates on wire endpoints.

5. **Wire-First Orthogonal Routing, Zero Short-Through-Pin & Mandatory Unused-Pin NC (同区实线直连 + 严禁跨引脚短接 + 未用引脚必加非连接标识)**
   - **Mandatory No-Connect (`NC`) on Unused Chip Pins (芯片未用引脚强制添加非连接标识)**: Every unused pin on any IC, MCU, USB-UART bridge, connector, or module (e.g., unused MCU GPIOs, unused CH340 flow-control pins, Type-C `SBU1/SBU2`, mechanical NC pins) that is not tied to a datasheet-mandated fixed rail MUST have an explicit **No-Connect (`NC`) marker** (e.g., `SCH_SourcePin.setNoConnect` in EasyEDA Pro). Never leave unused pins unmarked/dangling.
   - **Inside a functional zone (Local)**: MUST connect adjacent/related components with **actual orthogonal wires** (horizontal/vertical only, 90° turns, never diagonal, never crossing through component bodies, and **NEVER passing through another pin's coordinate `(px, py)`**). Decoupling caps, pull-up/down resistors, voltage dividers, LED+resistor, RC filters, crystals, and MOSFET gate/power loops MUST be wired directly.
   - **3-Pin Switch (`MOSFET`/`BJT`) Post-Rotation Pin-Order Verification**: Before wiring any rotated MOSFET/BJT, verify its real post-rotation `D/S/G` (or `C/E/B`) coordinates from `getGeometry()`. Never route a horizontal/vertical wire from an input straight across the middle/opposite pin (which shorts `D-S`!), and verify in the exported netlist that `D`, `S`, and `G` belong to distinct nets.
   - **Mandatory Power-Ground (`PGND`) vs Signal-Ground (`GND`) Split on Power/Switching Boards (功率/开关板强制原理图分地 + 单点汇流)**: Whenever a board contains a switching converter (Buck/Boost) or power switching stage (motor H-bridge, power MOSFETs, current-sense shunts, relays), **NEVER** merge all returns into a single `GND` net while claiming "split it in PCB later". You MUST explicitly separate **`PGND`** (power input, TVS, bulk caps, Buck IC/catch diode/caps, H-bridge decoupling, sense resistor power return) and **`GND`** (MCU, USB/comm, driver `GNDA/GNDD/EP`, sensors/ADC/limits) at the schematic level, and join them at **exactly ONE physical star-ground bridge component** (a `0Ω` 0805/1206 resistor or Net-Tie) placed near the sense-resistor return / driver analog ground. Verify in the netlist that `PGND` and `GND` are two distinct nets bridged ONLY by that single star-ground element.
   - **Power & GND Polarity Isolation & Wire Clearance**: Use standard power/GND flags (VCC pointing UP, GND pointing DOWN); **NEVER** connect a GND flag onto a positive power rail, **NEVER** let a GND/power flag anchor land on or within `15–20 mil` of an unrelated signal wire (causing silent signal-to-GND shorts!), and never route a power wire across a GND pin (e.g., LDO `CE` to `VIN` MUST detour around `VSS`).
   - **Straight-Line Alignment, Minimal Bends & Multi-Pin Parallel Bus Span**: Align connected pins on the same horizontal or vertical line so wires run straight without unnecessary zigzags. For multi-pin parallel groups (e.g., USB-C `DP1/DP2`, `DN1/DN2`, `VBUS`, `GND`), always span the bus bar across `[minY, maxY]` of ALL parallel pins so no pin is missed. For connector power/GND pins located above/beside signal pins, detour outward/upward around adjacent signal labels rather than routing wires across label text.
   - **Exact NetLabel Anchoring**: Every `NetLabel` anchor `(x, y)` MUST lie strictly ON its target wire segment (never offset off the wire endpoint, which leaves single-pin dangling nets).
   - **No Overlapping Net Labels, Zone Titles, Power/GND Symbols, or Component Names (禁止文字与电源/GND符号遮挡标题、导线、边框与芯片)**:
     - **Zone Title Exclusion Band**: Reserve at least **`55–65 mil`** of clear vertical whitespace below the top edge of every zone frame for its numbered title; no power symbols, capacitors, or net labels may enter this band.
     - **Wide-IC Zone Margins**: Before placing wide multi-pin ICs (e.g., LQFP MCUs with long pin-function names), read their real `bodyBBox` width and reserve at least **`70–85 mil`** on both left and right inside the zone frame so uniform stubs, net labels, and power/GND flags stay 100% inside the dashed zone border.
     - Do NOT attach redundant wire `net` text labels on short/vertical segments or rails that already have Power/GND symbols (`+12V_VM`, `+5V_LOGIC`, `+3V3_LOGIC`, `+3V3_A`, `GND`); only place wire net names on open horizontal segments clear of pins.
      - Complete component placement and electrical routing first, then place designators, values, pin names/numbers, net labels, power/GND glyphs and names, and zone titles as a separate annotation pass. Export the EDA renderer's actual bbox for every visible text and symbol; guessed character widths, fixed stub formulas, or wire midpoints are not valid geometry.
      - Keep rendered text/symbol bboxes clear of component bodies, unrelated pins and wires, and other visible items. Use at least `2 mil` clearance or the renderer/tool-required larger clearance. A component's own designator/value may sit nearby but must not cover its body or pins.
      - **Power/GND escape corridor**: For dense IC pins, route power/GND wires outward past neighboring signal leads into clear space, then place upright (`rot=0`) symbols. Use the rendered symbol and text bboxes to verify there is no overlap with pins, wires, components, or labels.
      - **Uniform IC Net-Label Stub Length (多引脚芯片网络标号引线等长对齐)**: For any MCU or multi-pin IC (`≥ 8` pins), all lead-out wires on the same side that connect ONLY to a net label / NetFlag MUST have a **uniform length** (sized to cleanly fit the longest label on that side so all stub endpoints align on a crisp vertical/horizontal column — never jagged/uneven lengths; enforced by `UNEVEN_IC_STUB_LENGTH`).
      - If annotations do not fit, move/reorder parts, reroute wires, allocate more whitespace, enlarge the sheet, or split the page. Never solve collisions by hiding required text or shrinking it below readable limits.
     - Use concise `Value` strings on passives (e.g., `10uF` instead of `CL21A106KAYNNNE`) and maintain ≥ 55–65 units spacing between adjacent vertical passives and ≥ 35 units from zone borders so no component name or value overlaps wires or frames.
   - **Even Sheet Distribution (按真实图幅均匀分布)**: Read the actual sheet frame `[Width, Height]` of EACH page; spread functional zones evenly across ≥ 70% of safe width and ≥ 60% of safe height (`CRAMPED_CANVAS_LAYOUT` check) — never cram circuits into a corner.
   - **Across zones or sheets (Inter-Block / Global)**: Use `NetFlag` / `NetPort` with consistent naming (e.g., `SPI_SCK`, `M_EN`, `VBUS_24V`), always attached to a short lead-out wire (`20–30 mil`) rather than stuck directly on top of a pin.

   - **Standard Designator Format (`英文字母+数字`, `^[A-Za-z]+[0-9]+$`)**: Every component designator MUST follow EasyEDA / IPC standard format **letters followed by digits** (e.g., `R1`, `C12`, `D2`, `Q9`, `LED1`, `SW1`, `U3`, `J5`). **NEVER** use underscores or trailing English words/letters in designators (e.g., `D_TVS`, `Q_REV`, `LED_PWR`, `SW_RST`, `R_USB_DP`, `C35B` are forbidden; enforced by `INVALID_DESIGNATOR_FORMAT`). Put functional descriptions in `Value` or a nearby comment instead.
   - **3-Stage Transactional Local Edit Protocol (局部修改强制三阶段门禁：精准快照 → 净空/防误伤校验 → 确认干净再重绘)**: When replacing or deleting a sub-circuit on an existing sheet, **NEVER** delete and draw new circuitry in one blind script:
     1. **Pre-Delete Snapshot & Closed-Interval Filter Only (防多删，严禁单边不等式)**: Record exact target `designators`, deprecated `net` names, and a baseline of preserved modules (component count + connected pin count) on the same sheet. Any coordinate-based cleanup filter MUST enforce **closed intervals on BOTH axes (`x_min <= x <= x_max && y_min <= y <= y_max`)** or explicit `primitiveId` lists — **NEVER** use an open-ended inequality like `x <= 1080`, which can wipe out adjacent zones!
     2. **Post-Delete Cleanliness, Zero Warning Regression & Collateral Gate (防少删 + 防多删 + Warning 增量等同 ERROR)**: After deleting + `save()` + `waitForPersistReady` + `waitForAllDocsConsistent`, run a read-only verification BEFORE placing any new part or wire: recursively flatten all wire coordinates to verify **0 leftover components/wires/flags/labels** in the vacated region, **0 occurrences** of deprecated net names, and **0 collateral damage** (preserved modules keep identical connected pin counts). **Treat any +1 increase in `SHOWDANDLING`, `SHOWFLOATING`, or `CHECKFLOATPIN` as a blocking ERROR** — inspect the exact offending component/pin immediately rather than passing just because `DRC_ERRORS == []`.
     3. **Clean 2-Phase Redraw + Visual Verification of EVERY Touched Page**: Only after `CLEAN_VERIFIED == true`, place/wire the new circuit (Phase A wires → `save()` → Phase B flags/labels/NC), clean cross-sheet references, and **export & visually inspect PNG screenshots of EVERY page touched by the edit** (never inspect only the primary page when multiple pages were modified).
   - **Firmware-Aware MCU Pin Allocation (先查手册再配引脚，硬件外设优先减代码复杂度)**: Before assigning any MCU pin on a schematic, MUST consult the exact MCU datasheet's peripheral multiplexing table and prioritize **hardware peripherals over bit-banging/polling** to minimize firmware complexity:
     - **Quadrature Encoders / High-Speed Pulses**: Prefer **hardware timer/PWM encoder channels** (e.g., STM32 TIMx_CH1/CH2, STC32G PWMA `PWM1P/PWM2P` or PWMB `PWM5/PWM6` hardware quadrature decoder) or **hardware external interrupts (`INT0~INT3`)** — never dump high-speed pulses onto plain GPIO without verifying interrupt/timer capability.
     - **Fault/Diag/Key Triggers**: Assign to **hardware external interrupt pins (`INTx`/`EXTI`)** rather than polling-only pins.
     - **SPI / I2C / UART / PWM**: Always map to true **hardware peripheral pins** (same alternate-function switch group!) rather than software bit-bang, and verify no pin conflicts with boot/download/SWD/USB pins (`P3.0/P3.1/P3.2` on STC32G, `BOOT0/SWDIO/SWCLK` on STM32).
     - Include a **"Firmware Resource Rationale (软件资源匹配说明)"** column in the Phase 0 Pre-Draw Manifest MCU Pin Table.
   - **Surgical In-Place Edits Over Full Redraw (小改局部原地修改，禁止全图重绘)**: When fixing localized issues (such as renaming designators, tweaking values, rotating a single part, or adjusting a few wires), **DO NOT** delete and redraw the entire schematic page — perform minimal in-place modifications on the affected primitives only.

6. **Incremental Zone-by-Zone Execution (增量分步，禁止一把梭)**
   - Never generate an entire dense schematic in a single blind script.
   - Build and validate **one functional zone / one page at a time**: `Floorplan → Place Zone N → Measure Real Pin Coords & Check Overlap/Bounds → Wire Zone N → Validate Layout & Power-Short Graph → Next Zone`.

7. **Deterministic Script Gate + Mandatory Power-Short Check (自动化脚本硬校验 + 必查电源短接)**
   - Run `scripts/validate_schematic_layout.py` against the exported layout JSON snapshot (including real `pins` coordinates) after **every single page** and before final delivery.
   - Any `ERROR` — including `PIN_WIRE_MISALIGNED`, `WIRE_SHORT_THROUGH_PIN`, `POWER_GND_SHORT`, `POWER_RAIL_SHORT`, `ZONE_FRAME_NOT_POLYLINE`, `ZONE_FRAME_LINE_WIDTH`, overlap, out-of-bounds, title-block collision, or excessive NetFlag ratio — MUST be fixed before proceeding.

8. **Per-Page ERC/Netlist Power-Short Check + Visual Screenshot Sign-Off (单页电气查短 + 视觉双验收)**
   - **Immediately after finishing EACH page** (before moving to the next page), run `SCH_Netlist.getNetlist('Protel2')` and `SCH_Drc.check(true, false, true)` to verify **0 power-to-GND shorts**, **0 power-rail-to-rail shorts**, **0 signal pins accidentally shorted into `GND` or power rails**, **0 MOSFET/BJT `D-S` shorts**, **0 single-pin dangling nets**, and **0 missing Device/Footprint bindings**.
   - **EasyEDA Pro CLI Execution Guardrails**:
     - Do **NOT** use `SCH_SourcePrimitiveComponent.update` solely to move/rotate a component (in EasyEDA Pro 4.1.x it can strip Device/Footprint bindings and trigger `MISSDEVICE`/`MISSFOOTPRINT`); place with the target pose via `add` (or `remove` + `add`).
     - Separate wiring into two strict phases per sheet: **Phase A** draw all orthogonal wire segments with `SCH_PrimitiveWire.create([x1, y1, x2, y2])` (which auto-splits T-junctions and renders junction dots) followed by `save()`; **Phase B** batch all Source calls (`addNetFlag`, `addNetLabel`, `setNoConnect`) followed by `waitForPersistReady` + `waitForAllDocsConsistent`. Never interleave Source writes inside canvas wiring loops.
     - Always verify exported deliverables (PDF, BOM CSV/XLSX, Netlist) on disk are non-empty and match the exact component count before handoff.
   - Export a schematic screenshot (via `SCH_ManufactureData.getExportDocumentFile` / `getPngFile`) and visually inspect it via `read_file` for pin alignment, power/GND flag placement, zone-title clearance, polyline zone frames (`lineWidth=3`), text overlap, and wire clarity before delivering to the user.

---

## 6-Phase Standard Workflow (SOP)

## Whole-Schematic Audit Gate (整板审查门禁)

For review or post-drawing sign-off, trace behavior from authoritative evidence, not just symbol appearance or a clean ERC result. Use the detailed checklist in [references/design-checklist.md](references/design-checklist.md). In particular:

- Verify mechanical switch contact groups and released/actuated connectivity from the exact manufacturer's drawing and footprint pad mapping; compare both states with the netlist.
- For enable, reset, strap, and other state-sensitive inputs, compare actual pin voltage limits, internal bias, and external network against the datasheet over input and power-up/down boundaries. A series resistor alone is not a voltage divider; do not claim an unmeasured pin voltage.
- Trace power return and sensing nets from the actual netlist. Distinguish Kelvin sense conductors from conductors carrying load current, and check current, pulse, resistance, dissipation, and thermal ratings before recommending a part change or DNP.
- Recheck bootstrap and charge-pump components against the exact driver and MOSFET data, including the stated test conditions for gate charge, capacitor derating, and associated supply-capacitor requirements.
- Verify connector footprint pad numbering, pitch, mounting style, mechanical pads, mating part, and current rating against the selected orderable part and design requirements.
- Treat DNP as an assembly/BOM variant property: confirm the default BOM and manufacturing outputs. Mutually exclusive interface options must not be populated together in a single variant.
- Separate visual overlap findings from electrical shorts by checking rendered geometry and netlist independently. Report evidence, confidence, and unresolved checks; do not equate ERC pass with design correctness.
- Before running geometry checks, confirm the snapshot coordinate unit and conversion scale. Treat validator hits as candidates: inspect the relevant rendered region and net topology, accounting for NC markers, junctions, label anchors, and renderer text bounds. Classify confirmed defect, electrical issue, visual issue, and likely false positive separately; never report raw hit counts as confirmed defects without triage.

### Quality Control & Release Gate Addenda (质量控制与交付增强门禁)

1. **P0–P5 Evidence Hierarchy (资料优先级)**: Resolve technical specs strictly in order `P0 官方 Datasheet > P1 官方 Reference Design > P2 官方 App Note > P3 官方符号/封装库 > P4 经验证开源硬件 > P5 论坛/博客`. Lower-priority sources MUST NEVER override higher-priority datasheet limits; never mix pinouts across suffixes/revisions/packages.
2. **Symbol/Footprint Hidden-Pin & Multi-Unit Check**: Verify multi-unit symbols have no missing units and check hidden pins for unintended electrical connections.
3. **Design-Intent Netlist Diff (设计意图网表比对)**: In Phase 0, record an **Expected Connectivity Table** (`Net → [Ref-Pin#]`) for all power and critical signal nets; in Phase 5, diff the exported actual netlist against it **by exact Pin Number** (not pin name alone) to catch missing, extra, or swapped connections.
4. **No ERC Masking (禁止掩盖 ERC)**: Never silence ERC errors/warnings by loosening ERC rules or adding meaningless power flags; every waived warning must have a documented root cause.
5. **Backup Before Major Edits (修改前可恢复备份)**: Preserve a recoverable backup/version before major or destructive edits; never overwrite the sole known-good project file without a rollback copy, and log what changed and why.
6. **S0–S3 Severity & Release Gate (问题分级与放行标准)**: Classify all audit findings into `S0` (Fatal: power short, wrong IC pinout, over-voltage, broken drive), `S1` (Severe: missing required peripheral, broken comm/protection, floating critical pin), `S2` (General: tight margin, missing optional protection/debug), and `S3` (Visual/layout polish). **Release requires 0 unresolved `S0`/`S1`, explicit disclosure & risk assessment of all `S2`, and an explicit "未验证事项 (Unverified Items)" list** (see templates in [references/design-checklist.md](references/design-checklist.md)). Never fabricate certainty for unverified items.



### Phase 0: Fact & Pinout Alignment
- Read the user's design document / datasheet / existing project files.
- Produce the **Pre-Draw Manifest** (see [references/design-checklist.md](references/design-checklist.md)): BOM with real LCSC/library IDs, verified pinout mapping, power rails, and `[待确认]` questions.
- Stop and confirm with the user if any critical assumption is unverified.

### Phase 1: Sheet Frame & Floorplan
- Select sheet size (A4 / A3 / A2) and compute the safe area + title block exclusion box (see [references/layout-and-wiring-rules.md](references/layout-and-wiring-rules.md)).
- Allocate non-overlapping `zones[]` with routing gutters between them.
- Draw the polyline zone frames and numbered titles before placing components. Read the renderer's actual title bboxes, reserve them, and include them in the final visual-geometry snapshot.

### Phase 2: Zone-by-Zone Placement & Geometry Readback
- Place components for Zone `i` inside its allocated rectangle.
- Read back actual `bodyBBox` and pin coordinates (`SCH_SourcePin.getGeometry()` in EasyEDA Pro).
- Adjust coordinates immediately if any component overflows its zone or collides with a neighbor.
- Reserve whitespace for full rendered designator/value labels, pin fan-out, and power symbols; body-only clearance is not sufficient.

### Phase 3: Wire-First Routing
- Route all local connections inside Zone `i` with orthogonal wires (avoiding component bodies and unnecessary crossings).
- Attach power/GND symbols cleanly and add lead-out stubs + `NetFlag` only for cross-zone signals.

### Phase 3.5: Annotation Layout (标注排布)
- After routing, place and export/read the actual rendered bbox for every remaining visible designator, value, pin name/number, net label, power/GND glyph and text. Include the zone titles already placed in Phase 1 in the complete visual-item inventory.
- Ensure each annotation has a valid owner/zone; each net label must reference its exact wire anchor. Move annotations into clear whitespace rather than guessing font metrics or forcing labels next to pins.
- Re-export the snapshot after any edit. Continue only when the validator reports zero annotation collisions and the page-fit screenshot is visually legible.

### Phase 4: Automated Layout Validation
- Export the current sheet geometry snapshot as JSON matching the schema in [references/layout-and-wiring-rules.md](references/layout-and-wiring-rules.md).
- Run:
  ```bash
  python "<skill-dir>/scripts/validate_schematic_layout.py" "<snapshot.json>"
  ```
- Fix every reported `ERROR` (and review all `WARNING`s) until exit code is `0`. Missing or incomplete rendered geometry is an error, not a reason to skip visual checks.

### Phase 5: Electrical & Visual Verification
- Run ERC / netlist verification in the EDA tool, then independently inspect connectivity and state-dependent behavior using the Whole-Schematic Audit Gate and `references/design-checklist.md`.
- Capture a screenshot of each sheet and inspect it directly via `read_file`; compare actual rendered text/symbol geometry against the complete visual inventory.
- Triage validator findings against the source coordinate units, rendered screenshot, and netlist. Fix confirmed defects; label unresolved or likely false-positive findings with evidence rather than silently dismissing them.
- Re-export the final netlist, BOM/assembly variants, geometry snapshot, and screenshots after edits. Confirm local modifications did not leave required power paths open or create assembly conflicts.
- Fix any confirmed visual or electrical defects before declaring done.

---

## Bundled References & Tools

- [references/design-checklist.md](references/design-checklist.md): Pre-draw verification checklist, electrical sanity rules, and pinout verification template.
- [references/layout-and-wiring-rules.md](references/layout-and-wiring-rules.md): Sheet dimensions, grid/padding standards, Wire-First thresholds, and JSON snapshot schema for the validator.
- [references/prompt-template.md](references/prompt-template.md): Ready-to-use high-constraint prompt template the user can copy into new sessions.
- `scripts/validate_schematic_layout.py`: Zero-dependency Python validator for AABB overlap, sheet bounds, title block exclusion, zone containment, grid snap, and Wire-vs-NetFlag ratio.
