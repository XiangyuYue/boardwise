# assembly3d — 跨板 3D 模型装配匹配与结构干涉检查

## 0. 当前进度与挂起状态（2026-12-28 岳指令挂起，绘制线完成后再继续）

**状态：离线核心已合入本地 `main` 并通过验收；后续推进按岳 2026-12-28 指令主动挂起，优先完成绘制线重画与双绘对比。**

### 0.1 已完成并入库（本地 `main`，未 push）
- 代码合入提交 `9f4d465`（任务 `asm3d-01` 分支合并），文档与打包入口提交 `2d84c06`（两份同步 `SKILL.md`、`packaging/boardwise.spec`、`src/boardwise/resources.py`）。
- 已实现且主代理独立验收通过：纯标准库解析立创整板 `.obj` / `.zip`、法线定向 Z 区间干涉求交（0.1mm 局部精算、防缺顶盖翻转）、A 蓝 / B 橙 / 重叠鲜红的 3D 斜轴测总览 PNG 与局部特写 PNG、合并 OBJ/MTL 与彩色 GLB、可旋转及调板间距滑块的原生 WebGL 单文件 `assembly-viewer.html`、JSON/MD 报告。
- 验收读数：聚焦 + 文档钉 + 资源一致性 + 治理测试 `172 passed, 1 skipped`；主代理亲手变异（`total_ov >= 0.0`）先红（`2 failed, 5 passed`）后 `cp` 恢复 SHA-256 一致；总览与特写经主代理亲眼 `read_image` 审图并退回做了一轮三色分离视觉修订。演示产物跟踪在 `docs/verification/asm3d-01/demo/out/`。

### 0.2 恢复推进时的接续起点（届时按此顺序接着做）
1. **真实 `LZGJ` 两板离线实测**：`LZGJ`（projectUuid `4c7c4e11a99b4dc8b8e84bc42e35fb2a`）MCU 控制板（PCB `44a6f755cfb049ca`）与功率板（PCB `3027a75087048ddc`）在另一台 `C:\Users\22400` 环境的立创在线会话中，本机暂无其 OBJ。拿到两板官方 OBJ zip 后，按 `S=5.0mm` 与安装孔/`CANVAS.origin` 对齐参数直接跑 `python -m boardwise.assembly3d`，对照旧会话 `CN7↔Q10` 等数值复核。
2. **在线直取 3D 模型通道（待岳授权后做）**：当前 bridge 65 个 action 无直接 `get3DFile` 导出动作；本机纪律禁裸启 `lceda-pro.exe`。若需 AI 在线一键取模型，需在 connector 新增受守卫只读 `export.model3d` 并经岳同意后热更新立创插件。
3. **HTML 交互 GUI 实测**：WebGL 代码与 base64 网格数据已过结构/数据断言，尚未驱动 GUI 浏览器点击实测（用户本地双击即可复核）。
4. **顶层 CLI 集成（可选）**：`boardwise assembly3d` 挂进 `src/boardwise/cli.py` 需走 `tasks/shared-platform.md` 集成锁另批；当前用 `python -m boardwise.assembly3d` 独立入口完整可用。


boardwise **审查线**新增离线子功能包：把两块板的 3D 模型（立创 EDA Pro 导出的 OBJ 或官方 3D ZIP）按板间距 S 面对面叠合装配，精确算出结构干涉的**插入深度、重合范围、重合面积、净高缺口（还需加高多少毫米）与建议最小板间距**，并生成**真 3D 立体高亮标注图（PNG）**、**局部 3D 特写图**、**合并 OBJ/MTL 与彩色 GLB 3D 模型**以及**单文件可旋转、可调板间距滑块的 WebGL 交互 HTML 查看器**。

## 0. 硬边界与运行依赖

