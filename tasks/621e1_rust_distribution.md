# 621E1 — Rust 二进制分发与版本握手（任务书）

- 状态：**合同已冻结，实现中**。
- 归属：**shared-platform 集成锁批**（`tasks/shared-platform.md` §2）：改 `core/reviewmath.py`
  发现逻辑、packaging 与 Rust CLI 表面，不碰任何规则/绘制行为。
- 上游：`tasks/621_review_rust_migration.md` §4「621E 就绪评估」阻断①（exe/pip 未携带二进制）。
- 冻结：off/require 语义、Finding、报告、退出码、既有 monkeypatch 面全部不变；
  `BOARDWISE_RUST_BIN` 显式指定的行为一字节不变。

## 1. 这批做什么

让 exe 与 pip 两种分发**自带可发现的 Rust 二进制**，并建立**版本握手**：二进制上报的版本与
`boardwise.__version__` 逐字不等即具名拒绝（require）——分发件里混进异版二进制不许静默工作。

不做：auto 模式（621E2）、默认切换、Python 旧实现退役（621E4）、connector/daemon/draw。

## 2. 发现顺序（`core/reviewmath.binary_candidates` 新合同）

1. `BOARDWISE_RUST_BIN` 显式指定 → 唯一候选（现状冻结）。
2. PyInstaller frozen（`sys.frozen` 为真）：`sys._MEIPASS/resources/rust/boardwise-cli.exe`
   （镜像 `resources.py` 的 FROZEN_SUBDIR 约定）。
3. pip 包内：`Path(__file__).resolve().parents[1] / "_rust" / "boardwise-cli[.exe]"`
   （`src/boardwise/_rust/`，gitignored 构建产物，经 package-data 入 wheel）。
4. 源码 checkout 调试构建：`rust/target/debug/boardwise-cli[.exe]`（现状）。

第一个存在的候选即答案；不存在才列全部查找点具名拒绝。**不做版本购物**：命中的候选版本
不符就拒，不跳下一个候选（静默换二进制 = 没人选的歧义）。

## 3. 版本握手

- Rust：`rust/Cargo.toml` `[workspace.package]` 增 `version = "0.6.3"`，cli crate 改
  `version.workspace = true`；boardwise-cli 新增 **`version` 子命令**，stdout 输出
  `{"schema":"boardwise.cli-version/1","command":"version","exitCode":0,"version":"<CARGO_PKG_VERSION>"}`，
  stderr 空、exit 0；用法错误沿用既有 exit 2 形态。
- Python：`resolve_binary` 命中候选后执行一次 `binary version`（10 s 超时），
  校验 schema/command/exitCode/version 四字段，`version != boardwise.__version__` 即
  `ReviewMathBackendError` 具名拒绝（报双方版本与路径）。结果按
  `(path, mtime, size)` **记忆化**——一个 Python 进程对同一二进制至多一次握手进程。
- 三处版本钉（测试机器执行）：rust workspace version == pyproject `[project] version` ==
  `boardwise.__version__`。
- 显式 `BOARDWISE_RUST_BIN` 同样过握手（它指定的是路径，不是版本豁免）。

## 4. 打包

- exe：`packaging/build_exe.py` 在 npm 之后、PyInstaller 之前执行
  `cargo build --release -p boardwise-cli`；`packaging/boardwise.spec` 的 DATAS 增
  `(rust/target/release/boardwise-cli.exe, "resources/rust")`；build 报告增二进制 sha256
  与握手交叉核对（`boardwise.exe` 内 Python 版本 vs 二进制上报版本）。
- pip：`pyproject.toml` 增 `[tool.setuptools.package-data] boardwise = ["_rust/boardwise-cli*"]`；
  `.gitignore` 增 `src/boardwise/_rust/`；发布工序文档化（构建 release 二进制 → 拷入
  `src/boardwise/_rust/` → 打包），无 cargo 的环境装的 pip 件回退到具名拒绝（现状语义）。
- 卫生闸：`tools/check_repo_hygiene.py` 与 `packaging/check_exe_secrets.py` 必须对新产物
  绿；Rust PE 内嵌路径串若误报，用 `remap-path-prefix` 构建或最小 ALLOWLIST 并在任务书记录，
  不许默默加白。

