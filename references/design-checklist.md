# Pre-Draw Design Checklist & Electrical Verification (先审后画核对清单)

Complete this checklist in **Phase 0** BEFORE placing any schematic symbol or wire.

---

## 1. Source-of-Truth Verification (严禁凭空臆造)

For every functional block, explicitly list its source:

| 检查项 | 要求 | 未满足时的处理 |
| --- | --- | --- |
| **系统规格与方案** | 已阅读用户提供的方案文档（`.docx`/`.md`/`.pdf`）或需求说明 | 若关键参数缺失，列为 `[待确认]` 提问 |
| **核心 IC 参考电路** | 核对官方 Datasheet 典型应用电路（电源引脚、退耦、自举、采样电阻、使能逻辑） | 禁止凭印象编造外围阻容值，须查证或标注 `[待确认]` |
| **真实器件库与料号** | 通过 EDA 库搜索真实存在的器件（如 LCSC 编号 `Cxxxxx`）与封装 | 严禁编造不存在的料号或封装 |
| **真实符号引脚核对** | 放置/检索符号后，读取真实 `Pin Number ↔ Pin Name` 映射表 | 严禁凭记忆硬编码引脚编号连线 |

**资料来源优先级（低优先级不得覆盖高优先级）**：`P0 制造商官方 Datasheet` > `P1 官方 Reference Design` > `P2 官方 Application Note` > `P3 官方符号/封装库及模型` > `P4 经验证的开源硬件项目` > `P5 论坛/博客等非官方资料`。核验器件时须一并核对**完整型号后缀、版本、封装、多单元完整性及隐藏引脚**，禁止混用不同后缀/版本/封装的引脚定义，且**不得擅自更换用户已明确指定的 MCU IO 分配**。

---

## 2. Pre-Draw Manifest Template (前置确认表模板)

Output a concise manifest before drawing:

```markdown
### 原理图前置核对表
1. **图纸规划**：A3 单页 / 多页（列出各页名称）
2. **电源域**：`VIN_24V` -> `5V` (DC-DC) -> `3V3` (LDO)，共地 `GND`（如有功率地 `PGND` 与信号地 `AGND` 需明确单点连接方式）
3. **关键器件与真实料号**：
   - U1: TMC5160A-TA (LCSC: Cxxxxx, 封装: TQFP-48) — 引脚表已从库中读取核对
   - U2: ...
4. **功能分区计划（左→右）**：
   - Zone 1: 电源输入与防反接/保护
   - Zone 2: DC-DC / LDO 降压电源
   - Zone 3: 主控 MCU 最小系统
   - Zone 4: 电机驱动与功率 MOSFET 级
   - Zone 5: 通信接口与调试下载口
5. **待确认项 `[待确认]`**：
   - [ ] ...（若无则写“无”）
```

---

## 3. Whole-Schematic Electrical and Manufacturing Audit (整板电气与制造审查)

Use this during review and before release. Record the evidence source (exact part number/revision, datasheet section or drawing, EDA netlist/BOM output) and mark unavailable evidence `[待确认]`. Do not infer actual voltages, temperatures, or operating behavior without measurement or a justified calculation.

