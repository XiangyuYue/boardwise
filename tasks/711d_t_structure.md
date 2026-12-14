# 711D — `(560,425)` T 参与者的结构阻断

## 目标与结论

用生产 `resolve_group/check_grid` 判断是否存在能覆盖该 T 全部参与线的移动组。
结论：没有。T1 可移动，但 D3、C13 及 T1+C13 均不在 5-unit 网格；after 又要求
该 T 的全部参与者唯一重证。此路线停止，不再尝试 delta 或删除 junction。

## 证据与下一步

- `evidence/711d/t-participants.json` 记录各组网格结果与 `(560,425)` 的
  SEC_GND junction、segments[8]/[9]。
- 下一步只能由 PresentationSpec/摆放器改变参与者的座位和路由，重新生成 before，
  不能继续用 moveblock 修补当前几何。
