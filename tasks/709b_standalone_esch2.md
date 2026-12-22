# 709B — 独立 `.esch2` 原始页的公共只读入口

## ① 前因后果

用户要求 Boardwise 至少达到其提供的 `easyedatool-re-bundle` 参考水平。709A
对同一原始页做了双解析器对账：12/12 器件、18/18 引脚坐标一致，18/18 落在
导线端点；C1 从 180° 改成 0° 后恰好两脚报错。与此同时，公共
`load_epru_text` 对该独立 `.esch2` 抛出“not an EasyEDA .epro2 archive”，而
参考实验台能够直接读取。原始拒因与最终对账见 `evidence/709a/PARITY.md`。

本批只关闭这个公共只读入口缺口，不夹带布局、写回、90/270/mirror 或视觉工作。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`。
- 主仓是混合未提交工作树。`src/boardwise/parsers/epru_stream.py` 在派单前无
  未提交改动；708A–D 与审查线其他改动均保留，不许恢复或整理。
- 709A 只新增 `evidence/709a/probe_demo01.py`、`demo01-comparison.json` 和本报告。
- 实施前把目标生产文件复制到 `.tmp_709b/backup/`，记录 SHA-256；变异恢复只能
  用该备份，禁止 git checkout/restore。

## ③ 文件域与禁触清单

允许：

- `src/boardwise/parsers/epru_stream.py`
- 新建 `tests/test_709b_standalone_esch2.py`
- 本任务书与 `evidence/709b/`、`.tmp_709b/`
- 完成后由主代理登记 `tasks/TASKMAP.md` 一行

禁止：

- `parsers/schematic.py`、`parsers/eprj3.py`、`core/symbolprofile.py` 及所有
  draw/review/bridge/connector/DSH/Rust 文件；
- `tests/fixtures/` 既有夹具、`tests/test_doc_claims.py`、owner 清单和其他线
  已修改测试；
- `docs/draw-agent-assets.md`、708A–D 生产文件与证据；
- 真实工程、编辑器、daemon、参考 exe。

这些文件含有其他线未提交改动或属于另一集成域，碰了会混淆归属、破坏混合树。

## ④ 交付物与验收

公开合同：保留唯一 `load_epru_text(path) -> (text, meta)`。在既有 eprj3 文件夹
和 ZIP 判断之后，只有原“非 ZIP”分支可以尝试独立 `.esch2` 普通文件；后缀不
区分大小写，且记录流必须实际含 `DOCHEAD.docType == "SCH_PAGE"`。返回的
`meta["format"] == "eprj3"`，因为现有 `_pin_key_for` 用它选择 PIN 自身 id；
不宣称独立页带有完整工程身份或项目元数据。

- 非目标文件、空文件、任意 JSON、缺 SCH_PAGE 的 `.esch2` 继续抛原有
  `EncryptedProjectError`，类型与旧消息不变。
- ZIP 即使后缀叫 `.esch2` 也仍走 ZIP 路径；加密/损坏 ZIP 不得回退为文本。
- 新测试必须构造 `PIN.id != zIndex`、ATTR 按 PIN id 关联的记录，经公共入口验证
  编号、名称和坐标，防止“读到了文件但引脚语义错误”。
- 至少两个实际消费者：符号详情读取和原理图模型读取；既有 `.epro2` 仍走
  zIndex，既有 eprj3 文件夹结果不变。
- 聚焦测试至少包括新测试、`test_038_eprj3.py`、`test_101_b2_parser_hardening.py`、
  `test_epro2_model.py`；按实际调用影响增加 708A/B 邻域。pytest 必须
  `--basetemp=.tmp_pt_709b`，不跑全量。
- 至少两项独立变异先红：删除/破坏 SCH_PAGE 识别、令独立页 format 不再选择
  pin_id；恢复后 SHA-256 与备份一致。主代理会独立复验，子代理自报不算验收。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| V3 `.epro2` | 既有 zIndex 与错误合同回归 | 不改变 V3 解析或支持已停止的 V3 宿主 |
| V4 eprj3 文件夹 | 既有测试回归 | 不改工程索引、多页或 PCB 读取 |
| 独立 eprj3 `.esch2` | 单页合成输入 + 709A 原始样本探针 | 不宣称完整工程、写回或所有页面布局 |
| `.eprj2` | 未覆盖 | 不借 eprj3 读数宣称兼容完成 |
| 在线/离线 | 仅离线 | 不连接或写真机 |
| 单/多板 | 仅单页记录流 | 多板、重复 PCB、防串板未覆盖 |
| 普通器件/CBB | 普通 SYMBOL/COMPONENT | CBB 未覆盖 |

## ⑤ 纪律与红线

零 git 写、零删除命令、零全量、零真机、零额外 agent。不得调宽断言、skip/xfail、
复制第二套解析器或把任意文本放行。不得恢复、移动或格式化他人文件。长命令带
超时，交卷前停掉自己起的进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回不超过 1500 字，列出：实际 diff 摘要、
命令→汇总行原文、两项变异读数、备份/恢复 SHA-256、未覆盖项。详细日志放
`.tmp_709b/` 或 `evidence/709b/`。主代理负责亲看 diff、独立测试和变异复验。
