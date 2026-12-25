"""文档声明钉（doc-claims audit）：让重要声明没法再悄悄过期（issue #57  finding #7，
岳 2026-10-03 裁「病在文案」）。

仓库没有 CI，"实时更新文案"的实现方式就是这组测试：**load-bearing 的声明配机器可验的
钉子，谁让声明失效，谁的测试当场红**。v1 家族 = README 的评审纪律段 vs 规则常量引用
的取证板与评审集分堆。往这个文件里加新声明钉的规矩：

1. 声明必须是**机器可验**的（能量化的、能对拍的、能 grep 判真伪的）；验不了的散文
   不许写成断言式口号——要么改写，要么补一个能验的机制。
2. 钉子读**源头**（代码常量/评审集记录/argparse 定义），不读二手转述。
3. 每条钉子注释里写明它护的是哪句话、失效时的样子。
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_readme_raw = (REPO / "README.md").read_text(encoding="utf-8")
#: 声明钉按整句找——README 的换行是排版不是语义，先把空白归一再对拍。
README = re.sub(r"\s+", " ", _readme_raw)
#: 审查 SOP 的正文（139 收口的两条声明钉读这里：§3.1 的「按网找协同器件的 N 条规则」
#: 与 §3.1b 的 set-rail 双写）。同样先归空白再对拍。
SOP = (REPO / "docs" / "review-sop.md").read_text(encoding="utf-8")

#: 旧的绝对化口号（#7 的病灶原文，中英两版）：README 曾经断言验收集「从不参与调参」，
#: 而 params 的两条常量恰恰是在 holdout 板的证据上定出来的。
ABSOLUTE_CLAIMS = ("never used for tuning", "不许参与规则调试")
#: 替代它的诚实形态（README 现在的措辞钉）：机制无法泄漏 + 早期常量如实披露。
DISCLOSURE_TOKENS = (
    "predate the split discipline",
    "cannot leak",
    "先于分堆制度诞生",
)
DENOMINATOR_TOKEN = "holdout records enter no denominator"

_CONSTANT_RE = re.compile(r"^([A-Z][A-Z0-9_]{3,}) = ", re.MULTILINE)
_DESIGNATOR_RE = re.compile(r"\b[URCLDJQ]\d+\b")
_EVIDENCE_VERBS = re.compile(r"实测|measured|witness|oracle|见证|ruling|signed", re.IGNORECASE)
_EVIDENCE_BOARDS_RE = re.compile(r"^#: evidence-boards:\s*(.+)$", re.MULTILINE)


def _rules_comment_blocks() -> list[tuple[str, str, Path]]:
    """Every (constant name, the `#:` comment block directly above it, file)."""
    out: list[tuple[str, str, Path]] = []
    for path in sorted((REPO / "src" / "boardwise" / "rules").glob("*.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            match = re.match(r"^([A-Z][A-Z0-9_]{3,}) = ", line)
            if not match:
                continue
            block: list[str] = []
            cursor = index - 1
            while cursor >= 0 and lines[cursor].startswith("#:"):
                block.append(lines[cursor])
                cursor -= 1
            out.append((match.group(1), "\n".join(reversed(block)), path))
    return out


def _constants_citing_board_evidence() -> list[tuple[str, str, Path, list[str]]]:
    """Tuning constants whose comment cites designator evidence, with boards declared."""
    found = []
    for name, block, path in _rules_comment_blocks():
        if not (_DESIGNATOR_RE.search(block) and _EVIDENCE_VERBS.search(block)):
            continue
        declaration = _EVIDENCE_BOARDS_RE.search(block)
        boards = []
        if declaration:
            boards = [item.strip() for item in declaration.group(1).split(",") if item.strip()]
        found.append((name, block, path, boards))
    return found


def _reviewset_splits() -> dict[str, str]:
    """``board name -> split_default`` for every annotation record that says one."""
    splits: dict[str, str] = {}
    for record in sorted((REPO / "reviewsets").glob("*.json")):
        try:
            payload = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        board = str(payload.get("board") or record.stem)
        split = str(payload.get("split_default") or "")
        if split:
            splits[board] = split
    return splits


def _resolve_board(fragment: str, splits: dict[str, str]) -> str | None:
    """The split of the one reviewset board this fragment names, or ``None``."""
    matches = [split for board, split in splits.items() if fragment in board]
    return matches[0] if len(matches) == 1 else None


def test_every_evidence_citing_constant_declares_its_boards():
    """引用取证板的常量必须声明是哪些板——否则下一条常量又会悄悄在 holdout 上定出来。"""
    missing = [
        f"{name} ({path.name})"
        for name, _block, path, boards in _constants_citing_board_evidence()
        if not boards
    ]
    assert missing == [], (
        "these constants cite board evidence but declare no `evidence-boards:` line: "
        + ", ".join(missing)
    )


def test_every_declared_board_resolves_to_one_reviewset_record():
    """声明的板必须能唯一解析到评审集记录——写个模糊名字等于没声明。"""
    splits = _reviewset_splits()
    bad: list[str] = []
    for name, _block, path, boards in _constants_citing_board_evidence():
        for fragment in boards:
            if _resolve_board(fragment, splits) is None:
                bad.append(f"{name} ({path.name}): {fragment!r}")
    assert bad == [], "evidence-boards fragments that resolve to no single record: " + ", ".join(bad)


def test_readme_never_resurrects_the_absolute_claim():
    """旧口号一个字都不许回来——它曾经是真话的对立面（#7），中英两版同查。"""
    for claim in ABSOLUTE_CLAIMS:
        assert claim not in README


def test_readme_states_the_mechanism_and_the_disclosure():
    """替代形态的两半都在：harness 结构上无法泄漏 + 早期常量如实披露。"""
    for token in (*DISCLOSURE_TOKENS, DENOMINATOR_TOKEN):
        assert token in README, f"README's eval paragraph lost {token!r}"


def test_holdout_evidence_and_the_readme_stay_consistent():
    """核心不变量：只要还有常量的取证板是 holdout，README 就必须带着那句披露。

    反过来：哪天常量全部改在 dev 堆上标定（evidence-boards 里不再有 holdout），
    这条测试允许 README 换成无前缀的强声明——但那是另一次有意的文案决定，
    不是悄悄发生的。
    """
    splits = _reviewset_splits()
    holdout_citing: list[str] = []
    for name, _block, _path, boards in _constants_citing_board_evidence():
        for fragment in boards:
            if _resolve_board(fragment, splits) == "holdout":
                holdout_citing.append(f"{name} ← {fragment}")
    if holdout_citing:
        assert "predate the split discipline" in README, (
            "constants tuned on holdout evidence exist ("
            + ", ".join(holdout_citing)
            + ") but README dropped the disclosure — the claim outran the data again"
        )


def _cli_registration_text() -> str:
    """All argparse registration sources, after the 540 command-surface split."""
    package = REPO / "src" / "boardwise"
    sources = [package / "cli.py", *sorted((package / "commands").rglob("*.py"))]
    return "\n".join(path.read_text(encoding="utf-8") for path in sources)


def test_the_harness_default_stays_leak_proof():
    """审计确认过的机制钉死：`--split` 默认 `dev`（holdout 不显式给就进不了分母）。"""
    source = _cli_registration_text()
    split_block = re.search(
        r'add_argument\(\s*"--split",.*?default="(?P<default>[a-z]+)"', source, re.DOTALL
    )
    assert split_block is not None, "the --split argument definition was not found"
    assert split_block.group("default") == "dev", (
        "--split's default moved off dev — the harness's leak-proof claim in README "
        "is only true while holdout is opt-in, never the default"
    )


# ============================================================ issue #58-#60
#: 命令面抽取：README/SKILL 提到的命令必须与 cli.py + commands/ 的注册表**双向**对拍（issue #60
#: 的「contract-drift 同一把尺子对准自己」+ issue #62 的反向那一半）。只数**首词是真
#: 命令**的序列——散文里的「boardwise daemon」不是命令提及（:data:`PROSE_AFTER_BOARDWISE`
#: 逐个声明）；真命令的第二个词必须是它注册过的子命令。
def _cli_commands() -> tuple[set[str], dict[str, set[str]]]:
    """（顶层命令集, 顶层 -> 子命令集），从 assembly 与 commands/ 注册处直读。"""
    source = _cli_registration_text()
    tops = dict(re.findall(r'(\w+)\s*=\s*sub\.add_parser\(\s*"([^"]+)"', source))
    subparsers = dict(re.findall(r'(\w+)_sub\s*=\s*(\w+)\.add_subparsers', source))
    tree: dict[str, set[str]] = {name: set() for name in tops.values()}
    for match in re.finditer(r'(\w+)_sub\.add_parser\(\s*"([^"]+)"', source):
        sub_var, name = match.groups()
        parent = tops.get(subparsers.get(sub_var, ""), "")
        if parent:
            tree.setdefault(parent, set()).add(name)
    return set(tree), tree


#: `boardwise <词>` 后面跟的词里，**不是命令**的那些——散文（issue #62）。
#:
#: 写成表而不是隐式跳过：「哪些词是散文」是一个要有人负责的声明，写出来才能审。
#: 反向断言（未知顶层词）比正向断言更依赖这张表，所以它必须小而显式：这里每个词都是
#: 一次人工判读的结果，不是「跑出来啥是啥」。实测 SKILL.md 正文全集只有 ``connector``
#: 一个（`boardwise connector —— …` 指的是那个 npm 包，不是子命令）。
PROSE_AFTER_BOARDWISE: frozenset[str] = frozenset({"connector", "daemon"})


def _mentioned_commands(document: str) -> tuple[set[str], set[str]]:
    """文档提到的 boardwise 命令集，以及提到的**未知顶层词**集。

    返回 ``(commands, unknown_tops)``——issue #62 把这个 helper 从单向改成双向：
    原实现对未知首词 `continue`，于是「顶层命令被删/改名」这件事连同整条提及一起被丢掉，
    `checkup` 改名后 SKILL.md 十几处引用**不会让任何测试红**（实测 `review-mark` /
    `persistence` / `triage` / `checkup` 四个删掉都是 `stale=[]` 静默通过）。

    按**行**提取（行内反引号段 + 代码块里的裸命令行），不靠全局反引号配对
    （全文 2100+ 个反引号，一处失配全文档翻转——实测过）。三段判定：
    首词必须是注册的顶层命令（散文「boardwise daemon 常驻」不是命令提及）；
    第二词是注册的子命令才算双词命令；第二词紧跟 `.` 的是文件名参数
    （`review-mark report.json`），不是子命令。
    未知首词则进第二个返回值——由 :data:`PROSE_AFTER_BOARDWISE` 豁免散文，
    其余每一个都是「文档指向一个不存在的命令」。
    """
    tops, tree = _cli_commands()
    commands: set[str] = set()
    unknown_tops: set[str] = set()
    pattern = re.compile(
        r"boardwise\s+([a-z][a-z0-9-]*)(?:\s+([a-z][a-z0-9-]*)(\.?))?"
    )
    for line in document.splitlines():
        pieces = re.findall(r"`([^`]+)`", line) or [line]
        for piece in pieces:
            for match in pattern.finditer(piece):
                first, second, dot = match.groups()
                if first not in tops:
                    if first not in PROSE_AFTER_BOARDWISE:
                        unknown_tops.add(first)
                    continue
                if second is None or dot:
                    commands.add(first)
                else:
                    commands.add(f"{first} {second}")
    return commands, unknown_tops


def test_readme_rule_count_matches_builtin_rules():
    """护 #58：README 的规则数必须 == len(BUILTIN_RULES)，谁加规则谁更新 README。"""
    from boardwise.engines.review import BUILTIN_RULES

    count = len(BUILTIN_RULES)
    assert f"{count} design rules" in README, (
        f"README's English rule count drifted from BUILTIN_RULES ({count})"
    )
    assert f"{count} 条设计规则" in README, (
        f"README 中文段的规则数与 BUILTIN_RULES（{count}）漂移"
    )


def test_readme_power_review_example_matches_the_cli(tmp_path, monkeypatch, capsys):
    """Keep the bilingual walkthrough tied to a real error, path and open question."""
    from boardwise import cli

    sample = "reviewsets/injected/ldo-no-headroom.epro2"
    output = "outputs/review/ldo-demo"
    commands = [f"boardwise review {sample}", f"boardwise checkup --file {sample} --out {output}"]
    english, chinese = _readme_raw.split("\n## 中文\n")
    for text in (english, chinese):
        assert "\n".join(commands) in text
        for term in ("path-ldo-dropout", "**0 mV**", "**400 mV**", "`U5.5`", "`U1.16`",
                     "power_paths.boards[]", "Boardwise.SupplyMode", "(tasks/l4_usage.md)"):
            assert term in text

    # Run fixed arguments, never arbitrary text from Markdown. Keep all writes in tmp_path.
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    local_sample = tmp_path / sample
    local_sample.parent.mkdir(parents=True)
    local_sample.write_bytes((REPO / sample).read_bytes())
    assert cli.main(["review", sample]) == 1
    assert "path-ldo-dropout" in capsys.readouterr().out
    assert cli.main(["checkup", "--file", sample, "--out", output]) == 1
    report = json.loads((tmp_path / output / "report.json").read_text(encoding="utf-8"))
    assert "path-ldo-dropout" in (tmp_path / output / "report.md").read_text(encoding="utf-8")
    assert any(f["rule_id"] == "path-ldo-dropout" and f["severity"] == "ERROR"
               and f["target"]["component_ref"] == "U5" and "headroom 0 mV < dropout 400 mV" in f["message"]
               and {"U5 pin1 @ VCC = 3.3 V", "U5 pin5 @ VCC = 3.3 V"} <= set(f["evidence"])
               for f in report["findings"])
    board, = report["power_paths"]["boards"]
    assert any(p["source"] == "U5.5" and p["load"] == "U1.16" and p["before"]["status"] == "reachable"
               for p in board["paths"])
    assert any(q["target"] == "U1.16" and "Boardwise.SupplyMode" in q["request"]
               for q in board["questions"])


def test_readme_export_sentence_tells_the_truth():
    """护 #59：「各一条命令」从未成立——export-fab 一条同时出三样，网表没有导出命令。"""
    assert "one command each" not in README
    assert "各一条命令" not in README
    assert "export-fab" in README, "README 的导出句丢了 export-fab 这个真身"


