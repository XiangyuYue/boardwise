# 700AH 主代理验收：U5 平移通过，整页基线仍拒绝

日期：2026-12-04。

## 结论

- **U5 平移本身通过**：按用户建议，U5 从 `(605,275)` 移到 `(655,290)`（dx=50,dy=15），LED_A 直接水平拉到原标签 `(580,300)`；LED_K、PGND、COMP 也都是 30 units 水平直桩。独立视觉确认 U5 无叠印、无折线、无删字。
- **整页机器 proof 通过**：`review.ok=True`、after-proof 全文重算一致、32 required + 2 NC、identity/hard/softFloor/collinear 全空，before 的两条 U5 文字冲突在 after 归零。
- **整页视觉仍拒绝**：独立验收指出 SEC_GND 旗文字越过右页边界，以及 R9.1/R7.1 脚号零间隙读成“11”。这些是 before 基线问题，不是 700AH 回归，不得把 U5 的成功写成整页通过。

native art、live/apply/readback、发布均未验收；没有连接 EDA、没有 apply/save、没有 git 写或删除。

## 1. 距离与校准依据

`evidence/700ah/calibrated.profiles.json` 在 700AG 校准基础上增加 U5 native pinNumber：offset `(15,-0.50463)`，四个脚都有 number 测量，name 无捕获则不伪造。profiles SHA `4E7A66E9A4088387558028E4C9B448E1B3CE633967C245A0F7B83EC6BBBDB41B`。

选择 50/15 而不是 35/15，是按 measured pinNumber 与 carrier 名字行的真实宽度核算：最终 LED_A/LED_K 名字行止于 x=617.646，pinNumber 从 x=621.026 开始，净距约 3.38 units；U5 ref/value、label 静态盒与本体也均不重叠。没有搜索另一组距离凑图。

## 2. 生产链与四根直桩

before 是 700AG 的 afterLayout，保留已通过的 U4 反馈岛。只使用现有 v1 `plan_attachments` / `plan_wires` / `check_target_free` / `move_block_plan` / `build_after_proof` / `verify_after_proof`，没有生产代码修改。

- w4 LED_K：`(610,280)→(580,280)`，l2 move-with-group；
- w5 LED_A：`(610,300)→(580,300)`，l3 keep，`wireRoutes: straight`；
- w1 PGND：`(700,280)→(730,280)`，f0 move-with-group；
- w9 COMP：`(700,300)→(730,300)`，l5 move-with-group。

U5=(655,290) rot0；pin 1/2/3/4 分别为 `(610,300)/(610,280)/(700,280)/(700,300)`。l3 的 bent before carrier 不允许 move-with-group，所以 keep 后重画直连；其它三个是合法的一脚一直 stub 一末端附件平移。

主代理独立复跑 `.venv/Scripts/python.exe .tmp_700ah/run.py`：日志尾 `green: True status: after-built`，`review.ok: True`、`verify_after_proof: PASSED`。文本 18→18、labels 12→12、lostTexts/lostLabels/regressed 全空；U4=(1075,295)、l10=(990,305)、FB_SENSE J1=(985,335)、SEC_GND 各段与三旗逐点相同。

证据哈希：

- plan `AC387174BF4EE8D35E9297E0C638BCBE500AF402081F749DF2BD3FC9DE464CD9`
- after-proof `4F41F1F2D247EEC56CD2076CD4E5D142C0FA8E290B93FBC6B44D587F3184CF25`
- result `81283D9CEC8C721259E3DF88293268DE5A407ADF5BEDC4CFBE2223A3CF0628E7`

## 3. 负控与文档

七项生产负控均拒绝：bent stub move-with-group、缺 l3 decision、keep 又给 target、漏 l2 op、keep 行却写移动后坐标、afterLayout 篡改、plan 字节篡改。文档与证据声明钉：`67 passed`。

## 4. 独立视觉结论与剩余基线

独立报告：`evidence/700ah/independent-visual/VERDICT.md`，SHA `820B205B3B64A013AA0EB713EE71A9A8B988D6EF0841CB3FE256E99D78ED0AFA`，结论为 **“U5 通过但整页拒绝”**：

1. SEC_GND 旗文字盒横坐标约 1141–1175，右页边界 1170，越界约 5 units；这是 before 已有问题，不属于 U5；
2. R9.1 与 R7.1 脚号 x=924–929 与 929–934，零间隙，读成“11”；属于反馈岛基线，不是 U4 这次调整引入。

仅披露的其它 before 项：SS310 值基线 y=190、R7 位号/值贴 body 边框、Q1.3/R5.1 脚号近似重叠、label bbox 与 SVG 实画惯例差异、红页面上的弱负控。它们不得被本批隐藏，也未被 700AH 擅自修改。

主代理已亲看 U5 放大与整页：LED_A/LED_K/COMP/PGND 都是直接水平出线，U5 位号/值与四个网名清楚，SEC_GND 原位置未动。

## 5. 边界与下一步

本批只完成用户点名的 U5 平移，不自动扩到 SEC_GND 或 R9/R7 的基线清理。后续若继续，必须另起小批明确该岛/文字范围并重跑整页三关；不得借 U5 的 proof 宣称整页视觉或发布通过。

本批使用两个子代理：一个执行离线平移链，一个独立视觉；主代理完成距离核算、独立复跑、亲看渲染和证据归档。未跑全量四线（不是发布验收），未连接 daemon/EDA，未 apply/save，未 git 写、删除、移动或发布。
