# v0.6.9 正式版发布执行手册（RUNBOOK：岳点头后按序执行）

当前已完成的是**本地发版准备**（未提前改 `main` 版本号、未重编发布件、未打 tag、未 push）。之所以不在 `main` 提前 bump 到 `0.6.9`，是因为 Python `__version__` 与已编译 `src/boardwise/_rust/boardwise-cli.exe` 有版本握手，未重编 Rust 内核前直接 bump 会让 `main` 的 Rust 分发测试变红。

## 阶段 0：立创宿主原生核对（发版底线，未完成不得发布）

1. 岳在立创中「文件 → 打开工程」打开 `E:\boardwise\outputs\draw_pages_reuse_s2\CmpBoardV2\CmpBoardV2.eprj3`。
2. 主代理在 `bridge-real` 锁内只读运行（设 `BOARDWISE_HOME=E:\boardwise\.tmp_bridge_home`、`PYTHONDONTWRITEBYTECODE=1`）：
   - `bridge status` 确认焦点工程名为 `CmpBoardV2`；
   - `bridge call --project CmpBoardV2 --read-only` 调 `sch.netlist`（格式 `Protel2`）并逐脚对照 `docs/verification/draw-pages-reuse-s2/expected_spec.json`（注意 Protel2 脚位名与 CSV 格式转换，或调用仓库既有 Protel2 对拍助手）；
   - `export.render` 导出 3 页原生 PNG，主代理用 `read_image` 逐页亲看电源旗、连线与文字可读性。
3. 若岳觉得效果 OK 且 Protel2 逐脚全过，立创原生三关才算闭环；否则改 `design.toml` 换干净目录重生成迭代。

## 阶段 1：应用已沙箱验证的版本 bump 补丁

- 补丁文件：`docs/verification/draw-pages-reuse-s2/release-prep/v0.6.9-prepare.patch`（已在隔离沙箱 `git apply --check` 与 `git apply` 实测 rc=0，`tools/release_preflight.py` 的 `version_issues` 实测返回 `[]`）。
- 执行前确认工作树跟踪文件干净且 `README.md`/`pyproject.toml` 等 9 个原文件自 `ac5e4de`/`d312bb13` 后未被人改冲突，然后在 `E:\boardwise` 执行：
  `git apply --check docs/verification/draw-pages-reuse-s2/release-prep/v0.6.9-prepare.patch`
  `git apply docs/verification/draw-pages-reuse-s2/release-prep/v0.6.9-prepare.patch`

## 阶段 2：重编 Rust / 单文件 exe / DSH tgz（解决版本握手并产出真实附件哈希）

- 在 VS BuildTools `vcvars64.bat` 环境下（仓库内可写反斜杠目录作 `TEMP`/`TMP`，避免受限令牌 `EPERM`）：
  1. `cargo build --manifest-path rust/Cargo.toml --release -p boardwise-cli`，确认二进制 `version` 为 `0.6.9`，同步到 `src/boardwise/_rust/boardwise-cli.exe`（参考 `v0.6.9-rc.4-verification.md` 第 26 行既有流程）；
  2. `python packaging/build_exe.py` 构建 `boardwise.exe`（内嵌 Rust `0.6.9` 与 connector `0.6.4`）；
  3. `dsh-plugin/` 下 `npm pack` 生成 `boardwise-dsh-0.6.9.tgz`；connector 源码未变则沿用已验证的 `boardwise-connector-0.6.4.eext`（或重新 `npm run package`）。
- 用真实附件大小与 SHA-256 替换 `docs/releases/v0.6.9-verification.md` 第 4 节未完成项并补充产物哈希表，同时替换文件开头「本地发版准备草稿」提示段。

## 阶段 3：发布闸（L2 与 L3 分开授权）

- L2 `release`：跑 `python tools/release_check.py release <受影响测试文件...> --asset boardwise.exe --asset dsh-plugin/boardwise-dsh-0.6.9.tgz --asset connector/boardwise-connector-0.6.4.eext`（具体参数先以 `python tools/release_check.py --help` 与 `docs/testing-doctrine.md` 为准；`TEMP`/`TMP` 设为仓库内 Windows 反斜杠路径）。
- L3 `full`：**必须岳逐次明确批准**后才执行（不得传 `--approve-repeat` 绕过，`--durations` 等按 `docs/testing-doctrine.md`）。
- 提交 `release: prepare Boardwise v0.6.9` 到本地 `main`（用 `tools/check_git_governance.py --approve-main-commit` 一次性令牌）。

## 阶段 4：tag / push / GitHub Release（须岳逐次明确批准，绝不擅自 push）

1. 岳批准后打轻量 tag `v0.6.9`（与历史正式版一致，tag 指向 L2 通过的 prepare 提交，验证记录文档可紧随一笔 `docs(release): record v0.6.9 verification` 提交，与 `v0.6.9-rc.4` 惯例一致）。
2. 岳批准 `git push` 后推送 `main` 与 tag，并用 `gh release create v0.6.9`（非 `--prerelease`，设为 Latest）上传 `boardwise.exe`、`boardwise-dsh-0.6.9.tgz`、`boardwise-connector-0.6.4.eext`、`VERIFICATION.md`，发布说明取 `docs/releases/v0.6.9.md`。

## 阶段 5：正式版发布之后 → 启动自研轻量化离线内核

- 自研内核目标与边界已写入 `docs/roadmap.md` §1 与 §2：保持声明式 TOML 契约（器件 `lcsc`/`part`、`nets`/`nc`、`power`/`ground`、`[[blocks]]`）不变，自研 boardwise 自己的离线原理图布局/连线/旗标与 `.eprj3` 写出内核，逐步替代外部 `easyedatool` 依赖。
- 届时 `draw pages-gen` 的契约校验、私有库/输出安全边界、`--expect` 逐脚电气对拍与 `Protel2` + 原生 PNG 三关验收**全部保留复用**，只把外部 `gen` 调用逐步替换为自研内核并做同声明对拍。