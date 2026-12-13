# B07 — 大工程性能基线（测量工具与证据，不优化生产）

状态：**主代理复验通过**（三档全部实测完成，无 abort；B08 转 PCB 内部热点拆解）；证据
`evidence/large-project-b07/{BASELINE.md,baseline.json}`。

## ① 前因后果

外部 0.6.5 的「14 板 / 70 页 / 45 min」只是一个历史现象，**没有阶段构成**：无从知道那 45 分钟
花在解析、规则、PCB 还是渲染上。本仓随后有了三件基础：B03 的七阶段 `checkup --timings`、
B04 的 `progress.json` / `report.partial-*.json`、B02 的 `--board` 范围。缺的是**当前树自己的
规模基线**——没有它，B08 无法判断「单解析复用」值不值得做，任何提速主张都只能靠外部旧数字背书。

所以 B07 的产出是**尺子**，不是提速：一个确定性生成器 + 一套单进程测量壳，把当前树在
1 板/5 页、3 板×24 页、14 板×70 页三档上的真实读数冻结下来，之后谁改了什么都能同输入重测对比。

## ② 当前树状态

- HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树**混合未提交**（83 项，B01–B06 与
  他线改动在场，一律未碰）。
- 被测量的 CLI：`src/boardwise/cli.py` SHA-256 前缀 `30e59f16921c`（任务书 30E59F16…）。
- `psutil` 在本机 `.venv` 不可用，且**禁止安装依赖**；平台计量一律走 `ctypes`
  `GetProcessMemoryInfo` / `GetProcessTimes`。
- 本批新增仅四个文件（见 ③），生产代码 `src/` 零改动。

## ③ 文件域与禁触

新增（仅此四项）：

| 路径 | 作用 |
|---|---|
| `tools/perf_large_project.py` | 确定性生成器 + 三档测量壳（父+worker，单 child） |
| `tests/test_large_project_perf_generator.py` | 小档计数 + 同输入 SHA 复现（10 passed） |
| `tasks/large_project_b07_performance_baseline.md` | 本任务书 |
| `evidence/large-project-b07/{BASELINE.md,baseline.json}` | 读数与结论 |

运行产物（可弃、不入库）：生成容器 `.tmp_large_project/b07/inputs/`，日志与各档 report
`.tmp_large_project/b07/runs/<tier>/`，`BOARDWISE_HOME` 隔离在 `.tmp_large_project/b07/home/<tier>`。

未碰：`src/` 全部、其他 `tests/`、`contracts/`、`dsh-plugin/`、`connector/`、`tests/fixtures/`、
真实工程目录、B01–B06 文档。没有规则/verdict 改动，没有新生产字段。

## ④ 交付物与验收

验收锚（全部已实测，读数原文见 `BASELINE.md` §2）：

1. **生成器确定性**：固定 ZIP 时间戳（1980-01-01）、固定成员顺序、`ZIP_STORED`、
   `generatorVersion = b07-perfgen/1`；同输入两次写盘 SHA 相同，异规模 SHA 不同。
2. **计数正确**：1 板 3 页档 → boards 1 / pages 3 / pcbs 1；3 板 4 页档 → 3 / 12 / 3；
   `TIERS` 钉成 (1,5)、(3,24)、(14,5)，其中 3×24=72 页、14×5=70 页。
3. **三档实测完成**：`measured`，exit 全为 1（合成板的真实结论，不是运行失败），
   `completion.verdict = incomplete`，progress 三档 `outcome: completed` /
   `currentStage: write` / 六件产物齐全 / 无 partial。
4. **七阶段齐全**：model / architecture / rules / pcb / canvas 有读数，`drc` 为 `skipped`
   （离线无宿主 DRC，不是 0 ms 成功），`write` 为 `not-recorded`（B03 既定契约）。
5. **测试**：`pytest tests/test_large_project_perf_generator.py -q -n 6 --dist loadfile
   --basetemp=.tmp_pt_b07_perf` → **10 passed in 1.93s**；测试不读真实工程、不断言耗时。
