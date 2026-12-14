# 711F — 输出滤波 serviceGroups 合同核查

## 目标与结论

尝试把 C11/C13 作为 `secondary_output_filter` 联合座位组，让 C13 自然回网格。
编译拒绝：`C11 resolves to 0 host part(s) on its rail net(s)`。不得把 from 改成
其它信号网凑过，因为那会改变真实电气关系。此路径停止。

## 边界

锁、T 移动组、serviceGroups 均未形成合法路径。后续不得继续用同类声明试错。
下一步只在已有合同能明确表达输出滤波座位时继续，否则转其它可验证能力。
