# 声明式离线底座接入与画图效果对比记录（draw-pages-reuse-s2）

## 1. 结论（直接回答「跟参考项目画图效果比，接近或差不多吗」）

- **与参考项目 EasyEdaTool 原生直跑的画图效果：完全一致（不只是接近）**。在各自独立私有器件库、同一份声明式 TOML 下，`boardwise draw pages-gen`（薄封装）与参考工具原生 `easyedatool gen --layout pages` 产出的工程目录 9 个文件（`CmpBoardV2.eprj3`、`P1–P3.esch2`、配置/变体文件、`PCB1.epcb2`）SHA-256 **9/9 字节级一致**。boardwise 这层封装只做契约与安全校验、私有库隔离、命令调度与逐脚电气对拍，不篡改底座几何与电气输出。
- **电气全对（离线逐脚口径）**：共 **21 件器件、4 个功能块**（12V 转 3V3 LDO 电源、STM32G431 最小系统含晶振/复位上拉/SWD 调试排针、TJA1051 CAN 接口、SP3485 RS485 接口），**17 个网络、83 个连接脚、42 个显式 NC 脚**（MCU 未用 IO 全声明 `nc` 画标准非连接叉）。两路导出 CSV 网表对冻结期望表 `expected_spec.json` 逐脚对拍均为 **17/17 网络精确匹配、`distinctNetsOk=true`、`ncViolationCount=0`**。
- **对拍器负控验证（证明不是空转绿灯）**：对真实产出的 CSV 篡改期望表 3 次——① GND 成员改挂 `3V3` → `ok=False`；② 已连线脚谎报为 NC → `ok=False, ncViolationCount=1`；③ 两网成员合并 → `ok=False, netExactCount` 从 17 降到 16。正常期望表复跑恢复 `ok=True`。
- **原理图 ERC 与版面指标**：`ercFatal=0, ercError=0, ercWarn=0, ercInfo=0`（第 1 轮未接 SWD 插座的 2 条单引脚导线警告，在声明中补上 J4 SWD 2x2 排针后按「首稿封存、换干净目录重生成」迭代清零）；图框出界 `0`、压标题栏 `0`、重叠 `0`。`draw pages-gen` 从库复制到对拍与 3 页渲染端到端 **0.569 s**。PCB DRC 里的未连飞线数属于未布 PCB 走线的正常提示，不用于判定原理图对错。

## 2. 主代理亲眼审图（离线预览 PNG，见本目录 page_1.png / page_2.png / page_3.png）

- **优点**：功能分块外框与标题清晰（`12V to 3V3 LDO Power`、`STM32G431 MCU Core`、`CAN Transceiver TJA1051`、`RS485 Transceiver SP3485`），NC 红叉规范，跨块网络（`CAN_TX`/`CAN_RX`/`UART_TX`/`UART_RX`/`RS485_DE`）经标签清楚衔接，无旧编译器那种大回环、乱交叉或器件叠压。
- **离线预览器的局限（必须如实告诉看图人）**：底座自带 `render` 是软件示意预览器，部分电源/地端子在预览图里画成简化接地符号或蓝色文字网标（如 `3V3`、`GND` 蓝字），个别蓝字与相邻引脚行在视觉上容易看错行（例如 `J4` 引脚附近）；晶振两颗负载电容与晶振本体间距偏大。**`.esch2` 内部电源/地放置的是库符号实例，CSV 逐脚网表 17/17 全对**；立创原生打开后由立创自己的渲染引擎绘制，显示效果与离线软件预览不同，最终以立创原生渲染 PNG 为准。
- **立创宿主原生三关尚未完成（hostNativeChecked=false）**：bridge 动作白名单没有「打开外部 `.eprj3` 工程」的接口，主代理不能越权执行未声明 JS，也不会用脚本/CUA 强抢岳的立创窗口。因此立创打开后的 `Protel2` 逐脚核对与 `export.render` 原生 PNG 亲看留作发版放行前的必做闸，**未做前严禁把本结果写成三关全过**。

## 3. 岳只需一步：在立创中打开已备好的工程

已在仓库稳定目录（非临时目录，已核对与验证过的工程哈希完全一致）备好工程：

- 在立创 EDA Pro 里点「文件 → 打开工程」，选中文件夹或文件：
  `E:\boardwise\outputs\draw_pages_reuse_s2\CmpBoardV2\CmpBoardV2.eprj3`
- 打开后告诉主代理一声即可（无需手动改任何东西；主代理会在 `bridge-real` 锁内对该工程名只读跑 `sch.netlist`（`Protel2`）逐脚对拍与 `export.render` 原生渲染，不碰 `test v4` 或其它工程，绝不重启立创）。

## 4. 复现命令（离线，0.6 秒级）

- 声明文件：`design.toml`；期望冻结网表：`expected_spec.json`；对比汇总 JSON：`comparison_summary.json`；详细报告：`pages_gen_report.json` 与 `electrical_check.json`。
- boardwise 入口命令形式：
  `boardwise draw pages-gen <design.toml> --out <全新空目录> --exe <easyedatool.exe 路径> --seed-lib <私有库种子目录> --expect <expected_spec.json> --json`
- 外部底座 `easyedatool.exe`（本次实测版本 `0.3.1`）为闭源外部工具，通过 `--exe` 或环境变量 `BOARDWISE_EASYEDA_TOOL_EXE` 指定，不进入仓库与安装包。