- [ ] **Switches and connectors with internal contacts:** Read the exact manufacturer's contact diagram and map contact groups to symbol pin numbers and footprint pads. Determine continuity in released and actuated states, then compare each state with the netlist. Do not infer NO/NC behavior from symbol shape or pin numbering alone.
- [ ] **State-sensitive IC inputs:** For EN/UVLO, reset, boot/strap, chip-select, and similar pins, check recommended operating limits, absolute maximum, internal pulls, external bias, and input voltage across startup, steady state, shutdown, and credible fault/input extremes. A series resistor does not by itself clamp a high-impedance input or form a divider. If voltage is unmeasured, describe it as a calculated/possible condition, not an observed value.
- [ ] **Power, return, and Kelvin paths:** Trace the real netlist from load and switching devices through sense resistors and return connections. Identify which links carry load current versus only sense current. Check continuous and pulse current, resistance, dissipation, temperature rise, and copper/connector limits against exact part ratings and operating conditions. Do not mark a series element DNP or remove it until an alternate closed return path is proven.
- [ ] **Bootstrap and charge-pump networks:** Use the exact driver and MOSFET datasheets. Check MOSFET `Qg/Qgd` under stated test conditions, driver recommendations, capacitor tolerance and DC-bias derating, associated supply-capacitance ratio, voltage rating, and layout requirements. Do not transfer one capacitor value to another circuit or rail by name alone.
- [ ] **Connector and footprint fit:** Compare the selected orderable connector and mating part with the actual footprint pad numbering, pitch, through-hole/SMD construction, mechanical/hold-down pads, orientation, and current rating. Similar library names are not proof of mechanical compatibility.
- [ ] **DNP and assembly variants:** Verify the DNP state in component attributes, default BOM, assembly variants, and manufacturing outputs. For mutually exclusive options (for example, alternate communication paths), confirm each released variant populates exactly the intended branch and cannot populate conflicting branches together.
- [ ] **Protection-path review:** Trace normal, reverse-polarity, and transient-current paths through protection parts, fuses, and switches. Check component polarity and ratings for the relevant fault path; a protection topology's intent does not prove it blocks every fault mode.
- [ ] **Reference-circuit diff & native-peripheral check:** List every addition/deletion/change compared to the official datasheet or proven reference schematic (e.g., adding external G-S pull-downs to a dedicated bootstrap gate driver, or adding an external USB-UART chip when the MCU has native hardware USB). Justify each deviation with physics; reject unverified "generic discrete habits".
- [ ] **4-State circuit-physics audit (ERC ≠ correctness):** For every power switch, auto-download/reset circuit, cross-domain IO, and bootstrap/charge-pump loop, calculate actual node voltages/currents in: (1) Idle/normal run (verify real idle levels like `RTS#/DTR#` HIGH and MOSFET $V_{GS}$), (2) Single-supply vs dual-supply (verify zero ghost back-powering via IO ESD diodes), (3) Static worst-case hold (verify zero unintended leakage draining bootstrap/charge-pump caps), and (4) Factory-fresh chip defaults (verify default strap/reset pin behavior before first flash).
- [ ] **Evidence and disposition:** Separate schematic visual defects, netlist/connectivity defects, component-rating or topology concerns, manufacturing/assembly issues, and measurement-only questions. For each finding record severity, evidence, confidence, recommended action, and a concrete recheck condition. ERC/DRC cleanliness alone is not sign-off.

## 4. Post-Route Legibility Checklist (布线后可读性核对)

Complete this after routing and before ERC/final delivery:

- [ ] Place designators, values, pin names/numbers, net labels, power/GND symbols and names, zone titles, and drawing notes in a separate pass after wires are stable.
- [ ] Export actual rendered bboxes for every visible text and symbol into `visual_items`; do not infer text size from string length. Confirm `visual_geometry_complete: true` only after comparing the inventory with a full-page screenshot.
- [ ] Run `validate_schematic_layout.py`; resolve all component, pin, wire, annotation-to-annotation, bounds, title-block, and NetFlag geometry errors.
- [ ] Inspect the whole page at page-fit for flow and whitespace, then zoom to readable scale to check small values, pin labels, and dense IC fan-out. A passing geometry snapshot does not replace screenshot review.
- [ ] If text/symbols do not fit, move or reorder components, reroute, enlarge the sheet, or split the page. Do not hide required labels or reduce text below a readable size.

## 4. Electrical Sanity Checklist (电气完备性自检)