- **纯 Python 标准库**：运行时不引入 numpy / Pillow / trimesh / OpenCascade 等任何第三方依赖；项目 `pyproject.toml` 运行时仍只有 `websockets>=13.0`。
- **纯离线、零真机依赖**：不访问立创 bridge / daemon，不启动编辑器进程，不修改 `src/boardwise/cli.py`、connector、bridge、draw 或任何 shared 文件。
- **独立入口**：`python -m boardwise.assembly3d`（实现位于独立包 `src/boardwise/assembly3d/`）。
- **坐标单位统一为 mm**，板法向为 Z 轴。X/Y/Z 空间中的 1 mm 在报告、PNG、OBJ/GLB/HTML 中一致。

## 1. 输入契约（在线导出 / 离线文件）

### 1.1 模型文件输入（`.obj` 或 `.zip`）

- 支持直接给 `.obj`，也支持立创 EDA Pro 在线工程通过 `get3DFile` / 3D 导出得到的 `.zip`：
  - 用标准库 `zipfile` 读取；ZIP 内的 `.obj` 和 `.mtl` 允许中文/非 ASCII 文件名（直接以 `ZipInfo` 读取，不走 CP437 二次错编码）。
  - ZIP 内有多个 `.obj` 时自动选体积最大的主模型；`.mtl` 优先按 OBJ 内 `mtllib` 引用的文件名（basename 大小写不敏感）匹配，匹配不到时回退使用 ZIP 内唯一 MTL。
- **OBJ 解析能力**：
  - 流式逐行读取，顶点存 `array('f')`、三角形索引存 `array('i')`（不建百万级 Python list/tuple，适合立创整板几十万三角面）。
  - 支持 `v`、`f`（三角形或四边形/多边形扇形三角化）、`v/vt/vn`、`v//vn`、纯 `v`、负相对索引、`o`/`g` 对象名、`usemtl`/`mtllib` 与 MTL 的 `Kd` 颜色；无材质时给工业默认配色。
  - 有的立创导出器共享顶点索引，有的每个面独立写顶点——统一先做坐标量化（`1e-3 mm` 四舍五入）合并重合顶点，再用并查集**先全合并、后按最终根分组**切分连通壳体。

### 1.2 器件位号清单 `parts.json`（可选但强烈建议传）

用于把壳体标注成人认识的位号（如 `CN7`、`Q10`），未匹配壳体**绝不静默丢弃**：

```json
[
  {"designator": "CN7", "x_mm": 13.6, "y_mm": 34.8, "rotation_deg": 158, "side": "top"},
  {"designator": "Q10", "x_mm": 10.82, "y_mm": 35.92, "side": "bottom"}
]
```

- `x_mm, y_mm`：该器件中心在**本板局部坐标系**（立创 `CANVAS.origin`）中的 mm 坐标。
- `side`：可省略，取 `"top"` 或 `"bottom"`。壳体侧面归属判定：壳体质心 Z 在基板局部最高 Z 以上记 `top`，低于基板局部最低 Z 记 `bottom`，介于基板厚度内时按基板中位 Z 划分。
- **就近贪心匹配**：对所有满足 `side` 兼容且 XY 距离 ≤ `--match-radius-mm`（默认 `8.0 mm`）的 `(壳体, 器件)` 候选按距离升序贪心分配，一个壳体只归一个器件，**同一器件的多个壳体合并为一个干涉对象**。
- **未匹配非基板壳体**作为独立干涉对象保留，标签为 `未归属壳体@ (x,y,z)`，并在 `warnings` 和中文 MD 报告中提示；未传 `--parts-a` / `--parts-b` 时也会给出位置标签提示。

### 1.3 板体（PCB 基板）识别与跨板碰撞范围

- 识别 XY 包围盒面积 ≥ 全板最大壳体 XY 面积 40% 的大薄壳体（或占整板 XY 面积 ≥35%、厚度 ≤5mm 且靠近顶面 Z 的板片壳体，兼容板被槽分割成几片的情况）。
- 所有基板壳体合并为一个对象 `<板名> PCB基板`（短标签 `<板名>基板` / `下板基板` / `上板基板`），**保留参与跨板干涉计算**：
  - 上板长针/长引脚刺穿板间距 S、扎入下板基板（`z < top_z_a`）会被明确报成 `Q10 ↔ 下板基板` 或 `P12 ↔ MCU控制板基板` 的实体碰撞；
  - 只排除**同一块板内部**的自碰撞，跨板基板互撞同样检查。

