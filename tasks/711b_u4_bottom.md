# 711B — U4 bottom 反激候选与 after 受阻

## 目标与边界

711A 的 moveblock 路径失败表明当前 combined 几何不能靠平移修复。此批改回
PresentationSpec：仅把 TL431 attachment 从 top 改 bottom，并重编。禁止继续
移动 off-grid D3、扩页框、改网表、放宽零长度或阈值。

## 实际过程

- `secondary_off` 的偶数步 part-first 链先被现行编译器拒绝；尝试把 C13 放入链尾
  又重复 SEC_GND，故最终改为从原边 `SW` 起的 net-first 链，网表未改。
- U4 bottom 后整页仍有 6 个硬错和 11 次交叉，首项 SEC_SW 穿 C11。
- 用 T1/U5 `(0,5)` 网格移动与 SW/SEC_SW/LED_K 三条显式路径，逐一修正真实锚点
  和附件 keep 集合。

## 最终阻断

原始 LED_K 在 `(534.5,304.5)` 与 `(535.0,304.5)` 间有 0.5 单位，生产
`patchpin.SAME_POINT=0.5` 将其判为零长度线，after-proof 在评估新路径前拒绝。
不得以删点、改容差或手写 after 替代。此批不做视觉或交付。