- **供电与退耦**：逐个核对 IC 各电源引脚、参考设计及布局要求；按数据手册、实际负载和电容降容选择容量、耐压、ESR/纹波额定值与位置，不将某个常见电容值或统一耐压倍率当作所有器件的硬规则。
- **电平匹配**：核对跨电压域信号（如 5V MCU ↔ 3.3V 驱动芯片），确认引脚耐压或增加电平转换/限流分压。
- **确定态偏置**：根据器件上电默认状态、内部偏置和接口协议，核对复位、使能、片选、启动配置及总线是否需要外部上拉/下拉；阻值与电平须符合输入限制和时序要求，不默认所有引脚都必须外加电阻。
- **功率与采样**：核对电流采样电阻、功率回流链路、限流器件、TVS/肖特基的真实电流路径、极性、连续/脉冲额定、功耗和热裕量；按确切订货型号和工作波形计算。
- **MCU 引脚软件友好性核查（硬件外设优先）**：分配 MCU 引脚前必须核对官方复用表，确保通信（SPI/UART/I2C/USB）落在同一组硬件外设切换脚、高频脉冲/编码器优先落在**硬件正交编码器定时器/PWM 通道或外部中断脚（`INTx`/`EXTI`）**、故障/触发优先落在外部中断脚，且不与下载/启动/调试脚冲突，最大程度降低固件开发复杂度。
- **局部修改净空/防误伤与多页全检门禁**：替换或删除已有模块时，禁止使用单边坐标不等式（须用精确 `primitiveId` 或 `[x_min, x_max] × [y_min, y_max]` 双闭区间）；删除后须回读验证目标区零残留且保留区零误伤；**任何 `SHOWDANDLING`/`SHOWFLOATING`/`CHECKFLOATPIN` 的 +1 新增均视为阻断性 ERROR 立即展开排查**；凡跨页修改，**所有被触碰的图页必须逐页导出 PNG 目检**。
- **功率地与信号地显式分网（严禁“留到 PCB 再分”）**：凡含开关电源（Buck/Boost）或电机/MOSFET 功率级的电路板，原理图必须将 `PGND`（电源输入、TVS、母线电容、DC-DC、H桥去耦、采样电阻功率下端）与 `GND`（MCU、USB、驱动芯片逻辑/模拟地、传感器/限位）明确分为两个独立网络，并通过**唯一 1 颗 `0Ω` 电阻或 Net-Tie 短接符**在原理图中显式单点星形汇流；网表审计确认两地未在其他节点意外直连。
- **未用引脚强制 NC**：芯片、接插件及模块上所有明确未使用的引脚，若 Datasheet 未要求接固定电平，**必须显式添加非连接标识（`NoConnect / NC`）**，禁止留空悬置。
- **开关管与信号-地隔离网表复核**：导出 Protel2 网表后，逐一核对每颗 MOSFET/三极管的 `D/S/G`（`C/E/B`）是否位于独立网络（严禁跨引脚短接），并核查 `GND` 与各电源轨引脚清单中无任何信号引脚被误短接、无单引脚悬空网络。
- **网络命名一致性**：同一信号全图名称 100% 拼写一致（大小写统一，禁止混用 `UART_TX` 与 `TXD` 导致断网），且每个网络标号锚点必须严格落在导线线段上。
- **交付文件实测核验**：导出 PDF、BOM（CSV/XLSX）、网表后必须检查磁盘文件大小与器件行数，确认 100% 非空且与原理图器件总数一致。
- **被动元件选型细节**：除阻值/容值/功率/耐压外，须关注电容介质与温度特性（如 X7R/C0G 与直流偏置降容）及电感饱和电流（$I_{sat}$），关键器件保留选型依据。
- **ERC 反掩盖与版本备份**：禁止通过放宽 ERC 规则或随意添加无意义电源标记来掩盖真实错误；每次大幅修改前须保留可恢复的工程备份，并记录修改对象、内容与原因。

---

## 5. Power Tree & Design-Intent Netlist Templates (电源树与设计意图网表模板)

在 **Phase 0（动笔绘图前）** 除前置核对表外，应同步建立以下两张基准表，供 **Phase 5** 导出实际网表时逐项比对：

