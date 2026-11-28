//! Minimal Rust CLI process boundary for 540C contract smoke and differential
//! runs.
//!
//! `differential` mirrors the Python `tools.differential` surface where a script
//! can observe it: both `--flag PATH` and `--flag=PATH`, a repeated flag takes
//! its last value, no `--cases`/`--root` means "the repository's own case book"
//! and "the repository root" (never the current directory), `-h`/`--help` prints
//! help on stdout and exits 0, and a usage error is plain usage text on stderr
//! with exit 2. Only a *request* the runner cannot carry out — an unreadable
//! book, a schema refusal, an unknown case kind, an unwritable `--output` —
//! becomes the one `boardwise.cli-result/1` envelope on stderr with exit 2.
//! A completed run still prints the report on stdout and exits 0 (every golden
//! agrees) or 1 (a golden differs).
//!
//! `smoke` keeps the shape it always had: its refusal is the structured
//! envelope (see `tests/smoke.rs`), because it is the contract smoke surface and
//! not the differential compatibility surface.
//!
//! `review-math` is the production arithmetic surface (621B): the batch arrives
//! on stdin, the projection leaves on stdout, and **nothing is read from disk** —
//! no case book, no schema file, no repository root — so the answer depends on
//! the bytes it was given alone. Reading is capped at
//! `review_math::REVIEW_MATH_INPUT_LIMIT_BYTES`; a longer body is refused, never
//! truncated.
//!
//! `geometry` is the production measuring surface (621D) and has exactly the same
//! process shape: the `boardwise.review-geometry/1` document on stdin, its
//! projection on stdout, no disk read at all, and the same refusal envelope. Its
//! body ceiling is `geometry::GEOMETRY_INPUT_LIMIT_BYTES` (64 MiB), because a
//! board's shape list is far larger than a rule's query list.
//!
//! `rule` is the review-rule surface (621D7): one rule's whole answer for one
//! board, on the same process shape — the `boardwise.review-rule/1` document on
//! stdin, its projection on stdout, no disk read, the 64 MiB body ceiling of
//! `rule::RULE_INPUT_LIMIT_BYTES`. The rule is the body's own `name`
//! (`pcb-voltage-spacing`), so one command answers every rule this surface
//! learns without a new flag or a new ceiling.
//!
//! `model` is the canonical-model surface (621D2): one batch of already-normalised
//! PCB declaration records in, the `boardwise.canonical-model/1` document out, the
//! same no-disk-read shape and the same refusal envelope, with the 64 MiB body
//! ceiling of `model::MODEL_INPUT_LIMIT_BYTES`.
//!
//! `version` is the distribution handshake surface (621E1): one line of JSON on
//! stdout carrying the version this binary was compiled as, from
//! `CARGO_PKG_VERSION` — the workspace version. It reads no stdin, writes nothing
//! on stderr and exits 0, so a packager can ask a candidate binary who it is
//! without feeding it a document, and the Python side can refuse a binary whose
//! report disagrees with `boardwise.__version__`.

use boardwise_core::{CliResult, ContractError, run_cases};
use serde_json::Value;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};

mod module_import;

const DIFFERENTIAL_USAGE: &str =
    "usage: boardwise-cli differential [--cases PATH] [--root DIR] [--output PATH]";

const REVIEW_MATH_USAGE: &str = "usage: boardwise-cli review-math < batch.json > projection.json";

const GEOMETRY_USAGE: &str = "usage: boardwise-cli geometry < document.json > projection.json";

const RULE_USAGE: &str = "usage: boardwise-cli rule < document.json > projection.json";

const MODEL_USAGE: &str = "usage: boardwise-cli model < input.json > declarations.json";

const VERSION_USAGE: &str = "usage: boardwise-cli version";

/// The schema this surface's one line of JSON declares (621E1 §3).
const VERSION_SCHEMA: &str = "boardwise.cli-version/1";

const VERSION_HELP: &str = "\
usage: boardwise-cli version

Report the version this binary was built as.

The report is one line of JSON on stdout — `schema`, `command`, `exitCode` and
`version` — where `version` is the crate version compiled in from
`CARGO_PKG_VERSION`: the workspace version in `rust/Cargo.toml`, pinned equal to
`pyproject.toml`'s and `boardwise.__version__`'s by the release checks. Nothing is
read from stdin, nothing is written to stderr, and the exit code is 0, so a
distribution can ask every candidate binary which version it carries before
trusting it.

options:
  -h, --help     show this help and exit

