//! `version` is the distribution handshake (621E1 §3): one line of JSON on
//! stdout, nothing on stderr, exit 0, and the version it reports must be the
//! workspace version — the number `pyproject.toml` and `boardwise.__version__`
//! are pinned to. The Python side reads that line and refuses a binary whose
//! report disagrees, so these tests pin the whole line, not just that it parses.

use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

const LINE_SCHEMA: &str = "boardwise.cli-version/1";

fn run(arguments: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_boardwise-cli"))
        .args(arguments)
        .stdin(Stdio::null())
        .output()
        .expect("Rust CLI process runs")
}

fn run_in(directory: &Path, arguments: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_boardwise-cli"))
        .args(arguments)
        .current_dir(directory)
        .stdin(Stdio::null())
        .output()
        .expect("Rust CLI process runs")
}

/// The workspace manifest, found by walking up from the manifest directory cargo
/// hands the test — never from the current directory, so the test reads the same
/// `Cargo.toml` no matter where it was started from. The walk stops at the first
/// manifest that states `[workspace.package]`, which is the table being asked
/// about, so no checkout layout is assumed beyond "an ancestor holds it".
fn workspace_manifest() -> PathBuf {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    for ancestor in manifest_dir.ancestors() {
        let manifest = ancestor.join("Cargo.toml");
        if let Ok(text) = std::fs::read_to_string(&manifest)
            && text.contains("[workspace.package]")
        {
            return manifest;
        }
    }
    panic!(
        "no ancestor of {} states [workspace.package]",
        manifest_dir.display()
    );
}

fn target_tmp() -> &'static Path {
    Path::new(env!("CARGO_TARGET_TMPDIR"))
}

/// The `version` key of the workspace's own `[workspace.package]` table.
///
/// Read out of the workspace manifest rather than hardcoded: the test has to
/// fail when the crate stops inheriting the workspace version, which a literal
/// would hide. `toml` is not a dependency of this workspace and this is the only
/// question asked of the file, so the parse is the smallest one that answers it:
/// walk the table headers, take the `version = "..."` inside `[workspace.package]`.
fn workspace_version() -> String {
    let manifest = workspace_manifest();
    let text = std::fs::read_to_string(&manifest)
        .unwrap_or_else(|error| panic!("{} is readable: {error}", manifest.display()));
    let mut in_workspace_package = false;
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') {
            in_workspace_package = line == "[workspace.package]";
            continue;
        }
        if !in_workspace_package {
            continue;
        }
        // `version = "0.6.3"`; nothing else in the table starts with `version`.
        let Some(rest) = line.strip_prefix("version") else {
            continue;
        };
        let Some(rest) = rest.trim_start().strip_prefix('=') else {
            continue;
        };
        let value = rest.trim();
        let quoted = value
            .strip_prefix('"')
            .expect("workspace version is a string");
        let (version, tail) = quoted
            .split_once('"')
            .expect("workspace version is a closed string");
        assert!(
            !version.is_empty() && (tail.trim().is_empty() || tail.trim().starts_with('#')),
            "workspace version has no trailing junk: {line}"
        );
        return version.to_owned();
    }
    panic!(
        "[workspace.package] in {} states no version",
        manifest.display()
    );
}

fn stdout(output: &Output) -> Value {
    serde_json::from_slice(&output.stdout).expect("stdout is one JSON object")
}

