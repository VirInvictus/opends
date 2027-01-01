//! Text-listing parser. Consumes the per-line output of
//! `gpl-disasm` (the default labelled form OR `--no-labels`)
//! and produces a [`DisasmResult`] that the encoder can
//! re-emit.
//!
//! Two pieces sit on top of the `--no-labels-only` baseline:
//!
//! - **Label declarations**: lines ending with `:` of the form
//!   `label_0xNNNN:` or `entry_0xNNNN[ (function_name)]:` are
//!   pre-scanned and collected as a name -> offset map. Branch
//!   params that name a label resolve through the map.
//! - **`; raw_tail=HEX` trailers**: the disassembler emits this
//!   on `gpl_search` instructions (v0.4.6+); the parser reads
//!   the hex and reconstructs `Instruction.raw_tail`, closing
//!   the text-format round-trip on Search-containing chunks.
//!
//! The parser is deliberately strict: it accepts the exact
//! format `gpl-disasm` produces, not arbitrary human-friendly
//! variations. Modder workflow is disasm -> edit values ->
//! reassemble.

use gpl_disasm::{
    DisasmResult, EXTENDED_VAR, Expression, GPL_GBIGNUM, GPL_GBYTE, GPL_GFLAG, GPL_GNAME, GPL_GNUM,
    GPL_GSTRING, GPL_LBIGNUM, GPL_LBYTE, GPL_LFLAG, GPL_LNAME, GPL_LNUM, GPL_LSTRING, Instruction,
    MAX_KNOWN_OPCODE, OPCODES, Op, ParamSpec, StringSubType, VarKind, opcode_name, param_spec,
};
use std::borrow::Cow;
use std::collections::HashMap;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum ParseError {
    #[error("line {line}: expected 4-hex offset at column 0")]
    MissingOffset { line: usize },
    #[error("line {line}: bad offset {got:?}")]
    BadOffset { line: usize, got: String },
    #[error("line {line}: expected 2-hex opcode at column 6")]
    MissingOpcode { line: usize },
    #[error("line {line}: bad opcode {got:?}")]
    BadOpcode { line: usize, got: String },
    #[error("line {line}: opcode 0x{opcode:02x} expects {expected} params, found {found}")]
    ParamCount {
        line: usize,
        opcode: u8,
        expected: String,
        found: usize,
    },
    #[error("line {line}: failed to parse expression token at {position:?}: {detail}")]
    BadExpression {
        line: usize,
        position: String,
        detail: String,
    },
    #[error(
        "line {line}: opcode 0x{opcode:02x} ({mnemonic}) is not supported by the text parser ({reason})"
    )]
    UnsupportedOpcode {
        line: usize,
        opcode: u8,
        mnemonic: String,
        reason: &'static str,
    },
    #[error("line {line}: %define directive needs `<name> <replacement>`")]
    BadDefineSyntax { line: usize },
    #[error("line {line}: %define name {name:?} is invalid or reserved")]
    BadDefineName { line: usize, name: String },
    #[error("line {line}: %define {name:?} already defined")]
    DuplicateDefine { line: usize, name: String },
    #[error("line {line}: %search-tail needs whitespace-separated hex bytes")]
    BadSearchTailSyntax { line: usize },
    #[error(
        "line {line}: %search-tail conflicts with a `; raw_tail=...` trailer on the same instruction"
    )]
    DuplicateSearchTail { line: usize },
    #[error("line {line}: %search-tail has no instruction after it")]
    DanglingSearchTail { line: usize },
    #[error("line {line}: a second %search-tail before the instruction the first one is for")]
    StackedSearchTail { line: usize },
    #[error("line {line}: label {name:?} has no instruction after it")]
    DanglingLabel { line: usize, name: String },
    #[error("line {line}: parameterised %define needs `<name>(<args>) <body>`")]
    BadParamMacroSyntax { line: usize },
    #[error("line {line}: parameterised %define {name:?}: parameter {param:?} appears twice")]
    DuplicateMacroParam {
        line: usize,
        name: String,
        param: String,
    },
    #[error("line {line}: macro {name:?} call needs {expected} arguments, found {found}")]
    MacroParamCount {
        line: usize,
        name: String,
        expected: usize,
        found: usize,
    },
    #[error("line {line}: @include directive needs `\"path/file.asm\"`")]
    BadIncludeSyntax { line: usize },
    #[error("line {line}: @include {path:?}: {detail}")]
    IncludeIo {
        line: usize,
        path: String,
        detail: String,
    },
    #[error("line {line}: @include {path:?}: would cause a cycle")]
    CircularInclude { line: usize, path: String },
    #[error("line {line}: @include {path:?}: include depth exceeds limit ({limit})")]
    IncludeDepthExceeded {
        line: usize,
        path: String,
        limit: usize,
    },
}

/// Maximum nested-`@include` depth before the preprocessor
/// gives up. Generous enough to cover any realistic
/// authoring setup; the limit is a circuit-breaker against
/// runaway includes, not a design constraint.
pub const INCLUDE_DEPTH_LIMIT: usize = 16;

pub type Result<T> = std::result::Result<T, ParseError>;

/// Return the 1-indexed line the error refers to.
pub fn error_line(err: &ParseError) -> usize {
    match err {
        ParseError::MissingOffset { line }
        | ParseError::BadOffset { line, .. }
        | ParseError::MissingOpcode { line }
        | ParseError::BadOpcode { line, .. }
        | ParseError::ParamCount { line, .. }
        | ParseError::BadExpression { line, .. }
        | ParseError::UnsupportedOpcode { line, .. }
        | ParseError::BadDefineSyntax { line }
        | ParseError::BadDefineName { line, .. }
        | ParseError::DuplicateDefine { line, .. }
        | ParseError::BadSearchTailSyntax { line }
        | ParseError::DuplicateSearchTail { line }
        | ParseError::DanglingSearchTail { line }
        | ParseError::StackedSearchTail { line }
        | ParseError::DanglingLabel { line, .. }
        | ParseError::BadParamMacroSyntax { line }
        | ParseError::DuplicateMacroParam { line, .. }
        | ParseError::MacroParamCount { line, .. }
        | ParseError::BadIncludeSyntax { line }
        | ParseError::IncludeIo { line, .. }
        | ParseError::CircularInclude { line, .. }
        | ParseError::IncludeDepthExceeded { line, .. } => *line,
    }
}

/// Derive the 0-indexed column where the error manifests inside
/// the offending line. Returns a (column, span_length) pair so
/// the caret can underline the right number of characters.
///
/// The disasm-emitted line layout is fixed:
///   `OOOO  HH  MNEMONIC                <params>  ; trailer`
///    0   4 6  8 10                     32
///
/// For statically-positioned errors we point at the relevant
/// field; for `BadExpression` we search for the failing token
/// substring in the line.
pub fn error_span(err: &ParseError, source: &str) -> (usize, usize) {
    let line_text = source
        .lines()
        .nth(error_line(err).saturating_sub(1))
        .unwrap_or("");
    match err {
        ParseError::MissingOffset { .. } => (0, line_text.len().max(1)),
        ParseError::BadOffset { got, .. } => (0, got.len().max(1)),
        ParseError::MissingOpcode { .. } => (6, 2),
        ParseError::BadOpcode { got, .. } => (6, got.len().max(1)),
        ParseError::UnsupportedOpcode { .. } => (6, 2),
        ParseError::ParamCount { .. } => {
            // Params start after the 22-wide mnemonic field, at
            // column 32; if the line is shorter, point at end.
            let col = 32.min(line_text.len());
            (col, line_text.len().saturating_sub(col).max(1))
        }
        ParseError::BadExpression { position, .. } => {
            if let Some(c) = line_text.find(position.as_str()) {
                (c, position.len().max(1))
            } else {
                let col = 32.min(line_text.len());
                (col, line_text.len().saturating_sub(col).max(1))
            }
        }
        // v0.6.0 directive errors. The whole directive line is
        // the offending token; underline it end-to-end.
        ParseError::BadDefineSyntax { .. }
        | ParseError::BadDefineName { .. }
        | ParseError::DuplicateDefine { .. }
        | ParseError::BadSearchTailSyntax { .. }
        | ParseError::DuplicateSearchTail { .. }
        | ParseError::DanglingSearchTail { .. }
        | ParseError::StackedSearchTail { .. }
        | ParseError::DanglingLabel { .. }
        | ParseError::BadParamMacroSyntax { .. }
        | ParseError::DuplicateMacroParam { .. }
        | ParseError::MacroParamCount { .. }
        | ParseError::BadIncludeSyntax { .. }
        | ParseError::IncludeIo { .. }
        | ParseError::CircularInclude { .. }
        | ParseError::IncludeDepthExceeded { .. } => (0, line_text.len().max(1)),
    }
}

/// Render the error with a Rust-compiler-style caret indicator
/// against the source the parser saw. Multi-line output; meant
/// for user-facing display (CLI, IDE).
///
/// Example:
/// ```text
/// parse error: line 42: bad opcode "ZZ"
///   --> input:42:6
///    |
/// 42 | 0024  ZZ  gpl_immed
///    |       ^^
/// ```
pub fn format_with_caret(err: &ParseError, source: &str) -> String {
    let line_no = error_line(err);
    let line_text = source.lines().nth(line_no.saturating_sub(1)).unwrap_or("");
    let (col, span) = error_span(err, source);
    let line_label = line_no.to_string();
    let gutter = " ".repeat(line_label.len());
    let caret_pad = " ".repeat(col);
    let caret = "^".repeat(span.max(1));
    format!(
        "parse error: {err}\n\
         {gutter} --> input:{line_no}:{col}\n\
         {gutter} |\n\
         {line_label} | {line_text}\n\
         {gutter} | {caret_pad}{caret}\n",
        col = col + 1,
    )
}

/// Result of the preprocessor pass (v0.6.0). The `text` field
/// is the input with all directives blank-replaced (preserves
/// line numbers so caret-style errors still point at the
/// user's source line) and with every `%define` identifier
/// substituted in place. `search_tail_attachments` records
/// `%search-tail` directive bodies keyed by the line number of
/// the instruction the directive attaches to (the next
/// non-directive, non-comment, non-label instruction line).
///
/// v0.7.0 adds parameterised macros and `@include`; both are
/// expanded fully inside the preprocessor so the
/// instruction-parsing stage sees pre-expanded text. Included
/// files contribute additional lines beyond the user's source,
/// but the line-number invariant only holds for the top-level
/// source (errors inside included files still refer to a line
/// in the post-expansion buffer).
#[derive(Debug, Default)]
struct Preprocessed {
    text: String,
    search_tail_attachments: HashMap<usize, Vec<u8>>,
}

/// A parameterised macro: `%define name(p1, p2) <body>`.
/// Substitution captures each parameter name in the body and
/// replaces it with the actual argument text on call.
///
/// v0.7.0 keeps substitution textual (no type checking, no
/// hygiene); parameter names follow the same `is_valid_define_
/// name` shape as plain `%define`. Inside the body, a parameter
/// is recognised when it appears as a whole identifier token
/// (the same scan-for-identifier rule `apply_defines` uses).
#[derive(Debug, Clone)]
struct ParamMacro {
    params: Vec<String>,
    body: String,
}

