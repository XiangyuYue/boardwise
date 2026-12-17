# 710E — demo01 既有图纸只读视觉重放

## 目标与边界

用 Boardwise 现有 parser 的原始几何、图元、PIN、导线、旗标和文字，在
`evidence/710e/` 重放 `demo01_P1.esch2`，并与参考 `demo01_sch.png` 做独立视觉
对照。现有 replay 的 ActionPlan 与 svgpreview 的 LayoutPlan 没有合法转换，
本批不补生产适配，也不新增自动布局器。

## 硬合同

- 仅消费 parser 输出；禁止重新摆件、寻路、避让、手调偏移、补画缺失符号或从
  参考 PNG 反推图元/坐标/文字。
- 固定 2 px/unit、10 unit 边距、1170×825 页、2380×1690 PNG；候选先于参考对照
  生成。参考 PNG 只在最后生成 comparison 时使用。
- PageLayout/SymbolGraphic/pin_texts/placed ATTR 都是 canvas Y；原始页 RECT/TEXT
  body 是 file Y，必须分别核实，不得统一多翻一次。
- 检查 symbol_uuid、可见文字去重、18/18 脚位和 710D 拓扑。缺图元、错脚、错 Y
  三组自检负控必须检出。
- placed ATTR 仅在 `valueVisible=true` 时绘制，null/false 均不画；6 个器件值
  允许从既有 `build_schematic_model` 的 DEVICE `device_name` 取得，但只能按
  COMPONENT pose 唯一匹配填到原 Name 锚，不得硬编码或改变位置。
- 字体按 point→pixel 4/3 转换，不随几何 SCALE=2 放大；不得为像参考图手调字号
  或坐标。最终可见文字目标为 24 行，5 个 null Global Net Name 不画。
- 标题栏 TABLE 未复现的细节明确排除；影响电路识读的缺失不能豁免。

## 独立验收

主代理复跑后，独立审阅者先看候选，记录器件、连接和歧义，再看参考对照。
只评价本页的可见几何、连接表现和可读性；不以视觉连通替代 710D 逐脚核验，
不称生产 preview、自动布局或宿主原生渲染通过。

## 主审结果

**qualified 通过**：18 项机器 checks、18/18 脚位、32/32 图元、710D 拓扑及三组
负控全过；独立视觉经结点与 C1/J1 局部复核后，功能/连接/极性未决项为 0。
证据见 `evidence/710e/MAIN-ACCEPTANCE.md`。仅保留不声称宿主原生渲染。
