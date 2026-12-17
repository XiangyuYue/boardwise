# 可复现验证材料

本目录是文档声明测试使用的离线历史证据摘录，不是新一轮产品验收。保留报告、勘误、判定、断言读取的 JSON 字段和必要示意图；主机路径与长标识已做替换，部分日志只保留失败节点和汇总。历史记录内的本机路径与操作记录只说明来源，不是执行指令。合成回放及其输入在 `tests/fixtures/rc_replay/`，MCU 脱敏输入在 `tests/fixtures/mcu_synthetic/`。不需要复制个人工作区、`evidence/`、旧编译器备份或 `.tmp_068d1/`。

## Windows 离线复测

用 Windows 默认 Git CRLF 工作树检出；历史源码 SHA 对换行敏感，回放目录按字节保留。预先按项目开发说明准备 Python 环境（含项目开发依赖）。从根目录执行：

```powershell
python tools/release_check.py report
python tools/release_check.py focused tests/test_068i_signal_shunt.py tests/test_717c_mcu_flag_clearance.py tests/test_717f_boot0_flag_joint_corridor.py tests/test_717g_auto_long_signal_labels.py tests/test_717i_local_seat_retry.py tests/test_717k_rc_mechanism_experiment.py tests/test_doc_claims.py tests/test_release_check.py
uv build --wheel --offline --no-build-isolation --python (Get-Command python).Source
```

构建需预装 uv 和 setuptools。日常测试读取冻结的七张 Qt 预览；只有重建预览时需要 PyQt6 和 Arial。生成器不会更新独立的历史图片摘要。预览不等于真机交付，K5 五组视觉失败仍然有效，HOST_OUT 单项不代表整页通过。

068I 的显式意图禁止额外换位，并不冻结全局旗位策略。717C 改变首轮走线后，自动布局首轮从 20 弯变为 21 弯；回退用例必须在实测基础上再加一弯。历史与当前两套路径分别钉住。717H 的旧源码由 717I 的四段纯新增差异逆向还原，仍校验原 SHA-256。后续修改编译器时需复核这些历史源码钉，不能用当前哈希直接覆盖原证据。