/// Reserved identifiers that cannot be `%define`d (would
/// shadow real parser tokens).
fn is_reserved_define_name(name: &str) -> bool {
    matches!(
        name,
        // Operator words
        "and" | "or"
        // Variable shorts
        | "GBYTE" | "LBYTE" | "GNAME" | "LNAME" | "GSTR" | "LSTR"
        | "GNUM" | "LNUM" | "GBN" | "LBN" | "GF" | "LF"
        // Keyword tokens that the expression parser recognises
        | "INTRODUCE" | "UNCOMPRESSED" | "ACCM_ERROR"
        | "IMMED_WORD_UNIMPL" | "NAME" | "RETVAL" | "COMPLEX"
        | "ACCUM"
        // Mnemonic words that appear in the fixed mnemonic
        // field; if a user `%define gpl 99`'d these, the
        // mnemonic parser would misread.
        | "gpl" | "if" | "endif" | "else" | "while" | "wend"
        | "jump" | "local" | "global" | "sub" | "ret" | "exit"
        | "zero" | "cmpend"
    )
}

fn is_valid_define_name(name: &str) -> bool {
    if name.is_empty() || is_reserved_define_name(name) {
        return false;
    }
    let bytes = name.as_bytes();
    if !(bytes[0].is_ascii_alphabetic() || bytes[0] == b'_') {
        return false;
    }
    name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
}

/// Apply `%define` substitutions (plain and parameterised) to
/// a line. Plain `%define` matches an identifier; parameterised
/// `%define name(args) body` matches `name(actual1, actual2)`
/// at identifier-start positions and substitutes the args into
/// the body. Skips quoted regions (`"..."`) and the per-line
/// trailer after the first `  ; ` outside of quotes.
fn apply_defines(
    line: &str,
    defines: &HashMap<String, String>,
    macros: &HashMap<String, ParamMacro>,
    line_no: usize,
) -> Result<String> {
    if defines.is_empty() && macros.is_empty() {
        return Ok(line.to_string());
    }
    let bytes = line.as_bytes();
    // Bytes, because the walk is bytewise: every split point is
    // ASCII, so the result is valid UTF-8 again.
    let mut out: Vec<u8> = Vec::with_capacity(line.len());
    let mut i = 0usize;
    let mut in_string = false;
    let mut in_trailer = false;
    while i < bytes.len() {
        let b = bytes[i];
        if in_trailer {
            out.push(b);
            i += 1;
            continue;
        }
        if in_string {
            out.push(b);
            if b == b'\\' && i + 1 < bytes.len() {
                out.push(bytes[i + 1]);
                i += 2;
                continue;
            }
            if b == b'"' {
                in_string = false;
            }
            i += 1;
            continue;
        }
        if b == b'"' {
            in_string = true;
            out.push(b'"');
            i += 1;
            continue;
        }
        // Detect a trailer start: `  ; `.
        if b == b' '
            && i + 3 < bytes.len()
            && bytes[i + 1] == b' '
            && bytes[i + 2] == b';'
            && bytes[i + 3] == b' '
        {
            in_trailer = true;
            out.extend_from_slice("  ; ".as_bytes());
            i += 4;
            continue;
        }
        // Identifier start?
        if b.is_ascii_alphabetic() || b == b'_' {
            let start = i;
            while i < bytes.len() && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                i += 1;
            }
            let token = &line[start..i];
            // Parameterised macro call? `name(...)` where
            // `name` is in the macro table. The opening paren
            // must immediately follow the identifier.
            if let Some(macro_def) = macros.get(token)
                && i < bytes.len()
                && bytes[i] == b'('
            {
                let (args, args_consumed) = match split_macro_call_args(&line[i..]) {
                    Some(v) => v,
                    None => {
                        // Unterminated `(`: leave the
                        // token untouched and let the
                        // downstream parser complain.
                        out.extend_from_slice(token.as_bytes());
                        continue;
                    }
                };
                if args.len() != macro_def.params.len() {
                    return Err(ParseError::MacroParamCount {
                        line: line_no,
                        name: token.to_string(),
                        expected: macro_def.params.len(),
                        found: args.len(),
                    });
                }
                let mut local_defines = defines.clone();
                for (p, a) in macro_def.params.iter().zip(args.iter()) {
                    // Pre-expand the argument text against
                    // the outer defines/macros table so a
                    // `wrap(SLOT)` call where `SLOT` is a
                    // plain `%define` resolves before the
                    // param binding (avoids the recursive
                    // body never re-scanning the substituted
                    // text).
                    let expanded_arg = apply_defines(a.trim(), defines, macros, line_no)?;
                    local_defines.insert(p.clone(), expanded_arg);
                }
                // Expand the body with arg substitutions
                // applied via apply_defines (recursive call;
                // the empty macros table prevents infinite
                // recursion since the body cannot re-invoke
                // itself by name without an explicit
                // re-definition).
                let expanded =
                    apply_defines(&macro_def.body, &local_defines, &HashMap::new(), line_no)?;
                out.extend_from_slice(expanded.as_bytes());
                i += args_consumed;
                continue;
            }
            if let Some(replacement) = defines.get(token) {
                out.extend_from_slice(replacement.as_bytes());
            } else {
                out.extend_from_slice(token.as_bytes());
            }
            continue;
        }
        out.push(b);
        i += 1;
    }
    Ok(String::from_utf8_lossy(&out).into_owned())
}

/// Parse the parenthesised argument list of a parameterised
/// macro call. `s` starts with `(`. Returns `Some((args,
/// bytes_consumed))` where `bytes_consumed` includes the
/// opening and closing parens. Splits arguments on top-level
/// commas (not inside nested parens or quoted strings).
/// Returns `None` for an unterminated call.
fn split_macro_call_args(s: &str) -> Option<(Vec<String>, usize)> {
    let bytes = s.as_bytes();
    if bytes.is_empty() || bytes[0] != b'(' {
        return None;
    }
    let text = |raw: &[u8]| String::from_utf8_lossy(raw).trim().to_string();
    let mut depth = 0i32;
    let mut in_string = false;
    let mut args: Vec<String> = Vec::new();
    let mut current: Vec<u8> = Vec::new();
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        if in_string {
            current.push(b);
            if b == b'\\' && i + 1 < bytes.len() {
                current.push(bytes[i + 1]);
                i += 2;
                continue;
            }
            if b == b'"' {
                in_string = false;
            }
            i += 1;
            continue;
        }
        match b {
            b'"' => {
                in_string = true;
                current.push(b'"');
            }
            b'(' => {
                depth += 1;
                if depth > 1 {
                    current.push(b'(');
                }
            }
            b')' => {
                depth -= 1;
                if depth == 0 {
                    let trimmed = text(&current);
                    if !(trimmed.is_empty() && args.is_empty()) {
                        args.push(trimmed);
                    }
                    return Some((args, i + 1));
                } else {
                    current.push(b')');
                }
            }
            b',' if depth == 1 => {
                args.push(text(&current));
                current.clear();
            }
            _ => current.push(b),
        }
        i += 1;
    }
    None
}

fn parse_hex_byte(s: &str) -> Option<u8> {
    if s.len() != 2 {
        return None;
    }
    u8::from_str_radix(s, 16).ok()
}

/// Top-level preprocessor pass. Recognises four directive
/// shapes:
///
/// - `%define <name> <replacement>`: register a token
///   substitution applied to all subsequent non-directive
///   lines.
/// - `%define <name>(<args>) <body>`: register a parameterised
///   macro. Calls of the form `<name>(actual1, actual2)` at
///   identifier positions expand to `<body>` with `<args>`
///   substituted (v0.7.0+).
/// - `%search-tail <hex-bytes>`: queue raw_tail bytes that
///   will attach to the *next* instruction line (the same
///   role the `; raw_tail=HEX` trailer comment plays for the
///   disassembler-emitted form).
/// - `@include "path/file.asm"`: textually include another
///   file relative to `include_root`. Circular-include guard
///   tracks each included path canonically; depth is capped
///   by [`INCLUDE_DEPTH_LIMIT`] (v0.7.0+).
///
/// Lines are blank-replaced (not removed) so line numbers in
/// caret errors continue to match the source the user wrote.
/// Included files contribute additional lines beyond the
/// top-level source; their content is inserted at the
/// `@include` site and the post-expansion buffer is what the
/// instruction-parsing stage sees.
fn preprocess(input: &str, include_root: &std::path::Path) -> Result<Preprocessed> {
    let mut defines: HashMap<String, String> = HashMap::new();
    let mut macros: HashMap<String, ParamMacro> = HashMap::new();
    let mut search_tail_attachments: HashMap<usize, Vec<u8>> = HashMap::new();
    let mut pending_tail: Option<Vec<u8>> = None;
    let mut out_lines: Vec<String> = Vec::new();
    let mut visited: std::collections::HashSet<std::path::PathBuf> =
        std::collections::HashSet::new();

    preprocess_recursive(
        input,
        include_root,
        &mut defines,
        &mut macros,
        &mut search_tail_attachments,
        &mut pending_tail,
        &mut out_lines,
        &mut visited,
        /* depth */ 0,
    )?;
    if pending_tail.is_some() {
        return Err(ParseError::DanglingSearchTail {
            line: input.lines().count(),
        });
    }

    Ok(Preprocessed {
        text: out_lines.join("\n"),
        search_tail_attachments,
    })
}

