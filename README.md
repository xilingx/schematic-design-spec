# schematic-design-spec (原理图工程化硬约束规范 Skill)

一套面向 AI Agent（Antigravity / Claude Code / Codex / OpenClaw 等）的**电子原理图工程化设计与审查 Skill**，将模糊的“画整齐点”转化为 **8 条不可妥协的工程硬约束、6 阶段标准作业流程（SOP）、质量控制与 S0–S3 交付门禁，以及零依赖的 Python 几何/拓扑自动校验器**。

尤其适用于配合 **EasyEDA Pro（嘉立创EDA专业版，通过 `easyeda-cli` / `easyeda-api`）** 进行自动化原理图绘制与审查，同样兼容 KiCad、Altium Designer 等 EDA 工具。

---

## 核心特性

- **先审后画与证据分级（P0–P5）**：强制按 `官方 Datasheet > 官方参考设计 > App Note > 官方库 > 开源硬件 > 论坛` 核对器件与真实符号引脚，严禁凭记忆硬编码引脚。
- **内置外设优先与参考电路保真**：优先核对芯片内置外设与驱动级，禁止凭分立习惯对成熟参考电路（如自举栅极驱动、原生 USB）“画蛇添足”。
- **四工况稳态物理推演（ERC ≠ 电路正确）**：从空闲态、单/双供电边界、静态最坏保持态、出厂默认态推演电压与电流，拦截鬼电倒灌与静默短路。
- **功率地（`PGND`）与信号地（`GND`）显式分网**：开关电源/电机功率板强制在原理图级分地并以唯一 `0Ω` 电阻或 Net-Tie 单点星形汇流。
- **Wire-First 布局与防重绘破坏**：先画线宽=3 折线分格框与安全区规划，真实引脚坐标零取整、多引脚芯片网络标号引线等长对齐、未用引脚强制 `NC`，局部修改强制执行“闭区间清理 → 净空校验 → 逐页 PNG 目检”三阶段门禁。
- **设计意图网表比对 + S0–S3 问题分级**：绘图前建电源树与预期连接表，绘图后按真实 `Pin Number` 比对实际导出网表；`S0/S1` 零容忍，`S2` 必须披露与风险评估。
- **零依赖 Python 自动校验器**：[scripts/validate_schematic_layout.py](scripts/validate_schematic_layout.py) 自动检测 AABB 重叠、图框越界、标题栏侵入、引脚错位、跨引脚短接、电源/地短接、位号规范与标注遮挡。

---

## 目录结构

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

---

## 安装与使用

### 方式一：安装到全局 Agent Skills 目录

将本仓库克隆到你的 Agent 全局技能目录（以 `~/.agents/skills/` 为例）：

```bash
git clone https://github.com/xilingx/schematic-design-spec.git ~/.agents/skills/schematic-design-spec
```

> Windows PowerShell 示例：
> ```powershell
> git clone https://github.com/xilingx/schematic-design-spec.git "$env:USERPROFILE\.agents\skills\schematic-design-spec"
> ```

### 方式二：单独运行几何校验器与单元测试

```bash
# 运行内置单元测试
python -m unittest discover -s scripts/tests -v

# 对导出的原理图布局快照 JSON 执行校验
python scripts/validate_schematic_layout.py path/to/layout_snapshot.json
```

---

## 致谢与实践来源

本 Skill 在真实硬件项目（如 STC32 + TMC5160 外置 MOSFET 步进电机驱动板）的自动化原理图设计与多轮审查纠错中持续迭代沉淀。欢迎提交 Issue / PR 共同完善硬件 AI 工程化规范！
