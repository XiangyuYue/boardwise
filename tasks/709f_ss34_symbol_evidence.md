# 709F — SS34 真实符号记录与极性证据

## 目标与边界

参考 `client-docs/examples/lib/symbols/SS34_C8678.json` 是 `kind="symbol"` 的
JSON 包装，内部 `symbolDoc` 是 Boardwise 已支持的 DOCHEAD/POLY/PIN 记录流。
本批只在 `evidence/` 与 `.tmp_709f/` 做无损只读适配和验收，不新增生产容器、
模型或渲染器。

## 验收合同

- 外层 symbolUuid、units.id/pins 与内部 DOCHEAD/PART/Pin Number 一致；
  `symbolDoc` 17 条逐字保持源序，仅在临时验收页追加一个空白 SCH_PAGE。
- 经公共 `load_epru_text` 可读到 3 条 POLY，点序/closed 与源记录一致。
- K/1 本体端点为 (-5,0)，与两条阴极折线共点；A/2 为 (5,0)，落在三角形
  闭合边上。PIN length=15、rotation、隐藏文字坐标和 valueVisible=false 保真。
- 去阴极折线、交换 A/K、翻转三角 closed 三类负控必须检出。
- 诊断 PNG 从 Boardwise 实际解析结果生成，不叠加 A/K、阴阳极或答案标题。
  主代理与独立视觉分别判断，机器一致不替代视觉。

## 明确不关闭

- 原生 `kind="symbol"` JSON 的生产直读仍未支持；临时 SCH_PAGE 只是验收适配。
- 这不是立创宿主原生渲染，也不是 P7/反激视觉通过，不进入生产布局器。
- 不做 git 写、删除、全量、真机或参考 exe；不复制真实工程进仓库。

## 主审结果（停止 / 未验收）

机器记录保真通过；独立视觉无法判断阴极并判本体不可读。详见
`evidence/709f/MAIN-ACCEPTANCE.md`。本批不关闭 SS34 native art，也不证明原生
JSON 直读或宿主渲染。