#[allow(clippy::too_many_arguments)]
fn preprocess_recursive(
    input: &str,
    include_root: &std::path::Path,
    defines: &mut HashMap<String, String>,
    macros: &mut HashMap<String, ParamMacro>,
    search_tail_attachments: &mut HashMap<usize, Vec<u8>>,
    pending_tail: &mut Option<Vec<u8>>,
    out_lines: &mut Vec<String>,
    visited: &mut std::collections::HashSet<std::path::PathBuf>,
    depth: usize,
) -> Result<()> {
    for (i, raw_line) in input.lines().enumerate() {
        let line_no = i + 1;
        let trimmed = raw_line.trim_start();
        if let Some(rest) = trimmed.strip_prefix("%define") {
            let body = rest.trim_start();
            // Parameterised form? `name(args...) body`.
            if let Some(paren_idx) = body.find('(') {
                let name = body[..paren_idx].trim();
                if !name.is_empty() && body[..paren_idx].find(char::is_whitespace).is_none() {
                    let after_open = &body[paren_idx + 1..];
                    let close_idx = match after_open.find(')') {
                        Some(c) => c,
                        None => {
                            return Err(ParseError::BadParamMacroSyntax { line: line_no });
                        }
                    };
                    let params_str = &after_open[..close_idx];
                    let macro_body = after_open[close_idx + 1..].trim();
                    if !is_valid_define_name(name) {
                        return Err(ParseError::BadDefineName {
                            line: line_no,
                            name: name.to_string(),
                        });
                    }
                    if defines.contains_key(name) || macros.contains_key(name) {
                        return Err(ParseError::DuplicateDefine {
                            line: line_no,
                            name: name.to_string(),
                        });
                    }
                    if macro_body.is_empty() {
                        return Err(ParseError::BadParamMacroSyntax { line: line_no });
                    }
                    let params: Vec<String> = if params_str.trim().is_empty() {
                        Vec::new()
                    } else {
                        params_str
                            .split(',')
                            .map(|p| p.trim().to_string())
                            .collect()
                    };
                    let mut seen: std::collections::HashSet<&str> =
                        std::collections::HashSet::new();
                    for p in &params {
                        if !is_valid_define_name(p) {
                            return Err(ParseError::BadDefineName {
                                line: line_no,
                                name: p.clone(),
                            });
                        }
                        if !seen.insert(p.as_str()) {
                            return Err(ParseError::DuplicateMacroParam {
                                line: line_no,
                                name: name.to_string(),
                                param: p.clone(),
                            });
                        }
                    }
                    macros.insert(
                        name.to_string(),
                        ParamMacro {
                            params,
                            body: macro_body.to_string(),
                        },
                    );
                    out_lines.push(String::new());
                    continue;
                }
            }
            // Plain form: `name replacement` on one line.
            let (name, replacement) = match body.find(char::is_whitespace) {
                Some(idx) => (&body[..idx], body[idx..].trim()),
                None => return Err(ParseError::BadDefineSyntax { line: line_no }),
            };
            if name.is_empty() || replacement.is_empty() {
                return Err(ParseError::BadDefineSyntax { line: line_no });
            }
            if !is_valid_define_name(name) {
                return Err(ParseError::BadDefineName {
                    line: line_no,
                    name: name.to_string(),
                });
            }
            if defines.contains_key(name) || macros.contains_key(name) {
                return Err(ParseError::DuplicateDefine {
                    line: line_no,
                    name: name.to_string(),
                });
            }
            defines.insert(name.to_string(), replacement.to_string());
            out_lines.push(String::new());
            continue;
        }
        if let Some(rest) = trimmed.strip_prefix("%search-tail") {
            let mut bytes = Vec::new();
            for tok in rest.split_whitespace() {
                match parse_hex_byte(tok) {
                    Some(b) => bytes.push(b),
                    None => {
                        return Err(ParseError::BadSearchTailSyntax { line: line_no });
                    }
                }
            }
            if bytes.is_empty() {
                return Err(ParseError::BadSearchTailSyntax { line: line_no });
            }
            if pending_tail.replace(bytes).is_some() {
                return Err(ParseError::StackedSearchTail { line: line_no });
            }
            out_lines.push(String::new());
            continue;
        }
        if let Some(rest) = trimmed.strip_prefix("@include") {
            let path_str = parse_quoted_include_path(rest)
                .ok_or(ParseError::BadIncludeSyntax { line: line_no })?;
            if depth >= INCLUDE_DEPTH_LIMIT {
                return Err(ParseError::IncludeDepthExceeded {
                    line: line_no,
                    path: path_str.clone(),
                    limit: INCLUDE_DEPTH_LIMIT,
                });
            }
            let resolved = include_root.join(&path_str);
            let canon = match std::fs::canonicalize(&resolved) {
                Ok(c) => c,
                Err(e) => {
                    return Err(ParseError::IncludeIo {
                        line: line_no,
                        path: path_str,
                        detail: e.to_string(),
                    });
                }
            };
            if !visited.insert(canon.clone()) {
                return Err(ParseError::CircularInclude {
                    line: line_no,
                    path: path_str,
                });
            }
            let body = std::fs::read_to_string(&canon).map_err(|e| ParseError::IncludeIo {
                line: line_no,
                path: path_str.clone(),
                detail: e.to_string(),
            })?;
            let nested_root = canon.parent().unwrap_or(include_root).to_path_buf();
            out_lines.push(String::new());
            preprocess_recursive(
                &body,
                &nested_root,
                defines,
                macros,
                search_tail_attachments,
                pending_tail,
                out_lines,
                visited,
                depth + 1,
            )?;
            visited.remove(&canon);
            continue;
        }

        // A comment line is copied as it is: a macro name in prose
        // is not a call.
        if trimmed.starts_with(';') {
            out_lines.push(raw_line.to_string());
            continue;
        }

        // Non-directive line. Apply `%define` substitution and
        // see whether this is the instruction line that the
        // pending `%search-tail` attaches to.
        let substituted = apply_defines(raw_line, defines, macros, line_no)?;
        let stripped = substituted.trim();
        let is_instruction = !stripped.is_empty()
            && !stripped.starts_with(';')
            && label_declaration(stripped).is_none()
            && leading_offset(stripped).is_some();
        if is_instruction && let Some(bytes) = pending_tail.take() {
            // Keyed by line in the expanded text, which is what the
            // instruction pass counts; `line_no` is this file's own.
            search_tail_attachments.insert(out_lines.len() + 1, bytes);
        }
        out_lines.push(substituted);
    }
    Ok(())
}

/// The 4-hex-digit offset an instruction line starts with.
fn leading_offset(line: &str) -> Option<usize> {
    usize::from_str_radix(line.get(..4)?, 16).ok()
}

fn parse_quoted_include_path(s: &str) -> Option<String> {
    let trimmed = s.trim();
    if !trimmed.starts_with('"') {
        return None;
    }
    let mut out = String::new();
    let mut chars = trimmed.chars().skip(1);
    while let Some(c) = chars.next() {
        match c {
            '"' => return Some(out),
            '\\' => out.push(chars.next()?),
            _ => out.push(c),
        }
    }
    None
}

/// Parse a text-format disassembly listing into a
/// [`DisasmResult`]. The result has `cfg = None` and
/// `cross_chunk_calls = []`; the parser builds an instruction
/// list, not a CFG.
///
/// Three passes:
/// 1. Preprocess: expand `%define` substitutions and capture
///    `%search-tail` directives. Directive lines are blank-
///    replaced (not removed) so line numbers in caret errors
///    still match the user's source.
/// 2. Pre-scan for `label_0xNNNN:` / `entry_0xNNNN[ (...)]:`
///    declarations; build a `name -> offset` map.
/// 3. Parse each instruction line. Branch-param tokens that
///    name a label resolve to `Immediate14 { value: offset }`.
///    Lines with a `; raw_tail=HEX` trailer or a preceding
///    `%search-tail` directive set the parsed Instruction's
///    `raw_tail` field.
///
/// A relative `@include` is looked up from the current directory;
/// use [`parse_with_root`] for a listing that was read from a file.
pub fn parse(input: &str) -> Result<DisasmResult> {
    parse_with_root(input, std::path::Path::new("."))
}

/// [`parse`], with relative `@include` paths looked up from
/// `include_root` (the folder of the listing's own file).
pub fn parse_with_root(input: &str, include_root: &std::path::Path) -> Result<DisasmResult> {
    parse_with(input, 0, include_root)
}

/// Detour assembly mode (docs/reference/detour-repairs.md section 3; issue
/// #19, the yuan-ti `AssembleMovable` shape). Parse `source` with
/// every declared label rebased by `base`: the detour body is
/// authored against base 0 (labels at their in-detour offsets), and
/// `assemble_movable(source, detour_start)` emits the same program
/// with each label word rewritten to `detour_start + label_offset`.
/// Numeric operands are literals and are NOT rebased; author
/// anything that must move as a label. Same source and base always
/// produce the same bytes. A rebased label landing past 0x7FFF hits
/// the encoder's `Immediate14OutOfRange` (the 15-bit JUMP reach).
pub fn assemble_movable(source: &str, base: usize) -> Result<DisasmResult> {
    parse_with(source, base, std::path::Path::new("."))
}

fn parse_with(
    input: &str,
    label_base: usize,
    include_root: &std::path::Path,
) -> Result<DisasmResult> {
    let processed = preprocess(input, include_root)?;
    let labels = collect_labels_with_base(&processed.text, label_base)?;
    let mut instructions: Vec<Instruction> = Vec::new();
    let mut total_bytes = 0usize;
    for (i, raw_line) in processed.text.lines().enumerate() {
        let line_no = i + 1;
        let line = raw_line.trim_end();
        if line.is_empty() {
            continue;
        }
        if line.trim_start().starts_with(';') {
            // Standalone comment / footer line; not attached to
            // an instruction (we strip per-instruction trailers
            // separately).
            continue;
        }
        if label_declaration(line).is_some() {
            // Label declaration line; collected by the pre-scan,
            // no semantic effect on the instruction stream.
            continue;
        }
        let mut instr = parse_instruction_line(line, line_no, &labels)?;
        if let Some(tail) = processed.search_tail_attachments.get(&line_no) {
            if instr.raw_tail.is_some() {
                return Err(ParseError::DuplicateSearchTail { line: line_no });
            }
            instr.raw_tail = Some(tail.clone());
        }
        instr.length = instruction_length(&instr);
        total_bytes += instr.length;
        instructions.push(instr);
    }
    Ok(DisasmResult {
        instructions,
        bytes_consumed: total_bytes,
        total_bytes,
        aligned: true,
        cfg: None,
        cross_chunk_calls: Vec::new(),
    })
}

/// The name a label line declares: `name:` or `name (note):`. Any
/// other line that ends in a colon, such as an instruction with a
/// `; TODO:` comment, is not a label.
fn label_declaration(line: &str) -> Option<&str> {
    let head = line.trim().strip_suffix(':')?;
    let (name, note) = head.split_once(' ').unwrap_or((head, "()"));
    let is_note = note.starts_with('(') && note.ends_with(')');
    (is_note && is_valid_label_ident(name)).then_some(name)
}

/// Pre-scan pass: find every label line and record its byte
/// offset. v0.4.0 accepts arbitrary user-chosen labels in addition to the
/// `label_0xNNNN` / `entry_0xNNNN[ (function_name)]:` shapes
/// `gpl-disasm` emits.
///
/// The byte offset for a user-chosen label is the offset of the
/// instruction that follows it. Several labels may share one.
/// For `label_0xNNNN:` and `entry_0xNNNN:` the offset is the
/// hex value baked into the name; this is faithful to what
/// `gpl-disasm` emits.
///
/// Names that collide with binary operator words (`and`, `or`)
/// or variable shorts (`GNUM`, `LSTR`, ...) are rejected, since
/// they'd ambiguate with branch-param tokens during parsing.
/// `base` is the movable-assembly rebase (see [`assemble_movable`]):
/// both self-encoding `label_0x` names and user-chosen labels
/// resolve to their in-source offset plus `base`.
fn collect_labels_with_base(input: &str, base: usize) -> Result<HashMap<String, usize>> {
    let mut out: HashMap<String, usize> = HashMap::new();
    let mut pending: Vec<(usize, String)> = Vec::new();

    for (i, raw_line) in input.lines().enumerate() {
        let line = raw_line.trim();

        if let Some(bare) = label_declaration(line) {
            if bare.starts_with("label_0x") || bare.starts_with("entry_0x") {
                // Self-encoding offset; trust the hex.
                let hex_len = bare.len() - "label_0x".len();
                if hex_len > 0
                    && hex_len <= 4
                    && let Ok(offset) = usize::from_str_radix(&bare[bare.len() - hex_len..], 16)
                {
                    out.insert(bare.to_string(), offset + base);
                }
            } else {
                // User-chosen label; will be bound to the
                // offset of the next instruction line.
                pending.push((i + 1, bare.to_string()));
            }
            continue;
        }

        // An instruction line gives the waiting labels its offset.
        if !line.starts_with(';')
            && let Some(offset) = leading_offset(line)
        {
            for (_, name) in pending.drain(..) {
                out.insert(name, offset + base);
            }
        }
    }
    match pending.into_iter().next() {
        Some((line, name)) => Err(ParseError::DanglingLabel { line, name }),
        None => Ok(out),
    }
}

fn is_valid_label_ident(s: &str) -> bool {
    if s.is_empty() {
        return false;
    }
    let bytes = s.as_bytes();
    if !(bytes[0].is_ascii_alphabetic() || bytes[0] == b'_') {
        return false;
    }
    if !s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
        return false;
    }
    // Disallow names that collide with token-vocabulary words
    // the param parser already recognises (operators, special
    // tokens, variable shorts).
    !matches!(
        s,
        "and"
            | "or"
            | "INTRODUCE"
            | "UNCOMPRESSED"
            | "ACCM_ERROR"
            | "IMMED_WORD_UNIMPL"
            | "NAME"
            | "RETVAL"
            | "COMPLEX"
            | "ACCUM"
            | "GBYTE"
            | "LBYTE"
            | "GNAME"
            | "LNAME"
            | "GSTR"
            | "LSTR"
            | "GNUM"
            | "LNUM"
            | "GBN"
            | "LBN"
            | "GF"
            | "LF"
    )
}

