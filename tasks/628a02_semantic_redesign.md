# 628A-02 / 反激功能子组与支路关系重构（阻塞立项）

> 状态：**架构阻塞 / 未验收**。不提交伪修复；现有生产算法保持 G2/G3 已验收状态。

## 已证不可复用路径

- `led-series/near/right-of/left-of/above`：114 体缘冲突或 201b 线长/净空回归。
- 全局 hard body 与 soft body：都改写 201b 的关系取舍与线长。
- 通用 `peripheral` 多脚件：文法可过，正式编译可过，两个候选均出现 GND/值/位号压字，
  视觉拒止。
- `panelGroups`：VOUT 多宿主脚，不符合“from 网唯一宿主脚”。
- `serviceGroups`：必须显式模块；当前 P5 组合进一步在 T_3W 姿态上 `layout-unsat`。
  它不是任意功能岛声明，不能拿来冒充反激归岛。

## 架构结论

当前布局器的 chain/branch 槽与全局代价模型，无法在不破坏既有取舍的情况下表达
R9 这类多脚功能支路及无源件归岛。下一步必须是独立设计：**PresentationSpec 功能子组声明 +
子组局部布局上下文 + 全图文字/旗标验收**，先走 shared 合同与集成锁，再写消费器；
不能继续加角色名、改权重或复用 serviceGroups 顶替。

## 已保留成果与证据

G2 有符号自由货架、G3 gndClustering、547 缺旗不拆网均已提交；G1 与 626A-03 已回滚并留
停止记录。证据：`evidence/628a02_led/STOP.md`、`evidence/626a03/STOP.md`、
`.tmp_628a02_semantic/`。本立项不代表反激 P5 已视觉通过；P5 仍按原 STOP 记录未验收。
