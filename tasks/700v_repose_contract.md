# 700V：move-block v2 单器件旋转合同与两个消费者

> 状态：**shared 旋转集成完成（离线/fake 边界）**。ChangePlan v2、700V2 离线 after、
> 700V3 fake live、700V3A 兄弟线安全与公开文档均收口；最终完整聚焦
> **615 passed in 23.87s**。证据：`evidence/700v/CHECKPOINT.md`、
> `evidence/700v2/MAIN-REVIEW.md`、`evidence/700v3a/MAIN-REVIEW.md`。
> 真机、P5、镜像、多器件和发布验收仍未做。

## ① 前因后果

700U 已证明 U4 单纯 `(0,-50)` 平移会把 FB_SENSE 与 LED_K 短接；REF/CATHODE 同侧同高，
必须改变器件姿态或分侧引出线关系。现有 `sch.modify_primitive` 已支持普通器件 rotation，
但 `PlanMove` 只有 `to.x/y`，`from.rotation` 仅用于 stale 检查，moveblock、after-proof 和 apply
都假设旋转不变。用户 2026-12-03 明确“那你先修改好吧”，授权先补受守卫旋转能力。

本批是 `tasks/shared-platform.md` 的 shared 集成批，不是 P5 算法批。目标是让**一个未镜像
普通器件**在现有 move-block/after-proof/fake apply 链上完成显式旋转，旧 v1 行为完全不变。
真实 P5 的 U4 评估必须另批进行；本批只用合成、非镜像、非真实工程夹具。

## ② 当前树状态

- HEAD `80d31f2`，`main...origin/main [ahead 29]`，混合未提交。700A–U 与其它线改动都保留，
  不得 checkout/restore/格式化或把他人 hunk 当本批。
- 用户文字补充规则：位号、网络标签、电源网名、R/C/L 值和芯片文字不删；其它文字可删也不能
  掩盖短接。本批不删任何文字，不用文字可见性绕过检查。
- 基线备份 `.tmp_700v/baseline/`，当前 SHA-256：
  - `changeplan.py` `6322C16F6ACC0B99D09193DD7F33E8188CD5F888DD0F25A2567DB8CC50CFAE69`
  - `moveblock.py` `99DF86F3BB837EA485199914AF8D998FDEA05483E6C613F5D9A21262FD963BB8`
  - `agentadjusted.py` `8FF4467F7365B64F303E3D67CFE334CABCBDD535DCBA06DD0398CD703EB36200`
  - `cli.py` `FFE6A44FCA7F3D63004BD41BC20421D10E59AC7401F928F6127159108E48CD42`
  - `draw-agent-assets.md` `C6EEAD23B8FC62D6B3EDD21B6AD0B17502D9DF5A3909B0438EDA9DDEEB2629C8`
  - `draw.md` `449D3AD326E0F2587D3614D7D47C6D472FDEBB9A7DC95135EE40B6A839A384F7`
  - `shared-platform.md` `DD631E79324B55E8FD36C8DBAB6532505C5D4E3B2DEABC51A214E358C818BC39`
  - `test_doc_claims.py` `5CF0EF96F34E9A2B59DDD1B092E6090F49F89982286F31812A98F4FC9E940224`
- 既有事实：`core.geometry.transform_point` 是 LayoutPlan/file 的 CCW 角；`engines.draw.editor_pose`
  是 file→宿主 API 的唯一转换。不得把宿主角直接当 file 角，也不得新增第二套角度换算。

## ③ 文件域与禁触清单

允许修改：

- `src/boardwise/core/changeplan.py`：v2 行合同、reader/builder/序列化；
- `src/boardwise/engines/moveblock.py`：旋转后的 pin/wire/target/after/postcondition；
- `src/boardwise/engines/agentadjusted.py`：工作单可选 `toRotation`；
- `src/boardwise/cli.py`：仅限 move plan/apply 的 v2 必要段；
- 新建 `tests/test_700v_repose.py`；
- `docs/draw-agent-assets.md`、`docs/draw.md`、`tasks/shared-platform.md`、
  `tests/test_doc_claims.py` 的对应公开合同与声明钉；