fn parse_instruction_line(
    line: &str,
    line_no: usize,
    labels: &HashMap<String, usize>,
) -> Result<Instruction> {
    // Layout: "OOOO  HH  MNEMONIC               <params>  ; trailer"
    //         0   4 6  8 10                     (variable)
    // The mnemonic field is left-padded to 22 chars (gpl-disasm's
    // Display impl): `{:04x}  {:02x}  {:<22}`. After that, params
    // start with the literal two-space separator `"  "`.
    if line.len() < 10 {
        return Err(ParseError::MissingOffset { line: line_no });
    }
    // `get` rather than slicing: a multi-byte character can straddle
    // any of these columns.
    let field = |from: usize, to: usize| line.get(from..to).unwrap_or("not ASCII");
    let offset = leading_offset(line).ok_or_else(|| ParseError::BadOffset {
        line: line_no,
        got: line.chars().take(4).collect(),
    })?;
    if field(4, 6) != "  " {
        return Err(ParseError::MissingOffset { line: line_no });
    }
    let opcode = u8::from_str_radix(field(6, 8), 16).map_err(|_| ParseError::BadOpcode {
        line: line_no,
        got: line.chars().skip(6).take(2).collect(),
    })?;
    if field(8, 10) != "  " {
        return Err(ParseError::MissingOpcode { line: line_no });
    }

    // The mnemonic + params area is the rest of the line (column 10
    // is a boundary: the bytes before it are spaces).
    let rest = &line[10..];
    // Strip the comment trailer (best-effort / string-run /
    // raw_tail). GPL strings can contain `;` but our string
    // tokens are in escaped form (`\"` surrounds them), so we
    // split conservatively by looking for `  ; ` outside of
    // quoted regions.
    let (params_area, trailer) = split_trailer(rest);
    let raw_tail = trailer.and_then(parse_raw_tail_trailer);
    let params_str = split_mnemonic(params_area);
    let params = if params_str.is_empty() {
        vec![]
    } else {
        parse_params(params_str, line_no, labels)?
    };
    check_param_count(opcode, params.len(), line_no)?;

    Ok(Instruction {
        offset,
        length: 0, // set by the caller, once any %search-tail is attached
        opcode,
        mnemonic: opcode_name(opcode).map(Cow::Borrowed),
        params,
        // gpl-disasm's mark for an instruction it could not read in full.
        best_effort: trailer
            .is_some_and(|t| t.trim() == "best-effort" || t.starts_with(" best-effort  ;")),
        string_run: None,
        raw_tail,
        request_name: None,
    })
}

/// The params part of `MNEMONIC  PARAMS`. The renderer pads the
/// mnemonic to 22 columns and adds two spaces, so the first double
/// space ends it at any width, including in a hand-written line
/// without padding. A mnemonic itself has only single spaces.
fn split_mnemonic(area: &str) -> &str {
    if let Some(end) = area.find("  ") {
        return area[end..].trim();
    }
    // One space before params that start right at the old column.
    match area.split_at_checked(22) {
        Some((mnemonic, params)) if mnemonic.ends_with(' ') => params.trim(),
        _ => "",
    }
}

/// Parse a `; raw_tail=HEX` trailer's hex payload into bytes.
/// Returns `None` for trailers that aren't a raw_tail
/// annotation (e.g. `best-effort`, `"string"`).
fn parse_raw_tail_trailer(trailer: &str) -> Option<Vec<u8>> {
    parse_hex_run(trailer.trim_start().strip_prefix("raw_tail=")?)
}

/// The bytes of the hex digits `hex` starts with, or `None` if there
/// are none or an odd number.
fn parse_hex_run(hex: &str) -> Option<Vec<u8>> {
    let end = hex
        .find(|c: char| !c.is_ascii_hexdigit())
        .unwrap_or(hex.len());
    let hex = &hex[..end];
    if hex.is_empty() || hex.len() % 2 != 0 {
        return None;
    }
    let mut out = Vec::with_capacity(hex.len() / 2);
    for i in (0..hex.len()).step_by(2) {
        out.push(u8::from_str_radix(&hex[i..i + 2], 16).ok()?);
    }
    Some(out)
}

/// Split a line's "rest" portion into (params_area, trailer)
/// using the `"  ; "` marker. Quoted strings inside the params
/// area can contain `;`, but the escape rules mean `"` is
/// represented as `\"` inside the string content; a literal
/// closing `"` always marks the end of a token. So we can scan
/// linearly, tracking whether we're inside a string token.
fn split_trailer(rest: &str) -> (&str, Option<&str>) {
    let bytes = rest.as_bytes();
    let mut in_string = false;
    let mut i = 0;
    while i < bytes.len() {
        let b = bytes[i];
        if b == b'\\' && in_string && i + 1 < bytes.len() {
            i += 2;
            continue;
        }
        if b == b'"' {
            in_string = !in_string;
        } else if !in_string && b == b';' && i >= 2 && bytes[i - 2] == b' ' && bytes[i - 1] == b' '
        {
            return (&rest[..i - 2], Some(&rest[i + 1..]));
        }
        i += 1;
    }
    (rest, None)
}

/// An instruction's encoded length. For one the encoder refuses (the
/// error surfaces when the program is encoded) it is the length of
/// the part before the refusal.
fn instruction_length(instr: &Instruction) -> usize {
    let mut buf = Vec::new();
    let _ = crate::encode_instruction(&mut buf, instr);
    buf.len()
}

/// Parse the params region of an instruction line. Splits on
/// commas at the top level (not inside parens, quotes, or brackets)
/// then parses each part as a single param (a sequence of
/// Expression tokens).
fn parse_params(
    s: &str,
    line_no: usize,
    labels: &HashMap<String, usize>,
) -> Result<Vec<Vec<Expression>>> {
    split_top_level_commas(s)
        .into_iter()
        .map(|part| {
            let tokens = parse_param_tokens(part.trim(), line_no, labels)?;
            if tokens.is_empty() {
                return Err(ParseError::BadExpression {
                    line: line_no,
                    position: s.to_string(),
                    detail: "a param is empty".to_string(),
                });
            }
            Ok(tokens)
        })
        .collect()
}

/// Refuse a param count the opcode cannot have, so a param lost to a
/// typo is an error rather than a shorter instruction.
fn check_param_count(opcode: u8, found: usize, line_no: usize) -> Result<()> {
    if opcode > MAX_KNOWN_OPCODE {
        return Ok(()); // the encoder refuses the opcode itself
    }
    let (ok, expected) = match param_spec(opcode) {
        ParamSpec::None => (found == 0, "0".to_string()),
        ParamSpec::Fixed(n) => (found == n as usize, n.to_string()),
        ParamSpec::Log => (found == 1, "1".to_string()),
        ParamSpec::LoadVar | ParamSpec::SetRecord => (found == 2, "2".to_string()),
        ParamSpec::Menu => (found % 3 == 1, "a title plus 3 per item".to_string()),
        // The bytes after param 0 live in raw_tail, which the encoder
        // requires; the listing shows some of them as extra params.
        ParamSpec::Search => (found >= 1, "at least 1".to_string()),
        ParamSpec::Custom => {
            return Err(ParseError::UnsupportedOpcode {
                line: line_no,
                opcode,
                mnemonic: opcode_name(opcode).unwrap_or("?").to_string(),
                reason: "Custom-shape opcodes are not modelled (no decoder case to invert)",
            });
        }
    };
    if ok {
        return Ok(());
    }
    Err(ParseError::ParamCount {
        line: line_no,
        opcode,
        expected,
        found,
    })
}

/// Split `s` on `", "` at the top level (not inside parens,
/// brackets, or quoted strings). A comma at the end is followed by an
/// empty part, so the callers can refuse it.
fn split_top_level_commas(s: &str) -> Vec<&str> {
    let bytes = s.as_bytes();
    let mut parts: Vec<&str> = Vec::new();
    let mut depth_paren = 0i32;
    let mut depth_bracket = 0i32;
    let mut in_string = false;
    let mut start = 0usize;
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        if in_string {
            if b == b'\\' && i + 1 < bytes.len() {
                i += 2;
                continue;
            }
            if b == b'"' {
                in_string = false;
            }
            i += 1;
            continue;
        }
        match b {
            b'"' => in_string = true,
            b'(' => depth_paren += 1,
            b')' => depth_paren -= 1,
            b'[' => depth_bracket += 1,
            b']' => depth_bracket -= 1,
            b',' if depth_paren <= 0 && depth_bracket <= 0 => {
                parts.push(&s[start..i]);
                // Skip the space after the comma if present.
                let mut next = i + 1;
                while next < bytes.len() && bytes[next] == b' ' {
                    next += 1;
                }
                start = next;
                i = next;
                continue;
            }
            _ => {}
        }
        i += 1;
    }
    parts.push(&s[start..]);
    parts
}

/// Parse a single parameter — a sequence of [`Expression`]
/// tokens — from its rendered form.
fn parse_param_tokens(
    s: &str,
    line_no: usize,
    labels: &HashMap<String, usize>,
) -> Result<Vec<Expression>> {
    let mut tokens = Vec::new();
    let mut rest = s;
    // `prev_was_value` mirrors the renderer's tracking of the
    // same name. When true, the next `-DIGIT` is an operator
    // followed by a positive value, NOT a signed literal. (Inside
    // the unspaced RetVal rendering, `GNAME[33]-2i8` is three
    // tokens; with a leading space it'd be `GNAME[33] - 2i8`.)
    let mut prev_was_value = false;
    while !rest.is_empty() {
        rest = rest.trim_start();
        if rest.is_empty() {
            break;
        }
        let (tok, consumed) = parse_one_expression(rest, line_no, labels, prev_was_value)?;
        let is_open = matches!(tok, Expression::OpenParen);
        let is_op = matches!(tok, Expression::BinaryOp { .. });
        prev_was_value = !is_open && !is_op;
        tokens.push(tok);
        rest = &rest[consumed..];
    }
    Ok(tokens)
}

