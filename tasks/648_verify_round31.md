# 648 复验：2026-11-29 这一轮修复（wave 31）

## ① 前因后果

用户 2026-11-29 11:50 说「修了一轮了，你去看看」。修复线在 `7183955`（11-28 19:19）之后连落 9 笔修复，覆盖 646 对账里「仍开 95 条」中的约 20 条。挖洞线的活是**只判不修**：确认这 9 笔是否真的把对应的洞修掉、有没有把别处弄坏、还剩什么。

## ② 当前树状态

- HEAD = `bd5df14`（2026-11-29 11:01）。`git log 7183955..HEAD` = 19 笔，其中**修复笔 9 支**（另 10 笔是 621 Rust/auto 迁移、0.6.4 发版、docs、test 性能；不在本批射程）。
- **工作树 `src/`+`tests/` 全干净**（0 个 `M`/`??`）——这是这几周第一次干净树，读数是 HEAD 真读数。
- 9 支修复笔与声称的洞：

| 提交 | 主题 | 声称修掉 |
|---|---|---|
| `c3af99e` | pagecompiler 派生标题栏 + 巨整数具名拒 | 633A-01/632A-01、631B-01/07 |
| `1416c59` | island entry 派生标题栏 | 633A-02/632A-03 |
| `d3b009b` | pageframe 裁块到纸 + 统一最小页 | 634A-02、633A-05、642A-01 |
| `2f46683` | spec 省略 role 不写回 + sidePreferences 词表 | 645-A-02、633B-01/06 |
| `7b7e043` | visibility 藏掉一个位号的所有值行 | 638A-01/02 |
| `0ea86d2` | flags 不可达座位不共享旗 | 638A-03/08 |
| `e8a6353` | packing 拒绝反向 keep-out | 636A-01/02 |
| `cd13d68` | drawcompiler 读页自身属性 | 661 |
| `bd5df14` | cli 落地比较标题栏 + 读页属性 | 635A-01、632A-02、634A-01/05/07、661、662 |

## ③ 文件域与禁触

- 可读：`src/boardwise/{core/pageframe.py,core/presentationspec.py,engines/pagecompiler.py,engines/islandlayout.py,engines/drawcompiler.py,engines/pagepacking.py,engines/partvisibility.py,engines/flaggroups.py,cli.py}`、`tests/` 相关文件、`outputs/hole646/**`、各批 `outputs/hole63x/TRIAGE.md`。
- 可写：`outputs/hole648/`、`.tmp_hole648/`。
- **禁触**：任何 `src/`/`tests/` 写、源码变异、git 写、删除命令、真机/bridge、其他 `outputs/`。

## ④ 交付物与验收

`outputs/hole648/REPORT.md`：一条一行的表（洞号 | 判定 `FIXED/STILL/CHANGED/GONE` | 可复跑命令 | 实测读数 | 备注），覆盖上表**全部**洞 + 646 对账里同批仍未修的（636A-03/04、636B-01…03、637A/B、638A-04…07、639、640、642A-02、643、645-A-01、631A 八条、630A-02…07、628A-02/03、629A-04、626A-01/03、623A-07/08、624B-03/04、625B-06、633B-05、635A-01 残余）。

**硬要求**：每条 `FIXED` 必须有**读数**（探针输出/测试名+passed/代码行），不许只写「提交说了」；至少亲验 15 条。另附一节「这一轮有没有把别处弄坏」：跑受影响测试（至少 `test_631b_*`、`test_633b_*`、`test_634a_*`、`test_636*`、`test_638*`、`test_053a_specs`、`test_548j*`、`test_530g*`），报 passed/failed。

## ⑤ 纪律

- `src/`、`tests/` 零写；零源码变异；零 git 写；零删除；零真机。
- pytest 聚焦、`--basetemp=.tmp_pt_648`、禁 `-n auto`、禁全量、单次 ≤3 文件。
- 旧版用 `git show 7183955:<路径>` 导出 + `importlib` 加载（前缀 `boardwise.<pkg>`）。
- 上限 40 步 / 30 分钟。

## ⑥ 交卷

最终答复 ≤2000 字：① 一句话（FIXED/STILL 各多少）；② STILL 清单（洞号|一句现状|影响）；③ 回归（跑了哪些、红了几条、归属）；④ 未验与原因；⑤ 这一轮里**声称修了但实际没修/只修一半**的名单（最重要）。