### 5.1 电源树（Power Tree）
> 不得仅依据稳压芯片标称最大输出电流判断其能否使用，必须核算压差（LDO）、效率、功耗与热裕量。

| 电源网络 | 输入范围 | 输出电压 | 最大负载电流 | 稳压器型号 | 压差 / 效率 / 功耗与散热评估 | 去耦与防反灌措施 |
| --- | --- | --- | --- | --- | --- | --- |
| `+5V` | `9–12V` | `5.0V` | `1.0A` | `XL1509-5.0E1` | 估算效率 ~82%，功耗 ~1.1W，SOP-8 铺铜散热 | 68µH ($I_{sat} \ge 3\text{A}$) + SS34 + 220µF/16V |

### 5.2 设计意图网表（Expected Connectivity Table）
> 绘图完成后导出实际网表，**按真实 Pin Number**（而非仅凭引脚名）与本表逐网比对，识别缺失连接、意外多连、错脚、电源混接与隐性短接。

| 网络名 | 所属电源域 | 预期连接节点（`位号-PinNumber`） | 预期引脚数 | 允许其他连接 | 实测网表比对结果 |
| --- | --- | --- | --- | --- | --- |
| `SPI_SCK` | `+5V_MCU/+5V` | `U2-11`, `U4-33` | 2 | 否 | `[PASS / FAIL]` |

---

## 6. S0–S3 Issue Severity & Release Gate (问题分级与交付门禁)

独立工程审核阶段发现的所有问题必须按以下四级分类处理：

| 等级 | 定义与典型案例 | 强制处理与放行策略 |
| --- | --- | --- |
| **S0（致命）** | 电源短路、芯片引脚严重错误、供电超绝对额定值、功率器件错接、关键驱动无法工作 | **立即停止交付**，必须修复并重跑完整检查 |
| **S1（严重）** | 关键外围电路遗漏、关键通信/保护电路错误、关键引脚悬空、设计意图网表不匹配 | **禁止交付**，修复后重新完整核查（网表+DRC+截图） |
| **S2（一般）** | 参数余量偏紧、非关键接口缺少防护、调试接口不完整、选型存在优化空间 | 必须记录并完成**风险评估与明确披露**，说明对功能/可靠性的影响 |
| **S3（绘图优化）** | 布局偏挤、文字轻微重叠、导线过长、模块标识可更清晰 | 尽可能优化，但**不得引入新的电气连接风险** |

**交付放行条件**：同时满足 `0 未解决 S0`、`0 未解决 S1`、所有 `S2` 已披露并评估、设计意图网表与实际网表一致、ERC/DRC 已处理且无掩盖、工程文件可正常重新打开、图面清晰可读，方可标记为完成。

---

## 7. Standardized Final Delivery Report Structure (最终交付报告结构)

完成完整原理图设计与独立审核后，输出报告应覆盖以下 8 个部分（可根据项目繁简合并，但不可遗漏关键风险与未验证项）：

1. **设计概述**：功能目标、核心器件、总体架构与图纸分页说明。
2. **器件核验记录**：关键器件完整型号（含后缀）、封装、资料来源级别（P0–P5）及引脚/封装映射核验状态。
3. **电源审查**：电源树、电流预算、稳压器选型、压差/效率/功耗及防反灌检查结果。
4. **电气连接审查**：关键网络、引脚连接及「设计意图网表 vs 实际导出网表」比对结果。
5. **ERC / DRC 检查报告**：错误/警告总数、逐项定位与修复记录、合理例外说明（无规则掩盖）。
6. **工程合理性审查**：外围电路、保护措施、功率/采样/热设计及 S0–S3 问题清单与处置结果。
7. **文件交付清单**：可编辑工程文件、原理图 PDF、BOM、实际网表、审查报告及备份/版本变更记录。
8. **未验证事项（Unverified Items）**：明确列出仍需人工复核、仿真、打样实测或 PCB 阶段验证的事项。

> **底线原则**：宁可明确报告无法确认，也不允许编造一个看似正确的设计结论。