def test_skill_md_mentions_only_real_commands():
    """护 #60 主治法 + #62 的反向那一半：SKILL.md 提到的命令必须双向对拍。

    正向（#60）：SKILL ⊆ CLI——SKILL 是 SOP 不是命令参考，不反向要求 74 条全覆盖。
    反向（#62）：未知顶层词——SKILL 里 `boardwise <词>` 的首词若是 CLI 从未注册过的，
    就是 SOP 指向一个不存在的命令。旧实现对未知首词 `continue`，把整条提及丢掉，
    于是顶层命令被删/改名时这条钉子静默通过（实测把 `cli.py` 里 `review-mark` 注册名
    改成 `mark`：单向 11 passed 静默通过，双向 CAUGHT）。散文由
    :data:`PROSE_AFTER_BOARDWISE` 豁免——「哪些词不是命令」是有人负责的声明。
    """
    skill = (REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    tops, tree = _cli_commands()
    known = set(tops)
    for parent, subs in tree.items():
        known.update(f"{parent} {sub}" for sub in subs)
    mentioned, unknown_tops = _mentioned_commands(skill)
    stale = sorted(m for m in mentioned if m not in known)
    assert stale == [], (
        "SKILL.md names commands the CLI no longer has: " + ", ".join(stale)
    )
    # 反向：SKILL.md 提到的、CLI 没有的顶层命令（不是子命令）。
    phantom = sorted(unknown_tops)
    assert phantom == [], (
        "SKILL.md mentions `boardwise <word>` for top-level commands the CLI "
        "never registered (or dropped): " + ", ".join(phantom)
        + " — either the command was removed/renamed, or PROSE_AFTER_BOARDWISE "
        "needs the word declared as prose"
    )


def test_skill_md_covers_the_load_bearing_commands():
    """护 #60 的另一半：承重命令（画图链的机器闸与提案器）不许再 0 次提及。"""
    skill = (REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    mentioned, _unknown = _mentioned_commands(skill)
    for command in ("draw lint", "draw propose"):
        assert command in mentioned, (
            f"SKILL.md no longer mentions `{command}` — the draw pipeline's "
            "acceptance gate/proposer must stay discoverable in the SOP"
        )


def test_skill_md_protocol_line_refs_resolve():
    """护 #60 的次级实测：坑表里 `protocol.py:NNN` 的出处行号必须对得上——
    同一行里提到的大写常量，至少有一个真的定义在那一行（坑 2 曾引 :120，
    DELETE_TIMEOUT 真身在 :152）。124 减重后全表在 docs/pits.md，两处同查。"""
    protocol_lines = (
        REPO / "src" / "boardwise" / "bridge" / "protocol.py"
    ).read_text(encoding="utf-8").splitlines()
    bad: list[str] = []
    for doc in (
        REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md",
        REPO / "docs" / "pits.md",
    ):
        for lineno, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            for ref in re.finditer(r"protocol\.py:(\d+)", line):
                target = int(ref.group(1))
                constants = re.findall(r"\b[A-Z][A-Z0-9_]{3,}\b", line)
                resolved = (
                    1 <= target <= len(protocol_lines)
                    and any(
                        re.match(rf"{re.escape(name)}\s*=", protocol_lines[target - 1])
                        for name in constants
                    )
                )
                if not resolved:
                    bad.append(f"{doc.name}:{lineno} -> protocol.py:{target}")
    assert bad == [], "stale protocol.py line refs: " + ", ".join(bad)


# ============================================================ 124 减重预算闸
SKILL_BUDGET_LINES = 320


def test_skill_md_stays_within_its_line_budget():
    """护 124 的战果：SKILL.md 是运行时必读路由层，不是知识库（岳 2026-10-06：
    「skill 是对方的 5、6 倍」——峰值 686 行，拆层后 279）。预算 320 行：
    撞线的人先去压实或外置，不许再把 SKILL 当仓库写。"""
    skill_lines = (
        REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md"
    ).read_text(encoding="utf-8").splitlines()
    assert len(skill_lines) <= SKILL_BUDGET_LINES, (
        f"SKILL.md is {len(skill_lines)} lines (budget {SKILL_BUDGET_LINES}) — "
        "深水区内容外置到 docs/，别在路由层续写"
    )


def test_skill_md_doc_pointers_resolve():
    """路由层的存在理由是指针，指针烂掉路由层就死了：SKILL.md 提到的每个
    `docs/*.md` / `tasks/*.md` 都必须真的在仓库里。"""
    skill = (REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    missing: list[str] = []
    for ref in sorted(set(re.findall(r"(?:docs|tasks)/[A-Za-z0-9._-]+\.md", skill))):
        if not (REPO / ref).is_file():
            missing.append(ref)
    assert missing == [], "SKILL.md points at files that do not exist: " + ", ".join(missing)


def test_skill_md_referenced_docs_are_shipped_not_pointed_at_air():
    """护 124b（外部审计「路由层指向空气」）：SKILL.md 引用的 docs/*.md 必须同时
    在 **spec 的 DATAS**（exe 打包清单）与 **resources 的引用清单**（install-skill
    拷到 references/ 的清单）里——读者有两类（仓库内 AI / 装了 exe 的朋友），
    指针只对一类解析就是只对一类成立。"""
    from boardwise import resources

    skill = (REPO / ".kimi-code" / "skills" / "boardwise" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    mentioned = set(re.findall(r"docs/[A-Za-z0-9._-]+\.md", skill))

    spec_body = (REPO / "packaging" / "boardwise.spec").read_text(encoding="utf-8")
    in_spec = {m for m in mentioned if all(p in spec_body for p in m.split("/"))}
    shipped = {f"docs/{path.name}" for path in resources.skill_reference_paths()}
    missing_spec = sorted(mentioned - in_spec)
    missing_ship = sorted(mentioned - shipped)
    assert not missing_spec and not missing_ship, (
        f"SKILL.md references docs the install cannot resolve — "
        f"not in spec DATAS: {missing_spec}; not in resources.skill_reference_paths(): "
        f"{missing_ship}"
    )


# ================================================ 139 收口：轨电压的两个键与那份清单
#: §3.1 的那句清单：``协同器件的 N 条规则（`id` / `id` …）``。
_SOP_TIER_CLAIM_RE = re.compile(r"协同器件的\s*(\d+)\s*条规则（([^）]*)）")
#: 清单里的规则 id——反引号段里全小写带连字符的那些。
_SOP_RULE_ID_RE = re.compile(r"`([a-z][a-z0-9-]+)`")


def test_the_sop_rule_list_in_the_per_page_tier_matches_the_registry():
    """护 064/139：SOP 说的「按网找协同器件的 N 条规则」必须与真实清单对拍。

    失效时的样子（本钉就是为此写的）：064 把 `sel-tvs-standoff-rail` /
    `sel-ldo-fixed-output` 加进 `NET_MEMBERSHIP_RULES`，而 SOP 仍写着「9 条」并列着
    老的九个——读 SOP 的人以为少两条规则不下结论，per-page 档的诚实度就少两块。

    钉子读**源头**：条数 == 清单里真有几个 id，成员 ⊆ `BUILTIN_RULES` 的 id
    （注册表）**且** ⊆ `NET_MEMBERSHIP_RULES`（这段话真正的断言是「它们对出现在多于
    一个页的网名不下结论」，只有后者能担保）。数字与清单本身必须是同一个数。
    """
    from boardwise.engines.review import BUILTIN_RULES
    from boardwise.rules.unproven import NET_MEMBERSHIP_RULES

    match = _SOP_TIER_CLAIM_RE.search(re.sub(r"\s+", " ", SOP))
    assert match is not None, (
        "docs/review-sop.md §3.1 lost its per-page rule list — the sentence that says "
        "which rules refuse on a welded net"
    )
    stated, listing = int(match.group(1)), _SOP_RULE_ID_RE.findall(match.group(2))
    assert len(listing) == stated, (
        f"the SOP says {stated} rules and lists {len(listing)}: {listing}"
    )
    builtin = {rule.id for rule in BUILTIN_RULES}
    assert set(listing) <= builtin, (
        "the SOP names rules that are not in BUILTIN_RULES: "
        + str(sorted(set(listing) - builtin))
    )
    assert set(listing) <= set(NET_MEMBERSHIP_RULES), (
        "the SOP lists rules that do not refuse on a welded net: "
        + str(sorted(set(listing) - set(NET_MEMBERSHIP_RULES)))
    )


def test_the_sop_and_the_writer_agree_that_one_answer_fills_both_voltage_keys():
    """护 139 收口：SOP 的 set-rail 段必须写明**双写**并点名两个键，且代码真的一次
    写两份——「答一次就不问」这句话两半都要成立。

    失效时的样子（139 之前）：文档写着「`intent set-rail` 写 `voltage`；要那两条规则
    也算答过，就在同一份合同里补 `targetVoltage`」——把缝留给工程师手工补，于是
    `pwr-cap-voltage-rating` / `path-ldo-dissipation` 对一条已经答过的轨继续报
    `intent-missing`（`evidence/064/intent_slot_gap.txt`）。

    文档那一半（「双写」二字与两个键名）与代码那一半（`set_rail_voltage` 真落两键，
    键名与 `RAIL_VOLTAGE_SLOTS` 逐字一致）分开断言：只写文档不改代码，或反过来，
    这条测试都会红。
    """
    from boardwise.core.designintent import SECTION_RAILS, DesignIntent
    from boardwise.core.railquery import RAIL_VOLTAGE_SLOTS, set_rail_voltage

    assert "双写" in SOP, "the SOP stopped explaining why one answer goes into two keys"
    updated, _ = set_rail_voltage(DesignIntent(), "VCCA", "3.3V")
    entry = updated.entry(SECTION_RAILS, "VCCA")
    for slot in RAIL_VOLTAGE_SLOTS:
        assert entry.value(slot) == "3.3V", f"set_rail_voltage stopped writing {slot}"
        assert f"`{slot}`" in SOP, f"the SOP no longer names the {slot} key"
    assert RAIL_VOLTAGE_SLOTS == ("voltage", "targetVoltage"), (
        "the pair moved — update docs/review-sop.md §3.1b in the same breath, and this "
        "pin with it"
    )


# ============================ #87⑤ readback 的 value/mpn：可选键 + 离线归档配方
#: SOP §3.2 里那条配方的标题锚点（pits #3 指向它）。087E 起改口：新 connector
#: 每行**可选**带 value/mpn，旧 connector / 缺键才走这条归档配方。
_READBACK_RECIPE_MARKER = "**`sch.readback` 的 value/mpn 是 087E 起的可选键"
#: 仓库既有匿名 fixture：47 个器件，C3 的 Value/MPN 都可读，C1 有 MPN 但没有 Value
#: ——后半句正是「空值不伪造」要钉的形状。
_READBACK_FIXTURE = REPO / "tests" / "fixtures" / "llc_board.epro2"


def _sop_readback_section() -> str:
    """SOP 的 readback 配方段：从标题到下一个顶层 bullet 为止。"""
    assert _READBACK_RECIPE_MARKER in SOP, (
        "docs/review-sop.md lost the `sch.readback` value/mpn recipe — pit #3 "
        "would then point at nothing"
    )
    tail = SOP.split(_READBACK_RECIPE_MARKER, 1)[1]
    end = re.search(r"\n- \*\*", tail)
    return tail[: end.start()] if end else tail


def _sop_readback_recipe_code() -> str:
    """The ```python block the SOP tells the reader to copy, verbatim."""
    match = re.search(r"```python\n(.*?)```", _sop_readback_section(), re.DOTALL)
    assert match is not None, "the readback recipe lost its ```python block"
    return match.group(1)


def test_the_sop_readback_recipe_runs_and_reads_real_value_mpn():
    """护 #87⑤：文档里的配方必须能直接跑，且读的是 fixture 的真字段。

    提取 SOP 原文的代码块执行（不是测试里另写一份），把公开占位符
    `<导出.epro2>` 换成仓库既有匿名 fixture：C3 的值/料号可读，C1 的空
    Value 仍是空串——空值不补猜。字段改名或文档改了代码没改，这条当场红。
    """
    code = _sop_readback_recipe_code()
    section = _sop_readback_section()
    assert '"<导出.epro2>"' in code, (
        "the recipe must keep the public placeholder `<导出.epro2>`, not a real path"
    )
    assert "`C1`" in section, "the public example designator must stay generic C1"
    runnable = code.replace('"<导出.epro2>"', json.dumps(str(_READBACK_FIXTURE)))
    proc = subprocess.run(
        [sys.executable, "-c", runnable],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, (
        "the SOP recipe does not run as written:\n" + proc.stderr
    )
    rows = json.loads(proc.stdout)
    by_designator = {row["designator"]: row for row in rows}
    assert by_designator["C3"]["value"] == "330uF 400V"
    assert by_designator["C3"]["mpn"].strip(), (
        "C3's MPN must be read from the archive, not left empty"
    )
    assert by_designator["C1"]["value"] == "", (
        "a component with no Value must print an empty string, not an invented value"
    )
    assert set(by_designator["C3"]) == {"board", "designator", "value", "mpn"}


def test_the_sop_readback_recipe_keeps_its_readonly_and_live_gap_disclosure():
    """护 #87⑤ 的边界：配方只读归档，且不把未复测的 live 取档写成已验。"""
    section = _sop_readback_section()
    for token in ("只读", "不碰编辑器", "不写工程", "stdout"):
        assert token in section, f"the readback recipe lost its boundary token {token!r}"
    assert "sys.get_project_file" in section
    assert "未在本批复测" in section, (
        "the recipe claims a live archive transfer this batch did not verify"
    )
    assert "tests/test_doc_claims.py" in section, (
        "the SOP must name the test that keeps this recipe from drifting"
    )
    assert "C3" in section and "C1" in section, (
        "the recipe's coverage sentence must name what the pin reads"
    )


def test_pit_3_points_at_the_sop_readback_recipe():
    """pits #3 与 SOP 不许各说各话：坑表必须把读者送到同一条配方。"""
    pits = (REPO / "docs" / "pits.md").read_text(encoding="utf-8")
    rows = [line for line in pits.splitlines() if line.startswith("| 3 |")]
    assert len(rows) == 1, "docs/pits.md lost its readback row (pit 3)"
    row = rows[0]
    assert "`sch.readback`" in row
    assert "docs/review-sop.md" in row and "§3.2" in row
    assert "value/mpn" in row, "pit 3 must name the fields the recipe recovers"
    # 087E: 坑表与 SOP 必须说同一件事——新 connector 可选给，缺键/旧 connector
    # 才回落归档。只留其中一半就是把「读不到」或「已经能读」写成了唯一事实。
    for token in ("valueSource", "mpnSource", "ManufacturerId", "OtherProperty"):
        assert token in row, f"pit 3 lost the 087E optional-lift field {token!r}"


def test_the_sop_readback_section_states_the_optional_lift_before_the_recipe():
    """护 #87⑤ 的改口：SOP 必须先说新 connector 可选给，再说缺键才导归档。"""
    section = _sop_readback_section()
    for token in ("value", "mpn", "valueSource", "mpnSource", "ManufacturerId", "null"):
        assert token in section, f"the readback section lost the 087E field {token!r}"
    assert "缺键" in section or "没有这四个键" in section, (
        "the section must keep the old-connector / missing-key fallback explicit"
    )
    # 归档配方仍在同一段里、仍可直接跑（`test_the_sop_readback_recipe_runs_…` 提取它）。
    assert "build_project_model" in section


# ============================ #87② PCB 目视复核：几何与 viewport 两级证据
#: SOP §3.2 里 PCB 目视复核那条的标题（pits #23 的 PCB 边界指向它）。
#: 087F3 定稿：标题不再写「没有独立的已验图像通道」——test V4 上 viewport 通道已在线出图，
#: 标题得同时容得下几何与 viewport 两级，**但不等于**新能力已发布。
_PCB_VISUAL_MARKER = "- **PCB 目视复核：几何与 viewport 两级证据**"
_ACTIONS_TS = REPO / "connector" / "src" / "actions.ts"


def _sop_pcb_visual_section() -> str:
    """SOP 的 PCB 目视条：从标题到下一个顶层 bullet 为止。

    按**原文**切，不按模块级的 `SOP`（那份已把空白折叠，切不出行边界）——
    否则「这一条说了什么」会被后面几节的字混进来。
    """
    raw = (REPO / "docs" / "review-sop.md").read_text(encoding="utf-8")
    assert _PCB_VISUAL_MARKER in raw, (
        "docs/review-sop.md lost the PCB visual-review bullet — pit #23's PCB "
        "boundary would then point at nothing"
    )
    tail = raw.split(_PCB_VISUAL_MARKER, 1)[1]
    end = re.search(r"\n- \*\*", tail)
    return tail[: end.start()] if end else tail


def test_the_sop_separates_pcb_readonly_geometry_from_having_looked_at_the_board():
    """护 #87② 的第一句话：只读几何与「看过板子」是两条腿，不许合并。

    `pcb.readback` / `pcb.geometry` 回的是一组数字（位号/坐标/包围盒），
    `export.render` 出的才是图。**这条只钉文案与来源**：它不证明真机出过图，
    也不证明自绘/离线几何被渲染过——那种断言只有真机证据能给。
    """
    section = _sop_pcb_visual_section()
    for action in ("pcb.readback", "pcb.geometry"):
        assert f"`{action}`" in section, (
            f"the PCB visual bullet must name {action} as the read-only geometry route"
        )
    assert "`export.render`" in section
    assert "只读几何" in section and "几何复核" in section
    assert "数字" in section, "the bullet must say what the readback route returns"
    assert "这几件被读到了" in section, (
        "a readback ok must be described as 'these parts were read', never as a pass"
    )
    assert "没有 PCB 专用的第二个出图动作" in section, (
        "the bullet must say the render action is shared with the schematic route"
    )


def test_the_sop_never_turns_a_readback_or_a_png_into_a_visual_pass():
    """护 #87② 的第二句话：没图就写 missing / 人工待办，不写 visual-pass。

    `pcbImage` 的 `ok` 只等于「采集到一张合规 PNG」——087F1 之后这张 PNG 可能是
    viewport 级的，`ok` 的含义**不变**；`visual: missing` 才是「本次没有看过板子」
    的诚实写法。真机出图与否**不在本条断言范围**。
    """
    section = _sop_pcb_visual_section()
    assert "pcbImage: missing" in section
    assert "visual: missing" in section
    assert "人工待办" in section and "PCB 图未取到" in section
    assert "不证明有人看过" in section, (
        "a pcbImage ok must be read as 'a compliant PNG was collected', not as "
        "evidence that someone looked at it"
    )
    assert "伪造证据" in section
    # 唯一允许出现「视觉通过」的地方是那条否定式；把它当结论写就是造假。
    assert "PNG≠视觉通过" in section, (
        "the bullet must state that a PNG is not a visual pass by name"
    )
    assert "视觉通过" not in section.replace("PNG≠视觉通过", ""), (
        "the bullet must not claim a visual pass; the honest states are "
        "missing / failed / a named manual todo"
    )


def test_the_sop_keeps_the_v4_pcb_document_render_60s_boundary_as_history():
    """护 #87② 的第三句话：PCB 上的 60.01 s 是 **V4.1.93 实测**，钉在**文档出图路径**上。

    O2（2026-10-31）在已 `doc.open` + `document.current` 确证的 PCB1 上单发一次
    `timeoutMs:60000`，整 60.01 s 不返回；同会话原理图页秒回 ⇒
    `sch_ManufactureData.getExportDocumentFile` 那条路径是 schematic-only。
    087F1 的 viewport 分支不让这条读数过期：文档必须**同时**写实测读数、上限设计
    （`not-applicable` 的旧态处置仍在），**不许**回退成「本批没有复现」这类过期口径，
    也不许把 60 s 写成板子的性质。
    SOP 说的两个数字（`timeoutMs` 夹取 1–60 s、缺省 30 s）必须仍对得上
    connector 源码，否则文案里的「上限」就成了二手转述。
    """
    section = _sop_pcb_visual_section()
    assert "60.01" in section, (
        "the SOP must carry the measured wall clock of the V4 PCB document render timeout"
    )
    assert "4.1.93" in section, "the 60.01 s reading is 4.1.93's, not a general claim"
    assert "schematic-only" in section, (
        "the bullet must name the document-render path as schematic-only"
    )
    assert "只服务原理图" in section, (
        "the SOP must name the document render as schematic-only, not as a budget problem"
    )
    assert "不给 60 s 盲重试" in section
    assert "上限" in section and "TIMEOUT" in section
    assert "not-applicable" in section, (
        "a connector without the viewport capability still has to answer not-applicable"
    )
    assert "本批没有复现" not in section and "历史报告" not in section, (
        "the stale 'unreproduced this batch / historical report' wording is back; "
        "O2 reproduced it on V4.1.93"
    )
    source = _ACTIONS_TS.read_text(encoding="utf-8")
    assert "const EXPORT_RENDER_TIMEOUT_MS = 30_000;" in source, (
        "the connector no longer defaults to 30 s; the SOP's default is stale"
    )
    assert "const EXPORT_RENDER_TIMEOUT_MAX_MS = 60_000;" in source, (
        "the connector no longer clamps to 60 s; the SOP's upper bound is stale"
    )
    assert "1–60 s" in section and "30 s" in section


def test_the_sop_states_the_pcb_viewport_branch_as_accepted_but_unreleased():
    """护 #87② 的新态定稿（087F3 §8）：**已落 `3d4a0d5`（origin/main）、test V4 已在线验收、未发布**。

    087F1（PCB viewport 分支）与 087F2（`capabilities.pcbRenderViewport` 门）已由岳批准热更，
    2026-11-16 在 test V4 上跑完真机验收（PCB1/PCB2 直接出图、SVG 具名拒绝、默认全部页/板
    `review-evidence` exit 0、`pcbImage.status=ok` 三板）。所以文档既**不许**留着
    「未在线验收」的候选声明，也**不许**写成已发布/已上线：新态要带在线读数，同时保留
    旧态（缺旗标 → 零 render 调用 → `not-applicable`）与历史 60.01 s schematic-only 边界。
    本条对**新态 + 旧态**两侧都下钉，并回源码核旗标名与 channel/grade 取值。
    """
    section = _sop_pcb_visual_section()
    # 新态：能力旗标 + 通道语义 + 只收 png/page
    for token in ("pcbRenderViewport", "capabilities", "viewport", "evidenceGrade"):
        assert token in section, f"the PCB visual bullet lost the new-state token {token!r}"
    assert "不是 document render" in section, (
        "a viewport capture must be named as *not* a document render"
    )
    assert "PNG≠视觉通过" in section
    assert "format=png" in section and "scope=page" in section, (
        "the viewport branch accepts png + page only; the bullet must say so"
    )
    for token in ("svg", "pdf", "selection", "project", "NOT_IMPLEMENTED"):
        assert token in section, (
            f"the bullet must name what the PCB branch refuses ({token!r})"
        )
    # 在线验收读数：验收做过就要带读数，不能只说「验过了」
    for token in ("已在线验收", "3d4a0d5", "0.6.1", "196764", "93676",
                  "exit 0", "capture.ok=true", "pcbImage.status=ok", "P43"):
        assert token in section, (
            f"the accepted-but-unreleased bullet lost the live reading {token!r}"
        )
    # 旧态：缺旗标 = 零调用，不许拿 PCB 去试探（那正是 10 s / 60 s 的空等）
    assert "零 render 调用" in section, (
        "an old connector must be described as making no PCB render call at all"
    )
    assert "not-applicable" in section
    # 不许写成已发布/已上线；候选期的说法必须退场
    assert "已上线" not in section, "the branch is not shipped as a released capability"
    assert "已发布" not in section.replace('"已发布"', ""), (
        "only the negated '不是\"已发布\"' form may appear"
    )
    assert '这不是"已发布"' in section
    assert "工作树候选" not in section and "未在线验收" not in section, (
        "the pre-verification candidate wording is stale after the 2026-11-16 run"
    )
    # 未覆盖的宿主/板子
    assert "未发布" in section
    for token in ("生产非空板", "V3", "SVG/PDF"):
        assert token in section, (
            f"the bullet must state the uncovered scope {token!r}"
        )
    # 源码对拍：旗标名/通道取值必须还在两份实现里，文档不是自说自话
    live = (REPO / "src" / "boardwise" / "engines" / "liveevidence.py").read_text(
        encoding="utf-8"
    )
    assert 'PCB_VIEWPORT_CAPABILITY = "pcbRenderViewport"' in live
    assert 'PCB_RENDER_CHANNEL = "viewport"' in live
    assert 'PCB_RENDER_GRADE = "viewport"' in live
    connector = _ACTIONS_TS.read_text(encoding="utf-8")
    assert "pcbRenderViewport" in connector, (
        "the connector no longer publishes the capability the SOP gates on"
    )
    assert "channel: 'viewport'" in connector
    assert "evidenceGrade: 'viewport'" in connector


def test_every_pcb_visual_command_in_the_sop_uses_a_parameter_the_connector_reads():
    """护 #87② 的第四句话：固定命令里的参数名不许 invent。

    从 SOP 原文抠 `--action X --params '<json>'`，逐个参数回 connector 源码对，
    并确认动作真的注册过；参数名对不上就是文档自己编的（#87 的 old draft
    正是在这一步编出过不存在的高亮成功）。
    """
    section = _sop_pcb_visual_section()
    calls = re.findall(
        r"boardwise bridge call --action ([a-z.]+) --params '(\{[^']*?\})'", section
    )
    assert calls, "the PCB visual bullet lost its fixed `bridge call` commands"
    assert {action for action, _ in calls} == {"pcb.readback", "pcb.geometry"}
    bridge_doc = (REPO / "docs" / "bridge.md").read_text(encoding="utf-8")
    assert "--params" in bridge_doc, "`bridge call` no longer documents --params"
    source = _ACTIONS_TS.read_text(encoding="utf-8")
    for action, payload in calls:
        assert f"'{action}': bind(" in source, f"{action} is not a registered action"
        for key in json.loads(payload):
            assert f"params.{key}" in source or f"params?.{key}" in source, (
                f"the SOP tells the reader to pass {key!r} to {action}, but the "
                "connector never reads that parameter"
            )


def test_pit_23_carries_the_pcb_boundary_without_growing_a_new_pit_number():
    """护 #87② 的第五句话：坑表与 SOP 说同一句话，且不另开坑号。

    PCB 边界是同一个坑的另一个面：新开坑号会让「导出挂死」在坑表里看起来像
    两个不同的病。锚点原文必须仍在 SOP 里（上一条测试钉着它）。087F3 起坑表要
    **同时**保留旧态（60.01 s schematic-only 历史 + 缺旗标零调用）与候选态
    （viewport 分支：已落 `3d4a0d5`（origin/main）、test V4 已在线验收、未发布），不许只跟新文案改字符串。
    """
    pits = (REPO / "docs" / "pits.md").read_text(encoding="utf-8")
    rows = [line for line in pits.splitlines() if line.startswith("| 23 |")]
    assert len(rows) == 1, "docs/pits.md lost its export.render row (pit 23)"
    row = rows[0]
    assert "PCB 例外/边界" in row and "#87②" in row
    assert "docs/review-sop.md" in row and "§3.2" in row
    assert "PCB 目视复核：几何与 viewport 两级证据" in row, (
        "pit 23 must quote the SOP anchor verbatim or the pointer rots"
    )
    assert "`export.render`" in row and "`pcb.readback`" in row and "`pcbImage`" in row
    for token in ("V4.1.93", "60.01", "schematic-only", "not-applicable"):
        assert token in row, (
            f"pit 23 must carry the V4 O2 measured boundary token {token!r}; "
            "the '未复现' era wording is gone"
        )
    assert "已停止对 PCB 调用" not in row, (
        "the unconditional 'stopped calling on PCB' claim was replaced by the "
        "capability gate — an old connector makes no call, a flagged one may"
    )
    for token in (
        "pcbRenderViewport",
        "零 render 调用",
        "viewport",
        "PNG≠视觉通过",
        "3d4a0d5",
        "已在线验收",
        "未发布",
        "exit 0",
    ):
        assert token in row, (
            f"pit 23 must carry the 087F3 two-state token {token!r} — a pit table "
            "that only knows the old absolute claim sends the reader to the wrong "
            "recipe"
        )
    assert "未在线验收" not in row and "工作树候选" not in row, (
        "the pre-verification candidate wording is stale after the 2026-11-16 run"
    )
    assert "本批未复现" not in row and "没有逐项条目" not in row


def test_pit_27_records_both_the_v3_aggregate_and_the_v4_per_item_shape():
    """护 O3：主机 ERC 在 V4.1.93 返回逐条，坑表不能再说"所有版本都没有逐项"。

    V3（039 实测）只有 `counts/byType/total`；V4.1.93（2026-10-31 O3）每页 519 个
    `{type,rule,primitives}`、没有 `count`。connector 的归一化键 `entryShape` /
    `per-item` / `items` 必须仍在源码里，否则坑表描述的接口已经不存在；
    SOP 的两处 ERC 说明也必须按版本分家。
    """
    pits = (REPO / "docs" / "pits.md").read_text(encoding="utf-8")
    rows = [line for line in pits.splitlines() if line.startswith("| 27 |")]
    assert len(rows) == 1, "docs/pits.md lost its host-ERC row (pit 27)"
    row = rows[0]
    assert "没有逐项条目" not in row, (
        "pit 27 still claims host ERC has no per-item entries; V4.1.93 returns them"
    )
    for token in ("V3", "V4.1.93", "519", "entryShape", "per-item", "items",
                  "host-wide", "pages[].items"):
        assert token in row, f"pit 27 must state the current ERC contract token {token!r}"
    source = _ACTIONS_TS.read_text(encoding="utf-8")
    assert "entryShape" in source and "'per-item'" in source, (
        "the connector no longer emits entryShape='per-item'; pit 27 is stale"
    )
    assert "items" in source
    sop = (REPO / "docs" / "review-sop.md").read_text(encoding="utf-8")
    assert "V3 只有 host-wide 合计、没有逐条文本" in sop
    assert "V4.1.93 起返回值里" in sop and "直接带逐条对象" in sop


# ========================================== dsh 迁移：SOP 的两个入口必须同源
#: SOP 的**两份同步副本**。dsh 的 skill 扫描根是 `<repo>/.dsh/skills` 与
#: `<repo>/.agents/skills`（顶层 `<name>/SKILL.md`），`.kimi-code/` 不在其中；而 kimi
#: 的约定恰好就是 `.kimi-code/`。所以同一份 320 行 SOP 落两次——它们是**一份文件放在
#: 两个地方**，不是两个版本。两份路径与 `AGENTS.md` 的权威指针段逐字对应。
SOP_COPIES: tuple[str, ...] = (
    ".kimi-code/skills/boardwise/SKILL.md",
    ".agents/skills/boardwise/SKILL.md",
)


def test_release_levels_and_retry_policy_match_the_runner():
    from tools import release_check

    for relative in ('AGENTS.md', 'docs/testing-doctrine.md', 'docs/handoff.md', *SOP_COPIES):
        text = (REPO / relative).read_text(encoding='utf-8')
        assert 'tools/release_check.py' in text, relative
        assert '环境修复只复测失败项和关联用例' in text, relative
        assert '逐次明确批准' in text, relative
        for command, level in release_check.LEVELS.items():
            assert command in text and level in text, (relative, command)
        assert '四线全绿才交卷' not in text and '第三轮必须先' not in text, relative
    assert '普通补丁默认 L2' in (REPO / 'docs/roadmap.md').read_text(encoding='utf-8')
    doctrine = (REPO / 'docs/testing-doctrine.md').read_text(encoding='utf-8')
    for line in doctrine.splitlines():
        if line.startswith('.venv/Scripts/python.exe tools/release_check.py '):
            release_check.parser().parse_args(line.split()[2:])


def test_the_two_sop_copies_stay_byte_identical():
    """护 dsh 迁移（2026-10-22）：两份 SKILL.md 必须**逐字节**相同。

    失效时的样子（本钉就是为此写的）：在 `.kimi-code/` 那份里改一条纪律、忘了同步
    `.agents/` 那份。两边各自「存在、frontmatter 合法、指针解析得通」，所以没有任何东西
    会响——直到某个 dsh 会话按**另一套规矩**干活。这不是 DRY 洁癖：读哪份决定按哪套规矩
    办事，两份分叉就是两套 SOP（kimi 会话纠正过的坑，dsh 会话照旧踩）。

    比字节而不是比正文，是因为行尾也在契约里：`core.autocrlf=true` 下一次 checkout 会把
    两份一起写成 CRLF，逐字节仍然相等；只改一份的内容或行尾都会在这里红。搬家/复制用
    `cp`，不要手抄。
    """
    reference = REPO / SOP_COPIES[0]
    assert reference.is_file(), f"the SOP itself is missing: {SOP_COPIES[0]}"
    expected = reference.read_bytes()
    for relative in SOP_COPIES[1:]:
        path = REPO / relative
        assert path.is_file(), (
            f"the SOP copy at {relative} is missing — dsh's skill roots are "
            "`.dsh/skills` and `.agents/skills`, so a SOP that only lives under "
            "`.kimi-code/` is invisible there and its session silently loses R1–R3"
        )
        assert path.read_bytes() == expected, (
            f"{relative} drifted from {SOP_COPIES[0]} — the two are one file in two "
            "places; re-copy it (`cp`), never re-edit one side"
        )


# ===================== 宿主支持口径（0.6.5 正式口径：V3 停、V4 唯一、legacy 容器照留）
#: 岳 2026-12-01 定：0.6.5 起**不再支持立创 EDA 3.2.x 宿主**，不排适配、不修缺陷、不真机验收；
#: **V4 是唯一宿主目标**。`.epro2` / `.eprj2` 是**容器格式、不是宿主版本**，legacy 离线读取、
#: 解析器、夹具与历史证据全部保留。
#:
#: 这两件事必须分开钉：停的是**宿主支持**，保的是**容器与离线链路**。合成一句「V3 不再支持」
#: 会被读成「`.epro2`/`.eprj2` 也不要了」（岳当天的原话就是先否掉这一误读）；而整段原文快照
#: 又会把「改措辞」判成「改口径」。所以逐词钉一句话，断的是事实不是排版。
HOST_SCOPE_STOP_TOKENS: tuple[str, ...] = (
    "V3宿主（3.2.x）停止支持",
    "V4是唯一宿主目标",
)
HOST_SCOPE_CONTAINER_TOKENS: tuple[str, ...] = (
    "`.epro2`/`.eprj2`是**容器格式、不是宿主版本**",
    "legacy离线读取",
)
#: 宿主口径在 v3/v4 边界文档里是同一句话（去空白后与 SOP 共用同一组词）。
V3_V4_BOUNDARY = "docs/v3-v4-boundary.md"


def _tight(relative: str) -> str:
    """去空白后的正文：口径钉按整句找，换行是排版不是语义。"""
    return re.sub(r"\s+", "", (REPO / relative).read_text(encoding="utf-8"))


def test_both_sop_copies_stop_v3_host_support_and_name_v4_as_the_only_target():
    """护 0.6.5 宿主口径：V3 宿主停止支持、V4 唯一目标，**两份 SOP 都要写**。

    失效时的样子：口径只加在一份副本里（另一份 dsh 会话照旧按 V3 可支持干活），或者被下一次
    「顺手更新发布信息」的编辑抹掉。读者从 SOP 里读不到「3.2.x 不再修」，就会把历史坑当现行
    缺陷去复现、把 V3 真机验收重新排进批次——这正好是 0.6.5 要停掉的动作。
    """
    texts: dict[str, str] = {}
    for relative in SOP_COPIES:
        path = REPO / relative
        assert path.is_file(), f"the SOP copy at {relative} is missing"
        texts[relative] = _tight(relative)
    assert (REPO / SOP_COPIES[1]).read_bytes() == (REPO / SOP_COPIES[0]).read_bytes(), (
        "the two SOP copies drifted while carrying the host-scope declaration — "
        "they are one file in two places; copy with `cp`, never re-edit one side"
    )
    for relative, text in texts.items():
        for token in HOST_SCOPE_STOP_TOKENS:
            assert token in text, (
                f"{relative} lost the host-scope declaration {token!r} — 0.6.5 stopped "
                "supporting the V3 host; a SOP that does not say so re-opens V3 work"
            )


def test_the_sop_and_the_boundary_keep_both_legacy_containers_out_of_the_host_stop():
    """护同一条口径的另一半：**宿主停 ≠ 容器砍**。`.epro2` / `.eprj2` 仍是 legacy 离线链路。

    失效时的样子：把「V3 宿主停止支持」读成「`.epro2`/`.eprj2` 不要了」，连带删掉离线读取
    或历史夹具——那会砍掉 V4 也还在用的容器（V4 仍能打开 `.eprj2`），并让历史证据失去依据。
    三份文件（两份 SOP + 边界文档）必须说同一句话。
    """
    for relative in (*SOP_COPIES, V3_V4_BOUNDARY):
        text = _tight(relative)
        for token in HOST_SCOPE_CONTAINER_TOKENS:
            assert token in text, (
                f"{relative} lost {token!r} — the host stop must not be read as "
                "dropping the `.epro2` / `.eprj2` legacy offline containers"
            )


def test_the_boundary_doc_marks_its_v3_columns_as_history_not_as_support():
    """护边界文档：V3 列留着是**历史能力记录**，不是现行支持承诺；3.2.186 标历史校准。

    失效时的样子：矩阵还按「V3 = 现行、V4 = 部分」排版，读者就会照 V3 列排验收、把 V3 判成
    生产主路径；或者反过来把历史矩阵整段删掉，`if V3 / if V4` 的适配差异就没有依据了。
    两条都要：历史要留、要标历史。
    """
    boundary = _tight(V3_V4_BOUNDARY)
    for token in HOST_SCOPE_STOP_TOKENS:
        assert token in boundary, (
            f"{V3_V4_BOUNDARY} lost {token!r} — it is the唯一口径 for both lines"
        )
    for token in ("V3（历史，宿主停止支持）", "V4（唯一宿主目标）", "历史校准", "不再刷新"):
        assert token in boundary, (
            f"{V3_V4_BOUNDARY} lost {token!r} — the V3 columns must stay readable as "
            "history without being read as a live support promise"
        )
    assert boundary.count("V3（历史") >= 2, (
        f"{V3_V4_BOUNDARY} labels fewer than two V3 columns as history — the 版本矩阵 "
        "and 在线能力矩阵 both carry a V3 column"
    )


# ============================================ 537E：收尾顺序与交付边界（dsh 审查闭环）
#: 收尾小节从 `⓹ 收尾死一步` 起，到下一个 `### ` 标题为止。只解析**这一小节**：
#: 拿全文做等值比较，正文别处改一个字就红，钉住的是排版不是语义。
_SOP_TAIL_HEADING = "⓹ 收尾死一步"
#: 六步的**加粗标题**，按 SOP 要求的顺序。它们是顺序本身，不只是关键词。
_SOP_TAIL_STEPS = (
    "**结构化读取**",
    "**分诊**",
    "**environment / evidence 覆盖补全**",
    "**人工填 `review-summary.md`**",
    "**`boardwise review finalize --out <目录>`**",
    "**顺序交付**",
)


def _sop_tail_section() -> str:
    """`docs/review-sop.md` 的收尾小节（含 `⓹` 标题行，到下一个 `### ` 为止）。"""
    lines = SOP.splitlines()
    start = next((i for i, line in enumerate(lines) if _SOP_TAIL_HEADING in line), None)
    assert start is not None, (
        "docs/review-sop.md lost its `⓹ 收尾死一步` section — the 537E delivery order "
        "lives there"
    )
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("### ")),
        len(lines),
    )
    return "\n".join(lines[start:end])


def test_the_sop_tail_section_keeps_the_537e_order():
    """护 537E：收尾必须依次是 读取 → 分诊 → 覆盖补全 → 填总结 → finalize → 交付。

    失效时的样子（537E 之前）：SOP 的收尾只有「填 review-summary + 当面讲」两个动作，
    结构化读取、needs-manual 仍 pending、live/archive 覆盖分开、finalize 收据全没写；
    照着读的人照样解析 `runBoardwise` 的截断 stdout、照样用三词关掉无细节 ERC。
    """
    section = _sop_tail_section()
    positions: list[int] = []
    for step in _SOP_TAIL_STEPS:
        assert step in section, f"the 537E tail section lost its step {step!r}"
        positions.append(section.index(step))
    assert positions == sorted(positions), (
        "the 537E tail steps are out of order: " + " → ".join(_SOP_TAIL_STEPS)
    )
    assert "runBoardwise" in section and "截断" in section, (
        "the tail section stopped forbidding truncated `runBoardwise` stdout parsing"
    )
    assert "needs-manual" in section and "pending" in section, (
        "the tail section stopped saying a `needs-manual` slot stays pending"
    )


def test_the_sop_tail_section_keeps_finalize_and_the_board_verdict_apart():
    """护 537D2/537E：`finalize.ok`/退出 0 只是交付校验，板级结论只认 `report.conclusion`。

    失效时的样子：把 `finalize.ok` 读成板子通过（或拿 `summary.conclusion` 拼一句结论），
    于是交付校验冒充板级裁决；或者为了过闸，把模型记忆当手册证据、把归档当实时。
    """
    section = _sop_tail_section()
    assert "finalize.ok" in section and "不是板级通过" in section
    assert "report.conclusion" in section and "唯一权威" in section
    assert "在披露一致时可以交付" in section, (
        "the tail section stopped allowing partial/needs-manual deliveries when disclosed"
    )
    assert "只描述证据/交付覆盖" in section, (
        "the tail section stopped saying `partial` describes coverage, not a board verdict"
    )
    assert "编造证据" in section, "the tail section no longer forbids fabricating evidence"
    assert "模型记忆不是数据手册证据" in section
    assert "web_search" in section and "手册已核" in section, (
        "the tail section lost the rule that a failed web_search may not be worded as a "
        "checked datasheet"
    )
    assert "archive 不等于 live" in section
    assert "环境限制与证据缺口" in section and "披露" in section


def test_the_sop_tail_section_orders_the_dsh_receipt_before_present():
    """护 537D3：`boardwise_review_finalize` 成功之后才有 Session receipt，present 等它。

    失效时的样子（原会话 seq 431）：同一步里发检查与 present，present 在没有任何
    finalize 记录时把文件端出去；或把模型可写的手写 `finalize.json` 当成授权。
    闸由插件实现，但**顺序与「手写文件没有 Session 特权」是 SOP 必须说清的那一半**。
    """
    section = _sop_tail_section()
    finalize_at = section.index("boardwise_review_finalize")
    present_at = section.index("present")
    assert finalize_at < present_at, (
        "the tail section puts `present` before the Session receipt exists"
    )
    assert "不能与 finalize 并行" in section
    assert "手写 `finalize.json` 没有 Session 特权" in section
    assert "当前运行中的 DSH" in section and "新闸" in section, (
        "the tail section stopped warning that the running DSH has not loaded the new gate"
    )


def test_the_skill_review_route_compresses_the_tail_order_and_points_at_the_sop():
    """护 537E 的路由层：SKILL 只留压缩后的顺序 + 权威边界，细节指到 SOP。

    SKILL 是运行时必读的路由层（320 行预算由上面那条钉着），所以这里只要求它点到
    顺序与两个权威边界，不要求它复制 SOP 的正文。
    """
    skill = (REPO / SOP_COPIES[0]).read_text(encoding="utf-8")
    for token in (
        "收尾固定顺序",
        "boardwise_review_read",
        "runBoardwise",
        "boardwise_review_finalize",
        "present",
        "report.conclusion",
        "手写 `finalize.json` 没有 Session 特权",
        "docs/review-sop.md",
    ):
        assert token in skill, f"SKILL lost {token!r} from the review route"


def test_safety_plan_route_matches_the_review_parser():
    from boardwise.cli import build_parser
    from boardwise.engines.checkup import SAFETY_HEADING

    skill = (REPO / SOP_COPIES[0]).read_text(encoding="utf-8")
    route = skill.split("**收尾固定顺序**", 1)[1]
    assert route.index("覆盖补全") < route.index("--safety-plan") < route.index("人工填")
    section = SOP.split("### 3.0c ", 1)[1].split("### 3.1 ", 1)[0]
    for token in ("默认开启，用户可关闭", "先说明范围与风险", "boardwise review --safety-plan PLAN"):
        assert token in route and token in section
    assert SAFETY_HEADING in section and "不静默缩小范围" in section
    assert "不是空气间隙或爬电距离" in section and "不得把旧结论当作本轮" in section
    parser = build_parser()
    for args in (["review", "--safety-plan", "PLAN"],
                 ["review", "FILE.epro2", "--safety-plan", "PLAN", "--json", "NEW_PATH"]):
        assert f"boardwise {' '.join(args)}" in section
        assert parser.parse_args(args).safety_plan == ["PLAN"]


def test_safety_source_route_matches_the_review_parser():
    """护 068C1：`--safety-source DOC` 是真参数，SOP 与 SKILL 的路由也不许退回手填。

    旧入口报 `unrecognized arguments: --safety-source`，而手填来源的结果没有原件
    出处校验。这里把用户会原样照抄的三段命令逐字钉在 §3.0c，并要求 `build_parser()`
    真的解析出 `safety_source=["DOC"]`、`safety_plan=["CHOICE"]`：从文档或技能里
    删掉 `--safety-source`（退回手填）就该红，CLI 丢掉参数也一样。选择单必须由人
    确认，所以 §3.0c 还要点明 `confirmation.sha256` 取自 `selectionSha256` 且非签名。
    """
    from boardwise.cli import build_parser

    skill = (REPO / SOP_COPIES[0]).read_text(encoding="utf-8")
    section = SOP.split("### 3.0c ", 1)[1].split("### 3.1 ", 1)[0]
    parser = build_parser()
    cases = (
        (["review", "--safety-source", "DOC"], None),
        (["review", "--safety-source", "DOC", "--safety-plan", "CHOICE"], ["CHOICE"]),
        (["review", "FILE.epro2", "--safety-source", "DOC", "--safety-plan", "CHOICE",
          "--json", "NEW_PATH"], ["CHOICE"]),
    )
    for args, plan in cases:
        command = f"boardwise {' '.join(args)}"
        assert command in section, f"SOP §3.0c lost {command!r}"
        parsed = parser.parse_args(args)
        assert parsed.safety_source == ["DOC"], f"CLI lost --safety-source for {command!r}"
        if plan is not None:
            assert parsed.safety_plan == plan, f"CLI lost --safety-plan for {command!r}"
    for token in ("--safety-source DOC", "--safety-plan CHOICE",
                  "selectionSha256", "confirmation.sha256", "不是可执行计划",
                  "非签名", "不自动授予合规性", "不代选标准", "不许退回手填",
                  "OCR", "失效页按未核计"):
        assert token in section, f"SOP §3.0c lost {token!r}"
    for token in ("--safety-source DOC", "--safety-plan CHOICE",
                  "boardwise review --safety-plan PLAN"):
        assert token in skill, f"SKILL lost {token!r} from the safety route"


def test_safety_conditions_example_asks_before_approval(tmp_path):
    from boardwise.cli import _pdf_text
    from boardwise.engines.reviewsafety import run_safety_source

    section = SOP.split("**只追问所选条款缺少的产品实况**", 1)[1].split("**表格与跨行工况**", 1)[0]
    doc = tmp_path / "example.txt"
    doc.write_text(re.search(r"例如合成条文 `([^`]+)`", section).group(1), encoding="utf-8")
    source = run_safety_source(None, doc, None, _pdf_text)
    item = json.loads(re.search(r"```json\n(.*?)\n```", section, re.S).group(1))
    selection = {"schema": "boardwise.safetySelection/1", "document": "示例", "revision": "A",
                 "sourceSha256": source["sourceSha256"], "items": [item]}
    path = tmp_path / "choice.json"

    def submit():
        path.write_text(json.dumps(selection), encoding="utf-8")
        return run_safety_source(None, doc, path, _pdf_text)

    pending = submit()
    assert pending["schema"] == "boardwise.safetyQuestions/1" and "selectionSha256" not in pending
    assert [(q["id"], q["field"]) for q in pending["questions"]] == [("P1L1", "altitudeM")]
    answer = re.search(r"补 `([^`]+)`，重跑", section).group(1)
    item["conditions"].update(json.loads("{" + answer + "}"))
    proposal = submit()
    assert proposal["schema"] == "boardwise.safetyProposal/1" and proposal["selectionSha256"]
    assert proposal["items"][0]["conditions"]["altitudeM"] == 1500
    skill = (REPO / SOP_COPIES[0]).read_text(encoding="utf-8")
    assert "按 `questions`" in skill and "代填 `conditions`" in skill


def test_safety_table_examples_match_the_extractor(tmp_path):
    """Check the actual examples, including cell addresses a reviewer selects."""
    from boardwise.cli import _pdf_text
    from boardwise.engines.reviewsafety import run_safety_source

    section = SOP.split("**表格与跨行工况**", 1)[1].split("### 3.1 ", 1)[0]
    examples = dict(re.findall(r"```(md|csv)\n(.*?)\n```", section, re.S))

    def extract(ext):
        path = tmp_path / f"example.{ext}"
        path.write_text(examples[ext], encoding="utf-8")
        return run_safety_source(None, path, None, _pdf_text)

    table = extract("md")
    first, second = table["candidates"]
    assert (first["id"], second["id"]) == ("P1L3", "P1L4")
    assert first["condition"] == second["condition"] == "常温"
    assert {"P1L1", first["id"]} <= {row["id"] for row in second["support"]}
    assert table["possibleConflicts"][0]["limits"] == {"P1L3": 2.54, "P1L4": 3}
    assert any(row.get("id") == "P1L5" for row in table["unresolved"])
    cells = extract("csv")["candidates"]
    assert [(c["id"], c["condition"], c["minimumMm"]) for c in cells] == [
        ("P1L2C5", "常温", 2.54), ("P1L2C6", "湿热", 3),
    ]
    for cell in cells:
        assert cell["support"][0]["quote"] == examples["csv"].splitlines()[0]
    first_line, next_line = re.search(r"正文中 `([^`]+)` 和紧邻下一行 `([^`]+)`", section).groups()
    examples["txt"] = first_line + "\n" + next_line
    [split] = extract("txt")["candidates"]
    assert split["id"] == "P1L1" and split["quote"] == first_line
    assert split["support"][0]["quote"] == next_line


def test_rust_platform_names_the_real_case_book_size():
    """护 `docs/rust-platform.md` §3 的那句「仓库 case book 当前有 **N 个 case**」。

    唯一的量是 `contracts/differential/cases.json` 的 `cases` 长度；文档只是它的转述。
    失效形态：加了一组差分 case（038M 从 9 变 11、038N 从 11 变 13、038T 从 13 变 15）
    而平台文档仍写旧数——读的人会误判 Rust 覆盖率；反向同样算漂移——文档一旦不再提
    `device-library-sample`、`footprint-library-sample` 或 `footprint-declared-sample`，
    那句「五组各一个 kind、两个 case id」、「三组才是库投影」与「最后一组是声明解析投影」
    就失去字面支撑，读者找不到 DEVICE / FOOTPRINT / DECLARED 投影的入口。
    """
    cases = json.loads(
        (REPO / "contracts" / "differential" / "cases.json").read_text(encoding="utf-8")
    )["cases"]
    platform = re.sub(
        r"\s+",
        " ",
        (REPO / "docs" / "rust-platform.md").read_text(encoding="utf-8"),
    )
    count = len(cases)
    assert f"**{count} 个 case**" in platform, (
        "docs/rust-platform.md's case-book count drifted from "
        f"contracts/differential/cases.json ({count} cases)"
    )
    for kind, label in (
        ("device-library-sample", "DEVICE"),
        ("footprint-library-sample", "FOOTPRINT"),
        ("footprint-declared-sample", "DECLARED"),
    ):
        assert kind in platform, (
            f"docs/rust-platform.md no longer names `{kind}` — the {label} "
            "projection kind lost its entry in the case-book paragraph"
        )


def test_the_cbb_book_pins_its_negative_controls_and_its_unproven_lead():
    """护 038Q 的两处口径钉，它们都是「删掉一句就变成假话」的脆弱点。

    ① 原生 `block_symbol` 的本地解析与放置尚未实现，`type 17` 只是线索。任务书一旦把「待证实」写丢、
    或把「先读后写」写丢，后来的人就会照着线索去写解析或先写后补证据（R3 的反面）。
    ② 三条 negative control 是「兼容 CBB」这句话的全部支撑：已接块端口静默、真悬空仍报、
    普通器件读数不变。少一条，误报修复就会退化成全局静默。
    ③ 兼容矩阵的要求归 `tasks/shared-platform.md` 的集成锁管；它被删掉时，以后每批都会
    拿单一维度的绿读数冒充兼容。
    """
    book = re.sub(
        r"\s+",
        " ",
        (REPO / "tasks" / "038q_cbb_native.md").read_text(encoding="utf-8"),
    )
    for token in (
        "type 17 待证实",
        "先读后写",
        "block_symbol",
        "已接块端口",
        "真悬空",
        "普通器件读数不变",
    ):
        assert token in book, f"tasks/038q_cbb_native.md lost {token!r}"
    platform = re.sub(
        r"\s+",
        " ",
        (REPO / "tasks" / "shared-platform.md").read_text(encoding="utf-8"),
    )
    for token in ("兼容矩阵", "negative control", "未覆盖不得写"):
        assert token in platform, f"tasks/shared-platform.md lost {token!r}"


def test_the_boundary_doc_names_the_multi_board_guards_without_hiding_the_gap():
    """护 038P1 之后 `docs/v3-v4-boundary.md` 与 `tasks/shared-platform.md` 的口径。

    多板合流的三道守卫（相同库副本允许 / 分歧拒绝 / 重复 PCB 拒绝 / 无 uuid 板按文件名）
    是「多板能读了」这句话的全部支撑；边界文档一旦退回泛泛的「多板未支持」，或把守卫写丢，
    后来的人就会以为多板 + 库要么全能读、要么全都不能读——两种误读都会让人跳过真实样本。
    缺口那句同理：守卫只有合成证据，**真实多板 + 库工程未实测**必须留着，否则合成样本
    会被读成真机覆盖。

    `tasks/shared-platform.md` 的集成锁要求每批写 negative control，两个多板例子是它唯一的
    具体样式：少了它们，「不该变的东西必须不变」就退化成一句口号。
    """
    def tight(relative: str) -> str:
        return re.sub(r"\s+", "", (REPO / relative).read_text(encoding="utf-8"))

    boundary = tight("docs/v3-v4-boundary.md")
    for token in ("相同库副本允许", "分歧拒绝", "重复PCB拒绝", "按文件名命名"):
        assert token in boundary, (
            "docs/v3-v4-boundary.md no longer states the multi-board guard "
            f"{token!r} — the boundary fell back to a blanket 「多板未支持」"
        )
    assert "真实多板+库工程未实测" in boundary, (
        "docs/v3-v4-boundary.md lost the honest gap: the guards are synthetic-sample "
        "evidence, no real multi-board + library project has been read"
    )

    platform = tight("tasks/shared-platform.md")
    for token in ("分歧库", "重复PCB"):
        assert token in platform, (
            "tasks/shared-platform.md no longer carries the multi-board negative "
            f"control example {token!r}"
        )


# ============================ 绘制线专项 skill（分岛裁决与路由，2026-11-04）
#: 绘制线专项 skill 的**两份同步副本**，规矩同 :data:`SOP_COPIES`：一份文件放两个地方
#: （kimi 读 `.kimi-code/`，dsh 扫 `.agents/skills`），复制用 `cp`、不许手抄。
DRAW_SOP_COPIES: tuple[str, ...] = (
    ".kimi-code/skills/boardwise-draw/SKILL.md",
    ".agents/skills/boardwise-draw/SKILL.md",
)


def _frontmatter(document: str) -> dict[str, str]:
    """frontmatter 的顶层 `<key>: <value>` 对（本仓库用的是扁平形态，不解析 YAML）。"""
    lines = document.splitlines()
    assert lines and lines[0] == "---", "the file does not open with frontmatter"
    block: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return block
        key, sep, value = line.partition(":")
        assert sep, f"frontmatter line without a colon: {line!r}"
        block[key.strip()] = value.strip()
    raise AssertionError("the frontmatter is not closed by a second `---`")


def test_the_draw_skill_ships_as_two_byte_identical_copies():
    """护绘制线专项 skill 的两个入口：必须都在场、逐字节相同。

    失效时的样子：只写 `.kimi-code/skills/boardwise-draw/`——kimi 会话看得到，
    dsh 的 skill 根是 `.agents/skills`，它的绘制会话会退回总 SOP，分岛提交条件、
    成对支路一致性、机器闸/视觉闸的分工整套静默消失。
    """
    reference = REPO / DRAW_SOP_COPIES[0]
    assert reference.is_file(), f"the draw skill is missing: {DRAW_SOP_COPIES[0]}"
    expected = reference.read_bytes()
    for relative in DRAW_SOP_COPIES[1:]:
        path = REPO / relative
        assert path.is_file(), (
            f"the draw skill copy at {relative} is missing — dsh scans "
            "`.agents/skills`, so this entry would be invisible there"
        )
        assert path.read_bytes() == expected, (
            f"{relative} drifted from {DRAW_SOP_COPIES[0]} — the two are one file "
            "in two places; re-copy it (`cp`), never re-edit one side"
        )


def test_the_draw_skill_declares_its_name_and_its_trigger_surface():
    """护 skill 的可发现性：frontmatter 名字必须是 `boardwise-draw`，触发面要覆盖
    原理图绘制 / PresentationSpec / 分岛 / 布局布线 / draw 编译与画回编辑器。

    失效时的样子：名字抄成 `boardwise`（两个 skill 抢一个名字，加载哪个看运气），
    或描述只写「画图」——分岛、旗标、视觉自审的调用就落不到这个 skill 上。
    """
    skill = (REPO / DRAW_SOP_COPIES[0]).read_text(encoding="utf-8")
    front = _frontmatter(skill)
    assert front.get("name") == "boardwise-draw", (
        "the draw skill's frontmatter name must be `boardwise-draw`, got "
        f"{front.get('name')!r}"
    )
    for key in ("description", "whenToUse"):
        assert front.get(key), f"the draw skill frontmatter lost `{key}`"
    surface = front["description"] + "\n" + front["whenToUse"]
    for token in ("原理图", "PresentationSpec", "分岛", "布局布线", "draw compile"):
        assert token in surface, (
            f"the draw skill's trigger surface lost {token!r} — a caller asking "
            "for that job would not load this skill"
        )


def test_the_draw_skill_keeps_its_ruling_rules():
    """护本批立下的裁决规则本身：语义归属、拆岛前三条、成对一致性、两道闸分工、
    修复优先级、责任边界与反例。只钉语义关键词，不做全文等值（排版不是契约）。

    失效时的样子：规则被压成「机器闸全过即可交付」（`E` 被删），或把「编译能过」
    重新当成拆岛的合法理由（`B` 被删），或不再说明哪些关系是已有合同、哪些要派单
    （于是有人以为解释器已经自动保证成对支路）。
    """
    skill = (REPO / DRAW_SOP_COPIES[0]).read_text(encoding="utf-8")
    for token in (
        "语义归属优先",
        "功能理由",
        "预期图形结果",
        "等节距",
        "不自动语义分岛",
        "agent-adjusted",
        "机器全绿不改变判废结论",
        "没实现的约束",
        "每条不连续导线都要有可见去向",
        "导线终点的合法绕行距离",
        "禁止用焊盘欧氏距离",
    ):
        assert token in skill, f"the draw skill lost its ruling {token!r}"


def test_the_draw_skill_mentions_only_real_commands():
    """同 :func:`test_skill_md_mentions_only_real_commands` 的尺子对准绘制线 skill：
    文档指向的命令必须是 CLI 真注册过的（正反两向），不许写出想象中的子命令。"""
    skill = (REPO / DRAW_SOP_COPIES[0]).read_text(encoding="utf-8")
    tops, tree = _cli_commands()
    known = set(tops)
    for parent, subs in tree.items():
        known.update(f"{parent} {sub}" for sub in subs)
    mentioned, unknown_tops = _mentioned_commands(skill)
    stale = sorted(m for m in mentioned if m not in known)
    assert stale == [], (
        "the draw skill names commands the CLI no longer has: " + ", ".join(stale)
    )
    assert sorted(unknown_tops) == [], (
        "the draw skill mentions `boardwise <word>` for commands the CLI never "
        "registered: " + ", ".join(sorted(unknown_tops))
    )


def test_the_draw_skill_pointers_resolve():
    """路由层的指针必须落地：skill 里点到的 `docs/*.md` / `tasks/*.md` 都得在。"""
    skill = (REPO / DRAW_SOP_COPIES[0]).read_text(encoding="utf-8")
    missing = [
        ref
        for ref in sorted(set(re.findall(r"(?:docs|tasks)/[A-Za-z0-9._-]+\.md", skill)))
        if not (REPO / ref).is_file()
    ]
    assert missing == [], (
        "the draw skill points at files that do not exist: " + ", ".join(missing)
    )


def test_the_general_sop_and_the_agents_route_still_lead_to_the_draw_skill():
    """护路由：总 SOP 的两份副本与 `AGENTS.md` 都必须把绘制线指向 `boardwise-draw`，
    同时**保留** `boardwise` 作为通用 SOP / 真机纪律的权威入口。

    失效时的样子：新 skill 建好了但没人路由（等于没写），或者为了加路由把总 SOP 的
    权威指针删掉，于是通用 R1–R3 失去唯一出处。
    """
    for relative in SOP_COPIES:
        skill = (REPO / relative).read_text(encoding="utf-8")
        assert "boardwise-draw" in skill, (
            f"{relative} no longer routes the drawing line to the boardwise-draw skill"
        )
        assert "绘制线任务必须加载" in skill, (
            f"{relative} lost the hard requirement that draw-line tasks load the "
            "draw skill"
        )
        assert "docs/draw.md" in skill, (
            f"{relative} stopped pointing at the drawing manual"
        )

    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "绘制线任务开工前必须加载" in agents, (
        "AGENTS.md lost the hard routing requirement for draw-line tasks"
    )
    for relative in DRAW_SOP_COPIES:
        assert relative in agents, f"AGENTS.md does not name the draw skill entry {relative}"
    for relative in SOP_COPIES:
        assert relative in agents, (
            f"AGENTS.md dropped the general SOP entry {relative} — boardwise must "
            "stay the authority for R1–R3 and the live-editor discipline"
        )

    draw_line = (REPO / "tasks" / "draw-line.md").read_text(encoding="utf-8")
    assert "boardwise-draw" in draw_line, (
        "tasks/draw-line.md does not require loading the boardwise-draw skill"
    )
    assert "开工前必须加载" in draw_line, (
        "tasks/draw-line.md lost the hard loading requirement"
    )


def test_joint_service_seating_claims_keep_their_scope_and_behavior_test_references():
    """护 548P54/P55 文案边界与行为用例指针，不拿文案钉替算法验收。

    失效时的样子：把 module.branchOrder 偷换成 branches 数组序/固定上下，
    把合成链的绿写成真实 WiFi/整页/真机完成，或留下已不存在的测试名作证。
    本钉只验声明及引用仍在；算法因果仍由被引用用例和独立变异验证。
    """
    draw = (REPO / "docs/draw.md").read_text(encoding="utf-8")
    section = draw.split("### Joint service groups (", 1)[1].split("\n### ", 1)[0]
    flat = _squash(section)
    for claim in (
        "Historical 548J-A/B1 status",
        "the later bounded capabilities below",
        "one column an existing `GAP` farther outward",
        "Rows, columns and variants share the original complete-build budget",
        "an unsuccessful attempt cannot move the next attempt's seed",
        "`modules[].branchOrder` names at least two members of a power-pull group",
        "real host **from-pin rows**",
        "natural near-to-far foot-distance order matches that declaration",
        "same host and terminal net align only on a common real from-pin row",
        "no common row means no invented coordinate",
        "contradicts the declaration cannot be accepted",
        "the compiler refuses by name",
        "not the `serviceGroups[].branches` array order",
        "promises no fixed upper/lower coordinate",
        "No declaration keeps the original path",
        "pull-downs are outside this new preference",
        "no claim that all pull-down geometry is correct",
        "not acceptance of an automatic real WiFi drawing, the complete page or a live editor result",
        "they do not replace the algorithm tests",
    ):
        assert claim in flat, f"joint service seating lost its boundary: {claim!r}"

    references = re.findall(r"`(tests/test_548p(?:54|55)_[a-z_]+\.py)::(test_[a-z_]+)`", section)
    expected = {
        "tests/test_548p54_service_columns.py": {
            "test_one_outward_column_reaches_the_complete_builder",
            "test_complete_build_budget_can_stop_before_the_new_column",
            "test_refused_complete_build_cannot_move_the_next_columns_seed",
        },
        "tests/test_548p55_service_order.py": {
            "test_stated_near_order_and_shared_rail_reach_the_real_row",
            "test_reversing_intent_selects_the_other_natural_pin_row",
            "test_reversed_intent_is_drawn_when_its_natural_row_is_physically_reachable",
            "test_no_common_real_row_does_not_invent_a_shared_coordinate",
            "test_branch_array_order_cannot_change_the_stated_reading",
            "test_no_statement_keeps_the_preexisting_success_byte_for_byte",
            "test_a_pull_on_another_terminal_is_not_aligned_by_its_neighbour",
            "test_pull_down_order_does_not_enable_the_pull_up_preference",
        },
    }
    assert len(references) == 11, "the bounded seating claims lost a behavior test reference"
    assert set(references) == {
        (relative, name) for relative, names in expected.items() for name in names
    }, "the bounded seating claims cite a different behavior case"
    for relative, name in references:
        source = (REPO / relative).read_text(encoding="utf-8")
        assert re.search(rf"^def {re.escape(name)}\(", source, re.MULTILINE), (
            f"docs/draw.md cites a behavior test that does not exist: {relative}::{name}"
        )


def test_the_subagent_dispatch_rule_keeps_all_six_sections_and_the_incident():
    """护 `AGENTS.md` 的派单六节（岳 2026-11-14 定）。

    失效时的样子：有人把六节表删成一句"派单要写清范围"，于是派单又变成短派单，
    子代理只能猜上下文；本次事故（548K）就是这么来的——三条用例全钉在改动前就恒成
    立的值上，把因果 hunk 变异成 `if False:` 之后仍然 3 passed，真缺口一条都没覆盖。
    所以六节标题与事故记录都必须留在文件里，删掉任何一节即红。
    """
    agents = _squash((REPO / "AGENTS.md").read_text(encoding="utf-8"))
    for section in ("前因后果", "当前树状态", "文件域与禁触清单",
                    "交付物与验收", "纪律与红线", "预算与交卷格式"):
        assert section in agents, (
            f"AGENTS.md 的派单六节少了「{section}」——短派单会让子代理产出空转的绿"
        )
    assert "派单必须写全六节" in agents, (
        "AGENTS.md lost the headline rule that a dispatch must carry all six sections"
    )
    assert "在变异下仍然绿" in agents and "548K" in agents, (
        "AGENTS.md lost the 548K incident record that a green suite is not coverage"
    )


# ============================ 548O：基准口径（2026-11-14）


def test_the_draw_baseline_rule_demotes_the_retired_fingerprint():
    """护 `docs/draw.md` §Baseline 与 `tasks/draw-line.md` §4 的基准口径（548O 复盘）。

    失效时的样子：下一任又把 `geometry_sha256` 逐字节不变当成通过，于是又拿一张**已判废**
    的图当质量基准——548M/548N2/548O 就是这么连着三批报绿的。`8802d317cfae…` 是 **548L
    自己**的候选（`evidence/548L/renders/cand1.layout.json:581`），当时已被视觉闸判废，却被
    写成"默认页逐字节不变"的验收线；它连"默认页"都不是（该 spec 带 `stubLaneReserve: true`，
    开关全关是 `81557467…`）。所以作废声明、P44 四条目标与"指纹≠基准"这句都必须留在文件里，
    删掉任一项即红。
    """
    draw = _squash((REPO / "docs/draw.md").read_text(encoding="utf-8"))
    line = _squash((REPO / "tasks/draw-line.md").read_text(encoding="utf-8"))
    for text in (
        "a fingerprint is not a quality reference",
        "It never proves the drawing is readable",
        "is not a pass",
        "8802d317cfae",
        "81557467",
        "diagnostics, not universal acceptance thresholds",
    ):
        assert text in draw, (
            f"docs/draw.md 的 §Baseline 少了 {text!r}——少了它，「逐字节不变」又会变成通过")
    assert "指纹" in line, (
        "tasks/draw-line.md §4 lost the word that byte pins are fingerprints")
    assert "不得把「逐字节不变」写成通过" in line, (
        "tasks/draw-line.md §4 lost the rule that byte-identity is never a pass")
    assert "8802d317cfae" in line and "勘误" in line, (
        "tasks/draw-line.md lost the errata that retires 548L's own candidate")


def _assert_p44_functional_metrics(draw: str) -> None:
    """护 P44 本身会违反的旧 P1/P4 门槛，不能只加一句勘误却保留错误表格。"""
    p1 = _table_row(draw, "P1")
    p4 = _table_row(draw, "P4")
    assert "functional host-pin groups" in p1, (
        "P1 must inspect host-pin groups rather than impose one branch distance")
    assert "50 / 95 / 70 / 205 / 165" in p1, (
        "P1 must disclose P44's actual branch distances, including decoupling")
    assert "functional subgroup relationships" in p4, (
        "P4 must inspect subgroup relationships rather than impose origin span")
    assert "265 × 25" in p4, "P4 must disclose the human reference's actual span"
    for row in (p1, p4):
        assert "diagnostic only" in row, (
            "P1/P4 numerical readings must remain diagnostic in the table itself")


def test_the_draw_baseline_uses_p44_functional_relationships():
    """岳授权按 P44 功能关系纠正机械指标；25/205/165 不能再把人工样例判废。"""
    draw = (REPO / "docs/draw.md").read_text(encoding="utf-8")
    line = _squash((REPO / "tasks/draw-line.md").read_text(encoding="utf-8"))
    _assert_p44_functional_metrics(draw)
    assert "以 P44 样例为准，按功能关系修正机械指标" in draw
    assert "无必要绕行仍是拒因" in line
    assert "均只作诊断，不设成新阈值" in line


# ============================ 589：lint 谓词清单与机器源/规格一致（2026-11-24）


def test_the_draw_lint_predicate_lists_match_the_machine_table():
    """护 `docs/draw.md` 落图 SOP 的谓词清单与 S-08/S-11 的机器闸措辞（568A-H3）。

    失效时的样子：文档又写成「九条几何谓词」（代码跑到 17 条时它就是这么写的），或
    加了新谓词只改代码不改文档——工程师按清单评估「这页过了哪些闸」，漏掉的正是真在
    跑的那几条（L11×2 / L12×3 / L5-wire-rail-conflict）。钉子读
    `PREDICATES` / `NETLIST_PREDICATES`（机器源），不读二手转述；规格侧钉 S-08/S-11
    对应的两个谓词 id 仍在、且级别是 ERROR（文档把「判废」写成「提醒」即红）。
    """
    from boardwise.engines import drawlint

    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    assert "几何闸（" in draw and "仅网表闸（" in draw, (
        "docs/draw.md 落图 SOP 段缺了「几何闸（…）/ 仅网表闸（…）」两行清单")
    geometry_start = draw.index("几何闸（")
    netlist_start = draw.index("仅网表闸（", geometry_start)
    netlist_end = draw.index("\n\n", netlist_start)
    pattern = re.compile(r"`(L\d+[a-z]?-[a-z-]+)`")
    geometry = set(pattern.findall(draw[geometry_start:netlist_start]))
    netlist = set(pattern.findall(draw[netlist_start:netlist_end]))
    live = {predicate for predicate, _ in drawlint.PREDICATES}
    assert geometry | netlist == live, (
        "docs/draw.md 的谓词清单与 PREDICATES 不一致: "
        f"文档多 {sorted((geometry | netlist) - live)}，"
        f"代码多 {sorted(live - (geometry | netlist))}"
    )
    assert netlist == set(drawlint.NETLIST_PREDICATES)
    assert geometry.isdisjoint(netlist)

    spec = (REPO / "docs" / "schematic-style-spec.md").read_text(encoding="utf-8")
    levels = dict(drawlint.PREDICATES)
    for predicate in ("L13-non-orthogonal", "L13-crossing-budget"):
        assert predicate in spec, (
            f"规格没写 {predicate}——S-08/S-11 又退回成只有人眼能看的规格")
        assert levels[predicate] == "ERROR", (
            f"{predicate} 不再是 ERROR——「判废」被悄悄改成了「提醒」")


def test_the_crossing_budget_floor_is_documented_as_a_general_rule():
    """护 589B 的 S-11 口径（岳 2026-11-24 裁定）：页级 ERROR 要**同时**严格超过 3 处
    与 2%，即 `max(L6_PAGE_WARN, 0.02 × 段数)`；下限是通用规则，不是 P24 白名单。

    失效时的样子：文档又退回「2% 没有绝对下限/待裁」的旧冲突描述（下一任照着改回纯 2%，
    P24 与所有小页再被判废），或悄悄写成 `>=`/`or`；或为了 P24 给它开一条特判——那违反
    通用闸原则。钉子读代码常量（`S11_CROSSING_BUDGET` 仍是 0.02、`L6_PAGE_WARN` 仍是 3）
    与两份文档的口径句，不读二手转述。
    """
    from boardwise.engines import drawlint

    assert drawlint.S11_CROSSING_BUDGET == 0.02, (
        "2% 常量被改动了——下限收口不该动比例本身")
    assert drawlint.L6_PAGE_WARN == 3, (
        "L6 页级 3 site 阈值被改动了——下限就是它，改了等于换规则")

    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    spec = (REPO / "docs" / "schematic-style-spec.md").read_text(encoding="utf-8")
    for name, text in (("docs/draw.md", draw), ("docs/schematic-style-spec.md", spec)):
        assert "同时严格超过 3 处和 2%" in text, (
            f"{name} 丢了下限口径（同时严格超过 3 处和 2%）")
        assert "P24" in text and "evidence/589/P24_s11_conflict.txt" in text, (
            f"{name} 丢了 P24 的实测证据指针")
        assert "2% 没有绝对下限" not in text, (
            f"{name} 还在写「2% 没有绝对下限/待裁」的过时冲突描述")
    assert "待岳裁定" not in spec.split("S-08 / S-11 的机器闸", 1)[1].split(
        "## 四、", 1)[0], "规格的 S-08/S-11 小节还写着「待岳裁定」——规则已经落地"


@pytest.mark.parametrize("property_,old_rule", [
    ("P1", "a pull-up / decoupling body sits 30–65 units from its own host pin"),
    ("P4", "the island is two-dimensional; origin y-span must be at least 60"),
])
def test_the_draw_baseline_rejects_restored_mechanical_gates(property_, old_rule):
    """负对照：仅在内存恢复错误表格行，即使勘误和指纹声明仍在也必须红。"""
    draw = (REPO / "docs/draw.md").read_text(encoding="utf-8")
    mutated = draw.replace(_table_row(draw, property_),
                           f"| {property_} | {old_rule} | fixed gate | fails |")
    assert "diagnostics, not universal acceptance thresholds" in _squash(mutated)
    assert "8802d317cfae" in mutated and "is not a pass" in mutated
    with pytest.raises(AssertionError, match="must inspect"):
        _assert_p44_functional_metrics(mutated)


def test_the_draw_skill_keeps_the_acceptance_independence_rule():
    """护 `boardwise-draw` §5B「验收独立性」（2026-11-14 问责后立，548O 事故）。

    失效时的样子：实现者给自己的图签字，主代理看一眼"两条读数一致"就放行——548O 就是
    把"拒因搬家"当成了进展，连续两轮没修好同一张页。四条都必须留在**两份同步副本**里，
    删任一条即红。
    """
    for path in (".agents/skills/boardwise-draw/SKILL.md",
                 ".kimi-code/skills/boardwise-draw/SKILL.md"):
        doc = _squash((REPO / path).read_text(encoding="utf-8"))
        assert "验收独立性" in doc, f"{path} lost the section title"
        for text in ("不拿实现者的推理", "试图推翻", "能否证伪",
                     "先侦察再实现", "P1–P4"):
            assert text in doc, f"{path} lost {text!r}"


def test_700an_zero_copper_between_islands_is_pinned_in_docs_and_both_skills():
    """The retired page-level ``mainPath`` wire exception must not reappear as prose."""
    draw = _squash((REPO / "docs" / "draw.md").read_text(encoding="utf-8"))
    architecture = _squash((REPO / "docs" / "architecture.md").read_text(encoding="utf-8"))
    assert "Zero copper between islands (700AN)" in draw
    assert "retired historical contract" in draw
    assert "no conductor may join two of them" in architecture
    assert "one exception is the flow edge" not in architecture
    for path in (
        ".agents/skills/boardwise-draw/SKILL.md",
        ".kimi-code/skills/boardwise-draw/SKILL.md",
    ):
        skill = _squash((REPO / path).read_text(encoding="utf-8"))
        assert "两岛之间有没有铜" in skill, f"{path} lost the copper-first island decision"
        assert "`mainPath` 不是例外" in skill, f"{path} restored the retired exception"


# ============================ 700AE：引脚直出与密集支路文字（2026-12-04 工程师样式裁决）


def test_the_pin_escape_and_dense_branch_verdicts_are_pinned_in_the_spec_and_both_skill_copies():
    """护 2026-12-04 工程师原理图样式裁决的**声明面**：S-22「先直出、后弯折」、密集水平
    R/C/L 支路的「两端、线上方」文字变体、90° 无结点交叉的边界，以及两份 `boardwise-draw`
    副本里写死的引脚直出责任——这些必须落在仓库里，不能只活在会话记录。

    失效时的样子：下一个人继续让导线在引脚脚尖立刻拐弯（`CATHODE`/`REF` 旁就是这种被
    睁一只眼放过的折线），或把 `LED_K` 被 `FB_SENSE` 横段穿过归结为「标签位置不好」而去
    挪标签；或为消掉一处交叉拉出大 U；或把 `wirePaths` 写成 router 的锅。

    **本条不是机器闸，也不声称已经有 lint 实现**：它只钉「规格和 skill 里写着这条规则、
    写着它没有自动覆盖、写着自动与显式路径同责」。S-22 的几何判据本身仍只能由视觉自审
    与人眼验收，将来补了通用约束再由行为用例钉算法。两份副本的逐字节一致继续由
    :func:`test_the_draw_skill_ships_as_two_byte_identical_copies` 负责。
    """
    spec = _squash((REPO / "docs" / "schematic-style-spec.md").read_text(encoding="utf-8"))
    assert "S-22" in spec and "先直出，后弯折" in spec, (
        "样式规格丢了 S-22「先直出，后弯折」——导线又可以在引脚脚尖立刻拐弯")
    for text in ("沿该引脚自身朝外轴",
                 "禁止脚尖立刻垂直拐弯",
                 "象征性短桩后马上折返",
                 "不设未经验证的统一长度数值",
                 "当前没有统一 lint 自动覆盖",
                 "不许把 compile/proof ok 说成这条已过"):
        assert text in spec, f"样式规格的 S-22 丢了判据 {text!r}"
    assert "| [视觉硬] |" in spec, (
        "S-22 的级别不再是视觉硬规则——它被悄悄降成了建议/统计")
    for text in ("自动布线", "wirePaths", "不能把责任推给自动 router"):
        assert text in spec, f"样式规格的 S-22 丢了责任边界 {text!r}"
    for text in ("共享直出干线", "静默共线重叠", "不拿坏图凑过",
                 "LayoutJunction", "未受影响同网既有导线", "live/apply/"):
        assert text in spec, (
            f"样式规格的 S-22 丢了同脚多支路的共享干线边界 {text!r}")

    for text in ("分居器件两端", "载流线上方", "不是方位搜索"):
        assert text in spec, (
            f"样式规格丢了密集水平 R/C/L 支路的文字变体 {text!r}")
    for text in ("90° 交叉不等于连接", "180° 共线重叠", "大 U 形",
                 "undeclared-junction"):
        assert text in spec, f"样式规格丢了 90° 交叉/重叠的边界 {text!r}"
    for text in ("功能卫星岛", "禁止只为布局/布线/页框方便拆岛"):
        assert text in spec, f"样式规格丢了功能卫星岛的拆岛前提 {text!r}"

    for relative in DRAW_SOP_COPIES:
        skill = _squash((REPO / relative).read_text(encoding="utf-8"))
        assert "4A. 引脚直出" in skill, (
            f"{relative} 没有 §4A 的引脚直出裁决段——责任边界又回到只有规格里一句话")
        for text in ("自身朝外轴", "禁止脚尖立刻垂直拐弯",
                     "视觉硬规则", "当前没有统一 lint 自动覆盖",
                     "compile/proof ok", "不能把责任推给自动 router",
                     "挪线，不挪标签", "共享直出干线", "静默共线重叠",
                     "不拿坏图凑过"):
            assert text in skill, f"{relative} 的 §4A 丢了 {text!r}"
        assert "每根折线首段是否先沿引脚自身朝外轴直出" in skill, (
            f"{relative} 的视觉验收清单没有「首段先沿引脚直出」这一项")


def test_700af_shared_junction_docs_match_code_and_the_offline_p5_receipt():
    """700AF 的公开能力必须同时钉住生产锚、聚焦测试和 P5 的真实离线回执。

    这不是把 proof ok 写成视觉或真机通过：文档必须保留 live/apply/native 未验收，
    结果文件只证明逐脚、结点和机器闸。700AE 的「不含共享 T」已经变成历史，
    不允许再恢复成当前合同。
    """
    spec = _squash((REPO / "docs" / "schematic-style-spec.md").read_text(encoding="utf-8"))
    draw = _squash((REPO / "docs" / "draw.md").read_text(encoding="utf-8"))
    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    for text in ("内部顶点", "未受影响同网既有导线", "LayoutJunction",
                 "live/apply/", "native 未验收"):
        assert text in spec, f"S-22 的 700AF 当前合同丢失 {text!r}"
    for text in ("Declared wire paths and shared-trunk junctions",
                 "at most one per wire", "148 passed", "No ChangePlan",
                 "Shared-trunk live apply"):
        assert text in draw, f"draw.md 的 700AF 合同或边界丢失 {text!r}"
    for text in ("700AF 共享直出干线与显式结点", "未受影响同网既有端点",
                 "live/apply/native 未验收", "不是通用改网或真机执行能力"):
        assert text in assets, f"资产盘的 700AF 边界丢失 {text!r}"

    moveblock = (REPO / "src" / "boardwise" / "engines" / "moveblock.py").read_text(encoding="utf-8")
    agentadjusted = (REPO / "src" / "boardwise" / "engines" / "agentadjusted.py").read_text(encoding="utf-8")
    for marker in ("def _declared_anchor_problems", "def _boundary_target_point",
                   "LayoutJunction", "sanctioned=sanctioned"):
        assert marker in moveblock, f"700AF 文档点名的生产锚不存在: {marker}"
    assert "700AF's two narrow" in agentadjusted
    assert (REPO / "tests" / "test_700af_shared_wire_junctions.py").is_file()

    result = json.loads((REPO / "docs/verification" / "700af" / "p5" / "result.json").read_text(encoding="utf-8"))
    assert result["reviewOk"] is True and result["verify"] == "PASSED"
    assert result["hardViolations"] == [] and result["softFloor"] == []
    assert result["collinear"] == [] and result["crossings"] == []
    assert result["junctionsAfter"] == [["FB_SENSE", 1005.0, 335.0]]
    assert result["junctionsOk"] is True and result["pinEscapesOk"] is True
    audit = result["auditAfter"]
    assert audit["required"] == 32 and audit["nc"] == 2
    assert audit["partitionEqual"] is True
    for key in ("missing", "extra", "unwired", "wiredNc", "pinsNotInSpec"):
        assert audit[key] == [], (key, audit[key])
    assert result["l10After"]["anchor"] == [990.0, 305.0]
    assert result["visual"] == "unverified"


def test_700ag_measured_text_docs_match_code_calibration_and_baseline_boundary():
    """700AG 只能宣称有测量的文字补全；P5 的 U5 基线阻塞不得被写成通过。"""
    draw = _squash((REPO / "docs" / "draw.md").read_text(encoding="utf-8"))
    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    for text in ("Measured target-pose text and pin typography", "178 passed",
                 "only a `(part_id, kind)` missing", "keeps the generic number",
                 "whole-page proof is still refused"):
        assert text in draw, f"draw.md 的 700AG 合同或基线边界丢失 {text!r}"
    for text in ("700AG 目标姿态文字与 measured pin rows", "只消费已有测量",
                 "U5 基线由 700AH 另批验收", "不是 native export"):
        assert text in assets, f"资产盘的 700AG 边界丢失 {text!r}"

    agentadjusted = (REPO / "src" / "boardwise" / "engines" / "agentadjusted.py").read_text(encoding="utf-8")
    moveblock = (REPO / "src" / "boardwise" / "engines" / "moveblock.py").read_text(encoding="utf-8")
    preview = (REPO / "src" / "boardwise" / "engines" / "svgpreview.py").read_text(encoding="utf-8")
    assert "def _target_text_rows" in agentadjusted
    assert "target_texts=target_texts or None" in agentadjusted
    assert "target_texts: Sequence[LayoutText] | None = None" in moveblock
    assert "text.part_id == row.part_id and text.kind == row.kind" in moveblock
    assert 'kind == "pinNumber"' in preview
    assert "measured.get(str(pin.number), ())" in preview

    calibration = json.loads((REPO / "docs/verification" / "700ag" / "calibration.json").read_text(encoding="utf-8"))
    u4 = calibration["symbols"]["SOT23-3-TL431"]
    assert u4["offsets"]["name"][0] == pytest.approx(13.7)
    assert u4["offsets"]["number"][0] == pytest.approx(9.5)
    assert u4["pins"] == {"1": ["name", "number"], "2": ["name", "number"], "3": ["name", "number"]}
    assert calibration["symbols"]["R0603"]["status"] == "unavailable-no-pin-text-in-native-capture"

    result = json.loads((REPO / "docs/verification" / "700ag" / "p5" / "result.json").read_text(encoding="utf-8"))
    audit = json.loads((REPO / "docs/verification" / "700ag" / "p5" / "audit.json").read_text(encoding="utf-8"))
    assert result["reviewOk"] is False and result["visual"] == "unverified"
    assert result["softFloor"] == [] and result["collinear"] == []
    assert result["junctionsAfter"] == [["FB_SENSE", 985.0, 335.0]]
    assert result["l10After"]["anchor"] == [990.0, 305.0]
    before = audit["hardSoftBefore"]["hard"]
    after = audit["hardSoftAfter"]["hard"]
    assert before == after and len(after) == 2
    assert all("texts[2]" in row and ("labels[3]" in row or "segments[5]" in row) for row in after)
    assert not any("segments[28]" in row or "parts[U4]" in row or "parts[R8]" in row for row in after)
    verdict = (REPO / "docs/verification" / "700ag" / "independent-visual" / "VERDICT.md").read_text(encoding="utf-8")
    assert "反馈岛视觉通过（整页基线未清）" in verdict
    assert "native" in verdict and "apply" in verdict


def test_700ah_u5_shift_docs_match_the_offline_receipt_and_scope():
    """700AH 只证明这次 U5 平移，不能推广成任意岛搬移或真机通过。"""
    draw = _squash((REPO / "docs" / "draw.md").read_text(encoding="utf-8"))
    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    for text in ("Moving a functional island to make direct stubs", "reviewOk=true",
                 "30-unit horizontal", "seven production refusals", "not whole-page visual"):
        assert text in draw, f"draw.md 的 700AH 合同/边界丢失 {text!r}"
    for text in ("700AH U5 功能岛平移", "bent stub 不得 move-with-group",
                 "不是所有岛的自由搬移", "U4/SEC_GND"):
        assert text in assets, f"资产盘的 700AH 边界丢失 {text!r}"

    result = json.loads((REPO / "docs/verification" / "700ah" / "result.json").read_text(encoding="utf-8"))
    assert result["reviewOk"] is True and result["verify"] == "PASSED"
    assert result["hardViolations"] == [] and result["identityDifferences"] == []
    assert len(result["hardBefore"]) == 2 and result["hardAfter"] == []
    assert result["u5"]["at"] == [655.0, 290.0]
    assert result["decisions"] == {"l2": "move-with-group", "l3": "keep",
                                    "f0": "move-with-group", "l5": "move-with-group"}
    for wire_id, net in (("w1", "PGND"), ("w4", "LED_K"), ("w5", "LED_A"), ("w9", "COMP")):
        row = result["stubs"][wire_id]
        assert row["net"] == net and row["ok"] is True
        assert row["length"] == 30.0
        assert row["points"] == row["expected"]
        assert row["points"][0][1] == row["points"][1][1]
    assert len(result["controls"]) == 7
    assert all(row["refused"] for row in result["controls"].values())
    verdict = (REPO / "docs/verification" / "700ah" / "independent-visual" / "VERDICT.md").read_text(encoding="utf-8")
    assert "U5通过但整页拒绝" in verdict
    assert "native" in verdict and "apply" in verdict


# ============================ 543O：roadmap 稳定层与任务账同步（2026-11-06）
#: 543 的权威验收账（两拓扑真机读数）与总索引（543/201x 状态）。路线图是稳定层，
#: 它对 543 的每句话都必须能在这两处源头里找到同一句——否则稳定层就成了二手转述。
_543_LEDGER = "tasks/543_semantic_layout.md"
_TASKMAP = "tasks/TASKMAP.md"


def _squash(document: str) -> str:
    """声明钉按整句对拍：换行是排版不是语义，先把空白归一再比。"""
    return re.sub(r"\s+", " ", document)


def _table_row(document: str, key: str) -> str:
    """`| <key> | ...` 的整行；索引/表格里那行就是源头，找不到即失败。"""
    match = re.search(rf"^\|\s*{re.escape(key)}\s*\|.*$", document, re.MULTILINE)
    assert match, f"no table row starting with | {key} |"
    return match.group(0)


def test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync():
    """护 `docs/roadmap.md` §1/§4 与 543 权威验收账、TASKMAP 索引的同一句话。

    稳定层必须让只读路线图的人看到：543 有**两个各自不同**的持久化状态——CH343 P38 已关闭
    重开 `saved_verified`，CH340 P39 仍 `saved_unverified`、待关闭重开；agent 声明功能岛/
    核心/阅读关系而解释器负责确定性几何；201C/201D 经 543H 裁不复活、201E 已落；
    Board2/P1 是用户参考页而不是试验场；201x 读数只是诊断基线、不冒充 P38/P39 当前读数。

    失效时的样子：只写「两个拓扑都过了」而抹平 P39 仍待重开（或反过来把 P39 写成已重开/
    已 `saved_verified`）；删掉 agent/解释器分工，让「构造式布局」退化成一句空话；把
    201C/201D 写回「待复活」，或把 201E 写回「规划/在途」；再把 Board2/P1 写成试验场；
    把 201x 的历史读数当成当前页读数。状态与裁决先从任务账/索引读出来再要求路线图说同一句，
    防止两处各说各话。
    """
    ledger_raw = (REPO / _543_LEDGER).read_text(encoding="utf-8")
    taskmap_raw = (REPO / _TASKMAP).read_text(encoding="utf-8")
    roadmap_raw = (REPO / "docs" / "roadmap.md").read_text(encoding="utf-8")
    ledger = _squash(ledger_raw)
    roadmap = _squash(roadmap_raw)
    map_543 = _table_row(taskmap_raw, "543")

    # --- 源头：哈希在场，持久化状态钉死为具体事实（不是「两者只要不同」）。
    instances = {"P38": "0ec4dc022ef38563", "P39": "62e4828acc56a307"}
    for designator, instance in instances.items():
        for name, text in (
            ("tasks/TASKMAP.md", map_543),
            ("tasks/543_semantic_layout.md", ledger),
        ):
            assert f"{designator}=`{instance}`" in text, (
                f"{name} lost the {designator} instance hash"
            )
    assert "P39持久化未重开验证" in map_543, (
        "tasks/TASKMAP.md 543 row stopped disclosing that P39 was not reopened"
    )

    states: dict[str, str] = {}
    match = re.search(
        rf"P38=`{instances['P38']}`[^；。]*?`(saved_verified|saved_unverified)`",
        map_543,
    )
    assert match, "tasks/TASKMAP.md 543 row no longer states P38's persistence state"
    states["P38"] = match.group(1)
    match = re.search(r"P39[^。]{0,40}`(saved_verified|saved_unverified)`", ledger)
    assert match, "tasks/543_semantic_layout.md no longer states P39's persistence state"
    states["P39"] = match.group(1)
    assert states == {"P38": "saved_verified", "P39": "saved_unverified"}, (
        "the source ledger/index must record CH343 P38 as saved_verified and CH340 P39 as "
        f"saved_unverified awaiting a reopen; got {states!r}"
    )

    # --- 路线图：两个拓扑都要在场，且各自的持久化状态与源头逐字一致。
    roadmap_543 = _table_row(roadmap_raw, "543")
    assert "两拓扑三关" in roadmap_543, (
        "docs/roadmap.md 543 row lost the two-topology three-gate verdict"
    )
    for topology, designator in (("CH343", "P38"), ("CH340", "P39")):
        assert topology in roadmap_543, (
            f"docs/roadmap.md 543 row dropped the {topology} topology"
        )
        match = re.search(
            rf"{topology}[^；。|]*?{designator}[^；。|]*?`(saved_verified|saved_unverified)`",
            roadmap_543,
        )
        assert match, (
            f"docs/roadmap.md 543 row no longer pairs {topology} {designator} with a "
            "persistence state"
        )
        assert match.group(1) == states[designator], (
            f"docs/roadmap.md says {designator}={match.group(1)!r} but the source "
            f"ledger/index says {states[designator]!r}"
        )
    assert "待关闭重开" in roadmap_543, (
        "docs/roadmap.md 543 row stopped naming P39's pending close-and-reopen"
    )

    # --- P39 不许被写成已重开（状态对拍已挡 saved_verified，这里再挡散文说法）。
    for match in re.finditer("P39", roadmap):
        window = roadmap[match.start(): match.start() + 80]
        assert not re.search(r"已关闭重开|重开验证通过|重开完成", window), (
            "docs/roadmap.md describes P39 as reopened/verified although the ledger keeps "
            "it saved_unverified awaiting a close-and-reopen"
        )

    # --- agent / 解释器分工：路线图与索引都要保留，且分工方向不能反。
    assert "agent 声明功能岛" in roadmap, (
        "docs/roadmap.md lost 'agent declares functional islands' — the constructive "
        "layout claim becomes content-free"
    )
    assert "解释器负责确定性几何" in roadmap, (
        "docs/roadmap.md lost 'the interpreter owns deterministic geometry'"
    )
    assert "agent 语义分岛" in map_543 and "解释器负责几何" in map_543, (
        "tasks/TASKMAP.md 543 row lost the agent/interpreter division of labour"
    )
    assert not re.search(r"解释器[^；。]{0,20}声明功能岛", roadmap), (
        "docs/roadmap.md inverted the division of labour: the interpreter does not "
        "declare islands"
    )

    # --- 201C/201D 不复活、201E 已落：裁决从索引读出，再要求路线图同判。
    for key, verdict in (("201C", "不复活"), ("201D", "不复活"), ("201E", "已落")):
        source_row = _table_row(taskmap_raw, key)
        assert verdict in source_row, (
            f"tasks/TASKMAP.md {key} row no longer carries the {verdict!r} verdict"
        )
        roadmap_row = _table_row(roadmap_raw, key)
        assert verdict in roadmap_row, (
            f"docs/roadmap.md {key} row no longer carries the {verdict!r} verdict"
        )
        assert "待复活" not in roadmap_row, (
            f"docs/roadmap.md {key} row was written back to 'pending revival'"
        )
        if key == "201E":
            assert "规划" not in roadmap_row and "在途" not in roadmap_row, (
                "docs/roadmap.md 201E row was written back to planning/in-flight although "
                "the index records it as landed"
            )

    # --- Board2/P1 是用户参考页，不是试验场；任何提到它的窗口都不许反过来。
    assert "Board2/P1 是用户参考页，不是试验场" in roadmap, (
        "docs/roadmap.md lost the ruling that Board2/P1 is the user's reference page, "
        "not a proving ground"
    )
    for match in re.finditer("Board2", roadmap):
        window = roadmap[match.start(): match.start() + 60]
        if "试验场" in window:
            assert "不是试验场" in window, (
                "docs/roadmap.md calls Board2 a proving ground again"
            )

    # --- 201x 历史读数只能当基线，不许冒充 P38/P39 的当前读数。
    assert "不是 P38/P39 的当前读数" in roadmap, (
        "docs/roadmap.md stopped marking the 201x readings as historical baselines rather "
        "than the current P38/P39 readings"
    )


# ==================================== 549：`role-not-allowed` 属于 BAD_REQUEST，不属于 UNAUTHENTICATED


def test_bridge_doc_files_role_not_allowed_under_bad_request():
    """护 549 §4 的 `pair.authorize` 行与 §5 的错误码表（第二轮复核第 3 条）。

    失效时的样子（就是修之前的两处）：`bridge.md` 的 `pair.authorize` 行写着
    「connector-role caller gets `UNAUTHENTICATED` with `reason: role-not-allowed`」，
    §5 的 `UNAUTHENTICATED` 行把 `role-not-allowed` 列进 reason 清单。daemon 实际上
    在 `_local_action` 的角色闸就抛 `ErrorCodes.BAD_REQUEST`——帧已经认证过了，错的
    是「这个角色没资格调这个动作」。照错的那份读，读者会去 revoke + 重新配对，而正确
    的处置是改用 CLI。

    钉子读三处：文档不许把两个词写进同一行；`pair.authorize` 那一行必须写明
    `BAD_REQUEST`；daemon 源码那段角色闸抛的也必须是 `BAD_REQUEST`（文档跟着代码走，
    不是反过来）。
    """
    doc = (REPO / "docs" / "bridge.md").read_text(encoding="utf-8")

    # 1) 任何一行都不许再用「gets `UNAUTHENTICATED`」这种归属句式挂 role-not-allowed。
    attributed = [
        line
        for line in doc.splitlines()
        if "role-not-allowed" in line and "gets `UNAUTHENTICATED`" in line
    ]
    assert attributed == [], (
        "docs/bridge.md attributes `role-not-allowed` to UNAUTHENTICATED again; the "
        "daemon answers BAD_REQUEST for a wrong role on `pair.authorize`. Offending "
        "lines: " + " || ".join(attributed)
    )

    # 2) `pair.authorize` 那一行必须把真正的错误码写出来。
    rows = [line for line in doc.splitlines() if line.startswith("| `pair.authorize`")]
    assert len(rows) == 1, "docs/bridge.md lost its `pair.authorize` row"
    row = rows[0]
    assert "role-not-allowed" in row and "gets `BAD_REQUEST`" in row, (
        "the `pair.authorize` row must say a connector-role caller gets BAD_REQUEST with "
        "reason role-not-allowed; it is a role refusal, not an authentication one"
    )

    # 3) §5 的 `UNAUTHENTICATED` 行里那句 reason 清单不许再收 role-not-allowed
    #    （这一行可以提到它，但只能用来把读者指向 BAD_REQUEST）。
    unauth = [line for line in doc.splitlines() if line.startswith("| `UNAUTHENTICATED`")]
    assert len(unauth) == 1, "docs/bridge.md lost its §5 `UNAUTHENTICATED` row"
    enumerated = re.search(r"`reason` is one of ([^.]*?)\.", unauth[0])
    assert enumerated, "the §5 `UNAUTHENTICATED` row no longer lists its reasons"
    reasons = set(re.findall(r"`([a-z0-9-]+)`", enumerated.group(1)))
    assert "role-not-allowed" not in reasons, (
        f"the §5 reason list is {sorted(reasons)}; role-not-allowed is BAD_REQUEST (§4)"
    )
    assert reasons == {
        "no-grant",
        "grant-expired",
        "code-missing",
        "code-mismatch",
        "record-changed",
        "connector-attached",
    }, f"the documented pairing-refusal reasons are {sorted(reasons)}"

    # 4) 文档跟着代码走：daemon 的角色闸抛的必须仍是 BAD_REQUEST。
    daemon = (REPO / "src" / "boardwise" / "bridge" / "daemon.py").read_text(
        encoding="utf-8"
    )
    gate_start = daemon.index('if action == "pair.authorize":')
    gate = daemon[gate_start: daemon.index("return self._authorize_pairing", gate_start)]
    assert "ErrorCodes.BAD_REQUEST" in gate, (
        "the daemon no longer refuses a connector-role `pair.authorize` with BAD_REQUEST; "
        "docs/bridge.md and its §5 table are now describing something else"
    )
    assert "ErrorCodes.UNAUTHENTICATED" not in gate, (
        "the role gate now raises UNAUTHENTICATED — that is the doc defect the 549 review "
        "fixed, and it has come back in the code"
    )


def test_the_sop_pcb_drc_claim_matches_the_verdict_the_code_writes():
    """护 038R2：SOP 说「PCB 工程宿主 DRC 没跑 → 开放项，不是可引用通过」必须与代码对拍。

    失效时的样子（本钉就是为此写的）：038R2 之前 SOP 只有一句
    「`drc.*.checked=false` + `reason` 一律是"没查"，不是"零错误"」——读者据此可以
    正确地理解「这不是零错误」，却仍以为报告会给出干净结论；而当时
    `completion.coverage` 根本没有这一项，其余闸全清时报告给 `complete` +
    `mayQuotePassed=true` +「可以投板」（离线 `--file` 的 PCB 工程常态）。说法与行为
    分家的那一段，就是这块闸的整条缺口。

    钉子读三处：SOP 正文必须写下新口径（开放项 / `coverage.hostPcbDrcUnchecked` /
    `mayQuotePassed=false` / 不得写「可以投板」/ 退出码仍 0）；`cli` 的 coverage 段
    必须真的发这个键；而**行为**必须是这句话——同一份 fake 读数带上这个键时 verdict
    是 `complete-with-open-items`、`mayQuotePassed` 为假，不带时才是 `complete`。
    改代码不改文案、或改文案不改代码，这条都红。
    """
    from boardwise.cli import _clean_coverage, _completion_body
    from boardwise.engines.checkup import conclusion_section

    flat = re.sub(r"\s+", " ", SOP)
    assert "`coverage.hostPcbDrcUnchecked`" in flat, (
        "the SOP no longer names the coverage key that carries the fact"
    )
    assert "`complete-with-open-items`" in flat and "`conclusion.mayQuotePassed=false`" in flat, (
        "the SOP must state the verdict and the quotable flag for a PCB project whose "
        "host DRC did not run"
    )
    assert "不得写「可以投板」" in flat.replace("**", ""), (
        "the SOP must forbid the shipping sentence on that reading"
    )
    assert "不是 `complete`" in flat.replace("**", ""), (
        "the SOP must say it is **not** `complete` — that is the whole ruling"
    )

    # 代码真的发这个键：`hostPcbDrcUnchecked` 必须出现在 cli 的 coverage 段里。
    import boardwise.cli as cli_module

    source = Path(cli_module.__file__).read_text(encoding="utf-8")
    assert '"hostPcbDrcUnchecked"' in source, (
        "cli no longer emits the key the SOP promises"
    )

    # 行为跟着文案走：同一份读数，带键 vs 不带键。
    def verdict_of(coverage: dict) -> dict:
        body = _completion_body(
            scope={"rules": 74, "boards": 1, "pages": 1},
            summary={"errorCount": 0, "errors": [], "exitCode": 0, "countsIncomplete": False},
            unreviewed=[],
            triage=[],
            needs_datasheet=[],
            architecture={"totals": {"slots": 1, "filled": 1, "stale": 0}},
            coverage=coverage,
        )
        return conclusion_section(
            {"summary": {"exitCode": 0}, "completion": body, "findings": []}
        )

    flagged = verdict_of({**_clean_coverage(), "hostPcbDrcUnchecked": True})
    assert flagged["verdict"] == "complete-with-open-items", flagged
    assert flagged["mayQuotePassed"] is False, flagged
    assert "可以投板" not in flagged["oneLiner"], flagged["oneLiner"]
    clean = verdict_of(_clean_coverage())
    assert clean["verdict"] == "complete" and clean["mayQuotePassed"] is True, clean


def test_cli_tree_sees_pcb_gate_as_a_subcommand():
    """038Y5: `pcb gate` is a subcommand, and the guard has to be able to see it.

    `_cli_commands` reads the registration text, so a subparser variable that does
    not end in `_sub` (`gate_commands = pcb.add_subparsers(...)`) makes the whole
    `pcb` branch invisible here — the tree would show `pcb` with no subcommands and
    every mention check below would pass without ever looking at `gate`. Asserted
    on the extraction itself, not through any document's readability. 550 adds
    `net-path` beside `gate`, so the pinned set is the pair: the same extraction
    has to see both, and a third subcommand must come here deliberately. 559
    added that third one — `connection`, the online read-only pad-to-pad
    evidence — so the pinned set is the three, and a fourth still has to come
    here deliberately. 562 added that fourth one: `path`, the online read-only
    multi-hop copper path (`pcb.path_probe`). 068Q2c adds the fifth command,
    `power-loop`, for an explicitly declared offline DC loop. 068Q2d adds
    `net-clearance` for two named nets and their same-layer copper spacing.
    """
    tops, tree = _cli_commands()
    assert "pcb" in tops, sorted(tops)
    assert tree["pcb"] == {"gate", "net-path", "connection", "path", "power-loop", "net-clearance"}, tree["pcb"]


def test_pcb_connection_docs_name_the_dsh_adapter():
    """561: the public docs and the actual DSH registration must move together."""
    sop = (REPO / "docs" / "review-sop.md").read_text(encoding="utf-8")
    readme = (REPO / "dsh-plugin" / "README.md").read_text(encoding="utf-8")
    index = (REPO / "dsh-plugin" / "src" / "index.ts").read_text(encoding="utf-8")
    for document in (sop, readme):
        assert "boardwise_pcb_connection" in document
    assert "DSH 工具面本批同样不跟" not in sop
    assert "NOT_PROVEN" in readme and "不是开路" in readme
    assert index.count("registerPcbConnection") == 2


# ---------------------------------------------------------------------------
# 620 hole570 集成：覆盖账与全量读数都从机器源重算。
#
# 护的是这两句：COVERAGE 的 26 行就是 holes.json 里 26 条 reproduced，且没有一行
# 还在「待修/在途/待父验」；最终第二轮是 9 failed / 12976 passed / 26 skipped /
# 2 xfailed，failures 与 junit 逐名一致、newFailures 为空、resolved 恰是 590 与
# 534z。改错任一计数、删/加一行覆盖，或把 suspect 的 G2-H3 塞回表里，这里当场红。
# 证据文件不在当前检出时明确 skip，不把缺席当通过。
# ---------------------------------------------------------------------------

_HOLE570_DIR = REPO / "outputs" / "hole570"
_COVERAGE_620 = REPO / "evidence" / "620" / "COVERAGE.md"
_INTEGRATION_620 = REPO / "evidence" / "620" / "INTEGRATION.md"
_SUMMARY_620 = REPO / "evidence" / "620" / "full-r2-summary.json"
_BLOCK_620_RE = re.compile(r"```json\s*\n(\{.*?\n\})\s*\n```", re.DOTALL)


def _canon_570(hole: str) -> str:
    normalized = hole if hole.startswith("570") else f"570-{hole}"
    return re.sub(r"^570-", "570", normalized)


def _hole570_reproduced_ids() -> set[str]:
    ids: set[str] = set()
    for path in sorted(_HOLE570_DIR.glob("*/holes.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        for hole in document.get("holes", []):
            if hole.get("status") != "reproduced":
                continue
            ids.add(_canon_570(str(hole["id"])))
    return ids


def _coverage_620_rows() -> list[tuple[str, str, str]]:
    text = _COVERAGE_620.read_text(encoding="utf-8")
    table = text.split("## 不纳入 reproduced 修复的项", 1)[0]
    rows: list[tuple[str, str, str]] = []
    for line in table.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0] == "洞" or set(cells[0]) <= set("-: "):
            continue
        rows.append((cells[0], cells[1], cells[2]))
    return rows


def test_the_620_coverage_ledger_matches_every_reproduced_hole():
    if not _HOLE570_DIR.is_dir() or not _COVERAGE_620.exists():
        pytest.skip("hole570 machine source or evidence/620/COVERAGE.md absent in this checkout")
    machine = _hole570_reproduced_ids()
    assert len(machine) == 26, sorted(machine)

    rows = _coverage_620_rows()
    listed = [hole for hole, _, _ in rows]
    canonical = [_canon_570(hole) for hole in listed]
    assert len(listed) == len(set(listed)) == 26, listed
    assert set(canonical) == machine, (sorted(machine - set(canonical)), sorted(set(canonical) - machine))
    for hole, batch, verdict in rows:
        assert batch, hole
        assert re.search(r"已修|既有修复|格式反证", verdict), (hole, verdict)
        assert not re.search(r"待修|在途|待父验|待刷新", verdict), (hole, verdict)

    text = _COVERAGE_620.read_text(encoding="utf-8")
    assert "570-G2-H3" not in "|".join(listed), "suspect 不得算进 26 行覆盖账"
    assert re.search(r"570-G2-H3.*suspect", text), "G2-H3 必须留在开放项里"


def _junit_620_counts(junit: Path) -> tuple[int, int, int, int, int, list[str]]:
    root = ET.parse(junit).getroot()
    tests = failures = errors = skipped = xfailed = 0
    names: list[str] = []
    for case in root.iter("testcase"):
        tests += 1
        if case.find("failure") is not None:
            failures += 1
            names.append(f"{case.get('classname', '').replace('.', '/')}.py::{case.get('name')}")
        elif case.find("error") is not None:
            errors += 1
            names.append(f"{case.get('classname', '').replace('.', '/')}.py::{case.get('name')}")
        skip = case.find("skipped")
        if skip is not None:
            if skip.get("type") == "pytest.xfail":
                xfailed += 1
            else:
                skipped += 1
    return tests, failures, errors, skipped, xfailed, sorted(names)


def _integration_620_block() -> dict:
    match = _BLOCK_620_RE.search(_INTEGRATION_620.read_text(encoding="utf-8"))
    assert match, "INTEGRATION.md 缺 ```json 机器块"
    block = json.loads(match.group(1))
    assert block.get("kind") == "620-hole570-integration/1", block.get("kind")
    return block


def test_the_620_final_round_is_recomputed_from_the_junit():
    if not (_INTEGRATION_620.exists() and _SUMMARY_620.exists()):
        pytest.skip("evidence/620 integration or full-r2 summary absent in this checkout")
    block = _integration_620_block()
    summary = json.loads(_SUMMARY_620.read_text(encoding="utf-8"))
    junit = REPO / summary["junit"]
    log = REPO / summary["log"]
    if not junit.exists() or not log.exists():
        pytest.skip("620 second-round junit/log absent in this checkout")

    tests, failures, errors, skipped, xfailed, names = _junit_620_counts(junit)
    assert errors == 0
    round_two = block["r2"]
    for document in (summary, round_two):
        assert document.get("testcases", summary.get("testcases")) == tests
        assert document.get("failed") == failures == 9
        assert document.get("skipped") == skipped == 26
        assert document.get("xfailed") == xfailed == 2
        assert document.get("passed") == tests - failures - errors - skipped - xfailed == 12976
    assert summary["failed"] == round_two["failed"]
    assert summary["passed"] == round_two["passed"]
    assert summary["skipped"] == round_two["skipped"]
    assert summary["xfailed"] == round_two["xfailed"]
    assert summary["testcases"] == round_two["testcases"] == 13013
    assert summary["newFailures"] == round_two["newFailures"] == []
    assert sorted(summary["failures"]) == names == sorted(round_two["failures"])
    assert sorted(summary["resolvedFailures"]) == sorted(round_two["resolvedFailures"])
    assert set(round_two["resolvedFailures"]) == {
        "tests/test_590_plan_provenance.py::test_real_candidates_state_their_route_and_a_seal_of_their_own",
        "tests/test_534z_label_carriers.py::test_a_candidate_seat_clears_a_foreign_conductor",
    }
    assert not set(names) & set(round_two["resolvedFailures"]), "resolved 不得同时出现在失败名单"

    assert round_two["log"] == summary["log"] and round_two["junit"] == summary["junit"]
    for key, path in (("logSha256", log), ("junitSha256", junit)):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert summary[key] == digest
        assert round_two[key] == digest
    assert block["reproducedTotal"] == 26 and block["reproducedClosed"] == 26
    assert block["suspectClosed"] == 0
    assert block["fullRounds"] == 2

    text = _INTEGRATION_620.read_text(encoding="utf-8")
    assert "最终验收" in text and "（在途）" not in text


# ==================== 绘制线资产盘点：agent 主链必须可复用、可定位


def test_draw_agent_assets_inventory_is_routed_and_covers_agent_workflow():
    """护 `docs/draw-agent-assets.md` 的入口和复用主链。

    失效时的样子：文档只写自动编译器，忘记 `draw move-propose` 与
    `edit plan --move` 这条 agent-adjusted 工作单链，或根 AGENTS 不再要求开工前
    先查资产，下一批又会绕开已有工具扩自动布局算法。
    """
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/draw-agent-assets.md" in agents
    assert "绘制线资产盘点（动手前必查）" in agents

    text = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    required = (
        "draw move-propose", "edit plan --move", "isolate_part", "attach_part",
        "sch.modify_primitive", "sch.move_attribute", "draw explain", "export.render", "NativeSymbolArt",
        "agent-adjusted", "LayoutPlan", "ChangePlan", "attachmentOps", "90°", "180°",
        "合同本身不是移动能力", "apply 仍零写拒绝",
        "plan_attachments", "只有两种简单形状的离线规划", "page_pins 空表也算未覆盖",
        "layout_after_move", "review_move_after", "collinear_wire_overlaps",
        "sch.place_wire", "readback.merged", "connector/tests/572b-readback.test.mjs",
        "受影响线附件必须全覆盖", "只有离线 after，不是视觉通过或执行能力",
        "after-proof", "wireRoutes: straight", "replacement 必须同 net/to/rotation/glyph 且唯一",
        "没有通用 `isolate` / `attach` 命令", "多 group archipelago assembler 只有有限合成证据",
        "编译器不替 agent 决定最终布局", "复用优先于新造",
        "068D 任务书", "无手调首图、声明简化和局部修改分开记录",
        "离线计划不能证明宿主已保存或原生图面已通过盲读",
        "068P 反激原分岛首编", "跨岛同名连接", "tests/test_068p_flyback_retry.py",
        "713A 跨题型泛化基线", "探针不是第二套布局器", "parallel_probe.py",
        "068U 异网引线交叉复核", "按整网脚表排除同网引线", "交点没有接点也要单列读图风险",
        "068N 固定输出稳压器", "ADJ(GND)", "tests/test_068n_fixed_ldo.py",
        "068M 默认双脚避让", "tests/test_068m_default_rows.py", "零容忍",
        "068E 单岛文字", "默认模式保留符号锚点", "原生属性移动",
        "tests/test_068e_single_island.py", "tests/test_068e_attribute_moves.py",
        "068F 供电与单脚标签", "VBAT", "highFanout", "无遮挡",
        "tests/test_068f_backup_pin.py", "tests/test_068f_label_owner.py",
        "068G 单岛上拉", "同网补脚", "离线继承", "目标网实测",
        "tests/test_068g_pullup_seat.py", "tests/test_068g_sibling_wall.py",
        "068H 整页单核心", "省略 `modules`", "tests/test_068h_inline_input.py",
        "068I 信号下拉", "直连时保留原位", "tests/test_068i_signal_shunt.py",
        "068J 局部读图", "虚线轮廓只标出几何缺口", "原生图面未验收",
        "tests/test_068j_preview.py", "tests/test_068j_local_reading.py",
        "显式小核心", "核心脚表与符号完全一致", "非地网相连", "tests/test_explicit_host.py",
        "直接接地附件", "同脚按模块声明顺序追加", "labelPolicy.highFanout=wire",
        "tests/test_firstdraft_shelf.py", "tests/test_attachment_stems.py",
        "附件回流直出", "按距离形成的簇保留原成员", "tests/test_attachment_returns.py",
        "正对脚的排字避让", "只约束排字，不预画走线", "tests/test_attachment_corridor.py",
    )
    for claim in required:
        assert claim in text, f"draw-agent-assets lost the required asset/boundary: {claim}"


def test_068d_drawing_roadmap_routes_to_measurable_tasks():
    road = (REPO / "docs/roadmap.md").read_text(encoding="utf-8")
    assert "**v0.6.8**（正式版" in road and "少声明、局部稳定、文字可编辑" in road
    for path in ("docs/roadmap.md", "docs/draw-agent-assets.md", "tasks/SCHEDULE.md",
                 "tasks/draw-line.md", "tasks/TASKMAP.md"):
        assert "draw_lightweight_068.md" in (REPO / path).read_text(encoding="utf-8"), path
    task = (REPO / "tasks/draw_lightweight_068.md").read_text(encoding="utf-8")
    for term in ("PcbCliTool", "基础 LDO", "MCU 与去耦", "光耦与分压", "Test V4 反激",
                 "逐脚分区", "导线顶点", "attributeMoves", "11/11", "独立盲读"):
        assert term in task, term


def test_713a_generalization_evidence_and_docs_keep_their_boundaries():
    probe = json.loads((REPO / "docs/verification/713a_draw/probe.json").read_text(encoding="utf-8"))
    assert set(probe) == {"ldo", "mcu", "opto", "flyback"}
    assert all(row[mode]["ok"] and row[mode]["returncode"] == 0
               for row in probe.values() for mode in ("base", "anonymous"))
    parallel = json.loads((REPO / "docs/verification/713a_draw/parallel-v3.json").read_text(encoding="utf-8"))
    assert [case for case, row in parallel.items() if row["ok"]] == ["ldo", "opto"]
    assert parallel["mcu"]["returncode"] == 5 and parallel["flyback"]["returncode"] == 5
    for path in ("docs/archive/roadmap-history-2026-10-12.md", "docs/draw-agent-assets.md", "docs/archive/handoff-history-2026-12.md",
                 "docs/archive/draw-manual-and-index-history-2026-12.md", "tasks/TASKMAP.md"):
        text = (REPO / path).read_text(encoding="utf-8")
        assert "713A" in text and "713B" in text, path
    report = (REPO / "docs/verification/713a_draw/REPORT.md").read_text(encoding="utf-8")
    assert "没有修改生产代码" in report and "视觉或真机验收" in report
    boundary = (REPO / "docs/product-boundary.md").read_text(encoding="utf-8")
    assert "2026-12-16 岳明确授权" in boundary and "不承诺任意电路" in boundary
    stopped = (REPO / "docs/verification/713b_draw/REPORT.md").read_text(encoding="utf-8")
    assert "停止，未验收，没有生产修复" in stopped
    assert "ba50795340b8edeb61dfc66b8b60c34d3ee57e433b5ae961f64f61f6e26dd0a3" in stopped
    blockers = json.loads((REPO / "docs/verification/713c_draw/independent-base.json").read_text(encoding="utf-8"))
    negative = blockers["negative_control"]
    assert negative["trials"] == 124 and len(negative["hits"]) == 1
    assert negative["hits"][0]["removed_box"] == [424.5, 414.5, 595.5, 745.5]
    assert blockers["result"]["candidate_count"] == 0
    added = json.loads((REPO / "docs/verification/713d_draw/independent-add.json").read_text(encoding="utf-8"))
    assert added["negative_control"]["trials"] == 152
    assert added["negative_control"]["hits"][0]["removed_box"] == [134.5, 567.5, 155.5, 587.0]
    owner = (REPO / "docs/verification/713e_draw/REPORT.md").read_text(encoding="utf-8")
    assert "C4.2" in owner and "C_GEN.1 与既有 R8.2 的脚点还重合于 `(120,585)`" in owner
    assert (REPO / "tasks/713f_foreign_pin_tip_repair.md").is_file()
    reproduction = (REPO / "docs/verification/713f_draw/independent-repro.log").read_text(encoding="utf-8")
    assert '"ok": true' in reproduction and '"ok": false' in reproduction
    assert "C_GEN.1=(120.0, 585.0) R8.2=(120.0, 585.0)" in reproduction
    handoff = (REPO / "docs/verification/713f_draw/REPORT.md").read_text(encoding="utf-8")
    assert "复现完成，实施未开始" in handoff and "继续同一 713F，不换批号" in handoff
    candidate = json.loads((REPO / "docs/verification/713f_draw/candidate-blocker.json").read_text(encoding="utf-8"))
    assert candidate["negative"]["trials"] == 136 and candidate["negative"]["hits"] == []
    assert not candidate["built"]
    joint = json.loads((REPO / "docs/verification/713g_draw/independent.json").read_text(encoding="utf-8"))
    assert joint["joint_set_size"] == 0 and joint["build_calls"] == 0
    assert len(joint["combos"]) == 4 and "parts-only" in joint["preflight_limitation"]
    isolated = json.loads((REPO / "docs/verification/714a_draw/probe.json").read_text(encoding="utf-8"))
    assert isolated["ok"] and isolated["candidates"] == 1
    assert isolated["groups"]["GND_PRI"]["U1.2"] == ["U1.2"]
    assert set(isolated["groups"]["GND_SEC"]["U1.3"]) == {"U1.3", "R3.2", "C1.2"}
    assert {row["net"] for row in isolated["power_symbols"]} == {"GND_PRI", "GND_SEC"}
    focused = json.loads((REPO / "docs/verification/714a_draw/focused.json").read_text(encoding="utf-8"))
    assert focused["pytest"] == {"failed": [], "passed": 37, "skipped": 0, "unverified": []}
    mutations = json.loads((REPO / "docs/verification/714a_draw/mutations.json").read_text(encoding="utf-8"))
    assert all(row["red"] and row["restored_green"] for row in mutations.values())
    assert set(mutations) == {"merged_ground", "swapped_ground_membership"}


def test_draw_workflow_entry_binds_docs_tools_and_p7_visual_checks():
    """Keep the mandatory draw entry, DSH gate, and P7 acceptance list in sync."""
    source = (REPO / "dsh-plugin" / "src" / "draw-tools.ts").read_text(encoding="utf-8")
    quickstart = (REPO / "docs" / "draw-agent-quickstart.md").read_text(encoding="utf-8")
    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    style = (REPO / "docs" / "schematic-style-spec.md").read_text(encoding="utf-8")
    for claim in (
        "boardwise_draw_workflow",
        "requiredReading",
        "tools/pre-execute",
        "tools.guard",
        "boardwise_draw_compile",
        "boardwise_draw_plan",
        "boardwise_draw_lint",
        "boardwise_draw_explain",
    ):
        assert claim in source, f"DSH draw workflow implementation lost {claim!r}"
    assert "boardwise_draw_workflow" in quickstart
    assert "没有原理图 apply 工具" in quickstart
    # Deployment-agnostic entry guidance: call the entry when the Session
    # exposes it, otherwise enter from the skills and offline tools directly.
    assert "当前会话的工具清单" in quickstart
    assert "requiredReading" in quickstart
    assert "未注册该工具" in quickstart
    assert "DSH 绘制入口与同会话闸" in assets
    assert "P7 用户拒收清单" in style
    for claim in (
        "每段导线都要放一个标签",
        "AC_L 与 AC_N 从同一侧进入",
        "成对地旗保持对称",
        "电阻链不画无理由的折线",
        "5V→3.3V 转换按输入、稳压器、输出组织",
    ):
        assert claim in style, f"P7 visual acceptance list lost {claim!r}"

    for relative in (".agents/skills/boardwise-draw/SKILL.md",
                     ".kimi-code/skills/boardwise-draw/SKILL.md"):
        skill = (REPO / relative).read_text(encoding="utf-8")
        assert "boardwise_draw_workflow" in skill
        assert "docs/draw-agent-quickstart.md" in skill


def test_draw_agent_assets_inventory_links_and_implementation_anchors_exist():
    """护资产表的可复算性：链接必须落地，关键实现符号必须真实存在。

    失效时的样子：盘点写成一份愿望清单，点名了不存在的 isolate/attach 工具、
    工作单、native-art 或检查器；本钉只验证实现锚与文档边界，不替代行为测试。
    """
    text = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
    assert len(links) >= 15, "the asset inventory lost its source/test/evidence links"
    for target in links:
        if target.startswith(("https://", "http://", "#")):
            continue
        relative = target.split("#", 1)[0]
        resolved = (REPO / "docs" / relative).resolve()
        if not resolved.is_file() and relative.startswith("../outputs/"):
            # `outputs/` 是 gitignored 的本机产物：clone/清理后没有它不判红，与
            # test_the_local_beta_record_matches_its_measured_runs 的既有口径一致。
            continue
        assert resolved.is_file(), f"draw-agent-assets points at a missing file: {target}"

    anchors = (
        ("src/boardwise/engines/agentadjusted.py", "def propose_agent_adjusted_move"),
        ("src/boardwise/engines/islandedit.py", "def isolate_part"),
        ("src/boardwise/engines/islandedit.py", "def attach_part"),
        ("src/boardwise/engines/moveblock.py", "def postcondition_problems"),
        ("src/boardwise/engines/moveblock.py", "def plan_attachments"),
        ("src/boardwise/engines/moveblock.py", "def _verify_attachment_ops"),
        ("src/boardwise/engines/moveblock.py", "def layout_after_move"),
        ("src/boardwise/engines/moveblock.py", "def review_move_after"),
        ("src/boardwise/engines/readability.py", "def collinear_wire_overlaps"),
        ("src/boardwise/engines/agentadjusted.py", "def build_after_proof"),
        ("src/boardwise/engines/agentadjusted.py", "def verify_after_proof"),
        ("src/boardwise/engines/moveblock.py", "def netflag_replacements"),
        ("src/boardwise/engines/moveblock.py", "def wire_attr_replacements"),
        ("src/boardwise/engines/svgpreview.py", "class NativeSymbolArt"),
        ("src/boardwise/commands/drawexplain.py", "def register_explain_parser"),
        ("src/boardwise/core/changeplan.py", "class PlanAttributeMove"),
        ("src/boardwise/core/changeplan.py", "class PlanAttachmentOp"),
        ("src/boardwise/cli.py", "if plan.change.attachment_ops or reoriented:"),
        ("src/boardwise/engines/readability.py", "def derive_netlist"),
    )
    for relative, marker in anchors:
        source = (REPO / relative).read_text(encoding="utf-8")
        assert marker in source, f"draw-agent-assets names an anchor missing in code: {relative} {marker}"


def test_repose_v2_docs_match_the_contract_and_fake_only_boundary():
    """The public repose claims must stay tied to the implementation and its limits."""
    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    shared = (REPO / "tasks" / "shared-platform.md").read_text(encoding="utf-8")
    for text in (assets, draw, shared):
        for claim in ("moveVersion: 2", "toRotation", "after-proof", "fake"):
            assert claim in text, f"repose v2 documentation lost {claim!r}"
    combined = assets + draw + shared
    for claim in ("LayoutPlan/file", "editor_pose", "keep", "镜像", "多器件"):
        assert claim in combined, f"repose v2 documentation lost {claim!r}"
    assert "无附件 v2 也必须有 proof" in assets
    assert ("非共享端点" in draw or "non-shared-endpoint" in draw) and "90°" in draw

    changeplan = (REPO / "src" / "boardwise" / "core" / "changeplan.py").read_text(encoding="utf-8")
    moveblock = (REPO / "src" / "boardwise" / "engines" / "moveblock.py").read_text(encoding="utf-8")
    agentadjusted = (REPO / "src" / "boardwise" / "engines" / "agentadjusted.py").read_text(encoding="utf-8")
    cli = (REPO / "src" / "boardwise" / "cli.py").read_text(encoding="utf-8")
    assert "move_version: int = 1" in changeplan
    assert "to_rotation: float | None = None" in changeplan
    assert "def rotation_of" in agentadjusted
    assert "def _sibling_route_problems" in moveblock
    assert "to_host_rotation" in moveblock
    assert "editor_pose" in cli
    assert "if plan.change.attachment_ops or reoriented:" in cli

    for relative in (
        "tests/test_700v_repose.py",
        "tests/test_700v2_repose_after.py",
        "tests/test_700v3_repose_live.py",
        "tests/test_700v3a_sibling_routes.py",
        "docs/verification/700v2/MAIN-REVIEW.md",
        "docs/verification/700v3a/MAIN-REVIEW.md",
    ):
        assert (REPO / relative).is_file(), f"missing repose evidence: {relative}"

# --------------------------------------------------------------------------
# 700AI: `draw preflight` is the one read-only front door, and the docs must
# say the same chain as the code.  These pins are deliberately about the
# contract's *claims*, not a second implementation: the command's own tests
# live in tests/test_700ai_draw_preflight.py.
# --------------------------------------------------------------------------


def test_700ai_draw_preflight_is_the_documented_front_door():
    repo = REPO
    cli = (repo / "src" / "boardwise" / "cli.py").read_text(encoding="utf-8")
    assert "def _cmd_draw_preflight" in cli
    assert '"preflight": _cmd_draw_preflight' in cli
    # The refusal path must strip the executable next step, by construction.
    assert 'payload["nextCommand"] = None' in cli

    draw = (repo / "docs" / "draw.md").read_text(encoding="utf-8")
    for claim in ("boardwise draw preflight", "page-size-unreadable",
                  "page-size-mismatch", "project-level", "nextCommand",
                  "read-only"):
        assert claim in draw, f"docs/draw.md lost the preflight claim {claim!r}"
    assert draw.index("## Preflight") < draw.index("## The flow")

    skills = [
        repo / ".agents" / "skills" / "boardwise" / "SKILL.md",
        repo / ".kimi-code" / "skills" / "boardwise" / "SKILL.md",
        repo / ".agents" / "skills" / "boardwise-draw" / "SKILL.md",
        repo / ".kimi-code" / "skills" / "boardwise-draw" / "SKILL.md",
    ]
    for path in skills:
        text = path.read_text(encoding="utf-8")
        assert "boardwise draw preflight" in text, f"{path} lost preflight"
        assert "profile → boardwise draw preflight" in text, (
            f"{path} must state the one default chain starting at the profile"
        )
        assert "不默认 A4" in text, f"{path} must forbid the A4 default"
    assert skills[0].read_bytes() == skills[1].read_bytes()
    assert skills[2].read_bytes() == skills[3].read_bytes()

    task = (repo / "tasks" / "700ai_draw_preflight.md").read_text(encoding="utf-8")
    assert "profile → boardwise draw preflight → draw compile → draw plan → draw apply" in task
    for claim in ("page-size-unreadable", "project", "nextCommand", "exit 4"):
        assert claim in task, f"tasks/700ai_draw_preflight.md lost {claim!r}"


# 700AJ: the preflight report is consumed by the rest of the chain; the public
# docs must not stop at measuring a box and then tell the caller to retype it.
def test_700aj_preflight_evidence_is_the_documented_compile_plan_apply_contract():
    cli = (REPO / "src" / "boardwise" / "cli.py").read_text(encoding="utf-8")
    for claim in (
        'DRAW_PREFLIGHT_SCHEMA = "boardwise.draw-preflight/1"',
        "def _draw_preflight_evidence",
        "def _draw_page_title_block_unsupported",
        "page-size-evidence-page-mismatch",
        "landing_sheet_declaration_mismatch",
        "--preflight <PREFLIGHT.json>",
    ):
        assert claim in cli, f"cli.py lost the 700AJ contract {claim!r}"

    commands = (REPO / "src" / "boardwise" / "commands" / "draw.py").read_text(
        encoding="utf-8"
    )
    assert commands.count('"--preflight", default=None') == 2, (
        "compile and plan must each expose --preflight exactly once"
    )

    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    for claim in (
        "draw compile --preflight <PREFLIGHT.json>",
        "draw plan --preflight <PREFLIGHT.json>",
        "page-size-evidence-page-mismatch",
        "landing_sheet_unreadable",
        "landing_sheet_declaration_mismatch",
        "page-title-block-unsupported",
        "offline diagnostic",
    ):
        assert claim in draw, f"docs/draw.md lost the 700AJ claim {claim!r}"

    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    assert "`draw preflight` + `--preflight` 图幅证据" in assets
    assert "test_700aj_page_size_chain.py" in assets
    assert "纯离线显式 `--page-box` 只是诊断" in assets

    task = (REPO / "tasks" / "700aj_page_size_chain.md").read_text(encoding="utf-8")
    for claim in (
        "page-size-mismatch", "page-size-evidence-page-mismatch",
        "page-title-block-unsupported", "landing_sheet_unreadable",
    ):
        assert claim in task, f"700AJ task lost {claim!r}"

    for relative in (
        ".agents/skills/boardwise/SKILL.md",
        ".kimi-code/skills/boardwise/SKILL.md",
        ".agents/skills/boardwise-draw/SKILL.md",
        ".kimi-code/skills/boardwise-draw/SKILL.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "--preflight <报告>" in text, f"{relative} does not teach evidence handoff"
        assert "live plan 重读目标页" in text, f"{relative} lost the live re-read"


# 700AK: island spacing is inspectable as final geometry, not only as a frame
# summary hidden inside the checker. These are documentation claims, while the
# exact distances and negative controls live in test_700ak_page_spatial_audit.py.
def test_700ak_page_spatial_audit_is_public_and_bounded():
    source = (REPO / "src" / "boardwise" / "engines" / "readability.py").read_text(
        encoding="utf-8"
    )
    keys = (
        "page_spatial_audit",
        "page_min_drawing_gap",
        "page_min_frame_margin",
        "page_min_drawing_margin",
        "page_frame_utilization",
        "page_drawing_utilization",
    )
    for key in keys:
        assert f'"{key}"' in source, f"readability lost {key}"
    assert "def _page_spatial_metrics" in source
    assert "def _nearest_object_gap" in source
    assert "def _run_run_gap" in source

    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    assert "### Island spatial audit (700AK)" in draw
    for key in keys:
        assert key in draw, f"docs/draw.md does not document {key}"
    assert "pages[].metrics" in draw
    assert "bounding-extent utilization" in draw
    assert "None of these new" in draw and "moves an island" in draw

    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    assert "岛间距离与功能分区空间审计" in assets
    assert "test_700ak_page_spatial_audit.py" in assets
    assert "700AK 是空间审计，不是自动布局优化或视觉签字" in assets

    task = (REPO / "tasks" / "700ak_page_spatial_audit.md").read_text(encoding="utf-8")
    for key in keys:
        assert key in task, f"700AK task lost {key}"
    test_file = (REPO / "tests" / "test_700ak_page_spatial_audit.py").read_text(
        encoding="utf-8"
    )
    assert "test_draw_compile_exposes_the_same_audit_in_json_and_the_page_document" in test_file


# 700AL: the guarded multi-part move must not be documented as v2-only or as a
# blanket refusal of every pre-existing junction. Exact pin/T/NC proofs live in
# tests/test_700al_group_shared_t.py; these pins guard the public claims.
def test_700al_group_shared_t_is_documented_with_its_proof_boundary():
    agent = (REPO / "src" / "boardwise" / "engines" / "agentadjusted.py").read_text(
        encoding="utf-8"
    )
    move = (REPO / "src" / "boardwise" / "engines" / "moveblock.py").read_text(
        encoding="utf-8"
    )
    assert "700AL accepts it for a v1 translation too" in agent
    assert "wirePaths is only read with a v2 toRotation" not in agent
    assert "affected_junctions" in move
    assert "唯一重证" in move
    assert "migrated.get(index, junction)" in move

    draw = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    assert "700Z / 700AB / 700AF / 700AL" in draw
    assert "A v1 or v2 work order may state `wirePaths`" in draw
    assert "v1 multi-part translation" in draw
    assert "same non-empty net and the same" in draw
    assert "participating-wire set" in draw
    assert "two part writes, four wire redraws and exactly one save" in draw
    assert "A v2 work order may state `wirePaths`" not in draw

    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    assert "700AL 多器件平移与既有 T 唯一迁移" in assets
    assert "test_700al_group_shared_t.py" in assets
    assert "700AL 只证明显式多器件共享 T 复合形状" in assets

    for relative in (
        ".agents/skills/boardwise-draw/SKILL.md",
        ".kimi-code/skills/boardwise-draw/SKILL.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "700AL 已扩到" in text
        assert "既有 T 须同网同参与集唯一重证" in text
        assert "live/native 未验收" in text

    task = (REPO / "tasks" / "700al_group_shared_t.md").read_text(encoding="utf-8")
    assert "两个移动器件 R1/R2" in task
    assert "同参与导线关系唯一重证" in task
    for relative in (
        "docs/verification/700al/MAIN-REVIEW.md",
        "docs/verification/700al/after.svg",
        "docs/verification/700al/after.png",
    ):
        assert (REPO / relative).is_file(), f"missing 700AL evidence {relative}"


# ==================== 700AN/700AO + 本机 DSH beta + LCEDA CLI（2026-12-05 文档同步）


def test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap():
    """护 700AN/700AO 的 RC 视觉未过边界仍在稳定 roadmap，且 12-05 快照原文在归档完整保留。

    2026-12-22 归档整理：2026-12-05 本机 beta 读数（0.418 等计时、beta 版本）与当时混合工作树
    快照是时点历史，原文移入 `docs/archive/roadmap-history-2026-10-12.md` 并在归档上继续钉住；稳定 roadmap
    只保留仍有效的 700AN/700AO 视觉边界、官方 CLI 主通道事实与指向归档的链接。
    """
    archive_path = "docs/archive/roadmap-history-2026-10-12.md"
    roadmap_raw = (REPO / "docs" / "roadmap.md").read_text(encoding="utf-8")
    roadmap = _squash(roadmap_raw)
    archive = _squash((REPO / archive_path).read_text(encoding="utf-8"))

    assert archive_path in roadmap, "roadmap 丢了指向历史快照归档的路径"
    # 稳定 roadmap 上仍成立且不外推的边界
    assert "700AN" in roadmap and "700AO" in roadmap
    assert "转 700AO" in roadmap and "RC 未过视觉" in roadmap
    assert "官方 CLI" in roadmap and "主通道口径" in roadmap
    assert "26 条原生 warn" in roadmap and "不是干净" in roadmap
    assert "boardwise_lceda_netlist" in roadmap and "38,563" in roadmap
    assert "真实 DSH" in roadmap and "REAL-CALL.md" in roadmap
    assert "PCB-ACCEPTANCE.md" in roadmap and "正常标签宿主" in roadmap

    # 2026-12-05 时点快照原文在归档中逐字保留并继续被钉住
    assert "2026-12-05 现状摘要" in archive, "归档丢了 2026-12-05 现状摘要快照"
    assert "本机 beta" in archive and "官方 CLI" in archive and "工作树" in archive
    assert "0.6.5-beta.700an.2" in archive, "归档丢了本机 beta 版本号"
    for seconds in ("0.418", "0.442", "0.425", "0.428"):
        assert seconds in archive, f"archive lost the measured RC compile time {seconds}"
    assert "性能只覆盖 4 器件单岛 RC" in archive
    assert "不是可迁移包" in archive and "也没有视觉通过" in archive
    assert "官方 CLI（2026-12-07 更新，主通道口径）" in archive
    assert "部署适配" in archive


def test_the_local_beta_record_matches_its_measured_runs():
    """护 `tasks/700ap_dsh_beta.md`：版本、独立后端、15 files 279 passed / 1 skipped、
    三次 compile 计时与几何一致，以及三条边界（不是发布/性能只限该输入/compile ok 不是
    视觉通过）。arch/doctor/roadmap 与资产盘点必须指向同一份记录。

    失效时：把本机安装写成发布、把性能外推到整板、或把 `ok=true` 写成视觉通过。
    `outputs/` 是 gitignored 的产物，**只有它在场时**才跨验 `performance.json`（clone 下来
    没有它也不红）；tracked 的任务书才是钉子本体。
    """
    beta = _squash((REPO / "tasks" / "700ap_dsh_beta.md").read_text(encoding="utf-8"))
    assert "boardwise-dsh-0.6.5-beta.700an.2" in beta
    assert "2A6BF8A8EC456AD6AAD10912BADB5EFA45B8F603B6B1B8645B9047323B40D5C4" in beta
    assert "outputs/beta/700an-20261205/backend" in beta
    assert "279 passed / 1 skipped" in beta
    assert "不是可迁移包" in beta
    assert "compile ok 不是视觉通过" in beta
    assert "性能只限 4 器件单岛 RC" in beta or "性能只限" in beta
    assert "0.418 / 0.442 / 0.425 s" in beta or "0.428" in beta

    architecture = _squash((REPO / "docs" / "architecture.md").read_text(encoding="utf-8"))
    assert "deployment adaptation, not a release" in architecture, (
        "architecture stopped calling the local beta a deployment adaptation")
    assert ".tmp_boardwise_dsh" in architecture and "recomputes nothing" in architecture
    assert "neither a visual pass" in architecture, (
        "architecture turned the beta compile ok into a visual pass")

    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    assert "700ap_dsh_beta.md" in assets, "资产盘点没有指向 beta 记录"
    assert "performance.json" in assets, "资产盘点丢了性能记录指针"

    perf_path = REPO / "outputs" / "beta" / "700an-20261205" / "performance.json"
    if perf_path.is_file():
        runs = json.loads(perf_path.read_text(encoding="utf-8"))
        assert len(runs) == 3, "RC compile 性能记录不是三次"
        seconds = [run["seconds"] for run in runs]
        assert seconds == [0.418, 0.442, 0.425]
        assert all(run["ok"] is True and run["pages"] == 2 for run in runs)
        assert len({run["sha256"] for run in runs}) == 1, (
            "三次 RC compile 的几何不再一致，性能结论失效")
        mean = sum(seconds) / len(seconds)
        assert f"{mean:.3f}" in beta, f"任务书的均值 {mean:.3f} 与实测不符"


def test_the_lceda_cli_adapter_is_closed_and_documented_as_the_primary_channel():
    """护官方 LCEDA CLI 这一层的边界：`lceda_cli.py` 是 assembly owner 的**封闭只读**适配器
    （五种 operation、不暴露任意 JS `invoke`、不产出 verdict、缺答案不当空 DRC），文档按
    岳 2026-12-07 的裁定把它写成**主通道**（bridge 兼容回退），并把已验/未验分开写进资产
    盘点与 700AO 缺口；TASKMAP 里 700AN/700AO/700AP/LCEDA-CLI 各恰好一行（append 防双执行）。

    失效时的样子：给它加 `--invoke` 式任意 JS 入口、把 adapter 说成"官方 CLI 已接入"
    却不写验收读数、或把 fake runner 的 42 passed 写成真 session 验收。
    """
    source = (REPO / "src" / "boardwise" / "lceda_cli.py").read_text(encoding="utf-8")
    from boardwise.lceda_cli import OPERATIONS

    assert OPERATIONS == frozenset({
        "cached", "get-fresh", "schematic-fresh", "schematic-netlist", "schematic-render-png",
    })
    for capability in ("PCB_Drc.getDrcResult", "PCB_Drc.checkDetailed", "SCH_Drc.check",
                       "SCH_ManufactureData.getNetlistFile", "SCH_ManufactureData.getPngFile"):
        assert capability in source, f"adapter 丢了能力 {capability}"
    assert "eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2')" in source
    assert "schematic-page-name-and-index/v1" in source
    assert "unsupported LCEDA CLI operation" in source, (
        "operation 不再是封闭映射，未知操作没被具名拒绝")
    assert "boardwise.lceda-cli-evidence/1" in source
    owners = (REPO / "contracts" / "module-owners.json").read_text(encoding="utf-8")
    assert '"lceda_cli.py": "assembly"' in owners, "adapter 不再归 assembly"

    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    assert "官方 LCEDA CLI 适配" in assets
    assert "不暴露官方客户端的任意 JS" in assets
    assert "700AO（单模块内部网误发 port 标签）未开工" in assets, (
        "资产缺口丢了 700AO")
    assert "官方 LCEDA CLI 是主通道" in assets
    assert "26 条原生 warn" in assets and "不得写成 clean" in assets, (
        "资产盘点把 26 warning 读成了干净，或丢了原生读数")
    assert "boardwise_lceda_netlist" in assets, (
        "资产盘点丢了 netlist 消费工具，或又把已验的消费写回未验")
    assert "真实 DSH" in assets and "REAL-CALL.md" in assets, (
        "资产盘点丢了真实 DSH 验收或其证据指针")
    assert "PCB-ACCEPTANCE.md" in assets, "资产盘点丢了 PCB DRC 验收指针"

    for relative in (
        "tasks/lceda_cli_readonly_adapter.md",
        "tasks/lceda_cli_target_contract.md",
        "tasks/lceda_cli_session_preflight.md",
        "tasks/lceda_cli_acceptance.md",
        "tasks/lceda_cli_netlist_file.md",
        "tasks/lceda_cli_render_zip.md",
        "tests/test_lceda_cli_adapter.py",
    ):
        assert (REPO / relative).is_file(), f"missing LCEDA CLI artifact {relative}"

    preflight = _squash(
        (REPO / "tasks" / "lceda_cli_session_preflight.md").read_text(encoding="utf-8"))
    assert "绝不自动" in preflight and "不暴露任意 JS" in preflight
    assert "UNAVAILABLE" in preflight, "没有目标 session 时的降级口径丢了"

    taskmap = (REPO / "tasks" / "TASKMAP.md").read_text(encoding="utf-8")
    for key in ("| 700AN |", "| 700AO |", "| 700AP |", "| LCEDA-CLI |"):
        assert taskmap.count(key) == 1, f"TASKMAP 的 {key} 不是恰好一行（append 双执行）"
    assert "fake runner" in taskmap and "不是真 session 验收" in taskmap, (
        "TASKMAP 把 fake runner 读数写成了真 session 验收")
    assert "outputs/beta/700an-20261205/INSTALL.md" in taskmap, (
        "700AP 行丢了安装证据路径")

    handoff = _squash((REPO / "docs" / "handoff.md").read_text(encoding="utf-8"))
    handoff_archive = _squash(
        (REPO / "docs/archive/handoff-history-2026-12.md").read_text(encoding="utf-8"))
    assert "工作树已是混合未提交" in handoff_archive, (
        "handoff 历史归档丢了 2026-12-05 混合工作树快照原文")
    assert "工作树已是混合未提交" not in handoff, (
        "当前 handoff 不应把 2026-12-05 的混合工作树快照写成当前状态")
    assert "700AO" in handoff and "lceda_cli_session_preflight" in handoff, (
        "handoff 的下一步没指向 700AO 与 LCEDA session preflight")


def test_the_lceda_primary_channel_claims_stay_honest_across_docs():
    """护 2026-12-07 的主通道口径：岳把官方 CLI 定为主通道后，五份文档 + 两份 SKILL 必须
    同一套说法，且只写实际验过的能力。

    钉住三件事：① status/preflight/drc/netlist/render 均已注册；② 直接 CLI
    在 `b6fbe5be75b71b39` 页留下 26 warn，**不得写成 clean**；真实 DSH 在当前
    `d87d88fe7344edee` 页的 0 项是另一份读数，二者不得混写；③ Low 标签宿主的环境边界写明、bridge 只作兼容回退、
    写仍预览→授权→回读；产品边界不得把「官方 API 退役」写成仓库已核实事实。

    失效时的样子：把 26 warn 写成通过、把 PCB 或真实 DSH 继续写成未验、
    某份文档退回「顶层 CLI/DSH 未接 / 官方真实 session 未验证」的旧口径、或边界改动丢掉
    2026-12-07 日期。
    """
    tops, tree = _cli_commands()
    assert "lceda" in tops, "顶层 CLI 没有 lceda 命令"
    assert {"status", "preflight", "drc", "netlist", "render"} == tree["lceda"], (
        f"lceda 子命令面漂移：{sorted(tree['lceda'])}")

    boundary = _squash((REPO / "docs" / "product-boundary.md").read_text(encoding="utf-8"))
    assert "官方 LCEDA CLI 为主通道" in boundary, "产品边界没写主通道口径"
    assert "2026-12-07" in boundary, "边界改动没留用户决策日期"
    assert "兼容回退" in boundary and "预览 → 授权 → 回读" in boundary, (
        "边界丢了 bridge 兼容回退或写操作纪律")
    assert "不是「官方 API 已退役」的仓库核实结论" in boundary, (
        "把用户方向写成了官方 API 退役的仓库事实")

    roadmap = _squash((REPO / "docs" / "roadmap.md").read_text(encoding="utf-8"))
    assert "主通道口径" in roadmap and "runtimeVerified=true" in roadmap
    assert "26 条原生 warn" in roadmap and "不是干净" in roadmap, (
        "roadmap 把 26 warning 写成了干净")
    assert "顶层 CLI/DSH 未接" not in roadmap, "roadmap 还在说顶层 CLI 未接"
    assert "官方真实 session 未验证" not in roadmap, "roadmap 还在说 session 未验证"

    architecture = _squash((REPO / "docs" / "architecture.md").read_text(encoding="utf-8"))
    assert "primary channel" in architecture and "compatibility fallback" in architecture
    assert "26 native warnings" in architecture and "boardwise_lceda_netlist" in architecture, (
        "architecture 丢了消费验收，或又把已验的消费写成 Unverified")
    assert "Low mandatory" in architecture, "architecture 没写 Low 标签宿主边界"

    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    assert "boardwise.lceda-cli-evidence/1" in assets and "source=lceda-cli" in assets, (
        "资产盘点丢了 schema 或 source 口径")
    assert "Low 完整性标签" in assets

    handoff = _squash((REPO / "docs" / "handoff.md").read_text(encoding="utf-8"))
    assert "2026-12-07 主通道口径" in handoff and "MEDIUM-ACCEPTANCE.md" in handoff

    skill = (REPO / ".agents" / "skills" / "boardwise" / "SKILL.md").read_text(
        encoding="utf-8")
    squashed_skill = _squash(skill)
    assert "官方 CLI 为主通道" in squashed_skill and "兼容回退" in squashed_skill
    assert "boardwise.lceda-cli-evidence/1" in squashed_skill and "source=lceda-cli" in squashed_skill
    assert "26 条 warn" in squashed_skill and "不是 clean" in squashed_skill, (
        "SKILL 把 26 warn 写成了通过")
    assert "boardwise_lceda_netlist" in squashed_skill and "Low 强制标签" in squashed_skill, (
        "SKILL 丢了消费验收工具名或环境边界")
    assert (REPO / "tasks" / "lceda_cli_transport.md").is_file()
    assert "docs/review-sop.md" in squashed_skill


def _lceda_acceptance():
    return (REPO / "tasks" / "lceda_cli_acceptance.md").read_text(encoding="utf-8")


def test_lceda_netlist_migration_and_focused_render_acceptance():
    summary = _lceda_acceptance()
    for token in (
        "SCH_ManufactureData.getNetlistFile", "47,399 B Protel2", "35,577 B / 2,475 行",
        "原理图 DRC 20 条 warn", "schematic-page-name-and-index/v1",
        "P16（7/7）", "ZIP 878,361 B", "PNG 148,377 B / 1191×846", "不是相邻页",
    ):
        assert token in summary, f"网表迁移或选图记录丢了 {token}"
    receipt = REPO / "evidence/lceda-cli-validation-20261212/render-check.json"
    if receipt.is_file():
        data = json.loads(receipt.read_text(encoding="utf-8-sig"))
        assert data["ok"] is True and data["kind"] == "zip" and data["page"] == "P16"
        assert data["method"] == "schematic-page-name-and-index/v1"
        assert (data["focusIndex"], data["pageCount"]) == (7, 7)
        assert (data["zipBytes"], data["pngBytes"]) == (878361, 148377)


def _check_local_lceda_dsh_acceptance():
    evidence = _squash(
        (REPO / "evidence" / "lceda-cli-dsh" / "REAL-CALL.md").read_text(encoding="utf-8"))
    for token in (
        "boardwise_lceda_status",
        "boardwise_lceda_preflight",
        "boardwise_lceda_drc",
        "runtimeVerified=true",
        "coverage.complete=true",
        "d87d88fe7344edee",
        "coverage.state=passed",
        "totalCount=0",
        "violationsReturned=0",
        "b6fbe5be75b71b39",
        "26 条 warning",
        "DSH NEXT.exe",
        "process-chain.jsonl",
    ):
        assert token in evidence, f"真实 DSH 验收记录丢了 {token}"

    chain_path = REPO / "evidence" / "lceda-cli-dsh" / "process-chain.jsonl"
    rows = [json.loads(line) for line in chain_path.read_text(encoding="utf-8").splitlines()]
    outer = next(row for row in rows if row["name"] == "boardwise.exe"
                 and "lceda status" in row["commandLine"]
                 and row["parentProcessId"] == 36528)
    inner = next(row for row in rows if row["name"] == "boardwise.exe"
                 and row["parentProcessId"] == outer["processId"])
    for command in ("doctor", "session list"):
        probe = next(row for row in rows if row["name"] == "lceda-pro.exe"
                     and row["commandLine"].endswith(command))
        assert probe["parentProcessId"] == inner["processId"], (
            f"{command} 不是本次 DSH boardwise 后端拉起")


def test_the_lceda_real_dsh_acceptance_keeps_page_results_separate():
    summary = _lceda_acceptance()
    assert "runtimeVerified=true" in summary and "coverage.complete=true" in summary
    assert "直接 CLI 原理图页 | 26 条 warn，`state=failed`" in summary
    assert "真实 DSH 另一原理图页 | `boardwise_lceda_drc` 返回 0 项，仅限该页" in summary
    if (REPO / "evidence/lceda-cli-dsh/REAL-CALL.md").is_file():
        _check_local_lceda_dsh_acceptance()

    for relative in (
        "docs/roadmap.md",
        "docs/handoff.md",
        "docs/draw-agent-assets.md",
        ".agents/skills/boardwise/SKILL.md",
        ".kimi-code/skills/boardwise/SKILL.md",
    ):
        text = _squash((REPO / relative).read_text(encoding="utf-8"))
        assert "真实 DSH" in text and "REAL-CALL.md" in text, (
            f"{relative} 丢了真实 DSH 验收或证据指针")
        for stale in ("真实 DSH 调用未验", "真实 DSH 工具调用未验", "真实 DSH 未验"):
            assert stale not in text, f"{relative} 仍保留过期声明：{stale}"

    architecture = _squash((REPO / "docs" / "architecture.md").read_text(encoding="utf-8"))
    assert "real DSH" in architecture and "REAL-CALL.md" in architecture
    assert "and a real DSH tool call" not in architecture, (
        "architecture 仍把真实 DSH 工具调用列为未验")


def _check_local_lceda_pcb_acceptance():
    evidence = _squash(
        (REPO / "evidence" / "lceda-cli-dsh" / "PCB-ACCEPTANCE.md").read_text(
            encoding="utf-8"))
    for token in (
        "260f9f1388330f3c",
        "operation=cached",
        "PCB_Drc.getDrcResult",
        "totalCount=1",
        "Import Changes",
        "Netlist Error",
        "checkedAt=1796545495422",
        "operation=get-fresh",
        "PCB_Drc.checkDetailed",
        "totalCount=0",
        "checkedAt=1796606179615",
        "includeGroups=true",
        "Creepage Error",
        "不得用 fresh 改写 cached",
        "不是 boardwise verdict",
        "pcb-process-chain.jsonl",
        "checkedAt=1796606735078",
    ):
        assert token in evidence, f"PCB 验收记录丢了 {token}"

    chain_path = REPO / "evidence" / "lceda-cli-dsh" / "pcb-process-chain.jsonl"
    rows = [json.loads(line) for line in chain_path.read_text(encoding="utf-8").splitlines()]
    outer = next(row for row in rows if row["name"] == "boardwise.exe"
                 and "lceda drc pcb" in row["commandLine"]
                 and row["parentProcessId"] == 36528)
    inner = next(row for row in rows if row["name"] == "boardwise.exe"
                 and row["parentProcessId"] == outer["processId"])
    preflight = next(row for row in rows if row["name"] == "lceda-pro.exe"
                     and "dmt_Project.getCurrentProjectInfo" in row["commandLine"]
                     and "--type=" not in row["commandLine"])
    operation = next(row for row in rows if row["name"] == "lceda-pro.exe"
                     and "checkDetailed" in row["commandLine"]
                     and "--type=" not in row["commandLine"])
    assert preflight["parentProcessId"] == inner["processId"]
    assert operation["parentProcessId"] == inner["processId"]
    assert operation["processId"] != preflight["processId"]


def test_the_lceda_pcb_acceptance_separates_cached_and_fresh_results():
    summary = _lceda_acceptance()
    assert "PCB cached | `PCB_Drc.getDrcResult` 返回 1 条 Import Changes / Netlist Error" in summary
    assert "同一 PCB fresh + groups | `PCB_Drc.checkDetailed` 返回 0 项" in summary
    assert "保留各自的 `checkedAt`" in summary
    if (REPO / "evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md").is_file():
        _check_local_lceda_pcb_acceptance()

    taskmap = _squash((REPO / "tasks" / "TASKMAP.md").read_text(encoding="utf-8"))
    assert "260f9f1388330f3c" in taskmap
    assert "netlist、render、review 消费未验" not in taskmap, (
        "TASKMAP 还留着已过期的「netlist、render、review 消费未验」")
    assert "boardwise_lceda_netlist" in taskmap

    for relative in (
        "docs/roadmap.md",
        "docs/handoff.md",
        "docs/draw-agent-assets.md",
        "docs/architecture.md",
        "tasks/TASKMAP.md",
        "tasks/lceda_cli_transport.md",
        "tasks/lceda_cli_session_preflight.md",
        ".agents/skills/boardwise/SKILL.md",
        ".kimi-code/skills/boardwise/SKILL.md",
    ):
        text = _squash((REPO / relative).read_text(encoding="utf-8"))
        assert "PCB-ACCEPTANCE.md" in text, f"{relative} 丢了 PCB 验收指针"


def _check_local_lceda_consumption():
    """完整实机验收记录仅在本机留存；额外核对两个 capture 和导出文件的摘要。"""
    netlist_doc = (REPO / "evidence" / "lceda-cli-netlist" / "PCB1-ACCEPTANCE.md").read_text(
        encoding="utf-8")
    for token in (
        "网表字节数：**38,563**",
        "行数：**2,792**",
        "器件段 `[` 标记：**43**",
        "网络段 `(` 标记：**40**",
        "1bf23b3a6aae0c680f464c27f966153f8de58ed27289916c89d181b3cf301da2",
        "Protel2",
        "getNetlistFile",
    ):
        assert token in netlist_doc, f"网表验收丢了 {token}"

    render_doc = (REPO / "evidence" / "lceda-cli-render" / "PCB1-ACCEPTANCE.md").read_text(
        encoding="utf-8")
    for token in (
        "281,796 B，1191×846 px",
        "82C1639B93F2A7DD7F7BE93A4C4E397F2D1FA164784A1CAFB205244860C1E750",
        "SCH_ManufactureData.getPngFile",
        "D34EB08F1876000309C112AC7DC9143E4C0613B67157295E41EE8E597C82A30C",
        "8 MiB",
    ):
        assert token in render_doc, f"render 验收丢了 {token}"

    cli_merge = (REPO / "evidence" / "lceda-cli-review" / "REAL-ACCEPTANCE.md").read_text(
        encoding="utf-8")
    for token in (
        "B6D55AB7126B40B39ADACBFDEB13953154AE5439661BC67E0313C5F684209590",
        "capture bytes=4457",
        "1669ff77c15d0e562c3a41c994427206d4f3329fdb24bfa3021f0d5d63d9354a",
        "VERDICT_FIELDS_CHANGED=[]",
        "222 个人工摘要",
        "report.officialCli",
    ):
        assert token in cli_merge, f"CLI 合并验收丢了 {token}"

    dsh_doc = (REPO / "evidence" / "lceda-cli-review" / "REAL-DSH.md").read_text(
        encoding="utf-8")
    for token in (
        "boardwise_lceda_netlist",
        "boardwise_lceda_render",
        "boardwise_review_official_evidence",
        "review_read",
        "section=officialCli",
        "textBytes:38563",
        "281,796 B",
        "4,458 B",
        "c19d9f33488ebd36c30dd3d0ccfc5670de3bd0df3e6ef7fff0d2f645591c7295",
        "incomplete",
        "76 项 ERROR",
        "mayClaimPassed:false",
        "captureReused:false",
        "verifiedAgainstReport:true",
    ):
        assert token in dsh_doc, f"真实 DSH 消费验收丢了 {token}"


def test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass():
    """2026-12-07 的工具总数是历史值；当前合同只约束官方 CLI 这组工具。"""
    summary = _lceda_acceptance()
    for token in (
        "当日共 23 个 DSH 工具", "Protel2 38,563 B / 2,792 行，43 器件段、40 网络段",
        "单 PNG 281,796 B / 1191×846", "CLI 4,457 B、DSH 4,458 B", "verifiedAgainstReport=true",
        "report.officialCli", "boardwise_review_read", "section=officialCli",
        "VERDICT_FIELDS_CHANGED=[]", "incomplete", "76 项 ERROR", "mayClaimPassed:false",
    ):
        assert token in summary, f"验收摘要丢了 {token}"
    if (REPO / "evidence/lceda-cli-review/REAL-DSH.md").is_file():
        _check_local_lceda_consumption()

    plugin = REPO / "dsh-plugin"
    source = (plugin / "src/lceda-tools.ts").read_text(encoding="utf-8")
    assert "registerLcedaTools(ctx)" in (plugin / "src/index.ts").read_text(encoding="utf-8")
    names = re.findall(r"name:\s*'(boardwise_[a-z_]+)'", source)
    assert names == [
        "boardwise_lceda_status", "boardwise_lceda_preflight", "boardwise_lceda_drc",
        "boardwise_lceda_netlist", "boardwise_lceda_render", "boardwise_review_official_evidence",
    ]
    registry = (plugin / "tests/register.spec.ts").read_text(encoding="utf-8")
    for name in names:
        assert f"'{name}'" in registry and name in summary, f"DSH 注册合同或摘要缺 {name}"

    routing = (
        "docs/roadmap.md",
        "docs/handoff.md",
        "docs/draw-agent-assets.md",
        "docs/architecture.md",
        "tasks/TASKMAP.md",
    )
    for relative in routing:
        text = _squash((REPO / relative).read_text(encoding="utf-8"))
        for token in (
            "boardwise_lceda_netlist",
            "boardwise_lceda_render",
            "boardwise_review_official_evidence",
            "boardwise_review_read",
            "officialCli",
            "38,563",
            "281,796",
            "incomplete",
            "76",
            "evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md",
            "evidence/lceda-cli-render/PCB1-ACCEPTANCE.md",
            "evidence/lceda-cli-review/REAL-DSH.md",
        ):
            assert token in text, f"{relative} 丢了 {token}（只写「完成」不算证据）"
        for stale in (
            "netlist / native render / review 消费未验",
            "netlist、native render、review 消费未验",
            "netlist、render、review 消费未验",
            "netlist/render/ review 消费未验",
            "Unverified**: netlist, native render and review consumption",
        ):
            assert stale not in text, f"{relative} 仍保留过期未验串：{stale}"
    for relative in (
        "docs/roadmap.md",
        "docs/handoff.md",
        "docs/draw-agent-assets.md",
        "docs/architecture.md",
        "tasks/TASKMAP.md",
    ):
        text = _squash((REPO / relative).read_text(encoding="utf-8"))
        assert "260f9f1388330f3c" in text, f"{relative} 的 PCB cached/fresh 证据被新胜利覆盖"

    for book in ("tasks/lceda_cli_transport.md", "tasks/lceda_cli_session_preflight.md"):
        text = _squash((REPO / book).read_text(encoding="utf-8"))
        assert "2026-12-07 已验" in text, f"{book} 仍把消费写成未验"
        assert "evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md" in text


def test_close_parallel_routing_claim_distinguishes_preference_and_page_acceptance():
    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    row = next(line for line in assets.splitlines() if line.startswith("| 混合功能岛内的异网贴线与绕行 |"))
    assert "`mixed-island`" in row and "三格是布线偏好" in row
    assert "test_draw_close_parallel_runs.py" in row and "(verification/draw-close-runs/verification.md)" in row
    assert "真机文字及整页视觉待验" in row


def test_divider_tap_asset_names_its_geometry_and_visual_boundary():
    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    row = next(line for line in assets.splitlines() if line.startswith("| 分压取样脚与旁脚重合 |"))
    assert "三段实线接到同一 T 结点" in row and "原生整页视觉待验" in row
    for name in ("test_draw_attachment_foreign_pin.py", "test_draw_island_attachment_refusal.py"):
        assert name in row and (REPO / "tests" / name).is_file()


def test_island_refusal_asset_names_the_engine_detail_and_cli_regression():
    assets = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    row = next(line for line in assets.splitlines() if line.startswith("| 整页同时遇到几何硬错与样式超限 |"))
    assert "`draw compile`" in row and "`RejectedCandidate.violations`" in row
    assert "test_draw_island_mixed_refusal.py" in row

def test_the_offline_layout_move_surface_is_built_and_documented():
    """draw-offline-move: both `--layout` branches are real commands, and the docs
    say what they really produce — the v2 schema, the real evidence kind, the
    coverage gaps and the fact that `edit apply` refuses an offline plan.

    The parser is checked, not just the prose: a doc that claims a mutually
    exclusive required pair while the parser still makes `--evidence` mandatory
    would be the "documented capability that does not exist" this file exists to
    stop.
    """
    import argparse as _argparse

    from boardwise import cli as _cli

    def sub(parser, name):
        for action in parser._actions:
            choices = getattr(action, "choices", None)
            if isinstance(choices, dict) and name in choices:
                return choices[name]
        raise AssertionError(f"the CLI parser has no {name!r} subcommand")

    parser = _cli.build_parser()
    move = sub(sub(parser, "draw"), "move-propose")
    by_flag = {
        flag: action
        for action in move._actions
        for flag in action.option_strings
    }
    assert "--layout" in by_flag and "--evidence" in by_flag
    # Neither flag is mandatory on its own: the *pair* is, and the two parses
    # below are what prove it (`--evidence` alone used to be `required=True`).
    assert by_flag["--evidence"].required is False
    assert by_flag["--layout"].required is False
    assert by_flag["--layout"].nargs is None and by_flag["--evidence"].nargs is None
    for argv in (
        ["draw", "move-propose", "--designators", "R1", "--dx", "5", "--dy", "0",
         "--reason", "x"],
        ["draw", "move-propose", "--evidence", "e.json", "--layout", "l.json",
         "--designators", "R1", "--dx", "5", "--dy", "0", "--reason", "x"],
    ):
        try:
            parser.parse_args(argv)
        except SystemExit as exc:      # argparse refuses, nothing is read
            assert exc.code == 2
        else:
            raise AssertionError(f"the parser accepted a work order with no single source: {argv}")

    plan = sub(sub(parser, "edit"), "plan")
    for flag in ("--layout", "--circuit", "--presentation", "--profiles", "--page-box"):
        assert any(flag in action.option_strings for action in plan._actions), flag

    # The three apply anchors are three separate statements in the gate, and the
    # structural layout ids are the half that survives deleting all three.
    source = Path(_cli.__file__).read_text(encoding="utf-8")
    gate_at = source.index("def _offline_plan_statement")
    gate = source[gate_at:source.index("def _cmd_edit_apply")]
    for anchor in ("OFFLINE_SOURCE_MODE", "OFFLINE_ID_KIND", "OFFLINE_EVIDENCE_SCHEMA"):
        assert anchor in gate, f"the offline apply gate lost its {anchor} anchor"
    for prefix in ("PART_PREFIX", "SEGMENT_PREFIX", "LABEL_PREFIX", "FLAG_PREFIX"):
        assert prefix in gate, f"the offline apply gate lost its structural {prefix} check"

    draw_text = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    for claim in (
        "draw move-propose --layout",
        "edit plan --move --layout",
        "boardwise.agent-adjusted-move/2",
        "boardwise-layout-plan",
        "source.idKind: \"layout-index\"",
        "coverage.complete: false",
        "source.mode=offline-layout",
        "source.idKind=layout-index",
        "source.evidenceSchema=boardwise-layout-plan",
        "layout:part:",
        "layout:seg:",
        "layout:label:",
        "layout:flag:",
        "readable, not executable",
    ):
        assert claim in draw_text, f"docs/draw.md lost the offline move claim: {claim}"

    assets = _squash((REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8"))
    for claim in (
        "boardwise-layout-plan",
        "offline-layout",
        "layout-index",
        "layout:part:",
        "可读不可执行",
    ):
        assert claim in assets, f"draw-agent-assets lost the offline move boundary: {claim}"


def test_readme_der114_example_keeps_native_asset_and_bounded_claims():
    """护 README 的 DER-114 示范：原生 PNG 不漂移，验收读数与边界不互相吞掉。

    数字来自本次 P5 交付记录；PNG 的字节数与 SHA-256 钉住公开素材就是验收原图。
    失效时：图片被换成合成预览、95/68/21 或 38/38 被改写、独立视觉结论被删掉，
    或宣传文案把 agent-assisted 示例夸成任意电路一键生成 / DRC clean / 生产签核。
    """
    relative = "docs/assets/der114-flyback-a2.png"
    asset = REPO / relative
    assert asset.is_file(), f"README example asset is missing: {relative}"
    payload = asset.read_bytes()
    assert payload.startswith(b"\x89PNG\r\n\x1a\n"), "example asset is not a PNG"
    assert len(payload) == 696830, "example PNG no longer matches the accepted native render"
    assert hashlib.sha256(payload).hexdigest() == (
        "61a4a1113bf6a973eaad58d65a9879e07702b9b477424a7a4c6ce1a38f6d8f8b"
    ), "example PNG hash differs from the independently reviewed native render"
    # 43e2a4a (岳在 GitHub 网页 Update README.md) 删除了中文 DER-114 历史段，
    # 仅保留英文段的一次缩略图链接与一次原图链接；图片哈希与英文段声明仍钉住。
    assert _readme_raw.count(f"({relative})") == 2, (
        "retained English section must link the image and its full-size PNG exactly once"
    )

    for claim in (
        "95 components, 68 nets and 21 explicitly declared NC pins",
        "95/95 components, 68/68 nets, 21/21 NC pins, with 0 shorts",
        "38/38 electrical assertions",
        "independent visual review",
        "not a promise of one-click generation for an arbitrary schematic",
        "not DRC-clean or production-signed-off",
        "独立视觉复核",
        "不承诺任意原理图一键全自动生成",
    ):
        assert claim in README, f"README DER-114 example lost its bounded claim: {claim}"


def test_ldo_supply_alias_docs_match_local_implementation_and_real_evidence():
    """护 715A 的局部角色归一化，失效时公共 IN/OUT 被误改或证据越界。"""
    from boardwise.core.symbolprofile import ROLE_BY_PIN_NAME

    assert ROLE_BY_PIN_NAME["IN"] == "IN" and ROLE_BY_PIN_NAME["OUT"] == "OUT"
    source = (REPO / "src/boardwise/engines/grammar/ldo.py").read_text(encoding="utf-8")
    assert "aliases = {'IN': 'VIN', 'OUT': 'VOUT'}" in source
    assert "ground_profile is not original" in source
    assert (REPO / "tests/test_715a_ldo_supply_aliases.py").is_file()
    real = json.loads((REPO / "docs/verification/715a_draw/real-after.json").read_text(encoding="utf-8"))
    before = json.loads((REPO / "docs/verification/715a_draw/real-before.json").read_text(encoding="utf-8"))
    assert before["ok"] is False and before["candidates"] == 0
    assert real["ok"] is True and real["candidates"] == 1
    assert real["wired_pin_count"] == 9 and len(real["conductor_groups"]) == 3
    assert real["hard_violations"] == real["grammar_findings"] == []
    assert "IN→VIN" in real["core_evidence"][0] and "OUT→VOUT" in real["core_evidence"][0]
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715a_ldo_supply_aliases.md", "docs/verification/715a_draw/REPORT.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "715A" in text and "IN" in text and "OUT" in text, relative


def test_ldo_same_net_duplicate_docs_and_mutation_evidence():
    """护 715B 的同网合并/异网拒绝边界，防止删掉别名证据后测试恒绿。"""
    source = (REPO / "src/boardwise/engines/grammar/ldo.py").read_bytes()
    expected = "1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0"
    assert hashlib.sha256(source).hexdigest() == expected, "715B 不应改生产"
    test_text = (REPO / "tests/test_715a_ldo_supply_aliases.py").read_text(encoding="utf-8")
    assert test_text.count("test_alias_and_existing_supply_role_on_same_net_is_one_node") == 1
    assert "one role, one node" in test_text and "LDO supply alias IN→VIN" in test_text
    mutations = json.loads((REPO / "docs/verification/715b_draw/mutations.json").read_text(encoding="utf-8"))
    assert set(mutations["mutations"]) == {"remove-in", "remove-out"}
    for row in mutations["mutations"].values():
        assert row["returncode"] == 1 and row["restored_sha256"] == expected
    for name in ("remove-in", "remove-out"):
        log = (REPO / f"docs/verification/715b_draw/mutation-{name}.log").read_text(encoding="utf-8")
        assert "5 failed, 3 passed" in log
        failed_nodes = [line for line in log.splitlines() if line.startswith("FAILED ")]
        assert sum("test_alias_and_existing_supply_role_on_same_net_is_one_node" in line
                   for line in failed_nodes) == 2
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715b_ldo_duplicate_supply_pins.md", "docs/verification/715b_draw/REPORT.md",
    ):
        assert "715B" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_ldo_visual_review_keeps_saved_findings_separate_from_checker_and_verdict():
    """护 715C 的视觉 fail 与证据分层，防止用 checker 空列表或 verdict 洗白。"""
    review = json.loads((REPO / "docs/verification/715c_draw/layout-review.json").read_text(encoding="utf-8"))
    assert len(review["saved_grammar_findings"]) == 2
    assert review["readability_grammar_findings"] == []
    assert review["saved_verdict"] == "pass"
    assert review["p44"]["P2"]["flags_by_net"] == {"GND": 1}
    assert review["p44"]["P2"]["missing_power_flags"] == ["VCC_5V", "VCC_3V3"]
    assert review["p44"]["P4"]["origin_span"] == [370.0, 20.0]
    report = (REPO / "docs/verification/715c_draw/REPORT.md").read_text(encoding="utf-8")
    assert "离线视觉 fail，未验收，不端图" in report
    assert "U1.1=GND、U1.3=IN" in report
    blind = (REPO / "docs/verification/715c_draw/blind_reply.txt").read_text(encoding="utf-8")
    assert "结论：fail" in blind
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715c_ldo_visual_review.md", "docs/verification/715a_draw/ADDENDUM-715C.md",
    ):
        assert "715C" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_ldo_power_flag_comparison_keeps_visual_failure_and_fixture_provenance():
    """护 715D 的补旗读数与视觉 fail，禁止把 saved finding 归零写成可交付。"""
    compile_c = json.loads((REPO / "docs/verification/715d_draw/vcc-compile.json").read_text(encoding="utf-8"))
    assert compile_c["ok"] is True and compile_c["candidates"] == 1
    assert compile_c["saved_grammar_findings"] == []
    assert compile_c["flags"] == {"VCC_5V": 1, "VCC_3V3": 1, "GND": 1}
    assert compile_c["wired_pin_count"] == 9 and len(compile_c["conductor_groups"]) == 3
    assert all("not a new host measurement" in value for value in compile_c["fixture_sources"].values())
    review = json.loads((REPO / "docs/verification/715d_draw/vcc-layout-review.json").read_text(encoding="utf-8"))
    assert review["p44"]["P3"]["largest_excess"] == 30.0
    assert review["p44"]["P4"]["origin_span"] == [370.0, 20.0]
    blind = (REPO / "docs/verification/715d_draw/blind-abc-reply.txt").read_text(encoding="utf-8")
    assert "故fail（三图中相对最可读）" in blind
    report = (REPO / "docs/verification/715d_draw/REPORT.md").read_text(encoding="utf-8")
    assert "C 相对最可读，但三候选均视觉 fail，未验收，不端图" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715d_ldo_power_flags.md", "docs/verification/715c_draw/ADDENDUM-715D.md",
    ):
        assert "715D" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_ldo_left_detail_pass_does_not_become_whole_page_acceptance():
    """护 715E 的左区通过边界，防止小图误读或局部 pass 被写成整页交付。"""
    geometry = json.loads((REPO / "docs/verification/715e_draw/left-geometry.json").read_text(encoding="utf-8"))
    assert geometry["pins"]["U1.1"] != geometry["pins"]["U1.3"]
    assert set(geometry["groups"]["U1.1"]).isdisjoint(geometry["groups"]["U1.3"])
    assert (REPO / "docs/verification/715e_draw/left-detail.png").is_file()
    note = (REPO / "docs/verification/715e_draw/geometry-note.md").read_text(encoding="utf-8")
    assert "1500×900" in note and "不是 1300×800" in note
    blind = (REPO / "docs/verification/715e_draw/blind_reply.txt").read_text(encoding="utf-8")
    assert "本裁图左半部命名与可追踪连通 pass" in blind
    assert "此前小图的疑点在此分辨率下可判为误读" in blind
    report = (REPO / "docs/verification/715e_draw/REPORT.md").read_text(encoding="utf-8")
    assert "整页仍未验收" in report and "不宣称整页视觉通过" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715e_ldo_left_return_detail.md", "docs/verification/715d_draw/ADDENDUM-715E.md",
    ):
        assert "715E" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_ldo_full_visual_pass_keeps_three_gates_and_native_boundary():
    """护 715F 的离线三关通过，防止把局部视觉或夹具预览写成真机交付。"""
    geometry = json.loads((REPO / "docs/verification/715f_draw/whole-geometry.json").read_text(encoding="utf-8"))
    assert set(geometry["parts"]) == {"C1", "U1", "C2", "R1"}
    assert {row["net"] for row in geometry["flags"]} == {"VCC_5V", "VCC_3V3", "GND"}
    assert geometry["crop_size"] == [2500, 1000]
    blind = (REPO / "docs/verification/715f_draw/blind_reply.txt").read_text(encoding="utf-8")
    assert "范围内为 PASS" in blind
    assert "R1 只是该网上的本地支路" in blind
    report = (REPO / "docs/verification/715f_draw/REPORT.md").read_text(encoding="utf-8")
    assert "离线三关均满足" in report and "主审另逐根完成 S-22 检查" in report
    assert "原生符号、宿主保存回读、原生 PNG、真机与其它拓扑未验收" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/715f_ldo_full_visual.md", "docs/verification/715c_draw/ADDENDUM-715F.md",
    ):
        assert "715F" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_opto_visual_failure_preserves_netlist_corrections_and_real_rejections():
    """护 716A 的真实拒因，禁止把盲读误认的 AN/无正电源写成网表事实。"""
    review = json.loads((REPO / "docs/verification/716a_draw/layout-review.json").read_text(encoding="utf-8"))
    assert review["saved_grammar_findings"] == []
    assert review["wired_pin_count"] == 12
    assert review["p44"]["P2"]["flags_by_net"] == {"GND_PRI": 1, "VCC_5V": 1, "GND_SEC": 1}
    assert review["p44"]["P3"]["largest_excess"] == 140.0
    assert review["p44"]["P4"]["origin_span"] == [225.0, 65.0]
    report = (REPO / "docs/verification/716a_draw/REPORT.md").read_text(encoding="utf-8")
    assert "整页视觉 fail，未验收，不端图" in report
    assert "R2.2=OPT_OUT" in report and "R2.1 接 VCC_5V" in report
    assert "不能作为拒因" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/716a_isolated_opto_visual.md",
    ):
        assert "716A" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_opto_native_art_pass_keeps_an_label_rule_and_source_boundary():
    """护 716B 的原生图元、AN 连续短网与离线通过边界，不把历史捕获当新实测。"""
    render = json.loads((REPO / "docs/verification/716b_draw/render.json").read_text(encoding="utf-8"))
    assert render["native_art_sha256"] == "e29317ae15c977f862e61784490134771364d312037394bf0f7ad4380ec03c95"
    assert render["primitive"] == "edf504493cf779d2"
    assert render["captured_pose"] == {"rotation": 0.0, "mirror": False}
    assert render["pin_count"] == 4 and render["saved_grammar_findings"] == []
    labels = json.loads((REPO / "docs/verification/716b_draw/label-review.json").read_text(encoding="utf-8"))
    assert labels["label_count"] == 0 and labels["continuous_segment_count"] == 1
    assert set(labels["AN_group"]) == {"R1.2", "U1.1"}
    assert labels["R2.2_group"] == ["C1.1", "R2.2", "R3.1", "U1.4"]
    followup = (REPO / "docs/verification/716b_draw/label-followup.txt").read_text(encoding="utf-8")
    assert "「AN 无文字」不应判 fail" in followup
    report = (REPO / "docs/verification/716b_draw/REPORT.md").read_text(encoding="utf-8")
    assert "A（方框）fail，B（同布局原生图元）离线三关通过" in report
    assert "不证明原生编辑器写入、当前宿主重开" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/716b_pc817_native_art.md",
    ):
        assert "716B" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_mcu_visual_failure_keeps_unmentioned_boot0_and_ground_boundaries():
    """护 717A 的未提及脚、R2 下拉与长绕线边界。"""
    audit = json.loads((REPO / "docs/verification/717a_draw/pin-audit.json").read_text(encoding="utf-8"))
    contract = json.loads((REPO / "docs/verification/717d_draw/nc-contract.json").read_text(encoding="utf-8"))
    assert audit["wired_pin_count"] == 28
    assert audit["nc_count"] == contract["unmentioned_count"] == 52  # legacy field, see ERRATUM-717D
    assert contract["explicit_nc_count"] == 0
    assert audit["implicit_supply"] == {"GND": ["U1.63"], "VCC_3V3": ["U1.64"]}
    review = json.loads((REPO / "docs/verification/717a_draw/layout-review.json").read_text(encoding="utf-8"))
    assert review["saved_grammar_findings"] == []
    assert review["p44"]["P2"]["flags_by_net"] == {"VCC_3V3": 11, "GND": 1}
    assert review["p44"]["P3"]["largest_excess"] == 350.0
    assert review["p44"]["P4"]["origin_span"] == [390.0, 130.0]
    report = (REPO / "docs/verification/717a_draw/REPORT.md").read_text(encoding="utf-8")
    assert "整页视觉 fail，未验收，不端图" in report
    assert "R2.1=BOOT0_N、R2.2=GND" in report
    assert "native-attr" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717a_mcu_visual.md",
    ):
        assert "717A" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_mcu_r2_ground_detail_separates_visual_clearance_from_short():
    """护 717B 的 0.5 单位贴线：无电气短接不等于局部可读。"""
    evidence = json.loads((REPO / "docs/verification/717b_draw/r2-clearance.json").read_text(encoding="utf-8"))
    assert evidence["R2_body_right_to_VCC_lead_gap"] == 0.5
    assert evidence["R2_2_to_C5_1_horizontal_gap"] == 5.0
    assert evidence["R2_1_group"] == ["R2.1", "U1.12"]
    assert "C5.2" in evidence["R2_2_group"] and "R2.2" in evidence["R2_2_group"]
    assert "R2.1" not in evidence["C5_1_group"] and "R2.2" not in evidence["C5_1_group"]
    assert evidence["zero_width_box_crossing"] is None and evidence["hard_violations"] == []
    report = (REPO / "docs/verification/717b_draw/REPORT.md").read_text(encoding="utf-8")
    assert "局部视觉 fail" in report and "没有据此断言电气短接" in report
    assert "本体到异网导线仅 0.5 单位" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717b_mcu_r2_ground_detail.md",
    ):
        assert "717B" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_mcu_clearance_fix_preserves_s22_and_visual_boundary():
    """护 717C 的局部修复、S-22 首段和整页未验收边界。"""
    evidence = json.loads((REPO / "docs/verification/717c_draw/clearance.json").read_text(encoding="utf-8"))
    assert evidence["minimum_R2_body_gap"] >= evidence["required_gap"] == 2.0
    assert evidence["S22_first_segment"] == [[125.0, 585.0], [125.0, 590.0]]
    contract = json.loads((REPO / "docs/verification/717d_draw/nc-contract.json").read_text(encoding="utf-8"))
    assert evidence["wired_pin_count"] == 28
    assert evidence["nc_count"] == contract["unmentioned_count"] == 52  # legacy field
    assert contract["explicit_nc_count"] == 0
    assert evidence["hard_violations"] == [] and evidence["saved_grammar_findings"] == []
    report = (REPO / "docs/verification/717c_draw/REPORT.md").read_text(encoding="utf-8")
    assert "局部缺口修复并通过独立视觉" in report
    assert "MCU 整页仍未验收" in report and "90 项关联 focused，不是全量" in report
    assert "(125,585)→(125,590)→(145,590)→(145,645)" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717c_mcu_visual_clearance.md",
    ):
        assert "717C" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_nc_contract_does_not_turn_unmentioned_pins_into_explicit_nc():
    """护 717D：未提及不是 NC，旧计数只能经勘误读取。"""
    evidence = json.loads((REPO / "docs/verification/717d_draw/nc-contract.json").read_text(encoding="utf-8"))
    assert evidence["wired_pin_count"] == 28
    assert evidence["explicit_nc_count"] == 0 and evidence["explicit_nc_pins"] == []
    assert evidence["unmentioned_count"] == 52 and len(evidence["unmentioned_pins"]) == 52
    assert evidence["unmentioned_with_explicit_nc"] == []
    assert not evidence["plan_has_explicit_nc_field"]
    assert not evidence["preview_accepts_explicit_nc"]
    assert not evidence["marker_authorized_for_current_mcu"]
    for batch in ("717a_draw", "717b_draw", "717c_draw"):
        erratum = (REPO / f"docs/verification/{batch}/ERRATUM-717D.md").read_text(encoding="utf-8")
        assert "未提及脚" in erratum and "CircuitSpec" in erratum
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717d_nc_contract_audit.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "717D" in text, relative
        assert "52 NC" not in text, relative


