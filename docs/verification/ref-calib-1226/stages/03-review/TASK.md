# Stage 03：独立审查与盲读任务书

- critic-a（视觉独立盲读）：只看中立源拓扑、样式规格与匿名 A/B 图，先盲写逐图/逐岛判读并算 SHA-256 写盲读凭据，再解封映射写核验。凭据落盘前绝不读 metrics/sealed_blind_mapping.json。
- critic-b（机器读数证伪核验）：直接对照源 circuit.json、原始 .esch2 / LayoutPlan / 日志与 scripts/ 复算，主动推翻 claims_for_falsification.json 中的声明。

输出只写 stages/03-review/critic-a/ 与 critic-b/ 各自目录，不改 REPORT.md/metrics/src，不碰 git/宿主/lceda-pro/lib pull。acceptance.json 由 critic 写自己目录，主代理复验后写 ACCEPTANCE.md。
