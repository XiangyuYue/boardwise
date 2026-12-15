# 产品实例选择 v1

## 独立集成批 A

仅改 `core/model.py`、`core/candidate.py`、`parsers/{enet,schematic}.py`、`cli.py` 的读取接线和 `tests/test_product_scope.py`。不改规则、严重度、几何、绘制、命令参数或发布状态。变更前 SHA-256 见 `evidence/product_scope/before.json`，回退按文件核对后仅撤本批差异，保留此前工作。默认读取依旧是原图，B06 保留同页双排除重号，原网表保留原来的覆盖顺序。命令消费者为 review、checkup，原图读取和绘制候选是等价性对照。

构造器增加仅关键字 `product_only=False`。True 以单个放置实例为单位，在根元件、单元合并、重复和网络成员判定之前，仅当 BOM 与 PCB 两项均明确否定才跳过。字段忽略大小写和空格，接受 Add into BOM、Add into PCB、Convert to PCB，值接受布尔假或文本 false/no。逐项实例优先，缺失才用无歧义库声明。未知、矛盾、仅一项、DNP 均保留。记录 `raw.productExclusions`，含位号、页、实例与两项证据来源。独立网表真实重号保留首件，标记重复及截断网络。产品投影同时保留实例命名空间 `Boardwise.*`。不替 PCB 实体去重。

| 维度 | 样本和负对照 |
|---|---|
| 离线单板 | 合成 epro2、enet，两种顺序、混合真重号、全排除、相矛盾声明、双入口与默认原图 |
| 跨页及多板 | B06、552、107，保留真实重复、合法多单元和板域，重复 PCB 拒绝双审，分歧库拒绝串板 |
| 在线 | 仅离线回放 netlist、模拟归档，未覆盖真机 |
| 版本与封装 | V3/V4、eprj2/eprj3、CBB 仅计实跑旧邻域，未逐种实测新字段。无新增兼容承诺 |

## 报告批 B

仅 `engines/{review,review_eval,checkup}.py`、CLI 报告接线及入口测试。两入口产品范围一致，JSON 可追溯，Markdown 指明忽略数量。无排除无新增字段，空审查不得报通过。负对照与 A 相同。两个批次顺序执行，保留 AST、owner、层级守卫与隔离变异记录。

## 独立实例标识复核

旧样本 13 的两个不同放置共用同一个库 partId。仅调整 `parsers/schematic.py` 的排除证据，id 优先用 COMPONENT 记录号，缺失再用 partId。原图和网表键不变，兼容矩阵与 A 相同。补测同页同型号重复放置，复核样本差异和双入口明细。

## 独立续跑接线复核

`checkup` 续跑直接拼接旧行。原身份只校验规则源码和引擎版本，未覆盖解析范围。在 CLI 的离线和在线续跑 identity.engine 中加入 `productScope` 版本。缺旧证据的断点按既有 identity mismatch 拒绝，避免拼回旧误报，原断点文件保留。新断点续跑、报告普通身份及版本不变。仅改 `cli.py` 两处及 `test_large_project_resume.py`，兼容矩阵和回退约束同 A。