- `.tmp_700v/**`、`evidence/700v/**`、pytest 独立 `.tmp_pt_700v*/`。

禁止改其它既有文件，尤其 connector/dsh-plugin/Rust/build/lib/contracts/fixtures/review 规则/
drawcompiler/pagecompiler/islandlayout/readability/700A–U 证据/P5 输入/其它 tests。不得新增
第二套模型、布局器、router、执行器、CLI 命令/参数或 DSH 工具。不得改 connector，因为现有
`sch.modify_primitive` 已有 rotation 写口。

禁止 git 全写、删除/移动、daemon/bridge/EDA/apply 真机/native 捕获、全量 pytest、额外代理、
workflow、`recompile-with-locks`、自动拆合岛、姿态梯/路由梯/评分器。变异用 `cp` 备份并 SHA 恢复，
禁止 `git restore`、`rm`、`unlink`、自动清理临时目录。

## 公开合同（本批必须先钉住）

1. `PlanMove` 增加 `move_version`（程序默认 1）和可选 `to_rotation`。旧 v1 JSON 不含
   `moveVersion` 或 `to.rotation`，字典、字节、pre/post 文案、CLI 和 apply 调用序完全不变。
2. v2 行显式写 `moveVersion: 2` 与 `to.rotation`；from/to 的 rotation 都是 **LayoutPlan/file 角**。
   只接受 0/90/180/270（等价模 360）且实际改变旋转；拒绝 bool、NaN/Inf、非 90 倍数、未知版本、
   目标 mirror 键、多个 move 行、同角伪 v2、缺失目标角。v1 出现 `to.rotation` 必须拒绝。
3. 工作单增加可选 `toRotation`（file 角）。只有单器件、未镜像、带 afterInput 时可写；
   `(dx,dy)=(0,0)` 仅在实际旋转时允许。无 `toRotation` 的旧工作单逐字节不变，零位移仍拒绝。
   v2 的 `attachmentDecisions` 可以为空（仅当没有受影响附件），旧空表拒绝不变；afterInput 必填。
4. v2 只允许附件 `keep`；`move-with-group`、镜像器件、多器件 repose、直接脚附件、受影响线
   junction 继续具名拒绝。无附件 v2 也必须有有效 after-proof 才能 apply，不能绕开 700R 守卫。
5. pin 以实测当前 tip 和器件原点，按 file 角差绕原点旋转，再施加 dx/dy；复用
   `core.geometry.transform_point`，不得发明另一套旋转矩阵。目标 body/bbox 和 part-owned text
   同样投影，缺坐标/镜像仍拒绝。
6. live 边界从 geometry raw rotation 转成 file 角做计划；写 apply 时经 `editor_pose()` 转回宿主角。
   v1 的 raw rotation 读取与调用序不得改变。90°/270° 必须有方向负控。
7. 回退：不产生 `toRotation` 即回到 v1，无迁移、无数据库、无旧计划重写；connector 不 bump、不发布。

## 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 未覆盖 |
|---|---|---|
| v1 平移 / v2 旋转 | v1 旧字节与 fake 调用序；v2 单件旋转+可选平移 | 多器件 repose、同角 v2、隐式版本均拒绝 |
| file / host 角 | file CCW 0/90/180/270；live fake 经 editor_pose | 90°/270° 不得转反；不得再建换算函数 |
| 镜像 | 仅 unmirrored 正例 | mirror=true、to.mirror 一律拒绝，不声称支持 |
| 附件 | 无附件 v2 + keep 正例；旧 v1 两种形状回归 | move-with-group on v2、直接脚附件、junction 拒绝 |
| 离线 / 在线 | 离线 round-trip+after-proof；fake live plan/apply | 真机、保存、关闭重开均未覆盖 |
| V3 / V4 | 仅 fake API 形状 | 不声称任一真实宿主已验收；V3 已停止支持 |
| `.epro2/.eprj2/.eprj3` | parser 未改，未覆盖 | 不得声称容器兼容完成 |
| 单/多板 | 单页合成几何 | 多板未覆盖；重复 PCB 双审与分歧库串板不在本批改变或验证 |
| 普通器件 / CBB / netflag | 单个普通未镜像器件 | CBB、netflag repose 未支持，不得泛化 |
| 两个消费者 | ① LayoutPlan after-proof；② fake live plan/apply | 旧 review/edit 无新键、无新动作、verdict 不变 |