## 2. 板间距 S 与对齐定义（装配不变量）

- 下板 A 不动：其局部坐标即装配基准坐标（两 OBJ 默认局部原点 `(0,0)` 对齐，对应立创 `CANVAS.origin`）。A 板顶面（TOP 铜面）局部高度为 `top_z_a`（`--top-z-a` 指定，默认 `0.0`）。
- 上板 B 面对面叠在 A 上方：
  1. 若 `--flip-b`：先绕 X 轴翻转 180°（`(x, y, z) -> (x, -y, -z)`）；
  2. 绕 Z 轴旋转 `--rotate-b-deg`（默认 `0°`）；
  3. 平移 `(dx_mm, dy_mm, dz_mm)`（`--dx-mm` / `--dy-mm` 默认 0）。
- **`z_bot_b`**：未翻面时 B 基板下表面（朝下朝向 A 的面）的局部 Z，默认从基板壳体自动实测（典型负值如 `-1.662 mm`），可用 `--z-bot-b` 手动覆盖。
- **`dz_mm` 公式与不变量**：
  - 未翻面：`dz = top_z_a + S - z_bot_b`（其中 `S = gap_mm`）。
  - `--flip-b` 且未手动传 `--z-bot-b`：翻转后朝下的是原基板最高面 `sub_z_max`，朝下面取向 Z 为 `-sub_z_max`，`dz = top_z_a + S - (-sub_z_max)`。
  - **`--flip-b` 且手动传 `--z-bot-b`**：朝下面取向 Z 取 `-z_bot_b`。
  - **统一不变量（单测钉死，误差 <1e-6）**：装配变换后，B 基板朝下的下表面最小全局 Z 减去 A 板顶面 `top_z_a` 精确等于 `gap_mm`（S），即 `min(z_global_of_B_substrate_bottom) - top_z_a == S`。

## 3. 精确干涉算法与指标定义（防漏报、防翻转）

1. **粗筛只筛候选，绝不下结论**：只有两对象的**世界 XY 包围盒有交集**且**世界 Z 包围盒有交集**（`clearance_mm > 0` 时 Z 检查放宽 `clearance_mm`）才进入精算。绝不拿 AABB 重叠当干涉。
2. **局部自适应步长精算**（`--step-mm` 默认 `0.1`，可选 `0.05`）：
   - 只在该候选对的 **XY 重叠小矩形**内生成网格单元中心采样点，并只扫描该小矩形附近的局部三角形空间哈希桶（每对毫秒级，不全板暴力扫大网格）。
   - 竖直射线与三角形用二维重心坐标（容差 `1e-7`）精确求交点高度 `z`，退化面积近零三角形跳过；法线 Z 符号取 `(B-A)×(C-A)` 的 Z 分量正负。
3. **法线定向材料 Z 区间（解决非水密 STEP 转 OBJ 缺顶盖翻转坑）**：
   - 交点按 Z 升序；相邻 `|Δz| < 1e-4 mm` 且同法线方向的交点合并去重（消除共边重复命中）；同平面一正一反的交点保持进入在前、穿出在后（零厚度不生成实心段）。
   - 自下而上维护深度 `depth`：遇 `nz_sign < 0`（外法线朝下，进入实体）`depth += 1`（`depth==0` 记 `seg_start`）；遇 `nz_sign > 0`（外法线朝上，穿出实体）`depth = max(0, depth-1)`，`depth` 回到 0 且段长 `> 1e-3 mm` 时输出材料区间。
   - **扫描结束仍未闭合的开口尾段一律丢弃**——缺顶盖的非水密外壳绝不会把整根高度翻转成跨 10 mm 的实心假重叠带。
