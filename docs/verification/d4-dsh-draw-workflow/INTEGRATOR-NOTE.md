# D4 → Integrator：两份 SKILL.md 同步说明（Worker 未改 SKILL）

Worker 按白名单禁触两份绘制 skill（`.agents/skills/boardwise-draw/SKILL.md` 与 `.kimi-code/skills/boardwise-draw/SKILL.md`），未改其一字。当前两份逐字节一致，SHA-256 均为 `DA0FE3D8E227AB474DAC9A80923E56C8166AAF756B429089E411835DCA09E670`。

## 需要替换的旧段落（两份文件当前第 28–33 行，原文逐字相同）

```markdown
- **DSH 入口 `boardwise_draw_workflow` 尚未合入 `main`（2026-12-22 核对）**：实现仍在未合并 WIP 分支
  `wip/dsh-draw-workflow-unfinished`，`main` 的 `dsh-plugin` 未注册它，配套的「未先调用即拒绝」前置闸也不在
  当前 `main` 工具面内；**当前 DSH 会话不要首调它，也不要假报已调用或通过该闸**。在 `main` 上直接从本 skill
  与 `docs/draw-agent-quickstart.md` 走本节固定顺序，实际打开上述文件阅读后使用已注册的离线工具配合只读桥动作；
  Kimi 等其它 harness 走同一流程。仅当 `boardwise_draw_workflow` 合入并出现在当前会话工具清单中时才调用它，
  并按其返回的必读清单补齐阅读。
```

## 建议替换为（两份文件写入完全相同的这段，保持逐字节一致）

```markdown
- **DSH 入口 `boardwise_draw_workflow` 已注册在当前会话工具清单时先调用它**：按其返回的 `requiredReading`
  逐项实际打开阅读（`AGENTS.md`、项目地图、通用与本 skill、`tasks/draw-line.md`、`docs/draw-agent-quickstart.md`、
  `docs/draw-agent-assets.md`、`docs/draw.md`、`docs/schematic-style-spec.md`），再按其工具顺序进入固定流程。
  同一 Session 未调用入口时，单调 `tools.guard` 只拒绝五个目标绘制工具（`boardwise_draw_compile` / `boardwise_draw_plan` /
  `boardwise_draw_lint` / `boardwise_draw_v4_facts` / `boardwise_draw_explain`），其它工具不受影响；调用入口只证明本 Session
  调过它，不证明文档已读懂，也不约束阶段顺序或证明完成落图。若当前会话未注册该工具（例如旧版插件），不把缺工具当入口闸
  报错，直接从本 skill 与 `docs/draw-agent-quickstart.md` 按固定顺序进入；Kimi 等其它 harness 走同一流程。
```

## 同步后核对

1. 两份文件仍逐字节一致（`Get-FileHash -Algorithm SHA256` 两值相等）。
2. 两份都仍含 `boardwise_draw_workflow` 与 `docs/draw-agent-quickstart.md`（`tests/test_doc_claims.py::test_draw_workflow_entry_binds_docs_tools_and_p7_visual_checks` 钉了这两个字符串）。
3. 第 23–27 行必读清单、第 34–42 行固定顺序/P7 视觉段落保持不动。
4. 建议 Integrator 重跑：`swarm_task.py run-tests --repo <主仓> --mode focused tests/test_doc_claims.py tests/test_dsh_plugin_sync.py`（L1 由主代理统一执行）与 `tests/test_agent_governance.py`。
5. 若 Integrator 选择不同的措辞，只需保持「任意部署状态都诚实、不写未合入/不要首调、保留 `boardwise_draw_workflow` 与 `docs/draw-agent-quickstart.md`」这几条与本分支已合入的实现一致。
