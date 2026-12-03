# 700H：mainPaths chain attachment 局部布局合同

> 状态：部分成立，未验收。合同与侧移座位使70单位T几何成立，但实际链序仍画出125且整页包块超界；700I 只修阅读链序，包块另批。禁止绝对坐标，不改分岛/网表/V4。

## ① 前因后果

700G 证明 mainPaths 不触发 series V4，但 U4 的8个合法姿态穷尽后 FB_SENSE 最短仍116（理想T=70），因为 U4 作为 anchor 被放在分压中点轴上；只搜姿态无解。侦察结论是需要显式局部布局关系，证据 `evidence/700g/REPORT.md`。本批在现有 `mainPaths` 条目增加可选 `attachments`：`{"part":"U4","pin":"REF","side":"right"}`，含义是 U4 本体位于该阅读链右侧、REF 朝链接入。它是阅读关系，不是坐标/pose锁；编译器仍从 profile 推姿态、原点、导线、文字和旗标。只有写 attachments 才启用新行为。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；他人 flyback/drawexplain/circuitsemantics/dsh-plugin/docs/tests/tasks 禁触。
- `presentationspec.py` 基线 `9337fa0819cf4a76360f327ef41cac9b74f9a6b925024644d72cd7678a52e6cd`。
- `islandlayout.py` 为700B/D/F，SHA-256 `0e01b5cfd3e98f13c6f5c1a81b705326acada45a32339f5c2ad1a94ede121f2e`；`islandcompile.py` 为 `06c1599a33b918063cc3cc7b04aa46df379874cc1e1331963c9066d19172cd03`。
- 700F 通用 series 消费聚焦 **131 passed**；700G 姿态最优仍116，不当作质量基准。

## ③ 文件域与禁触清单

实施代理可改仅限：

- `src/boardwise/core/presentationspec.py`（PresentationPath 的可选 attachment 数据合同）；
- `src/boardwise/engines/islandlayout.py`；
- `src/boardwise/engines/islandcompile.py`（仅传递 presentation.main_paths）；
- `src/boardwise/engines/drawcompiler.py`（仅 attachment 的跨文档引用校验，不改搜索/权重）；
- `docs/draw.md`；
- 新建 `tests/test_700h_chain_attachments.py`；
- `.tmp_700h/**`、`evidence/700h/**`。

禁止改 islands/archipelago/pagecompiler/placement/readability、其他 src/tests/docs/contracts/fixtures/connector/dsh-plugin/tasks、700A–G 证据/P5输入。禁止 git、删除、daemon、真机、全量；不得新增第三套分组模型/builder/router/placer，不改 seriesBranches/V4/ROLES/kind/阈值/页框/全局权重。

## ④ 交付物与验收

1. 先 cp+SHA 备份本批源文件；新测试在未改生产上先红。`PresentationPath` 增加默认空 `attachments`，每项封闭三键 `part/pin/side`，side∈left/right/top/bottom；无 x/y/rotation/mirror/offset/gap/points。缺省/[]不序列化，旧文档 digest/几何不变。
2. 跨文档校验：attachment part 必须存在且在链所属岛；pin 必须属于该件且在 profile 中存在；该件在链网上必须能确定唯一附着网（P5 的 U4→FB_SENSE），多候选/无候选具名拒绝。链仍限本批可证明的形状：fromNet→parts[0]→middleNet→parts[1]→toNet，恰好两件且全在同一岛；跨岛、循环、重复 attachment 具名拒绝。
3. 只有含 attachments 的 mainPaths 才进入新局部路径：复用 700F 的 service 父节点/middleNet/顺序逻辑摆两件链；再为 attachment 选择**面向链的合法姿态**并把该件落在声明侧，使其附着脚在链中点 T 接入。位置由链脚点、profile pin/body 和合法姿态推导，必须在最终文字/旗标/布线计算之前完成，不是事后手改 plan。
4. 先红/正例：P5 feedback 的 R7/R8 同列竖向，U4 位于链右侧且 REF 朝左，FB_SENSE 为 R7.2→U4.REF→R8.1 的 T 形连接，trunk=70，crossings=0，U4 body 不被 FB_SENSE 穿过，hard=[]；逐脚32/14/0NC一致。
5. 负控：无 attachments 的 mainPaths（含700G基线）parts+segments/geometry逐字节不变；无效 side、未知 part/pin、附着网歧义、跨岛 attachment 具名拒绝；不能只把 U4 旋转而仍留轴上（700G 的116不得冒充成功）。
6. 新建 `evidence/700h/p5.single-group.functional.attachments.json`：在700G mainPaths规格上仅给该链加 `attachments:[{"part":"U4","pin":"REF","side":"right"}]`。保存语义说明。重跑五岛与正式 page_box 整图、独立32脚审计和SVG；不转 agent-adjusted。
7. 聚焦：新测试 + 700F同集（含700E、548b、620a/618、548d两岛）+700B/D邻域，独立 `--basetemp=.tmp_pt_700h`；另跑 owner/layer/doc-claims必要测试，不跑全量。
8. 两项变异：删除 attachment 座位消费 → U4回轴上/测试红；删除链 service 转换 → R8回横放/测试红。cp+SHA恢复。保存修后渲染，主代理逐岛视觉后才决定本缺口是否关闭。

## ⑤ 纪律与红线

语义归属优先，attachment 只描述宿主与链的关系，不为算法改分岛。复用现有 service/route/gate，机器与视觉不互替，automatic 与 agent-adjusted 不混。不得改宽断言、skip/xfail、隐藏文字、放页框或改网表凑过。单进程带 timeout；不真机、不 git、不删除、不派下级、不用 workflow。相同拒因两轮无新证据即停。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，交回≤2000字：合同与消费者diff、先红/两变异、R7/R8/U4几何与70单位T证据、整图32脚读数、旧基线计数、渲染路径、未覆盖项。没有70单位T、整图或渲染只能交部分/停止，不能写 P5 完成。
