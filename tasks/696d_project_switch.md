# 696D / test V4 ↔ test2 身份与缓存切换

> 状态：跨窗口变体验收通过，待提交；**严格同窗口未验收**。

## 边界

test2 由用户安全开在独立实例 `inst-144628928-g12u9vtr`，不是 test V4 同窗口。
官方 `dmt_Project.openProject` 明确会丢失未保存数据，因此未调用。用户选择接受跨窗口验证，
本记录不把它写成同窗口通过。

## 实测

1. test V4 Board1 P1（`ae45e482ff90bcee`）→ test2 P1（`c7c82860f3597fcc`）：
   doc.list active.pageUuid 与 projectUuid `0d961d9ab27445e0fa51639f1e1648a8ad51aa2549d4af264494a3b9859caaec` 一致。
2. 切回 Board1：active.pageUuid 与 projectUuid
   `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b` 一致。
3. 两边页面名都为 P1，但 UUID/项目始终不串；实例路由没有读到旧焦点。
4. 切回后 sch.geometry 仍是 C901/C902/CN901/D901 的 Board1 应用页，无 test2 内容或旧缓存。
   test2 仅做焦点切换，未写其内容。

证据：`evidence/696d/ACCEPTANCE.md`。严格同窗口需在保存后由用户手动安排，另行验收。