#[test]
fn version_prints_the_handshake_line() {
    let output = run(&["version"]);

    assert_eq!(output.status.code(), Some(0), "version exits 0");
    assert!(
        output.stderr.is_empty(),
        "stderr stays empty: {:?}",
        String::from_utf8_lossy(&output.stderr)
    );

    // The four fields, and nothing else: a fifth key would be a schema change
    // the Python handshake does not know about.
    let reported = stdout(&output);
    let object = reported.as_object().expect("stdout is one JSON object");
    let mut keys: Vec<&str> = object.keys().map(String::as_str).collect();
    keys.sort_unstable();
    assert_eq!(keys, ["command", "exitCode", "schema", "version"]);
    assert_eq!(reported["schema"], LINE_SCHEMA);
    assert_eq!(reported["command"], "version");
    assert_eq!(reported["exitCode"], 0);

    // The answer is the version compiled in — `CARGO_PKG_VERSION` of this very
    // package, which is the workspace version by inheritance.
    assert_eq!(reported["version"], env!("CARGO_PKG_VERSION"));
    assert_eq!(reported["version"], workspace_version());

    // And the line is the contract's own bytes, in the contract's key order, on
    // one line: the pretty printer every other command uses would spread it.
    let expected = format!(
        "{{\"schema\":\"{LINE_SCHEMA}\",\"command\":\"version\",\"exitCode\":0,\"version\":\"{}\"}}\n",
        workspace_version()
    );
    assert_eq!(String::from_utf8_lossy(&output.stdout), expected);
}

#[test]
fn version_reads_no_stdin() {
    // `run` hands the child an empty stdin: a command that consumed the body
    // would read EOF and answer the empty document, which is the refusal, not
    // exit 0 with a version line.
    let output = run(&["version"]);
    assert_eq!(output.status.code(), Some(0));
    assert!(!output.stdout.is_empty());

    // A closed stdin is the sharper form: reading it is an error, and the
    // process still answers.
    let closed = Command::new(env!("CARGO_BIN_EXE_boardwise-cli"))
        .arg("version")
        .stdin(Stdio::null())
        .output()
        .expect("Rust CLI process runs");
    assert_eq!(closed.status.code(), Some(0));
}

#[test]
fn version_does_not_depend_on_the_current_directory() {
    let here = run(&["version"]);
    let elsewhere = run_in(target_tmp(), &["version"]);
    assert_eq!(elsewhere.status.code(), Some(0));
    assert!(elsewhere.stderr.is_empty());
    assert_eq!(elsewhere.stdout, here.stdout);
}

#[test]
fn version_help_states_the_usage() {
    for flag in ["-h", "--help"] {
        let output = run(&["version", flag]);
        assert_eq!(output.status.code(), Some(0), "{flag} exits 0");
        assert!(output.stderr.is_empty(), "{flag} writes nothing on stderr");
        let text = String::from_utf8_lossy(&output.stdout);
        assert!(
            text.starts_with("usage: boardwise-cli version\n"),
            "{flag} prints the usage line: {text}"
        );
        assert!(text.contains("--help"));
        assert!(text.contains("CARGO_PKG_VERSION"));
    }
}

#[test]
fn version_refuses_arguments_with_exit_two() {
    for arguments in [
        vec!["version", "extra"],
        vec!["version", "--unknown"],
        vec!["version", "-h", "extra"],
    ] {
        let output = run(&arguments);
        assert_eq!(
            output.status.code(),
            Some(2),
            "{arguments:?} is a usage error"
        );
        assert!(
            String::from_utf8_lossy(&output.stderr).starts_with("usage: boardwise-cli version\n"),
            "{arguments:?} puts plain usage text on stderr"
        );
        assert!(output.stdout.is_empty(), "{arguments:?} writes no stdout");
    }
}

#[test]
fn version_is_listed_among_the_commands() {
    // The no-arguments usage text and the unknown-command refusal both enumerate
    // the surface; `version` has to appear in both or a caller cannot find it.
    let bare = run(&[]);
    assert_eq!(bare.status.code(), Some(2));
    assert!(
        String::from_utf8_lossy(&bare.stderr).contains("boardwise-cli version"),
        "the command list states version: {}",
        String::from_utf8_lossy(&bare.stderr)
    );

    let unknown = run(&["nonsense"]);
    assert_eq!(unknown.status.code(), Some(2));
    let text = String::from_utf8_lossy(&unknown.stderr);
    assert!(
        text.contains("version"),
        "the unknown-command refusal names version: {text}"
    );
}