/// Parse a single Expression token; return it plus the byte
/// count of `s` consumed.
fn parse_one_expression(
    s: &str,
    line_no: usize,
    labels: &HashMap<String, usize>,
    prev_was_value: bool,
) -> Result<(Expression, usize)> {
    let bytes = s.as_bytes();
    if bytes.is_empty() {
        return Err(ParseError::BadExpression {
            line: line_no,
            position: "<eof>".to_string(),
            detail: "empty".to_string(),
        });
    }

    // Single-byte tokens first.
    if bytes[0] == b'(' {
        return Ok((Expression::OpenParen, 1));
    }
    if bytes[0] == b')' {
        return Ok((Expression::CloseParen, 1));
    }

    // Binary operators (rendered between values with surrounding
    // spaces; trimmed input may start with the symbol).
    if let Some((op, n)) = try_parse_binary_op(s, prev_was_value) {
        return Ok((Expression::BinaryOp { op }, n));
    }

    // Variable: SHORT[id] or SHORT+[id] or the decorated form
    // SHORT[id (NAME)] / SHORT+[id (NAME)] emitted by
    // gpl-disasm v0.5.0+ when a `syms/variables.toml` entry
    // is loaded. The decoration is round-trippable: gpl-asm
    // parses it back, discards the annotation (it's
    // documentation, not encoding), and reconstructs the
    // dispatch byte from `var_kind` + `id` + `extended`.
    // Plain `SHORT[id]` keeps working unchanged.
    if let Some((vk, extended, id, n)) = try_parse_variable(s) {
        return Ok((
            Expression::Variable {
                var_kind: vk,
                id,
                extended,
                name: None,
            },
            n,
        ));
    }

    // Label-form branch target: any identifier present in the
    // pre-scanned labels map resolves to an `Immediate14` with
    // the target byte offset.
    if let Some((tok, n)) = try_parse_label_ref(s, labels) {
        return Ok((tok, n));
    }

    // String literals start with `"`.
    if bytes[0] == b'"' {
        return parse_compressed_string(s, line_no);
    }

    // INTRODUCE / UNCOMPRESSED markers.
    if let Some(rest) = s.strip_prefix("INTRODUCE") {
        return Ok((
            Expression::ImmediateString {
                sub_type: StringSubType::Introduce,
                value: "<active_character_name>".to_string(),
            },
            s.len() - rest.len(),
        ));
    }
    if let Some(rest) = s.strip_prefix("UNCOMPRESSED") {
        return Ok((
            Expression::ImmediateString {
                sub_type: StringSubType::Uncompressed,
                value: "<uncompressed; decoder not implemented>".to_string(),
            },
            s.len() - rest.len(),
        ));
    }
    if let Some(rest) = s.strip_prefix("ACCM_ERROR") {
        return Ok((Expression::AccmError, s.len() - rest.len()));
    }
    if let Some(rest) = s.strip_prefix("IMMED_WORD_UNIMPL") {
        return Ok((Expression::ImmediWordUnimplemented, s.len() - rest.len()));
    }

    // NAME(value)
    if let Some(rest) = s.strip_prefix("NAME(") {
        let end = rest.find(')').ok_or_else(|| ParseError::BadExpression {
            line: line_no,
            position: s.chars().take(20).collect(),
            detail: "unterminated NAME(...)".to_string(),
        })?;
        let value: i32 = rest[..end].parse().map_err(|e| ParseError::BadExpression {
            line: line_no,
            position: rest[..end].to_string(),
            detail: format!("NAME value: {e}"),
        })?;
        return Ok((
            Expression::ImmediateName { value },
            s.len() - rest.len() + end + 1,
        ));
    }

    // RETVAL(mnemonic params)
    if let Some(after_open) = s.strip_prefix("RETVAL(") {
        return parse_retval(s, after_open, line_no, labels);
    }

    // COMPLEX(0xNN, ctx, depth=D, [e0,e1,...])
    if let Some(after_open) = s.strip_prefix("COMPLEX(") {
        return parse_complex(s, after_open, line_no);
    }

    // (Variable parsing now happens earlier in this function;
    // see above. The two arms must agree on order.)

    // ??0xNN unknown.
    if let Some(rest) = s.strip_prefix("??0x") {
        let hex: String = rest.chars().take(2).collect();
        let byte = u8::from_str_radix(&hex, 16).map_err(|e| ParseError::BadExpression {
            line: line_no,
            position: hex.clone(),
            detail: format!("Unknown byte: {e}"),
        })?;
        return Ok((
            Expression::Unknown { byte },
            s.len() - rest.len() + hex.len(),
        ));
    }

    // Integer immediates: try BigNum (i32), then Byte (i8), then 14-bit.
    parse_integer_immediate(s, line_no)
}

fn parse_compressed_string(s: &str, line_no: usize) -> Result<(Expression, usize)> {
    // Walk forward unescaping until we hit the closing `"`.
    let bytes = s.as_bytes();
    if bytes[0] != b'"' {
        return Err(ParseError::BadExpression {
            line: line_no,
            position: s.chars().take(8).collect(),
            detail: "string literal must start with \"".to_string(),
        });
    }
    let mut value = String::new();
    let mut i = 1usize;
    while i < bytes.len() {
        let b = bytes[i];
        if b == b'\\' && i + 1 < bytes.len() {
            let nx = bytes[i + 1];
            let ch = match nx {
                b'\\' => '\\',
                b'\"' => '"',
                b'n' => '\n',
                b'r' => '\r',
                b't' => '\t',
                b'x' if i + 3 < bytes.len() => {
                    let hex = s.get(i + 2..i + 4).unwrap_or("not ASCII");
                    let v = u8::from_str_radix(hex, 16).map_err(|e| ParseError::BadExpression {
                        line: line_no,
                        position: hex.to_string(),
                        detail: format!("string \\x escape: {e}"),
                    })?;
                    value.push(v as char);
                    i += 4;
                    continue;
                }
                other => {
                    return Err(ParseError::BadExpression {
                        line: line_no,
                        position: format!("\\{}", other as char),
                        detail: "unknown escape".to_string(),
                    });
                }
            };
            value.push(ch);
            i += 2;
            continue;
        }
        if b == b'"' {
            // Closing quote.
            return Ok((
                Expression::ImmediateString {
                    sub_type: StringSubType::Compressed,
                    value,
                },
                i + 1,
            ));
        }
        // Multi-byte UTF-8: take whole codepoint.
        let ch_start = i;
        let ch = s[ch_start..]
            .chars()
            .next()
            .ok_or_else(|| ParseError::BadExpression {
                line: line_no,
                position: s.chars().take(8).collect(),
                detail: "unexpected end inside string".to_string(),
            })?;
        value.push(ch);
        i += ch.len_utf8();
    }
    Err(ParseError::BadExpression {
        line: line_no,
        position: s.chars().take(20).collect(),
        detail: "unterminated string literal".to_string(),
    })
}

/// What precedes the `)` that closes a parenthesis opened just before
/// `body`; parentheses in strings do not count.
fn until_closing_paren(body: &str) -> Option<&str> {
    let bytes = body.as_bytes();
    let mut depth = 1i32;
    let mut in_string = false;
    let mut i = 0usize;
    while i < bytes.len() {
        match bytes[i] {
            b'\\' if in_string => i += 1,
            b'"' => in_string = !in_string,
            b'(' if !in_string => depth += 1,
            b')' if !in_string => {
                depth -= 1;
                if depth == 0 {
                    return Some(&body[..i]);
                }
            }
            _ => {}
        }
        i += 1;
    }
    None
}

fn parse_retval(
    s: &str,
    body: &str,
    line_no: usize,
    labels: &HashMap<String, usize>,
) -> Result<(Expression, usize)> {
    // body starts after `RETVAL(`. The first whitespace-delimited
    // token is the mnemonic (e.g. "gpl rand"), then optional
    // space-separated args. We need to find the matching `)`.
    // The mnemonic itself contains spaces, so we can't split on
    // whitespace naively.
    //
    // gpl-disasm's Display emits: RETVAL(MNEMONIC [param0_tokens
    // separated by spaces][, param1_tokens][, ...])
    //
    // We scan to find the matching `)` (tracking paren depth +
    // string state), then split the contents into mnemonic +
    // params.
    if let Some(inner) = until_closing_paren(body) {
        let consumed = s.len() - body.len() + inner.len() + 1;
        return parse_retval_inner(inner, consumed, line_no, labels);
    }
    Err(ParseError::BadExpression {
        line: line_no,
        position: s.chars().take(20).collect(),
        detail: "unterminated RETVAL(...)".to_string(),
    })
}

fn parse_retval_inner(
    inner: &str,
    consumed: usize,
    line_no: usize,
    labels: &HashMap<String, usize>,
) -> Result<(Expression, usize)> {
    // Find the mnemonic: the longest prefix of `inner` that
    // matches an `OPCODES[i]` entry. We try every opcode name in
    // order from longest to shortest and pick the first match.
    let mut indexed_names: Vec<(usize, &&str)> = OPCODES.iter().enumerate().collect();
    indexed_names.sort_by_key(|&(_, name)| std::cmp::Reverse(name.len()));
    let mut found: Option<(u8, usize)> = None;
    for (idx, name) in &indexed_names {
        if inner.starts_with(*name) {
            let next = inner.len() > name.len();
            let next_is_sep = if next {
                let c = inner.as_bytes()[name.len()];
                c == b' ' || c == b','
            } else {
                true
            };
            if next_is_sep {
                found = Some((*idx as u8, name.len()));
                break;
            }
        }
    }
    let (inner_opcode, name_len) = found.ok_or_else(|| ParseError::BadExpression {
        line: line_no,
        position: inner.chars().take(30).collect(),
        detail: "RETVAL mnemonic doesn't match any OPCODES entry".to_string(),
    })?;

    // After the mnemonic, there may be a single space + the
    // params. The renderer writes " " before the first param-
    // token and ", " between params. For nested `gpl_search`,
    // a ` raw_tail=HEX` sentinel may appear after the params
    // (gpl-disasm v0.4.6+); split that off first.
    let after_mn = &inner[name_len..];
    let (params_part, inner_raw_tail) = split_retval_raw_tail(after_mn);
    let params_str = params_part.trim_start();
    let inner_params = if params_str.is_empty() {
        vec![]
    } else {
        parse_params(params_str, line_no, labels)?
    };
    check_param_count(inner_opcode, inner_params.len(), line_no)?;
    Ok((
        Expression::RetVal {
            inner_opcode,
            inner_mnemonic: opcode_name(inner_opcode).map(Cow::Borrowed),
            inner_params,
            inner_raw_tail,
        },
        consumed,
    ))
}

/// Split a RETVAL's inner content (after the mnemonic) into
/// `(params_part, Option<inner_raw_tail>)`. The sentinel is
/// ` raw_tail=HEX`, appearing at the end after the params.
fn split_retval_raw_tail(after_mn: &str) -> (&str, Option<Vec<u8>>) {
    let Some(marker_idx) = after_mn.rfind(" raw_tail=") else {
        return (after_mn, None);
    };
    match parse_hex_run(&after_mn[marker_idx + " raw_tail=".len()..]) {
        Some(bytes) => (&after_mn[..marker_idx], Some(bytes)),
        None => (after_mn, None),
    }
}

fn parse_complex(s: &str, body: &str, line_no: usize) -> Result<(Expression, usize)> {
    // body starts after `COMPLEX(`. Format:
    //   0xTT, CTX, depth=D[, [E0,E1,...]]
    // Find matching `)`.
    if let Some(inner) = until_closing_paren(body) {
        let consumed = s.len() - body.len() + inner.len() + 1;
        return parse_complex_inner(inner, consumed, line_no);
    }
    Err(ParseError::BadExpression {
        line: line_no,
        position: s.chars().take(20).collect(),
        detail: "unterminated COMPLEX(...)".to_string(),
    })
}