4. **区间交集与聚合**：A、B 区间交集长度 `overlap_len > 1e-3 mm` 记为干涉点。对每对聚合：
   - `maxPenetrationMm`：最大单段插入深度（mm）；
   - `overlapSpanMm: [宽W, 深D]`：干涉点 XY 网格覆盖跨度（mm，单格量化误差 ≤ 1 格步长）；
   - `overlapAreaMm2`：干涉点数 × 单格面积（mm²）；
   - `bboxMm` / `centroidMm` / `worstPointMm` / `worstPointMil`：重叠区三维包围盒、中心、最大插入深度点（mm 与 mil，mil = mm ÷ 0.0254）；
   - `clearanceDeficitMm`：**当前板距 S 下的净高缺口 = `maxPenetrationMm + clearanceMm`**（即还需加高多少 mm）；
   - `requiredGapMm`：**建议最小板间距 = `gap_mm + clearanceDeficitMm`**；
   - `suggestedMinShiftMm`：按两对象 XY 包围盒重叠区间四条边算出的最小单向分离平移 `{movePart, axis, deltaMm, note}`（快速估算，挪位后需 3D 复核）；
   - `aZRangeAtWorstMm` / `bZRangeAtWorstMm` / `overlapZRangeAtWorstMm`：最深点处 A、B 各自材料区间与交集区间（用于侧视高度剖面真实绘制）。
5. **安全净隙预警（`--clearance-mm > 0`）**：默认 `0.0` 只报实体重叠（`kind: "collision"`）；当 `clearance_mm > 0` 时，若两对象未重叠但最近垂向净隙 `< clearance_mm`，报 `kind: "clearance_deficit"`，`clearanceDeficitMm = clearance_mm - 实测净隙`，同样给出 `requiredGapMm`。
6. **显式排除项（默认不排除任何对象）**：`--self-mate CN2`（自配对豁免）或 `--exclude-pair A:B`（可多次）排除的对不进入 `collisions` / `interferenceCount`，但会连同**若不排除时的实测最大重叠深度**一起如实列在 `excludedPairs` 中，保持透明。

## 4. CLI 用法

在仓库根或安装环境中（源码树内运行请确保 `PYTHONPATH=<仓库>/src`）：

```bash
python -m boardwise.assembly3d \
  --board-a MCU控制板_3D.zip --board-b 功率板_3D.zip \
  --name-a MCU控制板 --name-b 功率板 \
  --gap-mm 5.0 --top-z-a 0.0 --clearance-mm 0.0 \
  --parts-a parts-mcu.json --parts-b parts-pwr.json \
  --self-mate CN2 \
  --step-mm 0.1 --out-dir out_asm3d
```

