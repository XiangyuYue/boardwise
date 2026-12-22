# 717J — 竞品机制 × Boardwise 优势对照

## 结论

可借鉴的是**关系推导、首次适配、成功登记和局部回退**；不能宣称竞品有全局联合求解，也不能宣称它已把旗标、标签和实际文字包络放进同一碰撞账本。Boardwise 的发挥点是把这种决策顺序与自身的语义合同、真实文字度量、独立 readability、逐脚回验和审计回退结合，形成通用机制，而不是模仿参考图。

## 机制对照

| 机制 | 竞品证据与边界 | Boardwise 当前基础 | 结合方式 |
|---|---|---|---|
| 关系→角色/朝向 | 共享网与引脚影响核心附件和朝向；普通网实线锚随声明序变化。完整分组/旋转算法仍未还原 | CircuitSpec/PresentationSpec 已有功能归属与 obligations；不从图片取角色 | 显式声明优先，网表关系只作可审计约束；歧义不做决定，不搬第三方 `ic/island` 对象 |
| 排序+首次适配+成功登记 | `0x1410AA3A0` 排序后逐项试位，`0x1410B6030` 从已占矩形边界生成候选，首个硬约束通过者登记；未观察到数值评分，未证明全类图元共用 | `_variants`/`_build_candidate` 已是确定性阶梯，readability/check_grammar 独立门禁，`layered_key` 字典序 | 新机制只作为 `_Placement`/`_Variant` 来源，仍走同一 LayoutPlan、门禁和排序；不引入第二布局器 |
| 局部回退改表达 | 一侧附件排不下可改短线+标签，满页换页/车道顺延有证据；精确阈值与触发不全，未证明全局重排 | `LabelFallback`、局部旗标修复、717G 过弯标签、717I 局部换座已有记录 | 建立有序、可审计回退梯，逐步声明语义不变量与可读性不变量；失败保留红项，不静默降级 |
| 文字/原生可读性 | 出线按字符数，标签在中点；符号 bbox 不含文字，文字是否参与碰撞 unknown | 已有真实文字包络、native-attr、`_reserve_local_label_box`、`_lead_lane_reservations` 与独立视觉 | 把本体、pin 通道、旗标/标签及**实际文字包络**纳入显式预约，候选硬拒绝并登记冲突对象；补竞品未证的能力，而非复制其盲区 |

## 明确不搬入的内容

- 第三方内部角色枚举、布局状态机、未证权重、样板坐标与图片相似度指标。
- “全局联合最优”“统一碰撞账本”“文字参与碰撞”等没有证据的叙述。
- 另一套 LayoutPlan、路由器、readability 或候选评分器。

## 唯一接入方式

新机制只产生 Boardwise 既有 `_Placement`/`_Variant`，继续走 `_build_candidate` → `readability.check` + `check_grammar` → `_record_built_candidate`/`rank_key`。语义输入仍只有 CircuitSpec/PresentationSpec，输出仍只有 LayoutPlan，决策写 notes/label_fallbacks/RejectedCandidate。没有机器可读记录的能力不算落地。

详细证据见 `reverse-mechanisms.md` 与 `boardwise-mechanisms.md`；unknown 保留，不补猜。