fn parse_complex_inner(
    inner: &str,
    consumed: usize,
    line_no: usize,
) -> Result<(Expression, usize)> {
    // Split on top-level commas.
    let parts: Vec<&str> = split_top_level_commas(inner)
        .into_iter()
        .map(str::trim)
        .collect();
    if !(3..=4).contains(&parts.len()) {
        return Err(ParseError::BadExpression {
            line: line_no,
            position: inner.to_string(),
            detail: "COMPLEX needs tag, ctx, depth and at most one [..] list".to_string(),
        });
    }
    // tag = "0xTT"
    let tag_str = parts[0]
        .strip_prefix("0x")
        .ok_or_else(|| ParseError::BadExpression {
            line: line_no,
            position: parts[0].to_string(),
            detail: "COMPLEX tag missing 0x prefix".to_string(),
        })?;
    let tag = u8::from_str_radix(tag_str, 16).map_err(|e| ParseError::BadExpression {
        line: line_no,
        position: tag_str.to_string(),
        detail: format!("COMPLEX tag: {e}"),
    })?;
    // ctx = "POV" | "ACTIVE" | "PASSIVE" | "OTHER" | "OTHER1" |
    // "THING" | "id={N}", or "?" for a tag the listing cannot name
    let obj_name: i32 = match parts[1] {
        "POV" => 0x8025_u32 as i32,
        "ACTIVE" => 0x8026_u32 as i32,
        "PASSIVE" => 0x8027_u32 as i32,
        "OTHER" => 0x8028_u32 as i32,
        "THING" => 0x802B_u32 as i32,
        "OTHER1" => 0x802C_u32 as i32,
        "?" => {
            return Err(ParseError::BadExpression {
                line: line_no,
                position: "?".to_string(),
                detail: "the listing does not say which object this is; use the JSON form"
                    .to_string(),
            });
        }
        other => {
            let body = other
                .strip_prefix("id=")
                .ok_or_else(|| ParseError::BadExpression {
                    line: line_no,
                    position: other.to_string(),
                    detail: "COMPLEX ctx unknown".to_string(),
                })?;
            body.parse::<i32>().map_err(|e| ParseError::BadExpression {
                line: line_no,
                position: body.to_string(),
                detail: format!("COMPLEX id: {e}"),
            })?
        }
    };
    // depth=N
    let depth_str = parts[2]
        .strip_prefix("depth=")
        .ok_or_else(|| ParseError::BadExpression {
            line: line_no,
            position: parts[2].to_string(),
            detail: "COMPLEX expects depth=N".to_string(),
        })?;
    let depth: u8 = depth_str.parse().map_err(|e| ParseError::BadExpression {
        line: line_no,
        position: depth_str.to_string(),
        detail: format!("COMPLEX depth: {e}"),
    })?;
    // elements (optional): "[E0,E1,...]"
    let elements: Vec<u8> = if parts.len() > 3 {
        let inside = parts[3]
            .strip_prefix('[')
            .and_then(|s| s.strip_suffix(']'))
            .ok_or_else(|| ParseError::BadExpression {
                line: line_no,
                position: parts[3].to_string(),
                detail: "COMPLEX elements need [..] wrapping".to_string(),
            })?;
        let mut out = Vec::new();
        for e in inside.split(',') {
            let e = e.trim();
            if e.is_empty() {
                continue;
            }
            out.push(e.parse::<u8>().map_err(|err| ParseError::BadExpression {
                line: line_no,
                position: e.to_string(),
                detail: format!("COMPLEX element: {err}"),
            })?);
        }
        out
    } else {
        Vec::new()
    };
    Ok((
        Expression::ComplexAccess {
            tag,
            obj_name,
            depth,
            elements,
        },
        consumed,
    ))
}

/// Match an identifier token at the start of `s` and resolve
/// it through `labels`. v0.4.0 accepts any user-chosen
/// identifier in addition to the `label_0xNNNN` / `entry_0xNNNN`
/// shapes `gpl-disasm` emits.
fn try_parse_label_ref(s: &str, labels: &HashMap<String, usize>) -> Option<(Expression, usize)> {
    let bytes = s.as_bytes();
    if bytes.is_empty() {
        return None;
    }
    // Identifier head: letter or underscore.
    if !(bytes[0].is_ascii_alphabetic() || bytes[0] == b'_') {
        return None;
    }
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        if b.is_ascii_alphanumeric() || b == b'_' {
            i += 1;
        } else {
            break;
        }
    }
    let name = &s[..i];
    let offset = labels.get(name).copied()?;
    let value: u16 = offset.try_into().ok()?;
    Some((Expression::Immediate14 { value }, i))
}

fn try_parse_binary_op(s: &str, prev_was_value: bool) -> Option<(Op, usize)> {
    // Multi-char operators first (longest match wins).
    let candidates: &[(&str, Op)] = &[
        // Longest first to avoid prefix collisions: `&~` (Bclr)
        // must beat `&` (Band).
        ("&~", Op::Bclr),
        (">=", Op::GreaterEqual),
        ("<=", Op::LessEqual),
        ("==", Op::Equal),
        ("!=", Op::NotEqual),
        ("and", Op::And),
        ("or", Op::Or),
        ("+", Op::Add),
        ("-", Op::Minus),
        ("*", Op::Times),
        ("/", Op::Divide),
        (">", Op::Greater),
        ("<", Op::Less),
        ("&", Op::Band),
        ("|", Op::Bor),
    ];
    for (sym, op) in candidates {
        if let Some(rest) = s.strip_prefix(sym) {
            // `+` and `-` can also be the sign on a signed integer
            // literal (`-10i32`). Disambiguate by requiring a
            // trailing space (the top-level renderer wraps every
            // op in ` {op} `; a sign on an integer has the digit
            // immediately after). The RetVal Display impl in
            // `gpl-disasm` doesn't wrap ops in spaces, so for the
            // unambiguous operators (`==`, `<`, `>`, `&`, `|`,
            // `&~`, `*`, `/`, `==`, `!=`, `>=`, `<=`) we don't
            // require a trailing space.
            // Only `-` is sign-ambiguous. It's a sign on an
            // integer literal when (a) it's followed by a digit
            // AND (b) the parser is at a position where the
            // previous token was not a value (start of param,
            // after open-paren, or after an operator). After a
            // value-producing token, `-DIGIT` is op + positive
            // value. The renderer's spaced top-level form
            // (` - 10i8`) is handled implicitly because trimming
            // doesn't change the prev_was_value state.
            let next_is_digit = !rest.is_empty() && rest.as_bytes()[0].is_ascii_digit();
            let sign_ambiguous = matches!(*op, Op::Minus) && next_is_digit && !prev_was_value;
            // `and` / `or` need a word boundary after.
            let word_op = matches!(*op, Op::And | Op::Or);
            let next_ok = if sign_ambiguous {
                rest.is_empty() || rest.as_bytes()[0] == b' '
            } else if word_op {
                rest.is_empty()
                    || !(rest.as_bytes()[0].is_ascii_alphanumeric() || rest.as_bytes()[0] == b'_')
            } else {
                true
            };
            if next_ok {
                return Some((*op, sym.len()));
            }
        }
    }
    None
}

fn try_parse_variable(s: &str) -> Option<(VarKind, bool, u16, usize)> {
    // Strict longest-first ordering to avoid prefix collisions.
    // `GBYTE` must beat `GB`/`GBN`; `GNAME` must beat `GN`;
    // `GBN` must beat `GF`/`GB`; etc.
    let candidates: &[(&str, VarKind)] = &[
        ("GBYTE", VarKind::Gbyte),
        ("LBYTE", VarKind::Lbyte),
        ("GNAME", VarKind::Gname),
        ("LNAME", VarKind::Lname),
        ("GSTR", VarKind::Gstring),
        ("LSTR", VarKind::Lstring),
        ("GNUM", VarKind::Gnum),
        ("LNUM", VarKind::Lnum),
        ("GBN", VarKind::Gbignum),
        ("LBN", VarKind::Lbignum),
        ("GF", VarKind::Gflag),
        ("LF", VarKind::Lflag),
    ];
    // ACCUM doesn't correspond to a Variable kind; the renderer
    // emits it for `VarKind::Accm` which isn't in the public enum
    // (the decoder treats `GPL_ACCM | 0x80` as AccmError). We
    // handle "ACCUM" as a separate token in the caller if needed;
    // here we just return None for it.
    let _ = (
        EXTENDED_VAR,
        GPL_LSTRING,
        GPL_LNUM,
        GPL_LBYTE,
        GPL_LNAME,
        GPL_LBIGNUM,
        GPL_GSTRING,
        GPL_GNUM,
        GPL_GBYTE,
        GPL_GNAME,
        GPL_GBIGNUM,
        GPL_GFLAG,
        GPL_LFLAG,
    );
    for (prefix, vk) in candidates {
        if let Some(rest) = s.strip_prefix(prefix) {
            let extended = rest.starts_with('+');
            let after_plus = if extended { &rest[1..] } else { rest };
            if let Some(after_open) = after_plus.strip_prefix('[')
                && let Some(close_idx) = after_open.find(']')
            {
                let inner = &after_open[..close_idx];
                // Accept both the plain form `[id]` and the
                // decorated form `[id (NAME)]` emitted by
                // gpl-disasm v0.5.0+ when a syms/variables.toml
                // entry is loaded. The name is documentation
                // only and is discarded during parse; the
                // dispatch byte is reconstructed from
                // var_kind + id + extended on encode.
                let id_part = match inner.find(" (") {
                    Some(i) if inner.ends_with(')') => &inner[..i],
                    _ => inner,
                };
                if let Ok(id) = id_part.parse::<u16>() {
                    // Bytes consumed: prefix + optional `+` +
                    // `[` + entire inner content + `]`.
                    let consumed =
                        prefix.len() + (if extended { 1 } else { 0 }) + 1 + inner.len() + 1;
                    return Some((*vk, extended, id, consumed));
                }
            }
        }
    }
    None
}