version takes no positional arguments and no other flags.

Exit codes: 0 the version was reported (stdout carries it), 2 the request failed
(plain usage text on stderr).
";

const MODEL_HELP: &str = "\
usage: boardwise-cli model < input.json > declarations.json

Project one declared batch of PCB declaration records (stdin) to the canonical model (stdout).

The input is `boardwise.canonical-model-input/1`: `documents`, each with a `queryId`, the
`identity` to echo and the `records` (`kind` layer/stackup/net, `key`, `body`) the Python side
already normalised. The projection is `boardwise.canonical-model/1`, one result per document in
the order stated, carrying that document's `layers`, `stackup` and `netMeta` declarations.
Nothing is read from disk — no case book, no schema file, no repository root — so the answer
depends on the bytes on stdin alone.

options:
  -h, --help     show this help and exit

model takes no positional arguments and no other flags. The body is capped at 67108864 bytes,
one request may state at most 4096 documents and 262144 declaration records, and every number
must be finite; a longer body, a bigger batch or a field this domain does not know is refused,
never truncated or partially answered.

Exit codes: 0 the request was projected (stdout carries it), 2 the request failed (one
boardwise.cli-result/1 envelope on stderr; usage errors keep plain usage text).
";

const GEOMETRY_HELP: &str = "\
usage: boardwise-cli geometry < document.json > projection.json

Measure one declared batch of copper-geometry queries (stdin) and project it (stdout).

The document is `boardwise.review-geometry/1`: shapes stated as `rings` plus `radius`,
then clearance queries (a pair of shape-index lists) and connectivity queries (one shape
list). The projection is `boardwise.review-geometry/1` too, one `clearances` row and one
`connectivities` row per query in the order the queries state. Shapes are measured from
their rings, never from a stated box or edge list. Nothing is read from disk — no case
book, no schema file, no repository root — so the answer depends on the bytes on stdin
alone.

options:
  -h, --help     show this help and exit

geometry takes no positional arguments and no other flags. The body is capped at
67108864 bytes, and one document may state at most 4096 output queries and at most
16000000 candidate pairs; a longer body or a bigger batch is refused, never truncated.

Exit codes: 0 the document was projected (stdout carries it), 2 the request failed
(one boardwise.cli-result/1 envelope on stderr; usage errors keep plain usage text).
";

const RULE_HELP: &str = "\
usage: boardwise-cli rule < document.json > projection.json

Judge one rule for one board (stdin) and project its answer (stdout).

The document is `boardwise.review-rule/1`: `shapes` stated as `rings` plus
`radius` (the same records `geometry` reads), the `clearances` the rule asks for
as shape-index queries, the `nets` it is asked about with their prices, and the
`pairs` to judge. `name` is the rule: `pcb-voltage-spacing` is the one this
surface answers, and every pair comes back with a complete verdict —
`exempt_one_node`, `unmeasurable`, `band_unknown`, `pass` or `shortfall` — plus
the reading it was judged from and the band it was judged by. The projection is
`boardwise.review-rule/1` too, one `pairs` row per requested pair in the order
the request states. Nothing is read from disk — no case book, no schema file, no
repository root — so the answer depends on the bytes on stdin alone.

options:
  -h, --help     show this help and exit

rule takes no positional arguments and no other flags. The body is capped at
67108864 bytes, and one document may state at most 4096 clearance queries, at
most 4096 net pairs and at most 16000000 candidate pairs; a longer body or a
bigger batch is refused, never truncated or partially answered.

Exit codes: 0 the document was projected (stdout carries it), 2 the request failed
(one boardwise.cli-result/1 envelope on stderr; usage errors keep plain usage text).
";

const REVIEW_MATH_HELP: &str = "\
usage: boardwise-cli review-math < batch.json > projection.json

Project one declared batch of IPC-2221 queries (stdin) to its results (stdout).

The batch is `boardwise.review-math-sample/1`; the projection is
`boardwise.review-math/1`, one row per query in the order the queries state.
Nothing is read from disk — no case book, no schema file, no repository root — so
the answer depends on the bytes on stdin alone.

options:
  -h, --help     show this help and exit

review-math takes no positional arguments and no other flags. The body is capped
at 4194304 bytes; a longer body is refused, never truncated.

Exit codes: 0 the batch was projected (stdout carries it), 2 the request failed
(one boardwise.cli-result/1 envelope on stderr; usage errors keep plain usage text).
";