def test_boot0_label_ab_preserves_zero_candidate_and_joint_corridor_boundary():
    """护 717E：标签声明失败不得写成自动长网修复或全局无解。"""
    evidence = json.loads((REPO / "docs/verification/717e_draw/declaration-review.json").read_text(encoding="utf-8"))
    assert not evidence["candidate_found"] and not evidence["production_changed"]
    assert [row["mode"] for row in evidence["attempts"]] == ["default", "reserved-auto", "reserved-straight"]
    for row in evidence["attempts"]:
        assert not row["ok"] and row["candidates"] == 0
        assert any("C5.1" in detail and "7 variant(s)" in detail for detail in row["failures"])
    assert evidence["visual_review"] == "not run: no candidate"
    assert evidence["next_gap"] == "joint label/flag corridor selection, not another stub-mode retry"
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717e_boot0_label_ab.md",
    ):
        assert "717E" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_boot0_joint_corridor_preserves_s22_and_declaration_boundary():
    """护 717F 的同轴成对标签、联合通道与非自动策略边界。"""
    evidence = json.loads((REPO / "docs/verification/717f_draw/joint-review-v2.json").read_text(encoding="utf-8"))
    assert evidence["ok"] and evidence["candidates"] == 1
    assert len(evidence["BOOT0_labels"]) == 2
    assert [row["path"] for row in evidence["BOOT0_carriers"]] == [5.0, 5.0]
    axes = {row["member"]: (row["escape"], row["first_segment"]) for row in evidence["BOOT0_S22_first_segments"]}
    assert axes["R2.1"][0] == [0.0, 1.0]
    assert axes["R2.1"][1] == [[120.0, 625.0], [120.0, 630.0]]
    assert axes["U1.12"][0] == [-1.0, 0.0]
    assert axes["U1.12"][1] == [[415.0, 625.0], [410.0, 625.0]]
    assert evidence["C5_minimum_R2_body_gap"] >= 2.0
    assert evidence["wired_pin_count"] == 28 and evidence["unmentioned_count"] == 52
    assert evidence["explicit_nc_count"] == 0 and evidence["declaration_only_not_auto_policy"]
    assert evidence["saved_grammar_findings"] == [] and evidence["hard_violations"] == []
    report = (REPO / "docs/verification/717f_draw/REPORT.md").read_text(encoding="utf-8")
    assert "三项独立视觉均 pass" in report and "自动长网策略" in report
    assert "v1 盲读虽给 pass" in report and "未用于验收" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717f_boot0_flag_joint_corridor.md",
    ):
        assert "717F" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_auto_label_stop_preserves_pin_wall_and_current_red_state():
    """护 717G 停止态：pin-wall guard 不得被旧自动标签 pass 覆盖。"""
    evidence = json.loads((REPO / "docs/verification/717g_draw/current-state.json").read_text(encoding="utf-8"))
    assert evidence["stopped"]
    assert evidence["production_sha256"] == "9148dd9b603429c2ef0d545ab9e04a0999ab418192354124d7f1c92579ac4bfd"
    assert evidence["original_auto"]["BOOT0_label_count"] == 0
    assert evidence["original_auto"]["label_fallbacks"] == []
    assert len(evidence["original_auto"]["BOOT0_segments"]) == 1
    assert not evidence["explicit_label"]["ok"] and evidence["explicit_label"]["candidates"] == 0
    assert evidence["old_path_pin_wall_hits"]
    assert evidence["visual_review"] == "stopped; earlier auto candidate is not accepted"
    report = (REPO / "docs/verification/717g_draw/REPORT.md").read_text(encoding="utf-8")
    assert "停止/未验收" in report and "2 failed, 6 passed" in report
    assert "不得删除 guard" in report and "历史 SHA" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717g_auto_long_signal_labels.md",
    ):
        assert "717G" in (REPO / relative).read_text(encoding="utf-8"), relative