fn parse_integer_immediate(s: &str, line_no: usize) -> Result<(Expression, usize)> {
    // Number-token characters: optional `-`, digits.
    let bytes = s.as_bytes();
    let mut i = 0usize;
    if i < bytes.len() && bytes[i] == b'-' {
        i += 1;
    }
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == 0 || (bytes[0] == b'-' && i == 1) {
        return Err(ParseError::BadExpression {
            line: line_no,
            position: s.chars().take(8).collect(),
            detail: "expected integer or known token".to_string(),
        });
    }
    let digits = &s[..i];
    // Look for type suffix.
    if let Some(rest_after_suffix) = s[i..].strip_prefix("i32") {
        let value: i32 = digits.parse().map_err(|e| ParseError::BadExpression {
            line: line_no,
            position: digits.to_string(),
            detail: format!("i32: {e}"),
        })?;
        let consumed = i + (s.len() - i - rest_after_suffix.len());
        return Ok((Expression::ImmediateBigNum { value }, consumed));
    }
    if let Some(rest_after_suffix) = s[i..].strip_prefix("i8") {
        let value: i8 = digits.parse().map_err(|e| ParseError::BadExpression {
            line: line_no,
            position: digits.to_string(),
            detail: format!("i8: {e}"),
        })?;
        let consumed = i + (s.len() - i - rest_after_suffix.len());
        return Ok((Expression::ImmediateByte { value }, consumed));
    }
    // No suffix: Immediate14 (u16, but rendered as signed-friendly
    // decimal). Negatives don't happen here per the renderer.
    let value: u16 = digits.parse().map_err(|e| ParseError::BadExpression {
        line: line_no,
        position: digits.to_string(),
        detail: format!("Immediate14: {e}"),
    })?;
    // The encoded form carries 15 bits (high byte < 0x80); anything
    // wider is unrepresentable bare-immediate bytecode (validate.rs).
    if value > 0x7FFF {
        return Err(ParseError::BadExpression {
            line: line_no,
            position: digits.to_string(),
            detail: format!("Immediate14 value {value} exceeds the 15-bit range (max 32767)"),
        });
    }
    Ok((Expression::Immediate14 { value }, i))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scratch(name: &str) -> std::path::PathBuf {
        let dir = std::env::temp_dir().join(format!("gpl-asm-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    const SEARCH: &str = "0000  33  gpl search              5";

    #[test]
    fn search_tail_binds_in_and_after_an_include() {
        let dir = scratch("tail");
        std::fs::write(
            dir.join("inc.asm"),
            format!("; one\n; two\n%search-tail 01 02\n{SEARCH}\n"),
        )
        .unwrap();
        let main = format!("@include \"inc.asm\"\n%search-tail 03 04\n{SEARCH}\n{SEARCH}\n");
        // Nothing here changes the working directory, so this also
        // shows the include is found from the root it is given.
        let got = parse_with_root(&main, &dir).unwrap();
        let tails: Vec<_> = got
            .instructions
            .iter()
            .map(|i| i.raw_tail.clone())
            .collect();
        assert_eq!(tails, [Some(vec![1, 2]), Some(vec![3, 4]), None]);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn a_search_tail_with_nothing_after_it_is_an_error() {
        let err = parse("0000  67  gpl endif\n%search-tail 01\n").unwrap_err();
        assert!(matches!(err, ParseError::DanglingSearchTail { line: 2 }));
    }

    #[test]
    fn a_comment_ending_in_a_colon_is_not_a_label() {
        let src = "  ; indented:\n0000  67  gpl endif  ; TODO:\na001  67  gpl endif  ; TODO:\n";
        let got = parse(src).unwrap();
        let offsets: Vec<_> = got.instructions.iter().map(|i| i.offset).collect();
        assert_eq!(offsets, [0, 0xA001]);
        // The tail goes to the instruction right after it.
        let src = format!("%search-tail 01\n{SEARCH}  ; TODO:\n{SEARCH}\n");
        let got = parse(&src).unwrap();
        assert_eq!(got.instructions[0].raw_tail, Some(vec![1]));
        assert_eq!(got.instructions[1].raw_tail, None);
        // Not a label and not an instruction.
        assert!(parse("two words:\n").is_err());
        assert!(parse("entry_0x0000 (a name):\n0000  67  gpl endif\n").is_ok());
    }

    #[test]
    fn an_empty_param_is_an_error() {
        for line in [
            "0000  12  gpl jump                ,",
            "0000  4f  gpl print string        , 0",
            "0000  4f  gpl print string        0, , 0",
            "0000  4f  gpl print string        0, RETVAL(gpl rand ,)",
            "0000  4f  gpl print string        0, 1,",
            "0000  4f  gpl print string        0, 1, ",
            "0000  4f  gpl print string        0, RETVAL(gpl rand 1,)",
        ] {
            let err = parse(line).unwrap_err();
            assert!(err.to_string().contains("a param is empty"), "{err}");
            assert!(format_with_caret(&err, line).contains('^'));
        }
    }

    #[test]
    fn several_labels_can_share_an_instruction() {
        let src = "first:\n\n; a comment\nsecond:\n0000  12  gpl jump                first\n\
                   0003  12  gpl jump                second\nthird:\n0006  12  gpl jump  third\n";
        for (base, want) in [(0, [0, 0, 6]), (0x100, [0x100, 0x100, 0x106])] {
            let got = assemble_movable(src, base).unwrap();
            let targets: Vec<_> = got.instructions.iter().map(|i| &i.params[0][0]).collect();
            let want = want.map(|value| Expression::Immediate14 { value });
            assert_eq!(targets, want.iter().collect::<Vec<_>>());
        }
    }

    #[test]
    fn a_label_with_nothing_after_it_is_an_error() {
        let src = "0000  67  gpl endif\nend:\nalso:\n; the end\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(&err, ParseError::DanglingLabel { line: 2, name } if name == "end"));
        assert!(format_with_caret(&err, src).contains("^^^^"));
        // gpl-disasm's own labels carry their offset.
        assert!(parse("0000  67  gpl endif\nlabel_0x0001:\n").is_ok());
    }

    #[test]
    fn a_second_search_tail_is_an_error() {
        let src = format!("%search-tail 01\n%search-tail 02\n{SEARCH}\n");
        let err = parse(&src).unwrap_err();
        assert!(matches!(err, ParseError::StackedSearchTail { line: 2 }));
    }

    #[test]
    fn a_complex_that_cannot_be_read_in_full_is_an_error() {
        let line = |inner| format!("0000  4f  gpl print string        0, COMPLEX({inner})");
        assert!(parse(&line("0x10, POV, depth=1, [5]")).is_ok());
        for bad in [
            "0x10, POV, depth=1, [5],",
            "0x10, POV, depth=1, [5], [6]",
            "0x10, POV, depth=0,",
            "0x10, ?, depth=0",
        ] {
            assert!(parse(&line(bad)).is_err(), "{bad}");
        }
    }

    #[test]
    fn an_instruction_marked_best_effort_is_not_encoded() {
        for cut in [&[0x12, 0x87][..], &[0x48, 0x8F, 1]] {
            let listing = gpl_disasm::render_text(&gpl_disasm::disassemble(cut), true);
            let parsed = parse(&listing).unwrap();
            assert!(matches!(
                crate::encode(&parsed),
                Err(crate::EncodeError::BestEffortInstruction { .. })
            ));
        }
        // Anything else after the semicolon is the author's comment.
        let own = parse("0000  67  gpl endif  ; best-effort fix\n").unwrap();
        assert_eq!(crate::encode(&own).unwrap(), [0x67]);
    }

    #[test]
    fn include_paths_may_be_non_ascii() {
        let dir = scratch("utf8");
        std::fs::write(dir.join("d\u{e9}j\u{e0}.asm"), "0000  67  gpl endif\n").unwrap();
        let got = parse_with_root("@include \"d\u{e9}j\u{e0}.asm\"", &dir).unwrap();
        assert_eq!(got.instructions.len(), 1);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn a_macro_name_in_a_comment_is_not_a_call() {
        let src = "%define two(a, b) a\n; two(1) is not a call\n0000  67  gpl endif\n";
        assert_eq!(parse(src).unwrap().instructions.len(), 1);
    }

    #[test]
    fn a_multi_byte_character_anywhere_never_panics() {
        let src = "%define n 5\n%define m(a) a\n; note\nentry_0x0000:\nmine:\n\
                   0000  12  gpl jump                mine\n\
                   0003  4F  gpl print string        \"a\\x41;\", m(n)  ; raw_tail=0102\n\
                   0009  33  gpl search              RETVAL(gpl rand 5), NAME(-3)\n\
                   %search-tail 01 02\n\
                   0010  12  gpl jump  COMPLEX(0x30, 1, depth=1, [2])\n@include \"x\"\n";
        for line in src.lines() {
            for at in (0..=line.len()).filter(|&i| line.is_char_boundary(i)) {
                for wide in ["\u{e9}", "\u{20ac}", "\u{1f600}"] {
                    let damaged = format!("{}{wide}{}", &line[..at], &line[at..]);
                    // With and without defines, which take another path.
                    for prefix in ["", "%define q 1\n%define r(a) a\n"] {
                        let text = format!("{prefix}{damaged}");
                        if let Err(e) = parse(&text) {
                            format_with_caret(&e, &text);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn defines_leave_non_ascii_text_alone() {
        let defines = HashMap::from([("n".to_string(), "5".to_string())]);
        let got = apply_defines("n \"caf\u{e9} n\" \u{20ac}", &defines, &HashMap::new(), 1);
        assert_eq!(got.unwrap(), "5 \"caf\u{e9} n\" \u{20ac}");
    }

    #[test]
    fn unpadded_lines_keep_their_params() {
        let src = "L1:\n0000  12  gpl jump  L1\n0003  12  gpl jump  0  ; note\n";
        let got = parse(src).unwrap();
        for instr in &got.instructions {
            assert_eq!(instr.params, [[Expression::Immediate14 { value: 0 }]]);
            assert_eq!(instr.length, 3);
        }
        assert_eq!(got.total_bytes, 6);
    }

    #[test]
    fn a_wrong_param_count_is_an_error() {
        for line in [
            "0000  12  gpl jump",
            "0000  12  gpl jump L1",
            "0000  12  gpl jump                ",
            "0000  12  gpl jump                1, 2",
            "0000  67  gpl endif               1",
            "0000  16  gpl load variable       1",
            "0000  48  gpl menu                1, 2",
            "0000  33  gpl search",
            "0000  12  gpl jump                RETVAL(gpl rand)",
        ] {
            let got = parse(line);
            assert!(
                matches!(got, Err(ParseError::ParamCount { .. })),
                "{line:?}: {got:?}"
            );
        }
    }
    use crate::encode;

    #[test]
    fn user_chosen_label_in_branch_param() {
        // Two-instruction synthetic program. The user writes
        // `gpl if some_target` and declares `some_target:`
        // before the second instruction.
        let text = "\
            0000  3e  gpl if                  some_target\n\
            some_target:\n\
            0003  67  gpl endif             \n";
        let result = parse(text).unwrap();
        assert_eq!(result.instructions.len(), 2);
        // First instruction: gpl if 3.
        assert_eq!(result.instructions[0].opcode, 0x3E);
        let target = &result.instructions[0].params[0];
        assert_eq!(target.len(), 1);
        match target[0] {
            Expression::Immediate14 { value } => assert_eq!(value, 3),
            ref other => panic!("expected Immediate14, got {other:?}"),
        }
        let bytes = encode(&result).unwrap();
        assert_eq!(bytes, vec![0x3E, 0x00, 0x03, 0x67]);
    }

    #[test]
    fn user_label_with_underscore_and_digits() {
        let text = "\
            0000  3e  gpl if                  block_1_end\n\
            block_1_end:\n\
            0003  67  gpl endif             \n";
        let result = parse(text).unwrap();
        let bytes = encode(&result).unwrap();
        assert_eq!(bytes, vec![0x3E, 0x00, 0x03, 0x67]);
    }

    #[test]
    fn parser_rejects_label_named_after_variable_short() {
        // Reject `GNUM:` as a label declaration so it doesn't
        // shadow the GNUM[id] variable parser. The label is
        // silently ignored, so a branch later in the input
        // referring to GNUM is left unresolved — the parser
        // surfaces a clear error.
        let text = "\
            0000  3e  gpl if                  GNUM\n\
            GNUM:\n\
            0003  67  gpl endif             \n";
        let err = parse(text).unwrap_err();
        // We expect a parse error because `GNUM` looked like the
        // start of a variable short but isn't followed by `[id]`.
        match err {
            ParseError::BadExpression { .. } => {}
            other => panic!("unexpected: {other:?}"),
        }
    }

    #[test]
    fn caret_points_at_bad_offset_column_0() {
        let src = "ZZZZ  3a  gpl_immed\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadOffset { .. }));
        let (col, span) = error_span(&err, src);
        assert_eq!(col, 0);
        assert_eq!(span, 4);
        let rendered = format_with_caret(&err, src);
        assert!(rendered.contains("input:1:1"));
        assert!(rendered.contains("ZZZZ"));
        assert!(rendered.contains("^^^^"));
    }

    #[test]
    fn caret_points_at_bad_opcode_column_6() {
        let src = "0000  ZZ  gpl_immed\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadOpcode { .. }));
        let (col, span) = error_span(&err, src);
        assert_eq!(col, 6);
        assert_eq!(span, 2);
        let rendered = format_with_caret(&err, src);
        assert!(rendered.contains("input:1:7"));
        // Six leading spaces in the caret pad.
        assert!(rendered.contains("\n  |       ^^\n"));
    }

    #[test]
    fn caret_for_bad_expression_finds_token_in_line() {
        // GNUM without `[id]` triggers BadExpression with
        // `position = "GNUM"`; the caret should land at that
        // substring inside the line.
        let src = "0000  3e  gpl if                  GNUM\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadExpression { .. }));
        let (col, span) = error_span(&err, src);
        assert_eq!(span, 4);
        // GNUM appears at column 34 (after `0000  3e  gpl if` + 22-wide field).
        assert_eq!(&src[col..col + span], "GNUM");
        let rendered = format_with_caret(&err, src);
        assert!(rendered.contains("GNUM"));
        assert!(rendered.contains("^^^^"));
    }

    // v0.6.0 preprocessor tests ------------------------------------

    #[test]
    fn define_substitutes_in_params() {
        // Parameters are decimal. No label is in play, so only the
        // substitution can turn EXIT_POINT into a number.
        let src = "\
            %define EXIT_POINT 66\n\
            0000  12  gpl jump              EXIT_POINT\n\
            0003  00  gpl zero\n";
        let parsed = parse(src).expect("define version parses");
        assert_eq!(
            parsed.instructions[0].params,
            [[Expression::Immediate14 { value: 66 }]]
        );
        // The same line without the %define must not parse.
        let undefined = src.split_once('\n').unwrap().1;
        assert!(parse(undefined).is_err());
    }

    #[test]
    fn define_rejects_duplicate() {
        let src = "\
            %define X 1\n\
            %define X 2\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::DuplicateDefine { line: 2, .. }));
    }

    #[test]
    fn define_rejects_reserved_name() {
        // `gpl` is a mnemonic word; defining over it would break
        // the mnemonic parser.
        let src = "%define gpl 99\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadDefineName { line: 1, .. }));
    }

    #[test]
    fn define_skips_quoted_regions() {
        // A %define name appearing inside a string literal is
        // not substituted.
        let mut defines = HashMap::new();
        defines.insert("FOO".to_string(), "BAR".to_string());
        let macros = HashMap::new();
        let out = apply_defines(
            "0000  92  gpl_str               \"FOO BAR\"",
            &defines,
            &macros,
            1,
        )
        .expect("apply_defines");
        assert!(out.contains("\"FOO BAR\""), "{}", out);
    }

    #[test]
    fn search_tail_attaches_to_next_instruction() {
        // The %search-tail directive provides raw_tail bytes for
        // the following gpl_search instruction. The output should
        // round-trip identical to the same chunk authored with a
        // `; raw_tail=HEX` trailer comment.
        let with_directive = "\
            %search-tail 01 00 02 ff\n\
            0000  33  gpl_search            GBYTE[0]\n";
        let with_comment = "\
            0000  33  gpl_search            GBYTE[0]  ; raw_tail=010002ff\n";
        let a = parse(with_directive).expect("directive form parses");
        let b = parse(with_comment).expect("comment form parses");
        assert_eq!(a.instructions[0].raw_tail, b.instructions[0].raw_tail);
        assert_eq!(
            a.instructions[0].raw_tail.as_deref(),
            Some(&[0x01u8, 0x00, 0x02, 0xff][..])
        );
    }

    #[test]
    fn search_tail_conflicts_with_trailer_comment() {
        // If both the directive AND a `; raw_tail=...` trailer
        // appear on the same instruction, the parser must surface
        // DuplicateSearchTail rather than silently picking one.
        let src = "\
            %search-tail 01 02\n\
            0000  33  gpl_search            GBYTE[0]  ; raw_tail=03 04\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::DuplicateSearchTail { line: 2 }));
    }

    #[test]
    fn directive_lines_blank_replace_preserves_line_numbers() {
        // A %define on line 1 should NOT shift the offset of the
        // line-2 instruction in error messages; caret errors
        // continue to point at the user's source line.
        let src = "\
            %define VALID 42\n\
            ZZZZ  3a  gpl_immed\n";
        let err = parse(src).unwrap_err();
        // BadOffset on line 2 (where ZZZZ lives), not line 1.
        assert!(matches!(err, ParseError::BadOffset { line: 2, .. }));
    }

    #[test]
    fn define_bad_syntax_is_flagged() {
        // No replacement supplied.
        let src = "%define LONELY\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadDefineSyntax { line: 1 }));
    }

    #[test]
    fn search_tail_bad_hex_is_flagged() {
        let src = "%search-tail 01 zz\n";
        let err = parse(src).unwrap_err();
        assert!(matches!(err, ParseError::BadSearchTailSyntax { line: 1 }));
    }

    // v0.7.0: parameterised macros + @include -------------------

    #[test]
    fn param_macro_expands_at_call_site() {
        // A two-arg macro that produces a known token sequence.
        // The macro body uses parameter names that match the
        // arg list; calling it substitutes the actuals in.
        let src = "\
            %define imm_to_byte(slot, value) GBYTE[slot]\n\
            0000  03  gpl_load              imm_to_byte(42, 7)\n";
        let parsed = parse(src).expect("parses");
        let instr = &parsed.instructions[0];
        assert_eq!(instr.opcode, 0x03);
        // First parameter should be the expanded variable ref.
        let var = &instr.params[0][0];
        assert!(
            matches!(
                var,
                Expression::Variable {
                    var_kind: VarKind::Gbyte,
                    id: 42,
                    ..
                }
            ),
            "got {var:?}"
        );
    }

    #[test]
    fn param_macro_wrong_arg_count_is_flagged() {
        let src = "\
            %define two_args(a, b) GBYTE[a]\n\
            0000  03  gpl_load              two_args(1)\n";
        let err = parse(src).unwrap_err();
        assert!(
            matches!(&err, ParseError::MacroParamCount { name, expected: 2, found: 1, .. } if name == "two_args"),
            "got {err:?}"
        );
    }

    #[test]
    fn param_macro_duplicate_param_is_flagged() {
        let src = "%define bad(a, a) GBYTE[a]\n";
        let err = parse(src).unwrap_err();
        assert!(
            matches!(&err, ParseError::DuplicateMacroParam { name, param, .. } if name == "bad" && param == "a"),
            "got {err:?}"
        );
    }

    #[test]
    fn param_macro_and_plain_define_coexist() {
        // A plain %define value flowing into a macro arg
        // should expand to the substituted text.
        let src = "\
            %define SLOT 9\n\
            %define wrap(id) GBYTE[id]\n\
            0000  03  gpl_load              wrap(SLOT)\n";
        let parsed = parse(src).expect("parses");
        let var = &parsed.instructions[0].params[0][0];
        assert!(
            matches!(
                var,
                Expression::Variable {
                    var_kind: VarKind::Gbyte,
                    id: 9,
                    ..
                }
            ),
            "got {var:?}"
        );
    }

    #[test]
    fn include_directive_pulls_in_external_file() {
        use std::time::SystemTime;
        let nanos = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let dir = std::env::temp_dir().join(format!("gpl-asm-include-{nanos}"));
        std::fs::create_dir_all(&dir).expect("create");
        let inc_path = dir.join("inc.asm");
        std::fs::write(&inc_path, "%define MY_SLOT 17\n").expect("write");
        let main_src =
            "@include \"inc.asm\"\n0000  03  gpl_load              GBYTE[MY_SLOT]\n".to_string();
        let parsed = preprocess(&main_src, &dir).expect("preprocess");
        assert!(
            parsed.text.contains("GBYTE[17]"),
            "include + define expansion failed: {}",
            parsed.text
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn include_circular_is_flagged() {
        use std::time::SystemTime;
        let nanos = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let dir = std::env::temp_dir().join(format!("gpl-asm-circ-{nanos}"));
        std::fs::create_dir_all(&dir).expect("create");
        std::fs::write(dir.join("a.asm"), "@include \"b.asm\"\n").unwrap();
        std::fs::write(dir.join("b.asm"), "@include \"a.asm\"\n").unwrap();
        let err = preprocess("@include \"a.asm\"\n", &dir).unwrap_err();
        let _ = std::fs::remove_dir_all(&dir);
        assert!(
            matches!(err, ParseError::CircularInclude { .. }),
            "got {err:?}"
        );
    }

    #[test]
    fn include_missing_file_is_flagged() {
        let dir = std::env::temp_dir().join("gpl-asm-missing-include-test");
        std::fs::create_dir_all(&dir).expect("create");
        let err = preprocess("@include \"does-not-exist.asm\"\n", &dir).unwrap_err();
        assert!(matches!(err, ParseError::IncludeIo { .. }), "got {err:?}");
    }

    #[test]
    fn immediate14_rejects_above_15_bit_range() {
        // 40000 needs high byte 0x9C; the encoded form would read as
        // an opcode in the engine and the disassembler.
        let err = parse("0000  12  gpl jump                40000\n").unwrap_err();
        assert!(err.to_string().contains("15-bit range"), "{err}");
    }

    fn movable_src() -> String {
        [
            "0000  3e  gpl if                  target",
            "0003  67  gpl endif",
            "target:",
            "0005  67  gpl endif",
        ]
        .join("\n")
            + "\n"
    }

    #[test]
    fn movable_assembly_is_deterministic() {
        // Same source + base = same bytes, byte for byte.
        let src = movable_src();
        let a = assemble_movable(&src, 0x2000).unwrap();
        let b = assemble_movable(&src, 0x2000).unwrap();
        assert_eq!(a.instructions, b.instructions);
        let bytes_a = crate::encode(&a).unwrap();
        let bytes_b = crate::encode(&b).unwrap();
        assert_eq!(bytes_a, bytes_b);
    }

    #[test]
    fn movable_assembly_rebases_label_words() {
        // The branch target authored as a label at in-detour offset
        // 5 must encode as detour_start + 5.
        let src = movable_src();
        let at_zero = crate::encode(&assemble_movable(&src, 0).unwrap()).unwrap();
        assert_eq!(at_zero, vec![0x3E, 0x00, 0x05, 0x67, 0x67]);
        let moved = crate::encode(&assemble_movable(&src, 0x1000).unwrap()).unwrap();
        assert_eq!(moved, vec![0x3E, 0x10, 0x05, 0x67, 0x67]);
    }

    #[test]
    fn movable_assembly_refuses_beyond_15_bit_reach() {
        // detour_start + label_offset past 0x7FFF hits the encoder's
        // hard Immediate14OutOfRange (the 15-bit JUMP reach guard).
        let src = movable_src();
        let parsed = assemble_movable(&src, 0x7FFC).unwrap();
        let err = crate::encode(&parsed).unwrap_err();
        assert!(err.to_string().contains("15-bit range"), "{err}");
    }

    #[test]
    fn movable_output_round_trips_through_disasm() {
        // The emitted detour body must disassemble cleanly and
        // re-encode byte-identically through gpl-disasm/gpl-asm.
        let src = movable_src();
        let bytes = crate::encode(&assemble_movable(&src, 0x2000).unwrap()).unwrap();
        let result = gpl_disasm::disassemble(&bytes);
        assert!(result.aligned);
        let re = crate::encode(&result).unwrap();
        assert_eq!(re, bytes);
    }

    #[test]
    fn immediate14_accepts_15_bit_ceiling() {
        let result = parse("0000  12  gpl jump                32767\n").unwrap();
        let param = &result.instructions[0].params[0];
        match &param[0] {
            Expression::Immediate14 { value } => assert_eq!(*value, 32767),
            other => panic!("expected Immediate14, got {other:?}"),
        }
    }
}
