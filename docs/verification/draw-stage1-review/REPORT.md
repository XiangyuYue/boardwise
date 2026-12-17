# Test V4 第一轮反激功率级复核

**待验证。** 同一份 19 件、16 网的现场电路在 1170 × 825 页框内得到一张离线候选。功率链和分压取样节点已能顺线读，独立审图仍需要靠电源旗和 COMP 标签追踪两段反馈。现场 P11 保留原状。此批到功率级为止，市电入口另验。

| 检查 | 结果 |
|---|---|
| 正常编译与规划 | `draw compile` exit 0，1 个候选、5 岛局部检查均通过；`draw plan` exit 0，19 件、38 段线、10 面旗。主审独立重编的文件 SHA-256 为 `4fae3e13001593b1e772eefc4013baaea42377f3022959d4d31d629573e5f8aa`，与盲读所用候选逐字节相同。 |
| 声明脚 | 44/44 的接线、分区与已声明网名相符；T1.2 和 T1.5 是符号另有、源网未声明的两脚。源图无 PWM 控制器。 |
| 同一物理导体 | Q1.2→T1.3、T1.4→D3.2、D3.1→C11.1 和 C13.1、C11.2→T1.6、Q1.3→R5.1、分压中点→U4.1、R9.2→U5.1、U4.2→U5.2 均为实线。同一组 11 项观察中，C11.1→R7.1 和 U5.4→C10.1 仍需看网名。以只含同名连接的对照替换 SW 或 SEC_SW，相应实线消失，电气核对仍为 44/44。 |
| 几何 | 反馈岛的 U4.1 沿 20 单位支线到分压中点，U4.2 属于独立的 LED_K 导体。整页 1 处交叉、10 个折点，最小文字间距为 0。P44 四项均为 unverified。P1 有 19 件、38 段、8 标签、10 旗；P2 四轨旗数 2/4/2/2、5 个标签网；P3 路长 1856、直接距离合计 1812、最大额外绕行 44；P4 器件原点跨度 895 × 390。 |

## 两次独立盲读

旧图只遮了标题栏。审图者通过 4N60、变压器、肖特基整流管、TL431 与光耦识别出反激，同时指出 SW 和 SEC_SW 两处必须跳读。现场位号有过重排，源 D3/U4/U5 在原图是 D2/U1/U2。

新图按真实候选几何画出，隐藏页名、岛名和说明。另一位盲读者从 Q1 的 2 脚追到 T1 的 3 脚，又从 T1 的 4 脚追到 D3 的 2 脚，能顺读副边滤波及 TL431 至光耦的支路。其第一反应是上下排列的功率器件和右侧的调压器件，结合文字才推断反激。输出到取样、光耦到补偿各需跳读，关键符号缺内部图形，独立结论为未通过交付视觉。主审目检亦见次级回流绕过 D3 右侧，功率级与右侧取样组相隔较远。两份渲染媒介不同，不能据此比较完整原生视觉。

针对输出到取样的单项对照，合并功率与调压岛能产生 C11.1 到 R7.1 的实线且仍为 44/44，但整页有 4/53 交叉（本例允许 2），另有导线穿体，候选被拒。下一步先在原框内解决这条取样线的摆位与隔离带两侧的阅读顺序，再验证宿主符号与文字。

## 原生证据与工具回执

Boardwise bridge 实际连到目标项目，`doc.list` 核对过 Schematic2/P11 的 UUID 为 `9b9977fd64c61434`。P11 是旧布局，所用姿态与新布局只有 4 件相同。现有已核的图元能覆盖新候选 7/19，T1 所需 90°、D3 所需 270° 等仍缺。没有把旧页截图当作新图。没有切页、apply 或改工程。本轮启动的 daemon 已停止并复核端口释放。

用户遇到无法摆放的附件时，现在可以得到正式拒绝。真实 U4.1 指定右侧的输入返回 exit 5，JSON 指出分压链名、U4.1、所要求的一侧与可调整的条件。[失败回执](../draw-stage1-refusal/REPORT.md)

## 复算

```powershell
boardwise draw compile --circuit .tmp_smartlock/flyback_p11.circuit.json --presentation evidence/draw-stage1-spec/attached.presentation.json --profiles .tmp_smartlock/profiles_merged.json --page-box 0,0,1170,825 --out .tmp_stage1_primary/verify-compile --json .tmp_stage1_primary/verify-compile.json
boardwise draw plan --circuit .tmp_smartlock/flyback_p11.circuit.json --presentation evidence/draw-stage1-spec/attached.presentation.json --profiles .tmp_smartlock/profiles_merged.json --page-box 0,0,1170,825 --keep-names -o .tmp_stage1_primary/verify-plan.json
python -m pytest -q -p no:cacheprovider --basetemp=.tmp_pt_stage1_primary_final tests/test_draw_attachment_foreign_pin.py tests/test_draw_island_attachment_refusal.py tests/test_700h_chain_attachments.py tests/test_700q_main_path_anchor.py tests/test_owner_rules.py tests/test_layer_rules.py
```

使用本树源码与项目依赖，主审第三条命令为 69 passed，另有 4 项文档约束通过。独立源码变异各自触发 3 / 2 / 1 / 1 个预期失败，逐次复制还原后核对 SHA-256。四位子代理分别完成规格与局部回验、原生图元与拒绝回执、旧图盲读与侧接修复、新图独立盲读；主审复编、复测、目检及工件核查。新图盲读者未参与任何实现。自动编译、离线计划及与源网表核对的导体记录均随本目录保留。[侧接复现](../draw-stage1-tap/RESULT.md) · [逐件图元核查](../draw-stage1-art/live/comparison.json) · [实线与标签对照](conductors.json)
