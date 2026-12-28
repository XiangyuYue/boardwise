# 声明式离线底座接入与画图效果对比记录（draw-pages-reuse-s2）

## 1. 结论（直接回答「跟参考项目画图效果比，接近或差不多吗」）

- **与参考项目 EasyEdaTool 原生直跑的画图效果：完全一致（不只是接近）**。在各自独立私有器件库、同一份声明式 TOML 下，`boardwise draw pages-gen`（薄封装）与参考工具原生 `easyedatool gen --layout pages` 产出的工程目录 9 个文件（`CmpBoardV2.eprj3`、`P1–P3.esch2`、配置/变体文件、`PCB1.epcb2`）SHA-256 **9/9 字节级一致**。boardwise 这层封装只做契约与安全校验、私有库隔离、命令调度与逐脚电气对拍，不篡改底座几何与电气输出。
- **电气全对（离线逐脚口径）**：共 **21 件器件、4 个功能块**（12V 转 3V3 LDO 电源、STM32G431 最小系统含晶振/复位上拉/SWD 调试排针、TJA1051 CAN 接口、SP3485 RS485 接口），**17 个网络、83 个连接脚、42 个显式 NC 脚**（MCU 未用 IO 全声明 `nc` 画标准非连接叉）。两路导出 CSV 网表对冻结期望表 `expected_spec.json` 逐脚对拍均为 **17/17 网络精确匹配、`distinctNetsOk=true`、`ncViolationCount=0`**。
- **对拍器负控验证（证明不是空转绿灯）**：对真实产出的 CSV 篡改期望表 3 次——① GND 成员改挂 `3V3` → `ok=False`；② 已连线脚谎报为 NC → `ok=False, ncViolationCount=1`；③ 两网成员合并 → `ok=False, netExactCount` 从 17 降到 16。正常期望表复跑恢复 `ok=True`。
- **原理图 ERC 与版面指标**：`ercFatal=0, ercError=0, ercWarn=0, ercInfo=0`（第 1 轮未接 SWD 插座的 2 条单引脚导线警告，在声明中补上 J4 SWD 2x2 排针后按「首稿封存、换干净目录重生成」迭代清零）；图框出界 `0`、压标题栏 `0`、重叠 `0`。`draw pages-gen` 从库复制到对拍与 3 页渲染端到端 **0.569 s**。PCB DRC 里的未连飞线数属于未布 PCB 走线的正常提示，不用于判定原理图对错。

## 2. 主代理亲眼审图（离线预览 PNG，见本目录 page_1.png / page_2.png / page_3.png）

- **优点**：功能分块外框与标题清晰（`12V to 3V3 LDO Power`、`STM32G431 MCU Core`、`CAN Transceiver TJA1051`、`RS485 Transceiver SP3485`），NC 红叉规范，跨块网络（`CAN_TX`/`CAN_RX`/`UART_TX`/`UART_RX`/`RS485_DE`）经标签清楚衔接，无旧编译器那种大回环、乱交叉或器件叠压。
- **离线预览器的局限（必须如实告诉看图人）**：底座自带 `render` 是软件示意预览器，部分电源/地端子在预览图里画成简化接地符号或蓝色文字网标（如 `3V3`、`GND` 蓝字），个别蓝字与相邻引脚行在视觉上容易看错行（例如 `J4` 引脚附近）；晶振两颗负载电容与晶振本体间距偏大。**`.esch2` 内部电源/地放置的是库符号实例，CSV 逐脚网表 17/17 全对**；立创原生打开后由立创自己的渲染引擎绘制，显示效果与离线软件预览不同，最终以立创原生渲染 PNG 为准。
- **立创宿主原生三关已完成（岳授权主代理自行打开核对，2026-12-29 凌晨）**：经岳授权「你自己打开我给你权限」，主代理用 CUA 在已运行立创窗口通过 `Ctrl+O` 原生对话框打开工程并双击工程树打开原理图页，随后在 `bridge-real` 锁内以 `--read-only` 只读核对了宿主 `Protel2` 与 `export.render`。首轮 17/17 网络、83 脚精确匹配、42 NC 零违规；立创落盘保存、关闭工程并从磁盘重载后，第二轮 `Protel2` 仍 17/17 全对、NC 0 违规，两轮共 6 张立创原生 `channel=document` 渲染 PNG 均由主代理亲看。证据见 `docs/verification/draw-pages-reuse-s2/host-native/`。代码中 `draw pages-gen` 单次离线运行报告仍固定输出 `hostNativeChecked=false`（因为离线命令本身不连立创），本样例的宿主三关由上述外部核对独立证明。

## 3. 立创原生渲染图（保存 → 关闭 → 磁盘重载后，主代理已亲看）

以下 3 张是立创 EDA Pro V4.1.123 在「保存→关闭→磁盘重载」后用 `export.render`（`channel=document`）导出的原生图（目录 `docs/verification/draw-pages-reuse-s2/host-native/` 下同时保存首轮 3 张与重载后 3 张共 6 张原生 PNG）：

![立创原生 P1 电源](host-native/host_native_after_reload_P1.png)

![立创原生 P2 MCU](host-native/host_native_after_reload_P2.png)

![立创原生 P3 接口](host-native/host_native_after_reload_P3.png)

立创原生图中电源/地多以「短桩线 + 蓝色网络标签」呈现（底座 `pages` 风格，非全部电源旗），标题栏、分块框、NC 红叉与器件标号清晰，跨块信号网络标签清晰；个别标签（竖排 `NRST`、局部 `OSC_IN`）靠近引脚数字，列为自研内核后续改进点。重载后立创把工程主文件规范为小写 `cmpboardv2.eprj3`，故重载后标题栏工程名显示小写 `cmpboardv2`（第一轮为大写 `CmpBoardV2`）。`test v4` 全程未被修改（磁盘 49 个保留文件哈希 49/49 未变）。

## 4. 复现命令（离线，0.6 秒级）

- 声明文件：`design.toml`；期望冻结网表：`expected_spec.json`；对比汇总 JSON：`comparison_summary.json`；详细报告：`pages_gen_report.json` 与 `electrical_check.json`。
- boardwise 入口命令形式：
  `boardwise draw pages-gen <design.toml> --out <全新空目录> --exe <easyedatool.exe 路径> --seed-lib <私有库种子目录> --expect <expected_spec.json> --json`
- 外部底座 `easyedatool.exe`（本次实测版本 `0.3.1`）为闭源外部工具，通过 `--exe` 或环境变量 `BOARDWISE_EASYEDA_TOOL_EXE` 指定，不进入仓库与安装包。