Negative control 至少包括：v1 出现目标角；v2 多器件/镜像/非 90 倍数/同角；空 afterInput；
v2 move-with-group；90° 与 270° 方向相反；目标占位碰撞；旋转后异网短接/未声明 T/文字压件；
缺 proof 零写；错误宿主角回读不保存；旧 v1 不新增任何键或 bridge 调用。

## ④ 交付物与验收

1. 先让新测试在未改生产上针对因果项先红，再实现。保存 first-red 原文，不能用旧测试恒绿冒充覆盖。
2. 合同/reader/builder：v1 冻结 fixture 字典与字节不变；v2 round-trip 保留版本与目标角；
   上述非法形状全部具名拒绝，程序构造与 JSON reader 同责。
3. moveblock：用非对称 pin 证明旋转后的真实 tip、wire pointsAfter、目标 bbox、文本 bbox/anchor；
   `review_move_after` 比较全页 pin 分区/wired 状态并继续跑全部 hard 与显式 180° 检查。
4. 工作单/live planner：toRotation 单件零位移可生成，file↔host 转换只在 v2 边界发生；
   无 toRotation 的旧工作单和 live 调用序完全不变。after-proof 对无附件 v2 也必需。
5. fake apply：断言普通器件写参包含经 `editor_pose` 换算的 rotation；回读换算成 file 角后满足
   postcondition；错误角度、错误 pin、短接、缺 proof 均不保存。无旋转旧 fake 不写 rotation 键。
6. 文档：更新 `shared-platform.md` 的本批合同/矩阵、`draw-agent-assets.md` 的能力与边界、
   `draw.md` 的公开说明和 `test_doc_claims.py` 对应钉；append 后 `grep -c` 防双执行。
7. 聚焦测试至少：新测试、037、700R/S1/S2/T after-proof+attachment apply、agentadjusted、591、
   053B、540 CLI、owner/rules、doc claims；独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
8. 至少两项生产变异必须让对应新测试先红，再 `cp` 恢复并核 SHA。建议：目标角不参与 pin 投影；
   apply 不写/错写 rotation 或 v2 缺 proof 守卫被移除。主代理会独立复验，不接受仅自报绿。
9. 证据 `evidence/700v/`：公开合同摘要、first-red/聚焦/变异日志、两个消费者结果、最终 SHA、
   未覆盖项。无真机图片时必须写未验收，不得称 P5 已推进或可交付。

## ⑤ 纪律与红线

shared 改动不得夹带 P5、布局/路由算法、review verdict、网表/NC、页框、阈值或文字删除。
shared 不 import review/draw；draw 消费者可以复用 shared。不得让 `changeplan.py` import
LayoutPlan、moveblock 或 editor_pose；角度转换只能放在 draw/live 边界。
不得为了让测试通过而删改宽旧断言、skip/xfail、隐式接受未知键、把 90° 当 270°、或绕过 after-proof。
同一拒因两轮无新证据、超预算或需要镜像/多器件/第二执行器才能继续时立即停止交接。
真机、P5、git、发布、移动/删除和任何额外文件域均需再次确认。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 40 步或 30 分钟，先到先停。
交回不超过 2000 字，详细日志落 `.tmp_700v/`：实际 diff 文件、合同要点、命令→汇总行、
两个消费者读数、兼容矩阵逐项证据、两项变异红项与恢复 SHA、未覆盖项。超预算或存在本批红项时
只能交停止/未验收，不得写“完成”。主代理负责关键 diff 亲看、独立变异与最终验收。
