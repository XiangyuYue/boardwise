# 712A · 参考库符号的离线 SVG

`render_symbol_svg(load_symbol_json(path), rotation=90, mirror=True)` 在既有 `engines/svgpreview.py` 中绘制单单元符号。默认零旋转、无镜像。每个图元都来自源文档。图形和脚尖共用 `transform_point`。源文字锚点跟随姿态，文字保持正读。图形使用本地诊断样式，禁止充当宿主实测图。

## 本机复验

```powershell
$env:PYTHONPATH='src'
.venv/Scripts/python.exe -B evidence/712a/check.py <local>/dsh\easyedatool-re-bundle\client-docs\examples\lib\symbols .tmp_712a/fresh
$env:QT_QPA_PLATFORM='windows'
<local>/Python314\python.exe -B evidence/712a/contact.py .tmp_712a/fresh
```

`fresh` 须为新目录。第一个脚本只用现有解析器和标准库，第二个用本机 PySide6 渲染。两次图元复验各生成 312 份 SVG 和一份索引，313 文件逐一 SHA-256 相同。文件名与输入 SHA-256 见 [index.json](index.json)。

| 项目 | 实测结果 |
| --- | --- |
| 单单元 | 39 个，31 矩形、51 折线或多边形、26 圆、20 弧，共 128 个图元 |
| 多单元 | STM32MP157DAB1 拒绘。四单元的合并图元不能用于某个单元 |
| 引脚 | 662 脚 × 8 姿态。独立用复数旋转和三角函数核对脚尖及内端，5,296 次吻合 |
| 弧 | 从 SVG 端点、半径和方向反求圆心，验证中间点在所选弧段上，160 次吻合 |
| 文字 | 可见行的内容及顺序共核对 10,224 次。锚点、正读方向有合成用例。未测宿主字体 |

## 回归与负控

`$env:PYTHONDONTWRITEBYTECODE='1'` 下执行 `.venv/Scripts/python.exe -B tools/release_check.py focused`，参数见 [scope.txt](scope.txt)。既有九个文件基线 [92 passed](baseline.log)。首轮 [3 failed, 141 passed](run1.log)，原因是新用例翻转 Y 后仍要求翻转前的 sweep。按极角独立复算后同时锁定两向，原三项变六项。[retry-failed](retry.log) 为 6 passed，但旧节点名被列作 unverified，不能算重试通过。随后新用例 [31 passed](new.log)，同范围十三文件 [147 passed](run2.log)，含分层与归属规则。

隔离副本把 `int(det > 0)` 改为 `int(det < 0)` 得 [8 failed, 23 passed](sweep.log)，把大弧位固定为 0 得 [2 failed, 29 passed](large.log)。两次均用备份复制恢复，副本与产品 SHA-256 同为 `94F6D1621A31F2D3B0A74F0BD8B7532DB2E2CA9E7F8D4CA3934C073B7A8E9A84`。本批文件摘要见 [SHA256SUMS](SHA256SUMS)。混合工作树起点 `5c572a4`。预览模块初始 SHA-256 `0D3E2AD25C12717D7FFB27AC760E690F68D3BE9C9BEC413B065476441C7D9522`，原文件备份在 `.tmp_712a/backup/`。绘制资产索引已有其他改动，仅补一行。未写 git，未跑全量、宿主或真实项目，检查时 Boardwise Python daemon 为 0。

## 独立盲读与复核

`draw712a-visual` 只看 `reading.png`，识别 SS34 的阴极在左列左端、右列下端，读出 MP3202 的 1 SW、2 GND、3 FB、4 EN、5 OV、6 IN，注明小字 OV/EN 有糊化。逐条对照实际 SVG，极性和脚号均吻合。右侧线圈被数成 5 至 6 拱，实际两侧均为 4 弧。开关右列的引脚组也引起疑问，核对后左竖线 x=-20 连 4、3，右竖线 x=10 连 2、1，与原图两组一致。第五行的重复数字来自可见脚名和编号相同，保留源记录。盲读只证明这两个二极管姿态和六脚样本可辨，其余疑点不计通过。

## 视觉边界

[姿态对比](windows.png)、[密集符号](densefont.png)、[无标题样本](reading.png) 使用 Windows 字体。离屏 Qt 缺少字体目录，已弃用那一组渲染。此会话的图片接口仅返回图片标记。主审按实际像素的文字栅格核对，看到第一行四个同向拱、第三行折钩在原图左侧且镜像后移到右侧、第四行左右各三脚。BSS138 源图为矩形、定位圆和三脚。密集字可读性及整页视觉未验收。不得据此放行真实图纸。源文件明确隐藏的 SS34 脚名未补写。下一步用同一绘制函数核对参考页的元件、文字和端点，反激缺图须另证身份。

主代理约 57 步。符号批三名子代理分别为几何代理连接失败、测试代理留下初稿后中断、视觉代理完成一次盲读。另有一名只读核查反激料号。主代理补足实现、核对失败因果、运行变异并恢复。临近批次步数上限，本批到此封存。图片接口探测中有一次误以文本回显图像数据，未把该输出当图像证据。平台无完整用量读数。
