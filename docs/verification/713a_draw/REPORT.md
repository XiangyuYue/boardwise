# 713A　跨题型泛化基线与并联支路侦察

## 结论

本批建立了四类电路的两层泛化对照，没有修改生产代码。只替换位号和网名时，LDO、MCU、共地光耦、反激均首编成功。新增一条真实并联两端支路时，LDO 和光耦通过编译、生产可读性检查及逐脚回验，MCU 和反激仍失败。这四题及扰动不构成任意电路泛化证明，也没有通过视觉或真机验收。

## 逆向资料的用途与边界

资料来自 `<local>/dsh\easyedatool-re-bundle\docs`。其 README 明确目标为闭源 easyedatool 0.3.1，采用行为差分量测，没有提取、反编译或复制原生实现。本批只提炼行为规律，没有运行参考 exe 或脚本，没有复制第二套引擎。包内第三方 skill 的 MIT 文件不能当成闭源程序本身的授权。

独立只读代理 `general-re` 阅读了指定的八份算法文档，原文要点保存在 `reverse-findings.md`。可用的是能够构造反例的关系，不是固定常数或模板：

1. 核心和附件应由显式符号角色与共网关系决定。共享脚是哪一脚要按实际连接识别，不能硬编码 pin1。
2. 同一核心脚的多附件需要有确定且可复算的排列关系，不能把搜索结果误当成碰撞优化。
3. 多岛页面打包应记录声明顺序、页框和换行边界，不能用单页样本外推容量。

参考资料本身记录没有通用寻路器，多引脚场景会退到短线加标签。它还有未闭环项和文档相互矛盾处，不能作为质量金标准。

## 输入冻结与匿名化

`before.json` 冻结四题的 circuit、presentation、profiles，当前 drawcompiler、islandlayout、ldo grammar，以及四份逆向文档的 SHA-256。`probe.py` 保持电路拓扑与声明语义，仅把位号替换为 X1…、网名替换为 N1…，同步改写 circuit 和 presentation。每题串行调用当前源码的 `draw compile`，页框均为 1170 × 825。

| 电路 | 原输入 | 匿名化 |
|---|---|---|
| LDO | exit 0，1 候选 | exit 0，1 候选 |
| MCU | exit 0，1 候选 | exit 0，1 候选 |
| 共地光耦 | exit 0，1 候选 | exit 0，1 候选 |
| 反激 | exit 0，1 候选 | exit 0，1 候选 |

原始命令和输出路径在 `probe.json`，日志在 `probe.log`。这组结果只否决“必须依靠原位号或原网名才能出图”，不证明相对几何、文字或视觉效果不变。

## 并联支路扰动

`parallel_probe.py` 分别以 LDO 的 C2、MCU/光耦的 C1、反激的 C11 为模板，新增 C_GEN，保持相同 symbolRef，值改为 `1nF diagnostic`，把两脚加入源件所在的两个网，并同步所属 module 和 child island。它只使用现有编译器和 `readability`，没有替代摆位器。

| 电路 | 结果 | 既有件变化与未决项 |
|---|---|---|
| LDO | exit 0，逐脚分组通过，hard/grammar 为空 | R1 原点变化，视觉未验 |
| MCU | exit 5 | C1.2 的 100nF 值行覆盖脚尖，地旗引线无空间，8 个变体全拒 |
| 共地光耦 | exit 0，逐脚分组通过，hard/grammar 为空 | R3 原点变化，视觉未验 |
| 反激 | exit 5 | SEC_12V 出现 netlist-partition-mismatch，5 个交叉，另批处理 |

成功的两题逐一比较 C_GEN 与源件两个脚的分组，并检查每个声明网的所有成员仍在同一逻辑组。上述读数见 `parallel-v3.json` 和 `parallel-v3.log`。既有件移动只记录，不记为局部修改通过。

## 探针失败与修正

- 第一次并联探针只更新 module，CLI 按 islands 合同拒绝 C_GEN 未归 child island，没有生成 compile.json。这是探针输入缺项，原始错误保留在 `.tmp_713a_draw/parallel-runs/ldo/run.log`。
- 第二次补齐 island 后，候选编译与逐脚断言已执行，汇总阶段误把 `LayoutPlan.parts` 当字典，测量脚本自身报错。没有删除或覆盖该轮输出。
- 第三次改用实际的 `part_id/x/y` 接口，并将每轮输入、输出和日志分开，得到上表结果。三轮脚本演变保留在同一个 `parallel_probe.py` 的当前版本和分立输出目录中，旧日志未改。

## 测试与下一步

开发基线 `focused-0405ea3fa2` 为 **146 passed in 126.23s**，L1 总计 127.12s，目标为 068M、068I、068N、068E、068P 与 doc-claims 六个文件。未跑全量，没有真机、画布或发布行为。

下一批 713B 只处理 MCU 并联支路后的通用文字与地旗空间问题。先用不依赖外部样本的合成电路复现，复现不了就不改生产。反激分区失败、视觉、原生符号及真机均不并入该批。任务书为 `tasks/713b_parallel_branch_generalization.md`。