## 5. 测试与验收

实现侧：
- Rust CLI 真进程测试：`version` 子命令 exit 0 / stdout JSON 四字段 / stderr 空 / cwd 无关。
- Python 单测：四档发现顺序（frozen/pip/source/explicit 各自的 sys/env 伪造）；握手
  接受/异版拒/非 JSON 拒/超时拒/记忆化（同一路径两次 resolve 只一次握手进程）；
  三处版本钉；`BOARDWISE_RUST_BIN` 走握手。
- 既有 reviewmath/measuremath/rulejson/boardjson 测试不许红（monkeypatch 面冻结）。

主代理验收（不转述）：
1. `cargo build --release` + `packaging/build_exe.py` 构建 exe；
   `BOARDWISE_RUST_REVIEW=require packaging/out/boardwise.exe review --file <ROBOT 夹具>`
   与源码 off 运行 Finding 逐字节一致（且不设 `BOARDWISE_RUST_BIN`）。
2. 构建 release 二进制拷入 `src/boardwise/_rust/`，`pip install .` 入隔离 venv，
   同样 require 走通；删除 `_rust` 后 require 具名拒绝（不静默）。
3. 异版二进制伪造（改 version 子命令输出的假二进制）→ require 具名拒。
4. 聚焦：reviewmath 邻域 + owner/layer/doc/hygiene + 621 全系列；Rust fmt/clippy/test。
5. 变异 ≥2（发现顺序错、握手被跳过）先红后 cp+SHA-256 恢复。

## 7. 验收记录（2026-11-26）

- **exe**：`packaging/build_exe.py` 构建通过（17.3 MiB，内嵌 `boardwise-cli.exe` 0.6.3，
  sha256 `42bbc4e5…25e0`，卫生闸过）。ROBOT 夹具：**exe off == exe require == 源码 off**
  逐字节一致（require 未设 `BOARDWISE_RUST_BIN`，走 `_MEIPASS/resources/rust/` 发现 +
  握手）。本机受限令牌下 exe 需可写 TEMP（`Could not create temporary directory!`），
  属环境坑非缺陷。
- **pip**：release 二进制拷入 `src/boardwise/_rust/` 后 `pip install .` 入隔离 venv，
  **同安装件内 off == require** 逐字节一致（require 走 `boardwise/_rust/` 发现 + 握手）。
  与源码 off 的 `summary/findings` 差异源于 wheel 不含 blocklib 货架（打包内容差，
  非 Rust/Python 分歧），同件对照已隔离。
- **握手**：`boardwise-cli version` 输出 `{"schema":"boardwise.cli-version/1","command":"version","exitCode":0,"version":"0.6.3"}`
  （stderr 空、exit 0、cwd 无关、不读 stdin）；异版/非 JSON/超时/非零全部具名拒，
  不版本购物；`(path, mtime, size)` 记忆化；`BOARDWISE_RUST_BIN` 同样过握手；off 零握手。
  三处版本钉（rust workspace == pyproject == `__version__` = 0.6.3）机器执行。
- **测试**：Rust **392 passed / 0 failed**（fmt/clippy 绿，version 真进程 6 例）；
  Python 新文件 32 例 + 621 全系列与 owner/doc/hygiene 聚焦 **600 passed**。
- **主代理变异两项**（先红后 cp+SHA-256 恢复并复绿）：① 发现顺序 frozen/pip 对调 →
  红 2（`test_a_frozen_exe_reads_its_own_bundle_first` 等）；② `_trusted_version(path)`
  跳过握手 → 红 17（异版/不购物/显式握手/off 零握手全组）。恢复 SHA
  `80816818…6435` 一致。
- **过程披露**：cargo release 首次链接 LNK1104（临时文件打不开，Windows 瞬时），
  重试通过；P 侧发现握手若走文档 stub seam 会冲 35 例，已解耦为独立 `_run_version_process`。
- **未覆盖（具名）**：非 Windows 平台实测；daemon frozen 形态拉起时的 Rust 路径（未跑
  真机）。`_rust/` 缺失的 pip 件负面用例已补测：require exit 2 具名拒并列出查找点，
  不静默回退。默认仍 `off`，auto 未开放（621E2），无 git 写/发布。
