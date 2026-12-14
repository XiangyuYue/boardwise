# 711C — `_route` 在候选生成时消除近零段

## ① 前因后果

711B 的 after 失败不是单纯路径选择问题：`islandlayout._route` 的 Z 形候选可
把 detour 放在终点旁 0.5，生成 `(detour,end)` 近零段，after 用
`patchpin.SAME_POINT=0.5` 拒绝。真实探针显示 LED_K 的 `start=(-45,-10)`、
`end=(-180,-140.5)`，选中 `detour=-180.5`，产生近零横段。不能在 before
删点或改容差；应从候选生成处禁止。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `islandlayout.py` 派单前无未提交改动，SHA：
  `7D84DF75D748DE9C02680EBCD5D7196252B63D0453F425A994ACACDC9FFD8DDF`。
- `test_530c_island_routing.py` SHA：
  `E5900BEA6D216355B2F5B6CC3E8E8C4F680F3A6B99FB576C0A317D7DBDB83102`。
- 已备份至 `.tmp_711c/backup/`。711A 的 offline 集成已完成，711B 的 U4
  bottom 与 before 零长度仍是待验现场。

## ③ 文件域与禁触清单

允许：`src/boardwise/engines/islandlayout.py`、`tests/test_530c_island_routing.py`、
本任务书、`evidence/711c/`、`.tmp_711c/`；主代理验收后登记 TASKMAP。

禁止：moveblock、agentadjusted、drawcompiler/pagecompiler/placement、LayoutPlan
文件、fixtures、test_doc_claims、owner、其他线测试和文档、真机/daemon。
不得删除 before 的点、放宽 SAME_POINT、手写 after 或新增第二套路由器。

## ④ 交付物与验收

- `_route` 在生成 Z 形 detour 前，使用现有 `patchpin.same_point` 排除会让
  start/end 形成 ≤0.5 近零段的候选。start/end 的另一合法 detour 应继续被选中；
  只有近端 detour 时返回 None，不返回近零路径。
- 新回归必须构造直接 L 均被本体挡住、近端 detour 最短但非法的输入：
  有替代 detour 时选中它；只有近端 detour 时返回 None。断言不是仅看数量，
  还要逐段证明无 SAME_POINT 近零段，且路径仍正交、start/end 不变。
- 聚焦：`test_530c_island_routing.py`、相邻 island/route 测试与 owner/layer 必要项，
  basetemp `.tmp_pt_711c`，不跑全量。改 islandlayout 后按仓库要求重录引擎证据
  （548P126 replay、631b provenance、620a/618 邻域，若适用）。
- 至少两项变异先红：去掉近端过滤；把它误用于 start 与 end 双侧/错误坐标。
  恢复 cp+SHA。主代理独立复验并重跑 U4 bottom 的 compile 与 after。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| Z 形近端 detour | start/end 近零段过滤及替代/None | 不放宽 LayoutPlan/move-after 容差 |
| 其它路由形态 | 原候选/排序/负例不变 | 不重写路由器或加新搜索层 |
| U4 bottom | 重编 before 无近零段再评 after | 不承诺整页或视觉自动通过 |
| 多板/CBB/真机 | 未覆盖 | 不连接或写入 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得删 before 点、调宽断言、
skip/xfail、复制 router、格式化他人 hunk 或把 None 改成必然成功。长命令带超时，
交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_711c/` 或 `evidence/711c/`。主代理负责
关键 diff、独立测试/变异和 U4 bottom 重编/after/视觉。

## 主审结果

近零守卫通过：17 专项、154 邻域、24 引擎证据，两项变异均 1 failed/16 passed。
重生成 before 的 LED_K 已无零段。after 被既有 `(560,425)` T 迁移拒绝，未做视觉。
`test_620a` 的 pagecompiler hash 红项归其他线，已披露。详见 MAIN-ACCEPTANCE。