def _pinned_717k_drawcompiler_crlf_source():
    """717H-717K Windows checkouts were CRLF; the pinned 5210975 blob is LF."""
    import subprocess

    proc = subprocess.run(
        [
            "git",
            "show",
            "52109753d194c40fa2458586458b8ec4e862b656:src/boardwise/engines/drawcompiler.py",
        ],
        cwd=REPO,
        capture_output=True,
        check=True,
    )
    blob = proc.stdout
    assert blob and b"\r\n" not in blob
    return blob.replace(b"\n", b"\r\n")


def test_lateral_row_stop_rejects_far_anchor_and_keeps_current_baseline():
    """护 717H：70 外轴已撤回，停止证据不能写成修复交付。"""
    report = (REPO / "docs/verification/717h_draw/REPORT.md").read_text(encoding="utf-8")
    assert "停止/未交付，本批无生产改动" in report
    assert "9148DD9B603429C2EF0D545AB9E04A0999AB418192354124D7F1C92579AC4BFD" in report
    assert "2 failed, 23 passed" in report and "3 passed in 0.54s" in report
    # 717I was four pure insertions relative to the 717H receipt. Reverse
    # them in memory on the same frozen source checked by 717K below.
    lines = _pinned_717k_drawcompiler_crlf_source().splitlines(True)
    for start, count in ((26569, 15), (20810, 156), (3415, 6), (2148, 5)):
        del lines[start - 1:start - 1 + count]
    source = b''.join(lines)
    assert hashlib.sha256(source).hexdigest() == "9148dd9b603429c2ef0d545ab9e04a0999ab418192354124d7f1c92579ac4bfd"
    flipped = bytearray(source)
    flipped[len(flipped) // 2] ^= 1
    assert hashlib.sha256(bytes(flipped)).hexdigest() != "9148dd9b603429c2ef0d545ab9e04a0999ab418192354124d7f1c92579ac4bfd"
    test_text = (REPO / "tests/test_717h_legal_lateral_row.py").read_text(encoding="utf-8")
    assert "test_generic_lateral_never_wanders_past_flag_lead_limit" in test_text
    assert "test_generic_lateral_still_refuses_foreign_pin_wall_at_requested_anchor" in test_text
    assert "anchor_distance <= 4.0 * dc.FLAG_LEAD" not in test_text
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717h_legal_lateral_row.md",
    ):
        assert "717H" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_local_seat_retry_is_automatic_bounded_and_not_reference_replay():
    """护 717I 的自动换座、墙钟预算、pin-wall 与非模板化边界。"""
    evidence = json.loads((REPO / "docs/verification/717i_draw/auto-review.json").read_text(encoding="utf-8"))
    assert evidence["ok"] and evidence["candidates"] == 1
    assert evidence["origins"]["C5"] == [115.0, 565.0]
    assert evidence["origins"]["R2"] == [120.0, 605.0]
    assert evidence["origins"]["C4"] == [175.0, 570.0]
    assert evidence["C5_anchor_distance"] == 10.0 <= evidence["flag_lead_limit"]
    assert evidence["C5_minimum_R2_body_gap"] >= 2.0
    assert evidence["C5_pin_wall_crossings"] == []
    assert len(evidence["BOOT0_labels"]) == 2 and evidence["NRST_segment_count"] == 1
    assert evidence["wired_pin_count"] == 28 and evidence["unmentioned_count"] == 52
    assert evidence["plan_source_presentation_sha256"] == evidence["presentation_sha256"]
    source = _pinned_717k_drawcompiler_crlf_source()
    assert hashlib.sha256(source).hexdigest() == "047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe"
    flipped = bytearray(source)
    flipped[len(flipped) // 2] ^= 1
    assert hashlib.sha256(bytes(flipped)).hexdigest() != "047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe"
    test_text = (REPO / "tests/test_717i_local_seat_retry.py").read_text(encoding="utf-8")
    assert "test_generic_seat_retry_checks_wall_clock_before_every_build" in test_text
    report = (REPO / "docs/verification/717i_draw/REPORT.md").read_text(encoding="utf-8")
    assert "独立视觉均 pass" in report and "36 passed" in report
    assert "参考电路只作反例与测量尺，不作布局模板" in report
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717i_local_seat_retry.md",
    ):
        assert "717I" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_mechanism_study_combines_first_fit_text_metrics_and_unseen_experiment():
    """护 717J：学机制而非图片模板，717K 必须是未见拓扑的可证伪试验。"""
    mapping = (REPO / "docs/verification/717j_draw/MECHANISM-MAP.md").read_text(encoding="utf-8")
    assert "首次适配" in mapping and "成功登记" in mapping
    assert "实际文字包络" in mapping and "不能宣称竞品有全局联合求解" in mapping
    assert "唯一接入方式" in mapping and "_Placement" in mapping
    experiment = (REPO / "docs/verification/717j_draw/NEXT-EXPERIMENT.md").read_text(encoding="utf-8")
    assert "非 MCU、非参考样板" in experiment
    assert "R1、R2、C1、C2" in experiment and "三成员 signal 网" in experiment
    assert "预注册读数与判伪" in experiment and "P44" in experiment
    assert "图片相似度" in experiment and "停止线" in experiment
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717j_mechanism_study.md",
    ):
        assert "717J" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_717k_k1_frozen_inputs_pin_audit_and_mutation_boundaries():
    """护 717K-K1：五臂、11 脚、负控与未做边界都必须可重算。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k1-review.json").read_text(encoding="utf-8"))
    assert review["schema"] == "boardwise.717k-k1-review/1"
    assert set(review["arms"]) == {"t0", "t1", "t2a", "t2b", "t3"}
    required = {"placed-body", "pin-channel", "flag-glyph", "flag-name", "label", "layout-text"}
    for arm, row in review["arms"].items():
        assert row["compileOk"] is True and row["candidateCount"] >= 1, arm
        for candidate in row["candidates"]:
            assert candidate["source"]["matchesParsedInputFiles"] is True
            assert candidate["saved"] == {"hard": [], "grammar": []}
            assert candidate["independent"]["hard"] == []
            assert candidate["independent"]["grammar"] == []
            audit = candidate["pinAudit"]
            assert audit["ok"] is True
            assert audit["declaredPinCount"] == audit["derivedPinCount"] == 11
            assert audit["missing"] == audit["extra"] == audit["unwired"] == []
            ledger = candidate["collisionLedger"]
            assert ledger["collisionPairs"] == []
            assert ledger["coverage"]["objectCount"] > 0
            assert required <= set(ledger["coverage"]["requiredKinds"])
            assert all(ledger["coverage"]["byKind"][kind] > 0 for kind in required)
    manifest = json.loads((REPO / "tests/fixtures/rc_replay/inputs/manifest.json").read_text(encoding="utf-8"))
    for row in manifest["files"]:
        raw = (REPO / "tests/fixtures/rc_replay/inputs" / row["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == row["fileSha256"]
    assert review["recordedBaselineHead"] == "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
    compiler = _pinned_717k_drawcompiler_crlf_source()
    assert hashlib.sha256(compiler).hexdigest() == review["baseline"]["drawcompilerSha256"]
    assert review["baseline"]["drawcompilerSha256"] == "047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe"
    flipped = bytearray(compiler)
    flipped[len(flipped) // 2] ^= 1
    assert hashlib.sha256(bytes(flipped)).hexdigest() != review["baseline"]["drawcompilerSha256"]
    assert "9 passed" in (REPO / "docs/verification/717k_draw/k1-main-focused.log").read_text(encoding="utf-8")
    for name in ("k1-m1-group-mutation.log", "k1-m2-collision-mutation.log"):
        assert "1 failed, 8 passed" in (REPO / "docs/verification/717k_draw" / name).read_text(encoding="utf-8")
    for name in ("k1-m1-restored.log", "k1-m2-restored.log"):
        assert "1 passed" in (REPO / "docs/verification/717k_draw" / name).read_text(encoding="utf-8")
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "717K" in text, relative


def test_717k_k2_pre_group_local_first_and_geometry_digest_boundaries():
    """护 717K-K2：pre-group 真相、local_first 因果与对象/hash 口径。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k2-review.json").read_text(encoding="utf-8"))
    assert review["schema"] == "boardwise.717k-k2-review/1"
    t0 = review["arms"]["t0"]
    t1 = review["arms"]["t1"]
    assert t0["inputStubLaneReserve"] is False
    assert t1["inputStubLaneReserve"] is True
    for candidate in t1["candidates"]:
        assert candidate["build"]["binding"] == "plan-object-identity"
        build = next(row for row in t1["builds"] if row["buildId"] == candidate["build"]["buildId"])
        assert build["preGroupReservedLabels"] == ["HOST_OUT"]
        host = candidate["hostOut"]
        assert host["localFirstObserved"] == ["HOST_OUT"]
        assert host["reservation"]["inLeadInvocation"] is False
        assert host["reservation"]["success"] is True
        assert host["layoutSegmentCount"] == 0
        for key in (
            "reservationMatchesFinalAnchorAndDirection", "reservationSuccess",
            "deliveryPreferredStartsAtAnchor", "deliveryPreferredCellsSubsetOfReservationCells",
            "deliveryCellsUnownedByOtherNets", "noForeignPlanSegmentOnReservation",
        ):
            assert host["checks"][key] is True, key
    for candidate in t0["candidates"]:
        host = candidate["hostOut"]
        assert host["localFirstObserved"] == []
        assert host["reservation"]["inLeadInvocation"] is True
        assert host["order"]["labelReservationPrecedesFlagOrHostBranch"] is True
    isolation = review["localFirstIsolation"]
    assert isolation["isolateLocalFirst"] is True
    for candidate in isolation["candidates"]:
        host = candidate["hostOut"]
        assert host["preGroupDisabledForIsolation"] is True
        assert host["reservation"]["inLeadInvocation"] is True
        assert host["localFirstObserved"] == ["HOST_OUT"]
    for left, right in zip(t0["candidates"], t1["candidates"]):
        assert left["geometrySha256"] != right["geometrySha256"]
    compare = (REPO / "docs/verification/717k_draw/k2-geometry-compare.log").read_text(encoding="utf-8")
    assert "parts True" in compare and "segments True" in compare
    assert "labels True" in compare and "junctions True" in compare
    assert "source.presentationSha256" in compare and "diff_count 3" in compare
    erratum = (REPO / "docs/verification/717k_draw/ERRATUM-K2.md").read_text(encoding="utf-8")
    assert "对象相同、hash 不同" in erratum and "不能据此断言布局不同" in erratum
    assert "15 passed" in (REPO / "docs/verification/717k_draw/k2-main-focused.log").read_text(encoding="utf-8")
    assert "5 failed, 10 passed" in (REPO / "docs/verification/717k_draw/k2-m1-switch-mutation.log").read_text(encoding="utf-8")
    assert "4 failed, 11 passed" in (REPO / "docs/verification/717k_draw/k2-m2-local-first-mutation.log").read_text(encoding="utf-8")
    assert "5 passed" in (REPO / "docs/verification/717k_draw/k2-m1-restored.log").read_text(encoding="utf-8")
    assert "4 passed" in (REPO / "docs/verification/717k_draw/k2-m2-restored.log").read_text(encoding="utf-8")
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        assert "717K" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_717k_k3_glyph_envelope_two_rulers_and_mutation_boundaries():
    """护 717K-K3：18 个盒、双尺、11 脚与两类字宽变异。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k3-review.json").read_text(encoding="utf-8"))
    assert review["schema"] == "boardwise.717k-k3-review/1"
    equivalence = review["declarationEquivalence"]
    assert equivalence["codePointCounts"] == {"t2a": 6, "t2b": 6}
    assert equivalence["outMembersExactCharacterMatch"] is True
    assert equivalence["circuitDeclarationsEqualIgnoringOutName"] is True
    assert equivalence["presentationDeclarationsEqualIgnoringOutName"] is True
    expected = {"t2a": (21.0, 9.52159162303665), "t2b": (48.0, 47.17905759162304)}
    label_count = 0
    for arm, width_and_reference in expected.items():
        width, reference = width_and_reference
        ruler = review["rulers"][arm]
        assert ruler["textWidthNow"] == width
        assert ruler["renderWidthNow"] == reference
        for candidate in review["arms"][arm]["candidates"]:
            assert candidate["saved"] == {"hard": [], "grammar": []}
            assert candidate["independent"]["hard"] == []
            assert candidate["independent"]["grammar"] == []
            assert candidate["pinAudit"]["ok"] is True
            assert candidate["pinAudit"]["declaredPinCount"] == 11
            assert candidate["collisionLedger"]["collisionPairs"] == []
            assert candidate["outLabelCount"] == 3
            for label in candidate["outLabels"]:
                label_count += 1
                assert label["width"] == width
                assert label["widthMatchesLiveTextWidth"] is True
                assert label["boxMatchesLiveFontTextBox"] is True
                assert label["renderWidthNow"] == reference
                assert label["boxCoversRenderWidth"] is True
                assert label["boxMarginOverRenderWidth"] == width - reference
    assert label_count == 18
    compiler = _pinned_717k_drawcompiler_crlf_source()
    assert hashlib.sha256(compiler).hexdigest() == review["baseline"]["drawcompilerSha256"]
    assert review["baseline"]["drawcompilerSha256"] == "047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe"
    flipped = bytearray(compiler)
    flipped[len(flipped) // 2] ^= 1
    assert hashlib.sha256(bytes(flipped)).hexdigest() != review["baseline"]["drawcompilerSha256"]
    assert "21 passed" in (REPO / "docs/verification/717k_draw/k3-main-focused.log").read_text(encoding="utf-8")
    assert "6 failed, 15 passed" in (REPO / "docs/verification/717k_draw/k3-m1-char-count-mutation.log").read_text(encoding="utf-8")
    assert "7 failed, 14 passed" in (REPO / "docs/verification/717k_draw/k3-m2-fixed-box-mutation.log").read_text(encoding="utf-8")
    assert "6 passed" in (REPO / "docs/verification/717k_draw/k3-m1-restored.log").read_text(encoding="utf-8")
    assert "7 passed" in (REPO / "docs/verification/717k_draw/k3-m2-restored.log").read_text(encoding="utf-8")
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        assert "717K" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_717k_k4_visible_carriers_reservations_and_mutation_boundaries():
    """护 717K-K4：逐组件可见、同构建预约与两类生产变异。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k4-review.json").read_text(encoding="utf-8"))
    assert review["schema"] == "boardwise.717k-k4-review/1"
    expected_pins = ["C1.1", "R1.2", "R2.1"]
    for candidate in review["arms"]["t0"]["candidates"]:
        assert len(candidate["outComponents"]) == 1
        assert candidate["outComponents"][0]["pins"] == expected_pins
        assert candidate["outLabels"] == []
    reservation_count = 0
    for candidate in review["arms"]["t3"]["candidates"]:
        assert len(candidate["outComponents"]) == 3
        assert candidate["outLabelSummary"]["native"] == 3
        assert candidate["outLabelSummary"]["nativeHidden"] == 0
        assert sorted(pin for row in candidate["outComponents"] for pin in row["pins"]) == expected_pins
        for component in candidate["outComponents"]:
            assert len(component["visibleLabelIndices"]) == 1
            assert component["hiddenLabelIndices"] == []
        reservation_count += len(candidate["outReservations"])
        for label in candidate["outLabels"]:
            assert label["reservationMatches"]
            for match in label["reservationMatches"]:
                assert match["far"] == label["anchor"]
                assert match["cellCount"] > 0
                assert match["trialCellBoundsEqualsFinalBbox"] is False
    assert reservation_count == 9
    m3 = review["negativeControls"]["M3"]
    assert m3["allPositiveAssertionsRejected"] is True
    for candidate in m3["candidates"]:
        assert candidate["outLabelSummary"]["native"] == 1
        assert candidate["outLabelSummary"]["nativeHidden"] == 2
        assert [len(row["visibleLabelIndices"]) for row in candidate["outComponents"]] == [1, 0, 0]
    m4 = review["negativeControls"]["M4"]
    assert m4["allPositiveAssertionsRejected"] is True
    for candidate in m4["candidates"]:
        assert candidate["outReservationCellCounts"]
        assert set(candidate["outReservationCellCounts"]) == {0}
    assert "28 passed" in (REPO / "docs/verification/717k_draw/k4-main-focused.log").read_text(encoding="utf-8")
    for name in ("k4-m3-separate-runs-mutation.log", "k4-m4-empty-reservation-mutation.log"):
        assert "7 failed, 21 passed" in (REPO / "docs/verification/717k_draw" / name).read_text(encoding="utf-8")
    for name in ("k4-m3-restored.log", "k4-m4-restored.log"):
        assert "7 passed" in (REPO / "docs/verification/717k_draw" / name).read_text(encoding="utf-8")
    test_source = (REPO / "tests/test_717k_rc_mechanism_experiment.py").read_text(encoding="utf-8")
    assert test_source.count("_review_without_test_version") >= 3
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        assert "717K" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_rc_previews_match_independent_offline_render_archive():
    # A regenerated manifest alone also accepts a blank PNG of the right size.
    # Freeze the original seven Qt rasters independently of the replay writer.
    root = REPO / 'tests/fixtures/rc_replay/renders'
    files = sorted(root.rglob('*.png'), key=lambda p: p.relative_to(root).as_posix())
    assert len(files) == 7
    digests = b''.join(hashlib.sha256(p.read_bytes()).digest() for p in files)
    assert hashlib.sha256(digests).hexdigest() == '29dfa2d15753179b9e5f3c572837c825e879ac71159d4cc82087af85afe1876a'