完整参数：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--board-a` / `--board-b` | 必填 | 下板/上板 `.obj` 或立创 `.zip` 路径 |
| `--name-a` / `--name-b` | `下板` / `上板` | 报告与标注卡使用的板名 |
| `--gap-mm` | 必填 | 板间距 `S`（mm）：下板顶面到上板朝下面净距 |
| `--clearance-mm` | `0.0` | 安全净隙 mm；>0 时同时报 `clearance_deficit` |
| `--dx-mm` / `--dy-mm` / `--rotate-b-deg` | `0` | 上板 X/Y 平移与绕 Z 旋转（deg） |
| `--flip-b` | 关 | 上板绕 X 翻转 180° 后叠合 |
| `--top-z-a` | `0.0` | 下板顶面局部 Z |
| `--z-bot-b` | 自动实测 | 手动覆盖 B 基板下表面局部 z |
| `--parts-a` / `--parts-b` | 无 | 器件位号 JSON 文件路径 |
| `--self-mate` | 无 | 自配对豁免位号（如 `CN2`），记入 `excludedPairs` |
| `--exclude-pair A:B` | 无（可多次） | 显式排除指定对，记入 `excludedPairs` |
| `--step-mm` | `0.1` | 局部精算步长 mm（可选 `0.05`） |
| `--match-radius-mm` | `8.0` | 壳体匹配位号最大半径 mm |
| `--out-dir` | 必填 | 产物输出目录 |
| `--max-render-tris` / `--html-max-tris` | `60000` / `120000` | 渲染面数与 HTML 内嵌面数上限 |
| `--no-html` / `--json` / `--fail-on-collision` | 关 | 跳过 HTML / stdout 只输出 JSON / 碰撞时退出码 2 |

**退出码与输出**：
- 正常完成（含发现干涉）退出码 `0`，`verdict` 为 `"collision"` 或 `"clear"`。
- 显式传 `--fail-on-collision` 且 `verdict == "collision"` 时退出码 `2`（产物照常全部落盘）。
- 输入文件不存在、损坏 ZIP、格式错误等退出码 `1`，原因写入 `stderr`。
- `--json` 时 `stdout` 只输出 JSON 报告对象；默认打印精炼中文摘要。

## 5. 产物清单与怎么看

| 文件 | 用途 |
| --- | --- |
| `assembly-3d-interference.png` | **1800×1250 真 3D 斜轴测总览报告图**：左侧真 3D 网格实体（下板深绿、上板「玻璃透视板」显示实体侧壁与清晰外轮廓而不遮挡层间红块，碰撞器件鲜红+深色描边，最多前 6 对拉引线到白底红框中文标注卡：插入深度、超净高、S 需调至、重合宽×深与面积）；右上「最大干涉处俯视叠合放大图」（真实三角网格 XY 投影：A 浅蓝、B 浅橙、实测重叠区鲜红无缝填充 + 宽/深双向尺寸箭头 + 相对下板原点坐标）；右下「侧视高度剖面图」（下板顶面基准线、上板底面线、A/B 碰撞件真实 Z 区间条、交集红带、净距 S 与重叠 Δh 双向箭头） |
| `overlap-<labelA>-vs-<labelB>.png` | 最多前 6 对，每对一张 **1400×1000 局部 3D 特写**：相机拉近框住碰撞两器件及周边约 15 mm，周边器件淡色参照，碰撞件与交集区鲜红高亮，标 插入深 / 超净高 / 建议 S / 宽×深 / 最小挪位方向 |
| `assembly.obj` + `assembly.mtl` | 合并 3D 模型：下板原始顶点 + 已应用装配变换的上板顶点（索引偏移正确）；碰撞相关三角面单独放进 `o COLLISION_...` 组并 `usemtl collision_red` 鲜红色（基板只把碰撞点附近面染红），**总面数严格等于两输入面数之和** |
| `assembly.glb` | glTF 2.0 二进制（合法 header + 4 字节对齐 JSON chunk + BIN chunk，PBR `baseColorFactor`：下板绿、上板蓝、碰撞红，doubleSided） |
| `assembly-viewer.html` | **零外部依赖、零联网**单文件 WebGL1 交互页（不含任何 `http://`/`https://` 引用）：左键旋转、滚轮缩放、右键平移；`显示下板` / `显示上板` / `高亮碰撞部位` 复选框；`默认斜视` / `顶视` / `前视（看层间高度）` 预设按钮；**`板间距 S（mm）` 滑块 + 数字框实时改变上板 Z 平移 `dz` 并显示预计算 S 档位干涉数对照**；网格以 base64 紧凑编码（3×float32 位置 + 3×int8 法线，16 字节/顶点）在页面内解码为 TypedArray 上传 GPU |
| `assembly-interference.json` | 完整机器可读报告（全部 mm/mil 指标、变换参数、面数/壳体/耗时统计、`excludedPairs`、`warnings`、产物路径） |
| `assembly-interference.md` | 中文人类可读报告（含汇总、变换表、干涉明细表：位号/深度/净高缺口/建议 S/宽×深/面积/坐标/最小挪位建议、`excludedPairs` 披露、产物查看建议） |

## 6. AI 使用流程（审查线标准闭环）