const DIFFERENTIAL_HELP: &str = "\
usage: boardwise-cli differential [--cases PATH] [--root DIR] [--output PATH]

Run one 540C differential case book and print the language-neutral report.

options:
  -h, --help     show this help and exit
  --cases PATH   case book (default: <repository>/contracts/differential/cases.json)
  --root DIR     case input root (default: <repository>)
  --output PATH  also write the report as JSON; stdout still carries the report

Both `--flag PATH` and `--flag=PATH` are accepted, and a repeated flag takes its
last value, the same as the Python `argparse` surface.

Exit codes: 0 every golden agrees, 1 a golden differs, 2 the request failed (one
boardwise.cli-result/1 envelope on stderr; usage errors keep plain usage text).
";

struct Output {
    value: Value,
    exit_code: i32,
    stderr: bool,
}

enum Run {
    Report(Output),
    Help(&'static str),
    /// One line of JSON on stdout, ended by a newline — the shape `version`
    /// promises, where the pretty-printed envelope every other command uses
    /// would spread the answer over several lines.
    Line(String),
}

/// Why the process is about to fail, and which surface states it.
enum Failure {
    /// A flag syntax problem: usage text on stderr, exit 2, never the envelope.
    Usage(String),
    /// A request the runner could not carry out: one cluster of JSON, exit 2.
    Domain(ContractError),
}

impl From<ContractError> for Failure {
    fn from(error: ContractError) -> Self {
        Self::Domain(error)
    }
}

impl From<std::io::Error> for Failure {
    fn from(error: std::io::Error) -> Self {
        Self::Domain(error.into())
    }
}

impl From<serde_json::Error> for Failure {
    fn from(error: serde_json::Error) -> Self {
        Self::Domain(error.into())
    }
}

fn usage_for(usage_text: &str, command: &str, detail: impl std::fmt::Display) -> Failure {
    Failure::Usage(format!(
        "{usage_text}\nboardwise-cli {command}: error: {detail}\n"
    ))
}

fn usage(detail: impl std::fmt::Display) -> Failure {
    usage_for(DIFFERENTIAL_USAGE, "differential", detail)
}

/// The repository this binary was built in — the Python runner's `ROOT`
/// (`Path(__file__).resolve().parents[1]`), not the current directory.
fn repository_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(3)
        .expect("repository root")
        .to_path_buf()
}

fn required_value(
    arguments: &mut impl Iterator<Item = String>,
    flag: &str,
) -> Result<String, Failure> {
    match arguments.next() {
        Some(value) if !value.starts_with('-') => Ok(value),
        Some(value) => Err(usage(format!(
            "{flag}: expected one argument, got {value:?}"
        ))),
        None => Err(usage(format!("{flag}: expected one argument"))),
    }
}

fn flag_value(
    arguments: &mut impl Iterator<Item = String>,
    flag: &str,
    attached: Option<&str>,
) -> Result<String, Failure> {
    match attached {
        Some(value) => Ok(value.to_owned()),
        None => required_value(arguments, flag),
    }
}

fn differential(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    let mut cases: Option<String> = None;
    let mut root: Option<String> = None;
    let mut output: Option<String> = None;
    while let Some(argument) = rest.next() {
        let (flag, attached) = match argument.split_once('=') {
            Some((flag, value)) => (flag, Some(value)),
            None => (argument.as_str(), None),
        };
        match flag {
            "-h" | "--help" if attached.is_none() => return Ok(Run::Help(DIFFERENTIAL_HELP)),
            "--cases" | "--root" | "--output" => {
                let value = flag_value(rest, flag, attached)?;
                match flag {
                    "--cases" => cases = Some(value),
                    "--root" => root = Some(value),
                    _ => output = Some(value),
                }
            }
            other => return Err(usage(format!("unrecognized argument {other:?}"))),
        }
    }
    // Python's defaults are the repository itself, independent of `--root`:
    // `--root DIR` alone still reads the repository's case book.
    let root = root.map_or_else(repository_root, PathBuf::from);
    let cases = cases.map_or_else(
        || repository_root().join("contracts/differential/cases.json"),
        PathBuf::from,
    );
    let report = run_cases(&cases, &root)?;
    let value = serde_json::to_value(&report)?;
    // Write before printing: a failed write must leave stdout empty, so nobody
    // reading stdout sees a report that contradicts the exit code.
    if let Some(path) = output.filter(|path| !path.is_empty()) {
        fs::write(path, serde_json::to_string_pretty(&value)? + "\n")?;
    }
    Ok(Run::Report(Output {
        value,
        exit_code: i32::from(!report.ok),
        stderr: false,
    }))
}