def test_717k_k5_p44_complete_but_visual_and_topology_claims_are_not_overstated():
    """护 717K-K5：P44 完整与视觉判废、拓扑勘误必须同时存在。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k5-review.json").read_text(encoding="utf-8"))
    assert set(review["arms"]) == {"t0", "t1", "t2a", "t2b", "t3"}
    candidate_count = 0
    for arm, row in review["arms"].items():
        assert row["fallbackAudit"]["status"] == "not-triggered"
        assert row["fallbackAudit"]["tryLocalSeatRetryCallCount"] == 0
        assert row["labelFallbackAudit"]["status"] == "not-triggered"
        for index, candidate in enumerate(row["candidates"]):
            candidate_count += 1
            assert all(candidate[key] for key in ("P1", "P2", "P3", "P4"))
            assert len(candidate["P1"]["hostDistances"]) == 4
            assert candidate["P3"]["globalMaxExcessSegment"]["excess"] == 0.0
            expected_gnd_same_shape = index != 0
            assert candidate["P2"]["byNet"]["GND"]["sameShape"] is expected_gnd_same_shape
            assert candidate["P2"]["byNet"]["VIN"]["sameShape"] is True
    assert candidate_count == 13
    controls = review["negativeControls"]
    assert controls["P3ExtraBend"]["mutatedExcess"] == 40.0
    assert controls["P4Translation"]["spanUnchanged"] is True
    assert controls["P4ArtificialOrigin"]["spanChanged"] is True
    assert controls["P2SameShapeFlag"]["allCasesIdentified"] is True
    assert "33 passed" in (REPO / "docs/verification/717k_draw/k5-main-focused.log").read_text(encoding="utf-8")
    blind = (REPO / "docs/verification/717k_draw/blind-visual.md").read_text(encoding="utf-8")
    assert "全部 FAIL" in blind and "五臂不通过" in blind
    assert "HOST_OUT 标签悬空" in blind and "GND 旗形不同向" in blind
    assert "R1.2 与 R2.1 在引脚尖端立刻横向拐走" in blind
    erratum = (REPO / "docs/verification/717k_draw/ERRATUM-K5-TOPOLOGY.md").read_text(encoding="utf-8")
    assert "R1 是 VIN→OUT 的串联件" in erratum
    assert "C2 是 VIN→GND 的输入旁路" in erratum
    assert "R2 与 C1 是 OUT→GND 的并联" in erratum
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "717K" in text, relative


def test_717k_k6_host_out_recon_distinguishes_preview_gap_from_delivery_refusal():
    """护 717K-K6A：交付 stub 已存在，预览缺口与 T3 拒绝不得混写。"""
    report = (REPO / "docs/verification/717k_draw/K6-HOST-OUT-RECON.md").read_text(encoding="utf-8")
    assert "三种最小改法" in report and "预测读数" in report
    assert "delivery_wires" in report and "delivery_wires=()" in report
    assert "不改 LayoutPlan" in report
    t0 = (REPO / "docs/verification/717k_draw/k6-t0-module-plan.log").read_text(encoding="utf-8")
    assert "HOST_OUT_WIRE" in t0 and "(355.0, 715.0), (365.0, 715.0)" in t0
    assert "10-unit stub" in t0
    t3 = (REPO / "docs/verification/717k_draw/k6-t3-module-plan.log").read_text(encoding="utf-8")
    assert "DrawPlanError" in t3 and "not on the" in t3
    assert "wire[7]" in t3 and "wire[9]" in t3
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        assert "K6" in (REPO / relative).read_text(encoding="utf-8"), relative


def test_717k_k6_delivery_preview_passes_only_host_out_visual_item():
    """护 717K-K6B：交付预览只关闭 HOST_OUT，不能外推整页通过。"""
    review = json.loads((REPO / "tests/fixtures/rc_replay/k6-review.json").read_text(encoding="utf-8"))
    for arm in ("t0", "t1"):
        row = review["arms"][arm]
        assert row["suppliedDeliveryWireCount"] == 10
        assert row["projectedDeliveryWireCount"] == 1
        assert row["duplicateDeliveryWireCount"] == 9
        assert row["hostOutWire"]["points"] == [[355.0, 715.0], [365.0, 715.0]]
        assert row["hostOutRows"][0]["box"][0] == 360.0
        assert row["defaultSvg"]["matchesK5SavedSvg"] is True
        assert row["layoutPlanUnchanged"] is True
        facts = row["deliverySvg"]["facts"]
        assert facts["deliveryPolylines"] == [
            {"net": "HOST_OUT", "points": "1420.000,440.000 1460.000,440.000"}
        ]
        assert len(facts["hostOutTexts"]) == 1
    assert review["t3"]["status"] == "rejected"
    assert "not on the y 625..630 run of wire[7]" in review["t3"]["message"]
    assert "126 passed" in (REPO / "docs/verification/717k_draw/k6-main-focused.log").read_text(encoding="utf-8")
    assert "6 failed, 120 passed" in (REPO / "docs/verification/717k_draw/k6-m1-drop-wire-mutation.log").read_text(encoding="utf-8")
    assert "4 failed, 119 passed, 3 errors" in (REPO / "docs/verification/717k_draw/k6-m2-ignore-row-mutation.log").read_text(encoding="utf-8")
    assert "6 passed" in (REPO / "docs/verification/717k_draw/k6-m1-restored.log").read_text(encoding="utf-8")
    assert "7 passed" in (REPO / "docs/verification/717k_draw/k6-m2-restored.log").read_text(encoding="utf-8")
    blind = (REPO / "docs/verification/717k_draw/k6-blind-visual.md").read_text(encoding="utf-8")
    assert "T0 PASS；T1 PASS" in blind
    assert "绿色短横线" in blind and "不是整页验收" in blind
    for relative in (
        "docs/archive/roadmap-history-2026-10-12.md", "tasks/TASKMAP.md", "docs/archive/handoff-history-2026-12.md",
        "docs/draw-agent-assets.md", "docs/archive/draw-manual-and-index-history-2026-12.md",
        "tasks/717k_rc_mechanism_plan.md",
    ):
        text = (REPO / relative).read_text(encoding="utf-8")
        assert "K6B" in text and "未验收" in text, relative


def test_handoff_and_roadmap_keep_slim_routing_and_archive_links():
    """护 2026-12-22 瘦身后的结构合同：路由/稳定层不再堆流水，归档可达且 4B 归位。"""
    handoff_raw = (REPO / "docs" / "handoff.md").read_text(encoding="utf-8")
    roadmap_raw = (REPO / "docs" / "roadmap.md").read_text(encoding="utf-8")
    h_archive_rel = "docs/archive/handoff-history-2026-12.md"
    r_archive_rel = "docs/archive/roadmap-history-2026-10-12.md"
    for rel in (h_archive_rel, r_archive_rel):
        arch = (REPO / rel).read_text(encoding="utf-8")
        assert "## 归档元数据" in arch and "敏感信息审查" in arch, rel
    assert "archive/handoff-history-2026-12.md" in handoff_raw, "handoff 丢了历史归档链接"
    assert r_archive_rel in roadmap_raw, "roadmap 丢了历史归档路径"

    # 顶层 1–10 编号顺序固定，外部对 §7/§8/§10 的引用不漂移。
    top_nums = [int(m.group(1)) for m in re.finditer(r"^## (\d+)\.", roadmap_raw, re.MULTILINE)]
    assert top_nums == list(range(1, 11)), f"roadmap 顶层编号顺序漂移：{top_nums}"

    # 4B 内部审图门在 §4 内部（4A 之后、## 5 之前）。
    p4 = roadmap_raw.index("\n## 4.")
    p4a = roadmap_raw.index("\n### 4A.")
    p4b = roadmap_raw.index("\n### 4B.")
    p5 = roadmap_raw.index("\n## 5.")
    assert p4 < p4a < p4b < p5

    # 宽松防膨胀上限：路由/稳定层不得重新长成逐批流水账。
    assert len(handoff_raw.splitlines()) <= 160, "handoff 重新膨胀，请移入派单或归档"
    assert len(roadmap_raw.splitlines()) <= 320, "roadmap 稳定层重新膨胀，请移入归档"


def test_draw_eprj3_cli_surface_matches_docs_and_module_entry_points(capsys):
    """护 docs/draw.md 与 docs/draw-agent-assets.md 的「draw eprj3 已接 CLI」当前声明。

    护的话：boardwise draw 末尾追加 eprj3 子命令组，组内恰好 audit-page / sync-flags /
    grid-audit / snap-grid 四个子命令，分别薄壳转调 eprj3gen 的 audit_esch2_page /
    sync_flag_name_attr / audit_grid5 / snap_to_grid5，且两份文档如实列出子命令名与模块入口名。
    失效时的样子：命令被改名/漏接/改序、模块公开函数被删改，或文档仍写「未接 CLI」却宣称已接。
    """
    import argparse as _argparse

    from boardwise import cli as _cli
    from boardwise.engines import eprj3gen as _gen

    with pytest.raises(SystemExit) as exc_draw:
        _cli.main(["draw", "--help"])
    assert exc_draw.value.code == 0
    assert "eprj3" in capsys.readouterr().out

    with pytest.raises(SystemExit) as exc_eprj3:
        _cli.main(["draw", "eprj3", "--help"])
    assert exc_eprj3.value.code == 0
    group_help = capsys.readouterr().out

    parser = _cli.build_parser()
    top_action = next(
        a for a in parser._actions
        if isinstance(a, _argparse._SubParsersAction)
    )
    draw_action = next(
        a for a in top_action.choices["draw"]._actions
        if isinstance(a, _argparse._SubParsersAction)
    )
    assert list(draw_action.choices)[-1] == "eprj3"
    eprj3_action = next(
        a for a in draw_action.choices["eprj3"]._actions
        if isinstance(a, _argparse._SubParsersAction)
    )
    expected_pairs = [
        ("audit-page", "audit_esch2_page"),
        ("sync-flags", "sync_flag_name_attr"),
        ("grid-audit", "audit_grid5"),
        ("snap-grid", "snap_to_grid5"),
    ]
    assert list(eprj3_action.choices) == [sub for sub, _fn in expected_pairs]

    draw_doc = (REPO / "docs" / "draw.md").read_text(encoding="utf-8")
    assets_doc = (REPO / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    d1_row = next(line for line in assets_doc.splitlines() if "eprj3gen.py" in line)
    assert "`cli.py`/`commands/draw.py` 未接 CLI" not in d1_row
    assert "boardwise draw eprj3" in draw_doc
    assert "boardwise draw eprj3" in d1_row and "draw eprj3" in assets_doc
    for sub, fn_name in expected_pairs:
        assert sub in group_help, f"draw eprj3 --help missing {sub}"
        assert callable(getattr(_gen, fn_name, None)), f"eprj3gen.{fn_name} missing"
        assert f"draw eprj3 {sub}" in draw_doc, f"docs/draw.md missing draw eprj3 {sub}"
        assert fn_name in draw_doc, f"docs/draw.md missing module entry {fn_name}"
        assert sub in d1_row, f"asset table D1 row missing subcommand {sub}"
        assert fn_name in d1_row, f"asset table D1 row missing module entry {fn_name}"


def test_draw_development_process_doctrine_is_present_and_routed():
    """护绘制线长期流程总纲在场、关键纪律齐全，并被 AGENTS.md 与派单入口引用。"""
    doctrine_path = REPO / "docs" / "draw-development-process.md"
    assert doctrine_path.is_file(), "docs/draw-development-process.md is missing"
    doctrine = doctrine_path.read_text(encoding="utf-8")
    for token in (
        "C1 最初底稿初稿",
        "C2 修图",
        "C3 审查后的修改",
        "agent-adjusted",
        "reference-replay",
        "关闭并从磁盘重新加载",
        "design-intent.json",
        "submission.json",
        "acceptance.json",
        "needs_more_evidence",
        "回收站",
        "六节",
        "closeout",
        "bridge-real",
        "--approve-main-commit",
        "Phase 0",
        "Phase 1",
        "Phase 2",
        "Phase 3",
        "不叠日期补丁段",
    ):
        assert token in doctrine, f"draw-development-process.md lost {token!r}"
    agents_txt = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/draw-development-process.md" in agents_txt
    draw_line_txt = (REPO / "tasks" / "draw-line.md").read_text(encoding="utf-8")
    assert "draw-development-process.md" in draw_line_txt

