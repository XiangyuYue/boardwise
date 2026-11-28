"""Build ``packaging/out/boardwise.exe`` — the single-file friend build (028 §二.2).

The ordering matters and is the reason this is a script rather than a
``pyinstaller packaging/boardwise.spec`` line in a README:

1. **``npm run build`` in ``connector/``** — the exe embeds
   ``connector/dist/index.js``, and the whole point of embedding it is that the
   exe can hot-update the editor from what it carries. Building the exe around a
   stale bundle would ship a friend an extension older than the one the release
   notes describe, with no way to tell from the outside.
2. **The version cross-check** — the connector's ``package.json`` and
   ``extension.json`` must agree, because ``--version`` reports the manifest's
   number while the release notes (3c) quote the bundle's hash.
3. **``cargo build --release -p boardwise-cli``** (621E1 §4) — the exe embeds
   ``rust/target/release/boardwise-cli``, the spec's DATAS reads it, and the
   binary's own ``version`` is compared against this tree's
   ``boardwise.__version__`` before it is packaged: a distribution that mixed
   two builds would pass the build and refuse at run time instead.
4. **PyInstaller**, then a report: where the exe is, how big it is, its sha256,
   the sha256 and version of the Rust binary that went into it, and the sha256
   of the bundle. All of them go into the release notes.
5. **The artifact gate** (193 §B.3): ``tools/check_repo_hygiene.py --assets``
   over the exe that was just built — raw bytes plus every zlib stream inside
   it. A hit stops the build here, which is the last moment before the exe
   becomes a release attachment.

Usage: ``.venv/Scripts/python.exe packaging/build_exe.py [--skip-npm]``
Exits non-zero if any step fails; prints one line per step so a build log is
readable on its own.

**The pip artifact takes the same binary by hand** (621E1 §4): ``cargo build
--release -p boardwise-cli`` → copy ``rust/target/release/boardwise-cli[.exe]``
into ``src/boardwise/_rust/`` (gitignored) → ``python -m build``/``pip wheel``.
That directory is package data (``pyproject.toml``) and
``core/reviewmath.binary_candidates`` reads it as ``boardwise/_rust/``. Without
a cargo toolchain the wheel simply does not carry the binary, and ``require``
refuses by name — the same refusal as before 621E1, never a Python answer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGING = REPO / "packaging"
OUT = PACKAGING / "out"
WORK = PACKAGING / "build"
EXE = OUT / "boardwise.exe"
RUST = REPO / "rust"
RUST_BINARY_NAME = "boardwise-cli.exe" if sys.platform == "win32" else "boardwise-cli"
RUST_BINARY = RUST / "target" / "release" / RUST_BINARY_NAME


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(argv: list[str], cwd: Path) -> None:
    print(f"$ {' '.join(argv)}   (in {cwd})", flush=True)
    completed = subprocess.run(argv, cwd=cwd, shell=(sys.platform == "win32"))
    if completed.returncode != 0:
        raise SystemExit(f"boardwise build_exe: {argv[0]} failed ({completed.returncode})")


def python_version() -> str:
    """``boardwise.__version__`` from **this** tree — the number the exe will report."""
    source = str(REPO / "src")
    sys.path.insert(0, source)
    try:
        from boardwise import __version__  # noqa: PLC0415 — this build's own tree
    finally:
        sys.path.remove(source)
    return str(__version__)


def rust_handshake() -> tuple[str, str]:
    """The embedded binary's sha256 and the version it reports (621E1 §4).

    The exe carries ``rust/target/release/boardwise-cli`` and refuses to run it
    unless it reports this package's version — so the build checks the same pair
    *here*, while a mismatch is still fixable, instead of shipping an exe whose
    ``require`` mode can only refuse. Returns ``(sha256, version)``.
    """
    if not RUST_BINARY.is_file():
        raise SystemExit(
            f"boardwise build_exe: {RUST_BINARY} is missing after `cargo build --release` "
            "— the exe would ship without the Rust review core"
        )
    completed = subprocess.run(
        [str(RUST_BINARY), "version"], capture_output=True, check=False
    )
    answer = (completed.stdout or b"").decode("utf-8", "replace").strip()
    if completed.returncode != 0:
        raise SystemExit(
            f"boardwise build_exe: {RUST_BINARY} answered `version` with exit "
            f"{completed.returncode}: {(completed.stderr or b'').decode('utf-8', 'replace').strip()}"
            " — rebuild it with the `version` subcommand (621E1 §3)"
        )
    try:
        reported = json.loads(answer)
    except ValueError as error:
        raise SystemExit(
            f"boardwise build_exe: {RUST_BINARY} wrote no JSON for `version` ({error}): {answer!r}"
        ) from error
    version = reported.get("version") if isinstance(reported, dict) else None
    expected = python_version()
    if reported.get("schema") != "boardwise.cli-version/1" or reported.get("command") != "version":
        raise SystemExit(
            f"boardwise build_exe: {RUST_BINARY} answered `version` with {answer!r}, "
            "not the boardwise.cli-version/1 document"
        )
    if version != expected:
        raise SystemExit(
            f"boardwise build_exe: the binary reports version {version!r} while this tree is "
            f"{expected!r} — the exe would embed a binary its own Python half refuses; "
            "bump `rust/Cargo.toml` [workspace.package] version or rebuild"
        )
    return sha256(RUST_BINARY), str(version)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-npm", action="store_true",
        help="Skip `npm run build` (only when the caller just ran it).",
    )
    args = parser.parse_args()

    if not args.skip_npm:
        run(["npm", "run", "build"], REPO / "connector")

    # 621E1 §4: the exe carries the Rust review core (the spec's DATAS reads
    # `rust/target/release/boardwise-cli[.exe]`), so the binary has to be this
    # revision's. Built here — after the connector bundle, before PyInstaller —
    # and the handshake below is checked before anything is packaged.
    run(["cargo", "build", "--release", "-p", "boardwise-cli"], RUST)
    binary_digest, binary_version = rust_handshake()
    print(
        f"rust binary {RUST_BINARY.name}  version {binary_version}  "
        f"sha256 {binary_digest}  {RUST_BINARY.stat().st_size} bytes  "
        f"(handshake with boardwise {python_version()} ok)"
    )

    bundle = REPO / "connector" / "dist" / "index.js"
    manifest = json.loads((REPO / "connector" / "extension.json").read_text(encoding="utf-8"))
    package = json.loads((REPO / "connector" / "package.json").read_text(encoding="utf-8"))
    if manifest["version"] != package["version"]:
        raise SystemExit(
            "boardwise build_exe: connector/package.json says "
            f"{package['version']} but extension.json says {manifest['version']} — "
            "the exe would report one version and carry a bundle labelled the other"
        )
    print(f"connector bundle {manifest['version']}  sha256 {sha256(bundle)}  {bundle.stat().st_size} bytes")

    # A clean build directory: PyInstaller reuses build/ artefacts, and a stale
    # one is how "it worked before I changed the spec" happens.
    if WORK.exists():
        shutil.rmtree(WORK)
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.time()
    run(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath", str(OUT),
            "--workpath", str(WORK),
            str(PACKAGING / "boardwise.spec"),
        ],
        REPO,
    )
    if not EXE.is_file():
        raise SystemExit(f"boardwise build_exe: PyInstaller reported success but {EXE} is missing")
    print(
        f"\nboardwise.exe  {EXE}\n"
        f"  size     {EXE.stat().st_size} bytes ({EXE.stat().st_size / 1024 / 1024:.1f} MiB)\n"
        f"  sha256   {sha256(EXE)}\n"
        f"  bundle   {manifest['version']} sha256 {sha256(bundle)}\n"
        f"  rust     {RUST_BINARY.name} {binary_version} sha256 {binary_digest}\n"
        f"  build    {time.time() - started:.1f} s"
    )

    # The artifact gate (193 §B.3). Everything above is about reproducing the
    # exe; this is about not publishing it. The source gates ran before the
    # build, against a working tree that is not what PyInstaller read — and the
    # bytes it did read are zlib-compressed inside the exe, so a plain scan of
    # the file would not see them either. `--assets` decompresses the streams.
    # A missing word list (any clone, any CI) prints one line and passes; a hit
    # exits non-zero and this build stops before the exe can be attached to a
    # release — and so does an exe the gate could not **open** (S3#2: 读不到 ≠
    # 干净), which is the same refusal for a different reason.
    print(f"\n$ {sys.executable} tools/check_repo_hygiene.py --assets {EXE.name}", flush=True)
    gate = subprocess.run(
        [sys.executable, str(REPO / "tools" / "check_repo_hygiene.py"), "--assets", str(EXE)],
        cwd=REPO,
    )
    if gate.returncode != 0:
        raise SystemExit(
            "boardwise build_exe: 发布件闸拦下了这个 exe —— 要么敏感词表命中，要么闸读不到它"
            "（见上方输出；两种情况都不许发）。"
            "命中报告只印条目号，词在 .sensitive-words 里。"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
