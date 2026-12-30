"""Drift guard (045 §7, upgraded by 595): the dsh plugin wraps CLI commands **by
name and by flag**.

Every module under `dsh-plugin/src/` builds a boardwise CLI argv — `index.ts` for
most tools, `review-finalize.ts` for `review finalize`. Renaming or removing such
a command breaks the plugin on every dsh machine, silently from pytest's point of
view — unless this guard is watching. The reverse direction (a new CLI command not
yet wrapped) is a release-checklist judgment, not a failure: see
`tasks/045-dsh-plugin.md` §7.

hole568-C-01: this guard used to compare *sets of first tokens* — `const argv = […]`
contributed only its head token, and the CLI side was every `add_parser("name")`
string anywhere under `src/boardwise`. So `v4-facts → v4facts` and
`--out-circuit → --write-circuit` both stayed green. 595 replaces both sides with
the production tree: `boardwise.cli.build_parser()` is walked into
`(path) -> option strings`, and each plugin argv contributes its **complete**
leading command path plus every flag it can spell (array literals, `argv.push(…)`
literals and constants, and `{ flag: '--…' }` literals feeding `argv.push(item.flag)`).
A missing path and a flag the path does not define are separate, named failures.

`review finalize` also gets its own pin: the top-level `review` group surviving in
cli.py says nothing about the subcommand, which is not a subparser at all — the
`review` command takes a positional `file` and dispatches on it. The plugin's
`['review', 'finalize', …]` argv **and** the CLI dispatch to `_cmd_review_finalize`
are both asserted by name (537D3a), and `DISPATCHED` is only honoured while
that dispatch evidence is present.
"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src"
CLI = SRC / "boardwise" / "cli.py"
PLUGIN_SRC = REPO / "dsh-plugin" / "src"
REVIEW_FINALIZE_MODULE = PLUGIN_SRC / "review-finalize.ts"
PLUGIN_PKG = REPO / "dsh-plugin" / "package.json"
PLUGIN_README = REPO / "dsh-plugin" / "README.md"
ROOT_PLUGIN_PKG = REPO / "package.json"

# Since 0.6.7, session-store supplies the runtime values. Historical matrix
# entries stay documented but do not broaden the current runtime contract.
DSH_PEER_RANGE = ">=0.2.3-alpha.4 <0.3.0-0 || >=0.3.0-alpha.1 <0.4.0-0 || >=0.4.0-alpha.1 <0.4.1-0"
VERIFIED_DSH = ("0.1.7-rc.2", "0.2.0-rc.1", "0.3.0-rc.1", "0.4.0-rc.2")

# The fourteen command paths the plugin wrapped when 595 landed, plus 652's
# two netlist-query doors, 562E's multi-hop `pcb path`, and the five official
# LCEDA review entry points (`lceda preflight`, `lceda drc pcb`,
# `lceda netlist schematic`, `lceda render schematic`,
# `review-official-evidence`) — twenty-two total.
# Pinned as a *subset*: losing or renaming one (or a parse that stops seeing
# argv arrays) is red.
EXPECTED_PATHS = frozenset({
    ("arch",),
    ("bridge", "call"),
    ("checkup",),
    ("doctor",),
    ("draw", "compile"),
    ("draw", "explain"),
    ("draw", "lint"),
    ("draw", "plan"),
    ("draw", "v4-facts"),
    ("lceda", "drc", "pcb"),
    ("lceda", "netlist", "schematic"),
    ("lceda", "preflight"),
    ("lceda", "render", "schematic"),
    ("parts", "hunt"),
    ("pcb", "connection"),
    ("pcb", "path"),
    ("review-net",),
    ("review", "finalize"),
    ("review-evidence",),
    ("review-official-evidence",),
    ("review-read",),
    ("triage-batch",),
})

# `review finalize` is spelled as a positional value of `review`, not as a
# subparser (537D3a). The tree walk therefore has no node for it; this maps the
# plugin's path onto the node whose option strings the CLI parses it with. The
# mapping is only honoured while the dispatch itself is still in cli.py, so it
# cannot outlive the subcommand it borrows options from.
DISPATCHED = {("review", "finalize"): ("review",)}

# `['review', 'finalize'` with any spacing / quote style.
REVIEW_FINALIZE_ARGV = re.compile(r"\[\s*(['\"])review\1\s*,\s*(['\"])finalize\2")
# The CLI dispatch, either spelling: `getattr(args, "file", None) == "finalize"`
# (today's code) or `args.file == "finalize"`.
REVIEW_FINALIZE_DISPATCH = re.compile(
    r'(?:getattr\(\s*args\s*,\s*(["\'])file\1\s*(?:,\s*None\s*)?\)|args\.file)'
    r'\s*==\s*(["\'])finalize\2'
)
REVIEW_FINALIZE_HANDLER = "_cmd_review_finalize("


@dataclass(frozen=True)
class Invocation:
    """One `const argv = […]` a plugin module hands to the CLI."""

    module: str
    tool: str
    path: tuple[str, ...]
    flags: frozenset[str]


def cli_command_tree() -> dict[tuple[str, ...], frozenset[str]]:
    """Every argparse command path, mapped to the option strings it accepts.

    The tree comes from the parser the CLI actually builds at dispatch time, so
    a registration that moved into a line-owned command module is still found,
    and a nested command path keeps its parent (`draw lint` is not `lint`). Only
    the path's *own* options are recorded: `--version` on the root is not
    accepted after a subcommand, so folding it in would hide a real mismatch.
    """
    from boardwise.cli import build_parser

    tree: dict[tuple[str, ...], frozenset[str]] = {}

    def walk(parser: argparse.ArgumentParser, path: tuple[str, ...]) -> None:
        if path:
            tree[path] = frozenset(
                option for action in parser._actions for option in action.option_strings
            )
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, sub in action.choices.items():
                    walk(sub, path + (name,))

    walk(build_parser(), ())
    return tree


_LITERAL = re.compile(r"""^(['"])(.*)\1$""", re.S)
_CONST_FLAG = re.compile(
    r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*=\s*['\"](--?[\w-]+)['\"]", re.M
)
_TOOL_NAME = re.compile(r"^\s*name:\s*['\"]boardwise_(\w+)['\"]", re.M)
_FLAG_LITERAL = re.compile(r"\{\s*flag:\s*['\"](--?[\w-]+)['\"]")
_HELPER_DEF = re.compile(r"^(?:export\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", re.M)
_ARGV_ARRAY = re.compile(r"const\s+argv[^=\n]*=\s*\[")
_PUSH = re.compile(r"argv\.push\s*\(")
_DYNAMIC_FLAG = re.compile(r"[\w$]+\.flag$")


_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};+-*%<>~^")
_REGEX_KEYWORDS = ("return", "typeof", "case", "in", "of", "new", "delete", "void", "throw")


def _sanitize_source(text: str) -> str:
    """Blank comments and regex-literal bodies, keeping the code's shape.

    Brace and argument-list matching run over this text. Prose comments carry
    apostrophes ("the CLI's") that would otherwise open an unterminated string,
    regex literals carry quotes (`/No module named ['"]?boardwise/`), and a
    commented-out `argv.push(…)` must not count as a flag. Newlines are kept so
    the line-anchored `^function` / `name:` scanners still land.
    """
    out: list[str] = []
    quote: str | None = None
    last = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "'\"`":
            quote = ch
            out.append(ch)
            i += 1
            continue
        if text.startswith("//", i):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = len(text) if end < 0 else end + 2
            out.append("\n" * text.count("\n", i, end))
            i = end
            continue
        tail = "".join(out[-12:]).rstrip()
        starts_regex = last in _REGEX_PRECEDERS or not tail or tail.endswith(_REGEX_KEYWORDS)
        if ch == "/" and starts_regex:
            j = i + 1
            in_class = False
            while j < len(text):
                inner = text[j]
                if inner == "\\":
                    j += 2
                    continue
                if inner == "[":
                    in_class = True
                elif inner == "]":
                    in_class = False
                elif inner == "/" and not in_class:
                    break
                j += 1
            out.append(" " * (j - i + 1))
            i = j + 1
            while i < len(text) and text[i].isalpha():
                out.append(" ")
                i += 1
            last = "x"
            continue
        out.append(ch)
        if not ch.isspace():
            last = ch
        i += 1
    return "".join(out)


def _close_index(text: str, start: int, opener: str, closer: str) -> int:
    """Index of the `closer` matching the `opener` at `start`, quotes respected."""
    depth = 0
    quote: str | None = None
    i = start
    while i < len(text):
        ch = text[i]
        if quote is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"unbalanced {opener}{closer} starting at offset {start}")


def _balanced(text: str, start: int, opener: str, closer: str) -> str:
    """Inner text of the bracketed span opening at `start`."""
    return text[start + 1: _close_index(text, start, opener, closer)]


def _split_top_level(text: str) -> list[str]:
    """Split an argument list on commas that are not inside quotes or brackets."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
            buf.append(ch)
        elif ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return [part for part in parts if part]


def _literal(token: str) -> str | None:
    """The string a single-quoted/double-quoted literal token holds, else None."""
    match = _LITERAL.match(token)
    return match.group(2) if match else None


def _helper_bodies(text: str) -> dict[str, str]:
    """Module-scope `function name(…) { … }` bodies, so argv helpers are seen."""
    bodies: dict[str, str] = {}
    for match in _HELPER_DEF.finditer(text):
        # Skip a destructured parameter object: the body brace comes after the
        # parameter list closes, not after the signature's first `{`.
        params_close = _close_index(text, match.end() - 1, "(", ")")
        brace = text.find("{", params_close + 1)
        if brace < 0:
            continue
        bodies[match.group(1)] = _balanced(text, brace, "{", "}")
    return bodies


def _flag_tokens(tokens: list[str], consts: dict[str, str], flag_literals: set[str]) -> set[str]:
    """Every flag a list of argument tokens can spell."""
    flags: set[str] = set()
    for token in tokens:
        literal = _literal(token)
        if literal is not None:
            if literal.startswith("-"):
                flags.add(literal)
        elif token in consts:
            flags.add(consts[token])
        elif _DYNAMIC_FLAG.match(token):
            # `argv.push(item.flag, …)` — the values come from the segment's
            # `{ flag: '--…' }` literals.
            flags |= flag_literals
    return flags


def _segment_invocations(
    module: str,
    tool: str,
    segment: str,
    consts: dict[str, str],
    helpers: dict[str, str],
) -> list[Invocation]:
    helper_text = "".join(
        body
        for name, body in helpers.items()
        if re.search(rf"(?<![\w$.]){re.escape(name)}\s*\(\s*argv\b", segment)
    )
    scoped = segment + helper_text
    flag_literals = set(_FLAG_LITERAL.findall(scoped))
    arrays = [_balanced(segment, match.end() - 1, "[", "]") for match in _ARGV_ARRAY.finditer(segment)]
    pushes = [_balanced(scoped, match.end() - 1, "(", ")") for match in _PUSH.finditer(scoped)]

    push_tokens: list[str] = []
    for body in pushes:
        push_tokens.extend(_split_top_level(body))
    flags = _flag_tokens(push_tokens, consts, flag_literals)
    for body in arrays:
        flags |= _flag_tokens(_split_top_level(body), consts, flag_literals)

    invocations: list[Invocation] = []
    for body in arrays:
        path: list[str] = []
        for token in _split_top_level(body):
            literal = _literal(token)
            # The command path is the leading run of quoted literals; the first
            # non-literal (a value) or first flag ends it.
            if literal is None or literal.startswith("-"):
                break
            path.append(literal)
        if not path:
            if body.lstrip().startswith("..."):
                # `[...cli.prefix, …]` is the spawn wrapper, not a command.
                continue
            raise ValueError(
                f"{module}: {tool}: `const argv = […]` starts with no literal command token "
                f"({body.strip().splitlines()[0][:80]!r}) — the sentinel cannot read this argv"
            )
        invocations.append(Invocation(module, tool, tuple(path), frozenset(flags)))
    return invocations


def plugin_invocations(src_root: Path = PLUGIN_SRC) -> list[Invocation]:
    """Every CLI invocation spelled under `src_root`, one per argv array.

    Function bodies are scoped to the tool they belong to (`name: 'boardwise_x'`
    registration blocks); a module without such blocks (review-finalize.ts) is
    one segment. Flags pushed by a module-scope helper that receives this argv
    (`requireDesign(argv, …)`) are attributed to the tool that calls it.
    """
    invocations: list[Invocation] = []
    for module in sorted(src_root.glob("*.ts")):
        text = _sanitize_source(module.read_text(encoding="utf-8"))
        consts = dict(_CONST_FLAG.findall(text))
        helpers = _helper_bodies(text)
        bounds = [(match.start(), match.group(1)) for match in _TOOL_NAME.finditer(text)]
        segments = (
            [
                (start, bounds[index + 1][0] if index + 1 < len(bounds) else len(text), tool)
                for index, (start, tool) in enumerate(bounds)
            ]
            if bounds
            else [(0, len(text), module.stem)]
        )
        for start, end, tool in segments:
            invocations.extend(
                _segment_invocations(module.name, tool, text[start:end], consts, helpers)
            )
    return invocations


def _dispatch_is_pinned() -> bool:
    return bool(REVIEW_FINALIZE_DISPATCH.search(CLI.read_text(encoding="utf-8")))


def argv_problems(src_root: Path = PLUGIN_SRC) -> list[str]:
    """Named mismatches between the plugin's argv and the production parser tree."""
    tree = cli_command_tree()
    problems: list[str] = []
    for invocation in plugin_invocations(src_root):
        spelled = " ".join(invocation.path)
        node = invocation.path if invocation.path in tree else DISPATCHED.get(invocation.path)
        if node is None or node not in tree:
            problems.append(
                f"{invocation.module}: {invocation.tool} spawns `{spelled}`, which is not a "
                "command path in the CLI parser"
            )
            continue
        if node != invocation.path and not _dispatch_is_pinned():
            problems.append(
                f"{invocation.module}: {invocation.tool} spawns `{spelled}` on the strength of a "
                "dispatch that cli.py no longer contains"
            )
            continue
        unknown = sorted(set(invocation.flags) - tree[node])
        if unknown:
            problems.append(
                f"{invocation.module}: {invocation.tool} spawns `{spelled}` with flags the CLI "
                f"does not define for that path: {unknown}"
            )
    return problems


def test_every_command_the_dsh_plugin_spawns_exists_in_the_cli():
    invocations = plugin_invocations()
    assert invocations, "guard vacuous: no argv arrays found under dsh-plugin/src/*.ts"
    discovered = {invocation.path for invocation in invocations}
    lost = sorted(EXPECTED_PATHS - discovered)
    assert not lost, (
        f"the argv sentinel no longer sees command paths the plugin used to wrap: {lost} — "
        "either a tool/command was renamed (mirror it in dsh-plugin, 045 §7) or argv "
        "extraction stopped following this module's shape"
    )
    flagless = sorted({invocation.tool for invocation in invocations if not invocation.flags})
    assert not flagless, (
        f"no flags extracted for {flagless} — the flag extraction (array literals, argv.push, "
        "`{ flag: … }`) stopped seeing this tool's argv, so the flag half is vacuous"
    )
    problems = argv_problems()
    assert not problems, (
        "dsh-plugin argv no longer matches the CLI parser:\n  " + "\n  ".join(problems)
    )


def test_review_finalize_subcommand_is_wrapped_and_still_dispatched():
    """537D3a / base-dsh-1222: pin both sides; dispatch is checked on the branch AST.

    A fixed character window around the ``args.file == "finalize"`` test turned
    red when the ``--strict-resistors`` guard grew above it, even though the
    finalize branch still returned ``_cmd_review_finalize(args)``. The guard and
    the handler call are now anchored to the actual ``if`` body of
    ``_cmd_review``: renaming the handler, moving the call outside the branch
    (or under another conditional), or putting it after an unconditional
    ``return`` / ``raise`` is red regardless of how much text surrounds it.
    """
    import ast

    plugin = REVIEW_FINALIZE_MODULE.read_text(encoding="utf-8")
    assert REVIEW_FINALIZE_ARGV.search(plugin), (
        "dsh-plugin/src/review-finalize.ts no longer builds a `['review', 'finalize', …]` argv — "
        "a surviving top-level `review` command does not keep the finalize subcommand alive"
    )

    cli = CLI.read_text(encoding="utf-8")
    dispatch = REVIEW_FINALIZE_DISPATCH.search(cli)
    assert dispatch, (
        "src/boardwise/cli.py no longer dispatches `review finalize` on args.file == \"finalize\""
    )

    tree = ast.parse(cli, filename=str(CLI))
    handler_name = REVIEW_FINALIZE_HANDLER.removesuffix("(")
    review_cmd = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_cmd_review"
        ),
        None,
    )
    assert review_cmd is not None, (
        "AST: src/boardwise/cli.py no longer defines _cmd_review(args), so the "
        "`review finalize` dispatch has no entry point"
    )

    def is_args_file(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "file"
            and isinstance(node.value, ast.Name)
            and node.value.id == "args"
        ) or (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "args"
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "file"
        )

    def is_finalize_dispatch_test(test: ast.expr) -> bool:
        for node in ast.walk(test):
            if (
                isinstance(node, ast.Compare)
                and len(node.ops) == 1
                and isinstance(node.ops[0], ast.Eq)
            ):
                left, right = node.left, node.comparators[0]
                if (
                    is_args_file(left)
                    and isinstance(right, ast.Constant)
                    and right.value == "finalize"
                ) or (
                    is_args_file(right)
                    and isinstance(left, ast.Constant)
                    and left.value == "finalize"
                ):
                    return True
        return False

    def is_handler_call(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == handler_name
        )

    def requires_strict_resistors(test: ast.expr) -> bool:
        if isinstance(test, ast.Name):
            return test.id == "strict_resistors"
        if (
            isinstance(test, ast.Call)
            and isinstance(test.func, ast.Name)
            and test.func.id == "getattr"
            and len(test.args) >= 2
            and isinstance(test.args[0], ast.Name)
            and test.args[0].id == "args"
            and isinstance(test.args[1], ast.Constant)
            and test.args[1].value == "strict_resistors"
        ):
            return True
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return any(requires_strict_resistors(value) for value in test.values)
        return False

    dispatch_ifs = [
        node
        for node in ast.walk(review_cmd)
        if isinstance(node, ast.If)
        and is_finalize_dispatch_test(node.test)
        # The `--strict-resistors` guard spells the same comparison inside
        # `strict_resistors and (...)`; that is an early-exit guard, not the
        # finalize dispatch branch.
        and not any(
            isinstance(child, ast.Name) and child.id == "strict_resistors"
            for child in ast.walk(node.test)
        )
    ]
    assert len(dispatch_ifs) == 1, (
        "AST: expected exactly one `if ... == \"finalize\"` dispatch in _cmd_review, found "
        f"{len(dispatch_ifs)} — the subcommand is split, duplicated or gone"
    )
    dispatch_if = dispatch_ifs[0]
    body = review_cmd.body
    assert dispatch_if in body, (
        "AST: the `review finalize` dispatch is nested inside another branch of _cmd_review — "
        "a plain `review finalize` request can now miss _cmd_review_finalize"
    )

    def exits(block: list[ast.stmt]) -> bool:
        return any(
            isinstance(node, (ast.Return, ast.Raise))
            for stmt in block
            for node in ast.walk(stmt)
        )

    strict_guards: list[ast.If] = []
    for stmt in body[: body.index(dispatch_if)]:
        if isinstance(stmt, (ast.Return, ast.Raise)):
            raise AssertionError(
                "AST: _cmd_review returns/raises before the `review finalize` dispatch"
            )
        if not isinstance(stmt, ast.If) or not exits(stmt.body + stmt.orelse):
            continue
        mentions_strict = any(
            isinstance(node, ast.Name) and node.id == "strict_resistors"
            for node in ast.walk(stmt.test)
        )
        if mentions_strict:
            assert requires_strict_resistors(stmt.test), (
                "AST: the early-exit branch that mentions strict_resistors is not "
                "syntactically guarded by strict_resistors — a plain `review finalize` "
                "request (strict_resistors=False) can be returned early"
            )
            strict_guards.append(stmt)
    assert strict_guards, (
        "AST: _cmd_review no longer has an early-exit guard mentioning strict_resistors "
        "before the finalize dispatch — the --strict-resistors contract is no longer pinned"
    )

    reached = False
    stopped_by = "the branch body is empty"
    for stmt in dispatch_if.body:
        if isinstance(stmt, (ast.Return, ast.Raise)):
            if any(is_handler_call(node) for node in ast.walk(stmt)):
                reached = True
            else:
                stopped_by = (
                    f"an unconditional {type(stmt).__name__.lower()} at line "
                    f"{stmt.lineno} precedes any call to {handler_name}()"
                )
            break
        if isinstance(stmt, ast.If):
            # A call hidden under a conditional (e.g. `if safety:`) is not the
            # normal `review finalize` path; keep looking for a direct call.
            continue
        if any(is_handler_call(node) for node in ast.walk(stmt)):
            reached = True
            break
    assert reached, (
        f"AST: the `args.file == \"finalize\"` branch of _cmd_review does not reachably "
        f"call {handler_name}() — {stopped_by}; the handler was renamed, removed, moved "
        "outside the branch, or bypassed by an earlier return/raise"
    )


