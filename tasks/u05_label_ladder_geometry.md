# U-05-geometry / 小 grid 的 label 直出臂长

> 状态：主代理验收通过，待提交。只延长小 grid 的直出候选，不改折形、拒因、阈值或布局关系。

## 前因

`evidence/u05/recon.md` 证明 grid=2.5 的 lattice 残差全零，真拒因是 USB1.B6 的
local-label 候选被文字间距门槛清空。进一步实测推翻了侦察时“扩折形”的预测：原输入的
三折形全部因竖直 middle run 被 534 拒绝，真正不足的是直出长度——12×2.5=30，而原输入
需要约 58.32。

## 实现

`_local_label_paths` 按调用时的 `LOCAL_LABEL_RUNGS × 5 / grid` 扩直出档，保留旧直出为
前缀，120 档封顶；折形仍为旧 1/2 档。grid=5 序列不变，534 的四档 legacy replay 也不变。

## 文件域

`drawcompiler.py`、新 `test_u05_label_ladder.py`、`test_u05_page_disclosure.py` 的失败控制
输入与本文件。页级披露改由侦察已实测的 grid=10 lattice 拒绝覆盖，原 grid=2.5 改钉成功。

## 验收读数

- U-05 + 534 + 548P116：**16 passed, 1 skipped**；replay/provenance：**7 passed**。
- 原 CH343 grid=2.5：`ok=True`、8 页；grid=5 的八个旧几何 hash 不变。
- grid=5 的 34 候选序列 SHA-256 保持
  `319800ebbaed3004d9a677a491400a936d85aa15b4faec7bf186f84330ebe97d`。
- 三项变异均先红并 cp+SHA256 恢复：撤直出扩展=2 failed；参考 grid=10=1 failed；
  取消 120 档上限=1 failed。恢复 hash `019EE7BB…FB954`。
- 八页渲染联系表与首选页 USB/CH343 放大图均主代理亲眼检查，无新增文字/导线干涉，
  四岛在框内，标题栏禁地未碰。证据：`evidence/u05_geometry/`。
