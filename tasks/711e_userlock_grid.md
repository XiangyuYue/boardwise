# 711E — `userLocks` 对 island_page 的网格对齐核查

## 目标与结论

尝试用合法 `userLocks` 把 C13 锁到 `(580,400)` 回网格，继而覆盖 T 全部参与者。
实测 `rejected.layout.json` 中 C13 仍为 `(580,398)`，正常编译硬错由 6 增为 7。
`islandlayout.py` 没有任何 `userLocks` 读取，故 island_page 不支持这条对齐路径。
停止，不写成已生效。

## 边界

- 不把 `userLocks` 当成已落地的移动能力，也不继续改锁的 scope 碰运气。
- 下一步若要用锁，须先单独证明 island_page 的消费合同并明确批准扩展；
  若走 `serviceLayout`，必须先核其真实座位输出，不得混写成 userLocks 已生效。
