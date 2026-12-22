# 712B · 同一套图元绘制单页参考图

`render_schematic_svg` 只读 `.esch2`，沿用 `collect_page_layout`、符号、属性和设计模型解析器以及 712A 的图元函数。独立页保持原坐标，显式三路分支画点，隐藏的 NET 行不出图。器件名为空时沿用设计模型中解析的器件名。没有生成新的布局。图框需有宽高，缺图和不明确的多单元符号拒绘。

## 复验

```powershell
$env:PYTHONPATH='src'
$env:QT_QPA_PLATFORM='windows'
.venv/Scripts/python.exe -B evidence/712b/check.py <local>/dsh\easyedatool-re-bundle\evidence\models\demo01_P1.esch2 .tmp_712b/new.svg
<local>/Python314\python.exe -B evidence/712b/raster.py .tmp_712b/new.svg
```

使用未占用的输出路径。[输入摘要](inputs.txt)及[结果摘要](SHA256.txt)可用于核对版本。原页与预览均为 2380 × 1690。见[上原图、下预览](reference.compare.png)、[整页](reference.png)、[矢量图](reference.svg)。

| 核对项 | 实测 |
| --- | --- |
| SVG 对照 710E 的位置记录 | 6 个器件、5 个地符号、32 个图元、18 个引脚、12 条折线共 16 段、1 个 T 接点、24 个可见文字锚点 |
| 从 SVG 线段和脚尖独立重建 | 9 组物理连接与 710D 一致。设计模型的 13 个器件脚和 4 个逻辑网络一致。移线、移脚、删器件名均被检出，见 [check.log](check.log) |
| 同尺度电路区 | 裁剪框 `(60,50,1260,450)`。RGB 绝对差转灰度，统计 ≥32 的像素。首版均差 2.105、差异 2.154%，按原图校准字号和基线后均差 1.108、差异 0.960%。标题子区仍有 8.054%，详见 [pixels.log](pixels.log)。仅适用于该页该裁剪框，不能由此推算自动绘图质量 |
| 符号回归 | 重新运行 712A 同一套校验和渲染，39 个符号 312 种姿态，5,296 次引脚和 10,224 次文字检查。多单元仍拒绘，见 [symbols.log](symbols.log)。712A 旧图与哈希保留在校准前版本 |

独立盲读者 draw712b-visual 从上下对照图认出 5V 输入、LDO、3V3、输出电容、LED 支路、地符号和 T 点。对短线和旗位有疑问。主代理核对两图原始像素，J1 接地、R1 到 LED、LED 接地分别连续 140/140、60/60、40/40 像素，C1 下方指定空隙均为 0/48 着墨。LED 本体的源记录只有矩形，不能读出极性。主代理的图像工具只返回元数据，已核对栅格数据与独立读图结果，未完成主代理直接目检。标题栏表格、分区标识、精确宿主字形、填充和线型未验收，不能当作宿主实测或最终成图。

## 回归与负控

`.venv/Scripts/python.exe -B tools/release_check.py focused` 参数见 [scope.txt](scope.txt)。主代理合成样本最初因重复键 7 项失败，修正构造后重试 7 项通过。独立样本尚在编写时 `focused-0304da1c97` 为 4 failed, 179 passed。作者中断前已修正图框与注释框区分、子树选择器和分支输入。主代理核对解析记录、最终文件及[重试](retry.log) 4 passed，再跑全范围 [183 passed](verified.log)，含归属、分层。初始另一个范围的 709C 命令失败 6 项单独追踪于 712C。

只在隔离副本中强制画出隐藏行得 [1 failed](hidden.log)，抹掉线组得 [4 failed](wire-id.log)，三路改为四路画点得 [2 failed](tee.log)，画布上移 1 得 [2 failed](frame.log)。每次复制恢复 SHA-256 `26261BCB13B5A8F754518E630F64A8485B0B0BFFD895227EE728726D83D6F016`。修改前文件在 `.tmp_712b/backup/`。混合工作树内文档只插入新段和新行，未写 git、未跑全量、未调用宿主。主代理约 60 步含跨轮复核，两个子代理分别留下整页合成测试与盲读记录，前者未交卷。该批停止于诊断预览。
