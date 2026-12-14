# 068Q2e 逐负载保护路径与单点开路

`boardwise review-net FILE.enet --protection SPEC.json` 读取一份导出的 ENET 网表和一份直流工况，输出 `boardwise.protectionPaths/1`。每个负载独立列出原始路径、保护件是否必经、单点开路后的路径和缺失证据。原有 `--summary`、`--net`、`--part`、`--from/--to` 查询继续输出 `boardwise.netQuery/1`。

## 复现反向回供

在仓库根目录使用安装了本项目的 Python 环境，生成[十六组合成对照](../tools/review_quality_068_protection_cases.py)，再单独模拟 F1 开路。

```sh
python -c "from pathlib import Path; from tools.review_quality_068_protection_cases import write_cases; write_cases(Path('.tmp_protection'))"
boardwise review-net .tmp_protection/backfeed.enet --protection .tmp_protection/backfeed.json --single-open F1
boardwise review-net .tmp_protection/partial.enet --protection .tmp_protection/partial.json --single-open F1
```

在 `backfeed` 中，F1 开路后，J1.1 仍可经 R3、R4 和 JP1 到达 U1.1。从该节点经过 R1.2 → R1.1，再经过 R2，仍可到达 U2.1。`partial` 只把 R1 的初态改成开路。此时 F1 开路后，U1.1 仍可达，U2.1 失去路径。样本名 `partial` 指部分支路失去路径，该样本的证据齐全，返回 `assessed`。

## 声明工况

```json
{
  "source": "J1.1",
  "loads": ["U1.1", "U2.1"],
  "protection": "F1",
  "states": {
    "F1": "closed", "R1": "closed", "R2": "closed",
    "R3": "closed", "R4": "closed", "JP1": "closed", "C1": "open"
  }
}
```

`source` 和 `loads` 使用 `位号.脚号`。它们所属的器件只作端点。其余器件必须是双端器件，`states` 声明其开闭状态。漏填某个器件时，只在检查可能路径时纳入它。`protection` 可省略，此时覆盖待核，仍保留独立开路的影响。

每个 `--single-open REF` 从原工况独立打开一个器件。重复该参数可选择多个器件，默认逐一打开全部非端点器件。若未选中声明的保护件，命令会自动追加它。上述对照选择 F1、R1、R2、R3、R4、JP1 六项，默认还会包含 C1。

## 读取结果

| 字段 | 含义 |
|---|---|
| `loads[脚号].coverage` | `series` 必经，`bypass` 有旁路，`absent` 原本无路，`unknown` 待核 |
| `before` 和 `faults[位号].after` | 开路前后的可达性、网络序列及实际进入和离开引脚 |
| `faults[位号].impact` | `lost` 新失去路径，`retained` 仍可达，`absent` 原本无路，`unknown` 影响待核 |
| `gaps` | 顶层汇总所有缺项，负载层列出覆盖缺项，路径层列出该次判断的缺项 |

退出码 0 表示所问项目证据齐备，也可能存在旁路或断路。退出码 2 且有 JSON 表示部分待核，保留已知事实。退出码 2 且没有 JSON 表示参数有误。退出码 3 表示输入不符合要求或存在歧义。

分析只涉及单源正向供电路径，按声明工况把闭合器件视作双向理想连接。可达性不能证明实际电流、熔断动作、回流或整机安全。

[引擎测试](../tests/test_068q2e_protection.py)与[命令测试](../tests/test_068q2e_cli.py)覆盖反接、并联、原有断路、缺证和输入拒绝。按六项独立开路复算十六组对照，32 项覆盖中 10 项必经、9 项有旁路、5 项原本无路、8 项待核。192 项开路影响中 35 项新增失路、95 项仍可达、30 项原本无路、32 项待核。