6. **超时策略**：小档 120 s、大档 300 s；超时只 `kill` 本次 child，记 `aborted` + wall +
   最后 progress + 已有 partial，不估算完成时间。本批三档均未触发。
7. **计量自检（sanity）**：父进程读数与 worker 自测读数必须同量级且 > 0（比值 0.5–2.0×），
   逐档写入 `baseline.json` 的 `sanity`。本批三档 peak 比值均 1.000、CPU 比值 1.004–1.071、`ok: true`。
8. **计数口径**：同一函数对象的每个 `boardwise.*` 绑定都被重挂，`load_epro2_source=3`（每次载入
   归档 3 次）、`cli.page_attribution_from_archive=1`、`pcbreview._review_units=1` 均为实测；
   `_parse_archive=0` 与 `review_units=0` 分别是「checkup 不走该 helper」「公开包装器未被调用」，
   都不是「解析/PCB 未发生」。

## ⑤ 纪律红线（逐条遵守）

- 不改生产：`src/` 零 hunk；不加 flag、不改规则、不改 verdict、不减少审查来提速。
- 不读真实工程：输入全部由 `build_project()` 合成，测试亦只读自己生成的容器。
- 生成容器不入库：只落 `.tmp_large_project/b07/inputs`，`baseline.json` 记 SHA 与 census 以便重建。
- 不多进程并发：三档顺序执行，一次最多一个 child，无 fan-out、无线程池。
- 不隐藏超时/失败：`aborted` 与 `unavailableReason` 都是一等字段；**peak RSS unknown 绝不写 0**。
- 无 git 写、无删除命令；pytest 只用任务书指定命令与独立 basetemp。

## ⑥ 预算与交卷

读数为本机一次实测（每档一次，未重复取优），已按任务书要求带命令 → 原始汇总 → 差异/限制。
交卷前主代理指出口径问题，两处已修并**整批重跑**，`baseline.json` 里全部是最终脚本的新读数
（旧值不保留、不交付）：

- **父进程计量测错了进程**。本机 `.venv/Scripts/python.exe` 是启动器，真正干活的解释器是它的
  子进程，父进程原读数三档同为 4,132,864 B、CPU≈0，测的是 ~4 MB 的壳。现在父进程用 Toolhelp
  快照定位最深的那个后代（chain 长 2）再计量，并用 worker 自测交叉校验：三档 peak 比值 1.000、
  CPU 比值 1.004–1.071、`sanity.ok` 全 true。比值不合格时父进程数字会被撤回而非发布。
- **计数点原先挂错了模块**。`page_attribution_from_archive` 在 `boardwise.cli` 按值调用（原挂
  `engines.checkup` 恒 0），已改为 `cli.page_attribution_from_archive`→1；PCB 运行器实际走私有
  `pcbreview._review_units`（pcbreview.py:1743），已增补该测量点→1，公开 `review_units` 的 0
  不再被当作「PCB 未解析」。同时把扫描改成重挂**每个已导入模块里的同一函数对象**，按值别名不再漏数，
  于是 `load_epro2_source` 由 2 升到真实的 **3**（每次 checkup 载入归档 3 次，与规模无关）。
- `_summarise_report` 的 `modelComponents/modelNets` 原先从 `completion.coverage`（只有布尔/标记）
  取，恒为 null；已改读 `report.model.components/nets`，三档得到 10/144/140 个器件、20/288/280 条网、
  1/3/14 块板。

热点判断（只依数据）：`pcb` 阶段占 14 板档 85.9% 的 wall、每板约 557–560 ms，且随**板数**走
（3×24=72 页 1.67 s vs 14×5=70 页 7.84 s）；`model` 只占 1.8%。B08 的最小下一步因此不是
「单解析复用」，而是在 `pcb` 阶段内部加同级只读计时，入口已确认为 `pcbreview._review_units`，
逐板拆分要落在它返回的单元循环内部，确认是随板数线性还是含跨板项。
