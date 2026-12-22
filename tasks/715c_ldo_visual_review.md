# 715C　真实 LDO3 离线视觉与保存证据复核

## ① 前因后果

715A 的真实 LDO3 已通过生产 compile 和逐脚回验，但保存的 `LayoutEvidence.grammarFindings` 仍有 VCC_5V、VCC_3V3 缺电源旗两条，且文本最小边距为 0。此前 `readability.check` 返回空列表，不能代替保存证据或视觉判断。本批复核离线图面与证据一致性，不预设通过，不改生产掩盖。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。输入 `evidence/715a_draw/real-after.layout.json` SHA `099567ce41e196e6dbb085ac0f1b20b0b277d2b36cef6e3a9ffe488ff15b32f8`，geometry `e455773447f7971071b5cece4799c49d9d342afa947a51906215d579d1b6fee1`。原 profile 与真实符号只读。DSH 工具清单没有 `boardwise_draw_workflow`，按文件与生产 Python 路径执行，不猜工具名。

## ③ 文件域与禁触清单

只允许新建 `tasks/715c_ldo_visual_review.md`，写 `evidence/715c_draw/` 与 `.tmp_715c_draw/`。不改生产、既有测试、fixtures、715A/B 原始日志或真实输入。文档与声明钉由主代理按结果同步。禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 用生产 `LayoutPlan.load`、`svgpreview` 和 Qt 渲染整页 PNG，记录实际 SHA、尺寸和非空像素。
- 独立打印 P44 P1–P4、逐脚/导体、保存的 grammarFindings 与 readability.check 返回，不能相互替代。
- 独立读图者只拿匿名图和校验图，回答功能、输入输出方向、支路一致性、绕线/穿体/交叉、文字与 S-22、旗标去向。必须有能证伪的检查，不接受只看 ok。
- 主代理亲自读图并复核保存证据；任一闸未通过只能记未验收，不端图、不宣称交付。

## ⑤ 纪律与红线

不删字、不改线、不调阈值、不隐藏电源旗缺失，不用诊断预览冒充原生编辑器导出。保留原图与失败原因，子代理不得给自己的实现签字。

## ⑥ 预算与交卷格式

主代理与一名盲读者合计最多 30 步或 20 分钟。报告包含实际命令、图片/证据路径、P44 数值、盲读原文、主审结论、未覆盖项与文档同步。

## 结果（2026-12-16）

**离线视觉 fail，未验收，生产未改。** 两条电源轨缺旗、网名和电压不可辨，输入来源与外部输出去向不清；独立读者另将 GND/IN 脚号读反。`readability.check` 的空 grammar 列表与保存的两条 finding 已分开披露。P44、盲读原文和主审见 `evidence/715c_draw/REPORT.md`。不端图、不写真机、不跑全量。
