# schematic-design-spec

> **Engineering-grade Schematic Design Constraints, 6-Phase SOP, S0–S3 Audit Gates & Zero-Dependency Python Layout Validator for AI Agents**
>
> [中文说明](#中文说明) | [English](#english)

---

<a id="中文说明"></a>

## 中文说明

一套面向 AI Agent（Antigravity / Claude Code / Codex / OpenClaw 等）的**电子原理图工程化设计与审查 Skill**，将模糊的“画整齐点”转化为 **8 条不可妥协的工程硬约束、6 阶段标准作业流程（SOP）、质量控制与 S0–S3 交付门禁，以及零依赖的 Python 几何/拓扑自动校验器**。

尤其适用于配合 **EasyEDA Pro（嘉立创EDA专业版，通过 `easyeda-cli` / `easyeda-api`）** 进行自动化原理图绘制与审查，同样兼容 KiCad、Altium Designer 等 EDA 工具。

### 核心特性

- **先审后画与证据分级（P0–P5）**：强制按 `官方 Datasheet > 官方参考设计 > App Note > 官方库 > 开源硬件 > 论坛` 核对器件与真实符号引脚，严禁凭记忆硬编码引脚。
- **内置外设优先与参考电路保真**：优先核对芯片内置外设与驱动级，禁止凭分立习惯对成熟参考电路（如自举栅极驱动、原生 USB）“画蛇添足”。
- **四工况稳态物理推演（ERC ≠ 电路正确）**：从空闲态、单/双供电边界、静态最坏保持态、出厂默认态推演电压与电流，拦截鬼电倒灌与静默短路。
- **功率地（`PGND`）与信号地（`GND`）显式分网**：开关电源/电机功率板强制在原理图级分地并以唯一 `0Ω` 电阻或 Net-Tie 单点星形汇流。
- **Wire-First 布局与防重绘破坏**：先画线宽=3 折线分格框与安全区规划，真实引脚坐标零取整、多引脚芯片网络标号引线等长对齐、未用引脚强制 `NC`，局部修改强制执行“闭区间清理 → 净空校验 → 逐页 PNG 目检”三阶段门禁。
- **设计意图网表比对 + S0–S3 问题分级**：绘图前建电源树与预期连接表，绘图后按真实 `Pin Number` 比对实际导出网表；`S0/S1` 零容忍，`S2` 必须披露与风险评估。
- **零依赖 Python 自动校验器**：[scripts/validate_schematic_layout.py](scripts/validate_schematic_layout.py) 自动检测 AABB 重叠、图框越界、标题栏侵入、引脚错位、跨引脚短接、电源/地短接、位号规范与标注遮挡。

### 目录结构

```text
schematic-design-spec/
├── SKILL.md                              # 核心 Skill 指令（8 条硬约束 + 6 阶段 SOP + 质量门禁）
├── references/
│   ├── design-checklist.md               # 先审后画核对表、电源树/设计意图网表模板、S0–S3 门禁与 8 段交付报告
│   ├── layout-and-wiring-rules.md        # 图幅尺寸、网格留白、Wire-First 阈值与校验 JSON Schema
│   └── prompt-template.md                # 开新会话可直接复制的高约束 Prompt 模板
└── scripts/
    ├── validate_schematic_layout.py      # 零依赖 Python 布局与拓扑校验脚本
    └── tests/
        └── test_visual_layout.py         # 校验脚本单元测试
```

### 安装与使用

#### 方式一：安装到全局 Agent Skills 目录

```bash
git clone https://github.com/xilingx/schematic-design-spec.git ~/.agents/skills/schematic-design-spec
```

> Windows PowerShell：
> ```powershell
> git clone https://github.com/xilingx/schematic-design-spec.git "$env:USERPROFILE\.agents\skills\schematic-design-spec"
> ```

#### 方式二：单独运行几何校验器与单元测试

```bash
# 运行内置单元测试
python -m unittest discover -s scripts/tests -v

# 对导出的原理图布局快照 JSON 执行校验
python scripts/validate_schematic_layout.py path/to/layout_snapshot.json
```

### 实践来源

本 Skill 在真实硬件项目（如 STC32 + TMC5160 外置 MOSFET 步进电机驱动板）的自动化原理图设计与多轮审查纠错中持续迭代沉淀。欢迎提交 Issue / PR 共同完善硬件 AI 工程化规范。

---

<a id="english"></a>

## English

An **engineering-grade schematic design, layout, and review Skill** for AI agents (Antigravity, Claude Code, Codex, OpenClaw, etc.). It replaces vague "draw neatly" prompts with **8 non-negotiable engineering constraints, a 6-phase SOP, S0–S3 quality & release gates, and a zero-dependency Python geometry/topology validator**.

Designed primarily for **EasyEDA Pro (via `easyeda-cli` / `easyeda-api`)**, and equally applicable to **KiCad**, **Altium Designer**, and other EDA workflows.

### Key Features

- **Evidence-First & P0–P5 Source Hierarchy**: Verifies every component, suffix, footprint, and real symbol `Pin Number ↔ Pin Name` mapping strictly in order: `P0 Official Datasheet > P1 Reference Design > P2 App Note > P3 Official Library > P4 Verified OSHW > P5 Forum/Blog`. Never hardcodes pinouts from memory.
- **Native-Peripheral First & Reference-Circuit Fidelity**: Checks built-in MCU/driver peripherals first and forbids blindly adding generic discrete habits (e.g., external G-S pull-downs that drain bootstrap capacitors) onto proven reference circuits without physics justification.
- **4-State Circuit-Physics Audit (`ERC Pass ≠ Correct Design`)**: Verifies node voltages and currents across (1) Idle/Normal Run, (2) Single- vs Dual-Supply Boundaries (ghost back-powering), (3) Static Worst-Case Hold, and (4) Factory-Fresh Default States.
- **Explicit `PGND` vs `GND` Split**: Enforces schematic-level separation of power ground (`PGND`) and signal ground (`GND`) joined at a single star-ground bridge (`0Ω` resistor or Net-Tie) on switching/motor-driver boards.
- **Wire-First Orthogonal Routing & Safe Local Edits**: Enforces polyline zone frames (`lineWidth=3`), sheet/title-block safe bounds, exact unrounded pin coordinates, uniform IC net-label stub lengths, mandatory `NC` markers on unused pins, and a 3-stage transactional edit protocol (closed-interval cleanup → zero-residue/zero-regression check → per-page PNG visual inspection).
- **Design-Intent Netlist Diff & S0–S3 Release Gate**: Builds a Power Tree and Expected Connectivity Table before drawing, diffs the exported actual netlist by exact **Pin Number** afterward, blocks release on any unresolved `S0`/`S1`, requires explicit disclosure of all `S2` items, and mandates an "Unverified Items" section.
- **Zero-Dependency Python Validator**: [scripts/validate_schematic_layout.py](scripts/validate_schematic_layout.py) checks AABB overlap, sheet/title-block bounds, pin-to-wire alignment, wire-through-pin shorts, power/GND shorts, designator format, and annotation collisions.

### Repository Structure

```text
schematic-design-spec/
├── SKILL.md                              # Core skill rules (8 Hard Constraints + 6-Phase SOP + QC Gates)
├── references/
│   ├── design-checklist.md               # Pre-draw manifest, Power Tree & Design-Intent Netlist templates, S0–S3 gate & 8-part report
│   ├── layout-and-wiring-rules.md        # Sheet sizes, grid/padding standards, Wire-First thresholds & validator JSON schema
│   └── prompt-template.md                # Copy-ready high-constraint prompt template for new sessions
└── scripts/
    ├── validate_schematic_layout.py      # Zero-dependency Python layout & topology validator
    └── tests/
        └── test_visual_layout.py         # Unit tests for the validator
```

### Installation & Usage

#### Option 1: Install as a Global Agent Skill

```bash
git clone https://github.com/xilingx/schematic-design-spec.git ~/.agents/skills/schematic-design-spec
```

> Windows PowerShell:
> ```powershell
> git clone https://github.com/xilingx/schematic-design-spec.git "$env:USERPROFILE\.agents\skills\schematic-design-spec"
> ```

#### Option 2: Run the Validator & Unit Tests Standalone

```bash
# Run built-in unit tests
python -m unittest discover -s scripts/tests -v

# Validate an exported schematic layout JSON snapshot
python scripts/validate_schematic_layout.py path/to/layout_snapshot.json
```

### Origin & Contributions

Battle-tested and iteratively refined on real hardware designs (including an STC32 + TMC5160 external-MOSFET stepper motor driver board). Issues and Pull Requests are welcome!