1. **取模型**：从立创在线工程导出两块板的 3D `.zip`（或已有离线 `.obj`），拿到器件位号中心坐标清单（可从工程 BOM/坐标导出整理成 `parts.json`）。
2. **定装配参数**：确认两板是默认原点对齐还是需要 `dx/dy/rotate-b-deg/flip-b`，确认板间净距 `S`（如板对板座标称叠高 5.0 mm），确认连接器自配对位号（如 `--self-mate CN2`）。
3. **跑工具**：执行 `python -m boardwise.assembly3d ... --out-dir ...`；批量脚本检查可加 `--fail-on-collision` 与 `--json`。
4. **先读 JSON/MD 数值结论**：核对 `verdict`、每对 `maxPenetrationMm` / `clearanceDeficitMm` / `requiredGapMm`、坐标与排除项。
5. **亲眼审 PNG（AI 必做）**：用读图工具打开 `assembly-3d-interference.png` 和至少一张特写 PNG，逐处核对「是什么位号、怎么撞的、红区位置和网表/坐标对不对得上」。
6. **把证据发给用户 / 交用户复核**：
   - 发 PNG（总览 + 特写）告诉用户干涉范围与超出板距多少毫米；
   - 把 `assembly-viewer.html` 发给用户，让用户自己在浏览器里旋转、切换上下板、拖动 `S` 滑块看两板分开/靠近，确认「到底是不是 AI 搞错了」；
   - 需要专业 3D 软件细看时提供 `assembly.obj`/`assembly.mtl` 或 `assembly.glb`。
7. **迭代验证**：用户或 AI 调整布局/加高板距后重跑，直到 `verdict == "clear"`（必要时保留合理 `clearance-mm` 安全净隙）。

## 7. 性能与已知边界（诚实说明）

- **速度与内存**：OBJ 流式解析 + `array('f')/array('i')` 扁平存储 + `1e-3 mm` 量化并查集；检测只在候选对 XY 重叠小矩形内按步长采样并用局部三角形哈希桶加速，毫秒级/对。整板 40 万三角面时瓶颈主要在一次性 OBJ 解析与量化合并（秒级~十几秒级，远低于历史「每次重算好几分钟」）。
- **面片材质法线约定**：区间法依赖 OBJ 三角形绕序基本朝外（`nz` 符号代表外法线）。若个别壳体法线整体内翻，底/顶开口扫描可能漏掉局部极薄区间；工具对开口尾段采取「宁缺勿假」策略（不输出未闭合尾段），因此不会把开放边翻转成跨空腔假重叠。
- **斜向分离估算**：`suggestedMinShiftMm` 按 XY 包围盒四条边快速估算最小单向分离平移（只移动 B 侧该对象），不等于最小欧氏距离向量；斜摆件真实重叠轮廓请看 PNG 右上真实网格投影与特写图。Z 向加高板距的精确缺口以 `requiredGapMm` 为准。
- **采样离散性**：XY 步长默认 `0.1 mm`，极细小且宽度 `< step_mm` 的针尖若恰好落在采样网格间隙可能漏检；对细微引脚/尖刺结构可指定 `--step-mm 0.05`。面积与跨度按采样网格统计，边界误差量级为单格尺寸。
- **渲染深度**：3D 图采用三角形深度排序 painter's algorithm（非逐像素 Z-buffer），极端交叉穿插大面的前后遮挡顺序可能有局部近似；红色碰撞高亮与玻璃透视上板专门为看清干涉而设计。HTML 与 GLB/OBJ 在 GPU / 3D 查看器中使用真实 Z-buffer 渲染，可做无遮挡精确复核。
- **非 Windows 环境**：主渲染走 Windows GDI（微软雅黑中文抗锯齿、64 位句柄安全 `argtypes/restype`）；非 Windows 自动退回纯 Python 像素光栅兜底（能出图与几何标注，但中文使用块形近似字形，正式中文报告建议在 Windows 上生成）。