fn smoke(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    let mut command_name = None::<String>;
    let mut fail = false;
    while let Some(argument) = rest.next() {
        match argument.as_str() {
            "--command" => {
                if command_name.is_some() {
                    return Err(ContractError::Shape(
                        "--command may be given only once".to_owned(),
                    )
                    .into());
                }
                command_name = Some(next_value(rest, "--command")?);
            }
            "--fail" => fail = true,
            other => {
                return Err(
                    ContractError::Shape(format!("unknown smoke argument {other:?}")).into(),
                );
            }
        }
    }
    let command_name = command_name
        .ok_or_else(|| ContractError::Shape("smoke requires --command NAME".to_owned()))?;
    if command_name.trim().is_empty() {
        return Err(ContractError::Shape("smoke --command must not be empty".to_owned()).into());
    }
    let result = if fail {
        CliResult::failure(command_name, "business-free smoke refusal")
    } else {
        CliResult::success(command_name)
    };
    let exit_code = result.exit_code;
    Ok(Run::Report(Output {
        value: serde_json::to_value(result)?,
        exit_code,
        stderr: fail,
    }))
}

/// `smoke` keeps the parameter reading it always had (a missing value is its
/// structured refusal), which is why it does not share `required_value`.
fn next_value(
    arguments: &mut impl Iterator<Item = String>,
    flag: &str,
) -> Result<String, ContractError> {
    arguments
        .next()
        .ok_or_else(|| ContractError::Shape(format!("{flag} requires a value")))
}

/// Read the body, but never more than one byte past the ceiling.
///
/// `Read::take` is the cap: an oversized body is refused by `project_json`
/// without ever being held whole, so a caller cannot make this process allocate
/// by piping more. Reading stops one byte into the excess, which is enough to
/// tell "over" from "exactly at the limit" without truncating a body that would
/// otherwise be answered.
fn read_stdin_bounded(limit: usize) -> Result<Vec<u8>, Failure> {
    let mut buffer = Vec::new();
    let stdin = std::io::stdin();
    let mut handle = stdin.lock();
    handle
        .by_ref()
        .take(limit as u64 + 1)
        .read_to_end(&mut buffer)?;
    Ok(buffer)
}

/// One stdin-to-stdout command that takes the body and nothing else.
///
/// `review-math` and `geometry` share this shape: no positional arguments, `-h`/
/// `--help` answers without reading the body, and anything else is a usage error
/// — the difference is only which projection runs, how many bytes are read, and
/// which noun the refusal uses for the body.
fn stdin_projection(
    command: &'static str,
    noun: &'static str,
    usage_text: &'static str,
    help: &'static str,
    limit: usize,
    project: fn(&[u8]) -> Result<Value, ContractError>,
    rest: &mut impl Iterator<Item = String>,
) -> Result<Run, Failure> {
    if let Some(argument) = rest.next() {
        // Help is the one argument these commands take, and it answers without
        // reading the body: a caller inspecting the surface is not piping a
        // document into it.
        if argument == "-h" || argument == "--help" {
            if let Some(extra) = rest.next() {
                return Err(usage_for(
                    usage_text,
                    command,
                    format!("unrecognized argument {extra:?}; -h/--help takes no arguments"),
                ));
            }
            return Ok(Run::Help(help));
        }
        return Err(usage_for(
            usage_text,
            command,
            format!(
                "unrecognized argument {argument:?}; {command} takes the {noun} \
                 on stdin and no arguments"
            ),
        ));
    }
    let body = read_stdin_bounded(limit)?;
    let value = project(&body)?;
    Ok(Run::Report(Output {
        value,
        exit_code: 0,
        stderr: false,
    }))
}

fn review_math(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    stdin_projection(
        "review-math",
        "batch",
        REVIEW_MATH_USAGE,
        REVIEW_MATH_HELP,
        boardwise_core::review_math::REVIEW_MATH_INPUT_LIMIT_BYTES,
        boardwise_core::review_math::project_json,
        rest,
    )
}

fn geometry(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    stdin_projection(
        "geometry",
        "document",
        GEOMETRY_USAGE,
        GEOMETRY_HELP,
        boardwise_core::geometry::GEOMETRY_INPUT_LIMIT_BYTES,
        boardwise_core::geometry::project_json,
        rest,
    )
}

