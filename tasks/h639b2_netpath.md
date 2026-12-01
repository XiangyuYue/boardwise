# H639B-2 / netpath 消费非直线弦

> 状态：消费半条主代理验收通过，待提交。

文件域：`core/netpath.py`、新 `test_h639b2_netpath.py` 与本文件。共享合同已在 6c794e0
落地；本批不改 measure 的弧弦统计、EasyEDA ARC、fixtures、真机或 git（主代理提交）。

验收：只有弧弦时 CONNECTED→INDETERMINATE；另有真实直线路径仍 CONNECTED 且披露 unknown；
普通直线不变。两项变异分别验证“弦不能进图”和“负结论必须升级”，550/netpath/KiCad
聚焦全绿。
