# LCEDA CLI：原理图 ZIP 选页（独立 assembly 集成批）

## 行为基线与证据

2026-12-12，`main` 5bfeddb2 混合工作树。改动前 `lceda render schematic` 单 PNG 走身份、
PNG 结构和独占写回读；ZIP 一律 `UNSUPPORTED_ARCHIVE`。本地证据
`evidence/lceda-cli-validation-20261212/{06-render,render-map,render-map-preflight-mismatch}.json`
分别证明拒收、V4 七页归档的脱敏命名形状和错误页预检拒收。诊断只做子串匹配；
成员无 UUID，`<n>` 的实际值和图像内容未留存。不得认定目录顺序、数字或子串足以识别页。

## 合同与回退

`boardwise.lceda-cli-render/1`、原命令行、DSH `boardwise_lceda_render`、退出码与单 PNG 摘要不变。
封闭 JS 只调用一次无参 `getPngFile()`，无用户值注入、导航或写。ZIP 要求取图前后工程、文档、
页、父原理图与有序页表一致，并与显式预期工程/页一致。从焦点 UUID 定位唯一页，要求
整套平面 PNG 成员与 `<统一前缀>_<原理图名>_<一基页序>-<完整页名>_<统一日期>.png`
一一对应，忽略 ZIP 排列。一基页序已在下述七页样本核实；不匹配即拒，不猜测。
限制归档、成员数与解码大小，不解压到文件系统；拒绝非普通文件、重复、非法路径、破损与歧义。
选中的 PNG 必须通过既有校验和独占写后读回。ZIP 成功附脱敏 `evidence.archive` 来源
（归档 SHA/大小、页数、焦点序号、匹配方法），PNG 摘要仍绑定图片本身；不输出目录、页表、原始归档或 base64。
不能证明映射保留 `UNSUPPORTED_ARCHIVE` 和可诊断原因，无 artifact，退出 3。回退为旧版拒绝所有 ZIP。

## 兼容矩阵、负控与验收

- V4 官方在线只读：单图、七页乱序、相似页名、同名、缺页、多页、错页、身份漂移、损坏图、
  归档体积及错误输出；模拟不算实机。不支持 V3，不变更桥、离线容器、PCB/CBB 或多板模型。
  不导入任何板或合库，重复 PCB 不双审、分歧库不串板的既有入口不改，本批不验这些维度。
- CLI 与 DSH 仍消费同一份 JSON，既有参数及写入保护不改，帮助与 `contracts/cli/v1.json` 仅更新 ZIP 口径。
  不新增工具，不改 review 判决、绘制算法、安装配置。未跑四线，不发版。
- 聚焦 pytest：`test_lceda_cli_{adapter,surface,transport,render_zip}.py`、`test_owner_rules.py`、
  `test_540c_contracts.py`，独立 basetemp。前五个既有文件（不含新增 render_zip）基线 248 passed。
  DSH `tests/lceda-tools.spec.ts`。变异：按目录位置取图、忽略页序与全表冲突均须先红，再 cp + SHA 恢复。
- 实机由用户自行在 `test V4` 已聚焦的原理图页验证；不自动切页。回传脱敏摘要及是否与画布相符，
  不回传工程、图片或原始 ZIP。

## 验收结果（2026-12-12）

用户在 `test V4` 的 P16 实机验证通过。`schematic-page-name-and-index/v1` 从七页归档
选出第 7 页，退出 0；用户以独立文档渲染、页内器件回读及目检确认与当前页一致，非相邻页。
见本地 `evidence/lceda-cli-validation-20261212/render-check.json` 和同目录 `REPORT.md`。
P15 仅做过目录诊断。未据此宣称其余页均已目检、其他归档布局受支持或整板审查通过。