/// `model` (621D2) is the canonical-model surface, and takes the same process
/// shape as `geometry`: the body on stdin, the projection on stdout, no disk read.
fn model(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    stdin_projection(
        "model",
        "request",
        MODEL_USAGE,
        MODEL_HELP,
        boardwise_core::model::MODEL_INPUT_LIMIT_BYTES,
        boardwise_core::model::project_json,
        rest,
    )
}

/// `rule` (621D7) takes the same process shape again: the rule is the body's own
/// `name`, so the command needs no flag of its own.
fn rule(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    stdin_projection(
        "rule",
        "document",
        RULE_USAGE,
        RULE_HELP,
        boardwise_core::rule::RULE_INPUT_LIMIT_BYTES,
        boardwise_core::rule::project_json,
        rest,
    )
}

/// `version` (621E1 §3) answers without reading stdin: a caller asking a binary
/// who it is is not piping a document into it.
///
/// The line is written out here rather than through a `Serialize` struct because
/// the contract spells the four keys in an order, and the JSON object is the
/// contract. The version is escaped by `serde_json` like any other JSON string,
/// so a crate version is never concatenated into the line raw.
fn version(rest: &mut impl Iterator<Item = String>) -> Result<Run, Failure> {
    if let Some(argument) = rest.next() {
        if argument == "-h" || argument == "--help" {
            if let Some(extra) = rest.next() {
                return Err(usage_for(
                    VERSION_USAGE,
                    "version",
                    format!("unrecognized argument {extra:?}; -h/--help takes no arguments"),
                ));
            }
            return Ok(Run::Help(VERSION_HELP));
        }
        return Err(usage_for(
            VERSION_USAGE,
            "version",
            format!("unrecognized argument {argument:?}; version takes no arguments"),
        ));
    }
    let reported = serde_json::to_string(env!("CARGO_PKG_VERSION"))?;
    Ok(Run::Line(format!(
        "{{\"schema\":\"{VERSION_SCHEMA}\",\"command\":\"version\",\"exitCode\":0,\"version\":{reported}}}"
    )))
}

fn run(arguments: Vec<String>) -> Result<Run, Failure> {
    let Some(command) = arguments.first().cloned() else {
        return Err(ContractError::Shape(
            "usage: boardwise-cli differential [--cases PATH] [--root DIR] [--output PATH] \
             | boardwise-cli geometry < document.json > projection.json \
             | boardwise-cli model < input.json > declarations.json \
             | boardwise-cli review-math < batch.json > projection.json \
             | boardwise-cli rule < document.json > projection.json \
             | boardwise-cli smoke --command NAME [--fail] \
             | boardwise-cli version"
                .to_owned(),
        )
        .into());
    };
    let mut rest = arguments.into_iter().skip(1);
    match command.as_str() {
        "differential" => differential(&mut rest),
        "geometry" => geometry(&mut rest),
        "model" => model(&mut rest),
        "module-import" => module_import::run(&mut rest),
        "review-math" => review_math(&mut rest),
        "rule" => rule(&mut rest),
        "smoke" => smoke(&mut rest),
        "version" => version(&mut rest),
        other => Err(ContractError::Shape(format!(
            "unknown command {other:?}; expected differential, geometry, model, \
             module-import, review-math, rule, smoke or version"
        ))
        .into()),
    }
}

fn main() {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let command = arguments
        .first()
        .cloned()
        .unwrap_or_else(|| "cli".to_owned());
    match run(arguments) {
        Ok(Run::Report(output)) => {
            let text = serde_json::to_string_pretty(&output.value)
                .expect("a structured CLI result always serializes")
                + "\n";
            if output.stderr {
                eprint!("{text}");
            } else {
                print!("{text}");
            }
            std::process::exit(output.exit_code);
        }
        Ok(Run::Help(text)) => {
            print!("{text}");
            std::process::exit(0);
        }
        Ok(Run::Line(text)) => {
            // `println!` and not `print!`: stdout is line-buffered, so the
            // newline is what guarantees the line survives `process::exit`.
            println!("{text}");
            std::process::exit(0);
        }
        Err(Failure::Usage(message)) => {
            eprint!("{message}");
            std::process::exit(2);
        }
        Err(Failure::Domain(error)) => {
            let result = CliResult::failure(command, error.to_string());
            let text = serde_json::to_string_pretty(&result)
                .expect("a structured error always serializes")
                + "\n";
            eprint!("{text}");
            std::process::exit(2);
        }
    }
}
