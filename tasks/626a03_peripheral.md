# 626A-03 / 全连接多脚外围件

> 状态：**停止 / 未验收，已回滚**。文法与机器闸通过，但两个候选视觉均因 Q1 文字/旗标重叠判废。

## 来源

`outputs/hole626/TRIAGE.md`：P6 三脚件接核心 VCC/GND 与 P6b 全不接核心时，角色和约束
相同。676 已把未绑件具名，但真正修复需要角色与布局消费，并过图形三关。

## 本批边界

允许：`ic_periphery.py`、`drawcompiler.py` 的既有角色表、`test_626a_grammar_gates.py`、
`test_676_periphery_roles.py`，以及本批新测试/证据。不得改 placement、路由阈值、其他
文法或 fixtures；不真机、不 git（主代理验收后单独提交）。

## 判据

- 仅模块内、非 core/freeParts、SymbolProfile 已知、**全部引脚都有网络**、且连到至少两个
  不同核心脚网的多脚件，绑 `role=peripheral` 与 `near(core)`；不推断 switch/driver 等功能。
- P6/P6b（同拓扑不同器件名）结构相同且 Q1 均出现；全不接核心的多脚件不绑。
- 626A 的 J5 只声明 3/4 引脚，继续具名拒绑，不许被新角色吞掉。
- 复用 `owned-branch` 检查其电源/地连接，不新增空义务类型。
- 编译候选 `ok=True`，逐脚连通与渲染视觉均通过；任一失败即回滚停止。

## 验证

聚焦 626a/676/098/628B 角色检查与编译回归；至少两项变异先红后 cp+SHA256 恢复；
drawcompiler 改动后重录 replay 并跑 620a/618。交卷带真实汇总行、候选路径和视觉结论。
