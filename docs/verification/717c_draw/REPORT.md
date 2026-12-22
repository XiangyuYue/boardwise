# 717C — MCU 电源旗引线与器件本体的可视间隙修复

## 结论

**R2/C5 可视贴线这一局部缺口修复并通过独立视觉；MCU 整页仍未验收。** 普通旗标阶梯新增外来本体间距偏好和保 S-22 的横向偏置，生产候选、逐脚、NC、saved finding 与 hard 均保持。NC 标记、BOOT0_N/公共地长回线和原生编辑器不在本批完成。

## 根因与生产改动

- 717B 的 C5.1 VCC 直引线为 x=125、y=585→645，距 R2 本体右缘仅 0.5。既有 `_flag_anchor`/`_span_free` 只测穿越，不测旁侧间距。
- `drawcompiler.py` 新增 `LEAD_BODY_CLEARANCE=2.0`、`_foreign_part_bodies`、`_lead_body_too_close`，复用 `readability._polyline_box_gap`；贴体 rung 作为 fallback，有干净选位时优先避开，不制造新硬拒。
- `_lateral_flag_lead` 复用既有网格、span/vertex/fits/crossing/sibling/body 尺。主审第一次 diff 发现直接横移违反 S-22，返工后由 `_lateral_flag_path` 生成四点三段：先沿原轴直出一个 grid，再横移，再垂直到 anchor。
- 阈值是阶梯偏好；其他密排页若无更干净选位会保留旧 fallback，不能外推为所有页面贴线均已消除。

最终生产 SHA-256：`87CEFEB8DF891257CE8379C8F957E7A0DD4E5076CDBDADD8C492837083199A2A`。

## 主代理独立重编与逐脚

从原 circuit/presentation/profiles 重编，而非消费代理保存的布局：

- `ok=True`、1 候选，geometry `c9881569243896814814a2f32560241da53445396d61794cd3b6638964960045`。
- C5.1 VCC 路径为 **(125,585)→(125,590)→(145,590)→(145,645)**。首段 5 单位，与自身竖直轴线共线；三段到 R2 本体最小距离分别为约 4.528、4.528、20.5，均 ≥2。
- saved finding、checker hard/grammar 为空；28 已接脚、52 NC，隐式 U1.63/U1.64 和全部导体组保持。
- `main-replay.log` 保留了自设 5 单位门槛的首次失败；该门槛不是生产合同，第二次按命名常量 `LEAD_BODY_CLEARANCE=2` 复验通过，最终可读性另由视觉判断。

## 独立视觉

新代理 `mcu-clearance-blind` 对比 717B/717C，原文在 `blind_reply.txt`：

- 旧图 fail，新图本项 **pass**。R2.1 只接顶部 U 形长回线，R2.2 独立下公共回线；C5.1 先竖直上行再折向右，R2 可读为下拉，不再是 VCC 串联支路。
- R1/C6 复位支路和 C1–C5 公共回线保持；未见穿 R2/C5 本体。
- 盲读提到 VCC 折线与 R2.2 回线“无结点交叉”。坐标校正：VCC 横段 x=125→145，R2.2 GND 竖线 x=120，二者不相交；这是近邻观察，不另报穿线缺陷。
- 标号区像素级压字由主审复看离线 4× 图未见重叠，hard/grammar 也为空；原生宿主文字仍未验。长回线、整页 NC 和局部外连接不构成整页通过。

## 实测与变异

- 旗标/S-22 邻域：`focused-f51eade598`，**14 passed in 3.77s**；变异恢复后 `focused-6a7e951c19`，**14 passed in 5.16s**。最终注释订正后因果文件 `focused-b27bbc5b4d` 为 **3 passed in 5.02s**。
- 隔离光耦 `focused-abee754770`：**39 passed in 30.76s**；LDO 角色 `focused-47c67359a4`：**8 passed in 21.78s**；固定 LDO `focused-041b0bce79`：**12 passed in 6.69s**；光耦内联 `focused-9c79e92d68`：**17 passed in 1.93s**。合计 90 项关联 focused，不是全量。
- 主代理变异 A：`LEAD_BODY_CLEARANCE 2.0→0.0`，`focused-f39f869295` **2 failed, 1 passed**，复现旧直引线 gap 0.5。
- 主代理变异 C：`bend_y = point[1] + direction * grid → point[1]`，`focused-029d52a882` **2 failed, 1 passed**，通用 S-22 首段断言与 MCU 编译均红。
- 两次均从 `.tmp_717c_draw/drawcompiler.main-fixed` 用 Copy-Item 恢复并核对 SHA；最终注释订正后重新保护为上述最终 SHA。

## 下一步与边界

下一批评估 NC 显式标记，BOOT0_N 长网表达另留；不得把本批局部 pass 写成 717A 整页 pass。未跑全量、真机、bridge、daemon、提交或发布。实现代理一名、独立视觉代理一名，主代理完成 diff 审查、S-22 返工要求、独立重编、变异和文档同步。声明钉 `focused-b449770210` 为 **105 passed in 4.61s**。
