# 大工程 DSH 参数透传任务书（B02/B03/B05/B10/B11 的 harness 出口）

> 状态：**主代理复验通过；未部署。剩余 8 条红项均为既有 draw 注册/gate 问题，非本批。**

## ① 前因后果

Python 侧 B02/B03/B05/B10/B11 已完成 `checkup --board`（可重复）、`--timings`、`--resume RUN_ID`
以及 `review-read --min-severity / --exclude-rule`，并给 live 路径划定了 `project-file` 档限制。
DSH 插件 0.6.6 的工具 schema 与 argv 组装还没有这些开关，harness 用户用不上。本批只做 TS 薄适配、
测试与构建，判断一律留在 Python；不安装插件、不热替换、不改版本号。

## ② 当前树状态

HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交。本批只动
`dsh-plugin/src/review-tools.ts` 与两个测试文件；`npm run build` 会顺带重新生成 `lib`，其中
`draw-tools.js`、`lceda-tools.js`、`net-queries.js`、`types/draw-tools.d.ts` 是其他线已修改
`src` 的机械重编译产物，不是本批新增判断。Python 最终 CLI 基线 `FF845C2D…`。

## ③ 文件域与禁触

允许修改/新建：`dsh-plugin/src/review-tools.ts`、`dsh-plugin/tests/tools.spec.ts`、
`dsh-plugin/tests/review-tools.spec.ts`、`dsh-plugin/lib` 下对应产物、
`tasks/large_project_dsh_params.md`、`evidence/large-project-dsh-params/REPORT.md`。

禁触：`package.json`、`package-lock.json`、`pnpm-lock.yaml`、其他 `src` / `tests` 文件（含
`tests/register.spec.ts`）、他人未提交改动、profile 安装、`plugin_manager`、daemon、真实工程；
禁止 git 写、`rm` / `unlink` 直删、全量 Python。

## ④ 交付物与验收

- `boardwise_checkup` 新增可选 `board: string[]`、`timings: boolean`、`resume: string`；分别映射
  重复 `--board`、`--timings`、`--resume`，无参数时 argv 与旧版逐字相同。
- `boardwise_review_read` 新增可选 `minSeverity`（INFO/WARN/ERROR）与 `excludeRule: string[]`；
  仅 `section=findings` 可用，非法 section / 非法 severity / 空 rule id 一律本地拒绝且不 spawn；
  默认 argv 逐字不变；结构化 envelope 原样返回。
- 测试覆盖：重复 board 顺序、timings/resume 透传、旧默认 argv、minSeverity/excludeRule 透传、
  三种非法输入不 spawn、envelope 原样。
- 在 `dsh-plugin` 跑 `npm run typecheck && npm test && npm run build` 并保存原始汇总；
  再 `npm pack --pack-destination .tmp_large_project/dsh/pack` 验证可打包，不安装。
- 任务书六节与 REPORT 写参数映射、测试汇总、pack 路径、未覆盖项。

## ⑤ 纪律与红线

不改版本/lockfile/他人文件；不安装、不热替换；不增加 TS 业务逻辑（不实现 severity 排序、不解析
report、不判断 board 归属）；不改默认调用；不删既有宽断言；删除只回收站且本批不需要；真实工程禁读。

## ⑥ 预算与交卷

最多 30 步 / 25 分钟，先到先停。交卷 ≤1200 字，列参数映射、测试与构建原始汇总、pack 路径、
未覆盖项（profile 未部署、真实 CLI 未调用、register.spec 表面契约红见 REPORT）。