def _plugin_package() -> dict:
    return json.loads(PLUGIN_PKG.read_text(encoding="utf-8"))


def test_peer_range_is_the_one_we_tested():
    """The loader and npm must enforce the same post-session-store range."""
    package = _plugin_package()
    assert package["engines"]["dsh"] == DSH_PEER_RANGE
    for suffix in ("tools", "session", "session-projection", "session-store"):
        key = f"@deepseek-ai/dsh-{suffix}"
        assert package["peerDependencies"][key] == DSH_PEER_RANGE, key
    assert DSH_PEER_RANGE in PLUGIN_README.read_text(encoding="utf-8")


def test_root_shim_declares_the_same_dsh_runtime_requirement():
    """GitHub/file installs must reject old DSH before the store import runs."""
    package = json.loads(ROOT_PLUGIN_PKG.read_text(encoding="utf-8"))
    assert package["engines"]["dsh"] == DSH_PEER_RANGE
    assert package["main"] == "dsh-plugin/lib/index.js"
    assert package["dsh"]["bundle"]["patch"] == "dsh-plugin/cordis.patch.yml"


def test_readme_matches_the_current_version_and_shim_tool_count():
    readme = PLUGIN_README.read_text(encoding="utf-8")
    version = _plugin_package()["version"]
    assert f"当前发布包版本为{version}" in readme
    assert "注册 23 个工具" in readme
    assert "注册 10 工具" not in readme
    assert "历史通过（0.6.7 不支持）" in readme


def test_readme_lists_the_verified_dsh_versions():
    readme = PLUGIN_README.read_text(encoding="utf-8")
    missing = [v for v in VERIFIED_DSH if v not in readme]
    assert not missing, (
        f"dsh-plugin/README.md lost the verified dsh versions: {missing} — "
        "the 已验证的 dsh 版本 table is the only place we record what was actually run"
    )


def test_readme_install_snippet_matches_the_packed_version():
    readme = PLUGIN_README.read_text(encoding="utf-8")
    version = _plugin_package()["version"]
    assert f"boardwise-dsh-{version}.tgz" in readme, (
        f"dsh-plugin/README.md install snippet does not name boardwise-dsh-{version}.tgz "
        "(a version bump must carry the README tarball path along)"
    )
