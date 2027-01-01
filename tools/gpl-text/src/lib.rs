//! Fixed-length GPL string editing: the validate/apply layer behind
//! the `gpl-text` tool.
//!
//! The design ports `TimQuester/DarkSunTools`
//! `DarkSunRE/Models/GPLDocument.cs` (Apache-2.0; credited in the
//! repo `CREDITS.md`): GPL strings are inline in the instruction
//! stream, so an edit may only change characters -- same character
//! count implies the same packed byte count, no padding may follow
//! the terminator, and only 7-bit symbols are representable. The
//! layer here tracks every string operand's packed span (chunk byte
//! offset + payload length), validates a replacement against those
//! rules, and splices the repacked payload in place. Length
//! changes are refused by default; [`replace_strings_shorter`] opts
//! in to shorter strings, and a longer one is a gpl-asm job (see
//! `docs/reference/detour-repairs.md`), not a string edit.
//!
//! [`batch`] adds the JSON export/import used for translations, and
//! [`names`] the same for names outside the scripts.

use gff_edit::FourCC;
use gpl_disasm::{
    Expression, Instruction, StringSubType, darksun_tools_codec, disassemble,
    parse_string_operand_spans,
};
use std::collections::BTreeMap;
use thiserror::Error;

pub mod batch;
pub mod names;

#[derive(Debug, Error)]
pub enum TextEditError {
    #[error("string index {index} out of range (chunk carries {count})")]
    IndexOutOfRange { index: usize, count: usize },
    #[error(
        "replacement must have exactly {expected} characters to keep the packed length at {packed_len} bytes, got {got}"
    )]
    LengthMismatch {
        index: usize,
        expected: usize,
        packed_len: usize,
        got: usize,
    },
    #[error("string {index}: replacement carries a non-7-bit character {chars:?}")]
    NonSevenBit { index: usize, chars: Vec<char> },
    #[error("string {index}: replacement carries the 0x03 terminator")]
    TerminatorChar { index: usize },
    #[error("string {index}: this operand ({sub_type:?}) is not editable")]
    NotEditable {
        index: usize,
        sub_type: StringSubType,
    },
    #[error("string {index} is edited twice")]
    EditedTwice { index: usize },
    #[error(
        "string {index}: only {freed} byte(s) would be freed and the jump over them needs {SKIP_LEN}; pad the text with spaces to {expected} characters, or shorten it further"
    )]
    TooLittleFreed {
        index: usize,
        freed: usize,
        expected: usize,
    },
    #[error("string {index}: cannot be shortened: {reason}")]
    CannotShorten { index: usize, reason: &'static str },
    #[error("the edited chunk does not read back as intended; nothing was changed")]
    VerifyFailed,
    #[error(
        "string {index}: the uncompressed (0x02) form is not editable -- the original engine's kind-2 reader cannot terminate (it shifts instead of rotating; gpl-vm.md), so no repacked payload could decode back as the replacement text. Support decision is opends #54"
    )]
    UncompressedUnsupported { index: usize },
}

/// One editable string operand and its exact location in the chunk.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StringSpan {
    /// Operand index in disassembly order.
    pub index: usize,
    /// Byte offset of the packed payload (just past the sub-type
    /// marker) inside the chunk.
    pub payload_offset: usize,
    /// Packed payload length in bytes (through the terminator).
    pub packed_len: usize,
    pub sub_type: StringSubType,
    /// The decoded text as the tools render it.
    pub text: String,
}

/// Collect the string spans of a chunk. Uses gpl-disasm's span
/// walker, which reports each string operand's payload offset and
/// packed length up to the first best-effort instruction. If there
/// is one, the second value says where, and the list is incomplete.
pub fn collect_spans(chunk: &[u8]) -> (Vec<StringSpan>, Option<String>) {
    let (spans, warning) = parse_string_operand_spans(chunk);
    let spans = spans
        .into_iter()
        .map(
            |(index, payload_offset, packed_len, sub_type, text)| StringSpan {
                index,
                payload_offset,
                packed_len,
                sub_type,
                text,
            },
        )
        .collect();
    (spans, warning)
}

/// Validate a replacement against the fixed-length rules. Returns
/// the packed replacement bytes on success.
pub fn validate_replacement(
    span: &StringSpan,
    replacement: &str,
) -> Result<Vec<u8>, TextEditError> {
    validate(span, replacement, false)
}

fn validate(
    span: &StringSpan,
    replacement: &str,
    allow_shorter: bool,
) -> Result<Vec<u8>, TextEditError> {
    if span.sub_type == StringSubType::Uncompressed {
        // Refused since 0.1.1 (opends #59): the engine's kind-2 form
        // cannot terminate (it shifts instead of rotating), so the
        // old rotate-right repack emitted bytes the game would read
        // as garbage. Whether to support a Recompiled-dialect form
        // is the open #54 decision.
        return Err(TextEditError::UncompressedUnsupported { index: span.index });
    }
    if span.sub_type != StringSubType::Compressed {
        return Err(TextEditError::NotEditable {
            index: span.index,
            sub_type: span.sub_type,
        });
    }
    let expected = span.text.chars().count();
    let got = replacement.chars().count();
    if let Some(bad) = replacement.chars().find(|c| !c.is_ascii()) {
        return Err(TextEditError::NonSevenBit {
            index: span.index,
            chars: vec![bad],
        });
    }
    if replacement.contains('\x03') {
        return Err(TextEditError::TerminatorChar { index: span.index });
    }
    if got > expected || (got < expected && !allow_shorter) {
        return Err(TextEditError::LengthMismatch {
            index: span.index,
            expected,
            packed_len: span.packed_len,
            got,
        });
    }
    let packed = darksun_tools_codec::pack(replacement).ok_or(TextEditError::VerifyFailed)?;
    if packed.len() > span.packed_len || (got == expected && packed.len() != span.packed_len) {
        return Err(TextEditError::VerifyFailed);
    }
    Ok(packed)
}

/// Replace strings of a chunk, given as (index, text), all or none.
/// The result is disassembled again: every instruction must be where
/// it was, and every string must read as intended.
pub fn replace_strings(chunk: &[u8], edits: &[(usize, &str)]) -> Result<Vec<u8>, TextEditError> {
    let (mut spans, _) = collect_spans(chunk);
    let count = spans.len();
    let mut out = chunk.to_vec();
    let mut texts = BTreeMap::new();
    for &(index, text) in edits {
        let span = spans
            .get(index)
            .ok_or(TextEditError::IndexOutOfRange { index, count })?;
        let packed = validate_replacement(span, text)?;
        if texts.insert(index, text).is_some() {
            return Err(TextEditError::EditedTwice { index });
        }
        out.get_mut(span.payload_offset..span.payload_offset + span.packed_len)
            .ok_or(TextEditError::VerifyFailed)?
            .copy_from_slice(&packed);
    }
    for (index, text) in texts {
        spans[index].text = text.to_string();
    }
    let layout = |bytes: &[u8]| -> Vec<(usize, usize, u8, bool)> {
        disassemble(bytes)
            .instructions
            .iter()
            .map(|i| (i.offset, i.length, i.opcode, i.best_effort))
            .collect()
    };
    if collect_spans(&out).0 != spans || layout(&out) != layout(chunk) {
        return Err(TextEditError::VerifyFailed);
    }
    Ok(out)
}

/// `gpl print string` and `gpl string copy`. The other instruction
/// with strings of its own is `gpl menu`, whose shortened form has not
/// been tried in the game.
const SHORTENABLE: [u8; 2] = [0x4F, 0x0A];
const GPL_JUMP: u8 = 0x12;
const GPL_EXIT: u8 = 0x31;
/// `gpl jump` and its 15-bit target.
const SKIP_LEN: usize = 3;

/// Like [`replace_strings`], but a replacement may also be shorter.
/// What follows the string inside its instruction moves up, and a
/// `gpl jump` over the freed bytes leads to the next instruction, so
/// nothing else in the chunk moves. The method is DarkSunTools'
/// `ApplyStringChangesToBytes` (`DarkSunRE/Models/GPLDocument.cs`,
/// Apache-2.0). Unlike there, a string that cannot be shortened is an
/// error and not left alone.
///
/// Only GPL chunks qualify, and only strings that are an operand of
/// their own in a `gpl print string` or `gpl string copy`.
pub fn replace_strings_shorter(
    kind: FourCC,
    chunk: &[u8],
    edits: &[(usize, &str)],
) -> Result<Vec<u8>, TextEditError> {
    let (spans, _) = collect_spans(chunk);
    let count = spans.len();
    let before = disassemble(chunk).instructions;
    let mut texts: BTreeMap<usize, &str> = BTreeMap::new();
    // Per instruction: its edits as (string index, packed text).
    let mut work: BTreeMap<usize, Vec<(usize, Vec<u8>)>> = BTreeMap::new();
    let mut equal = Vec::new();
    for &(index, text) in edits {
        let span = spans
            .get(index)
            .ok_or(TextEditError::IndexOutOfRange { index, count })?;
        let packed = validate(span, text, true)?;
        if texts.insert(index, text).is_some() {
            return Err(TextEditError::EditedTwice { index });
        }
        if text.len() == span.text.chars().count() {
            equal.push((index, text));
            continue;
        }
        let refuse = |reason| TextEditError::CannotShorten { index, reason };
        if kind != FourCC(*b"GPL ") {
            return Err(refuse("only GPL chunks are supported"));
        }
        let at = before.partition_point(|i| i.offset <= span.payload_offset);
        let at = at.checked_sub(1).ok_or(TextEditError::VerifyFailed)?;
        let ins = &before[at];
        if !SHORTENABLE.contains(&ins.opcode) {
            return Err(refuse(
                "only strings of `gpl print string` and `gpl string copy` are supported",
            ));
        }
        if !strings_stand_alone(ins) {
            return Err(refuse("the string is part of an expression"));
        }
        if ins.offset + ins.length > 0x7FFF {
            return Err(refuse("a jump cannot reach this far into a chunk"));
        }
        work.entry(at).or_default().push((index, packed));
    }

    let mut out = replace_strings(chunk, &equal)?;
    for (&at, strings) in &mut work {
        let ins = &before[at];
        let end = ins.offset + ins.length;
        let mut code = out[ins.offset..end].to_vec();
        strings.sort_by_key(|(index, _)| std::cmp::Reverse(*index));
        for (index, packed) in strings.iter() {
            let span = &spans[*index];
            let start = span.payload_offset - ins.offset;
            if start + span.packed_len > code.len() {
                return Err(TextEditError::VerifyFailed);
            }
            code.splice(start..start + span.packed_len, packed.iter().copied());
        }
        let freed = ins.length - code.len();
        if freed > 0 {
            let index = strings[0].0;
            if end == chunk.len() {
                return Err(TextEditError::CannotShorten {
                    index,
                    reason: "its instruction is the last one of the script, so a jump has nowhere to go",
                });
            }
            if freed < SKIP_LEN {
                return Err(TextEditError::TooLittleFreed {
                    index,
                    freed,
                    expected: spans[index].text.chars().count(),
                });
            }
            code.extend([GPL_JUMP, (end >> 8) as u8, end as u8]);
            code.resize(ins.length, GPL_EXIT);
        }
        out[ins.offset..end].copy_from_slice(&code);
    }
    verify_shortened(chunk, &out, &spans, &texts, &before, &work)?;
    Ok(out)
}

/// True if no string of the instruction is part of an expression.
fn strings_stand_alone(ins: &Instruction) -> bool {
    fn nested(token: &Expression) -> bool {
        match token {
            Expression::ImmediateString { .. } => true,
            Expression::RetVal { inner_params, .. } => inner_params.iter().flatten().any(nested),
            _ => false,
        }
    }
    ins.params
        .iter()
        .all(|p| matches!(p[..], [Expression::ImmediateString { .. }]) || !p.iter().any(nested))
}

/// Read the result back: the edited instructions differ in their
/// strings only and are followed by the jump, everything else is where
/// and what it was.
fn verify_shortened(
    chunk: &[u8],
    out: &[u8],
    spans: &[StringSpan],
    texts: &BTreeMap<usize, &str>,
    before: &[Instruction],
    work: &BTreeMap<usize, Vec<(usize, Vec<u8>)>>,
) -> Result<(), TextEditError> {
    let check = |ok: bool| ok.then_some(()).ok_or(TextEditError::VerifyFailed);
    let texts_of = |spans: &[StringSpan]| -> Vec<(StringSubType, String)> {
        spans.iter().map(|s| (s.sub_type, s.text.clone())).collect()
    };
    let mut want = texts_of(spans);
    for (&index, &text) in texts {
        want[index].1 = text.to_string();
    }
    check(out.len() == chunk.len() && texts_of(&collect_spans(out).0) == want)?;

    // With the strings blanked, only the instruction's length may differ.
    let blank = |ins: &Instruction| {
        let mut ins = ins.clone();
        ins.string_run = None;
        for token in ins.params.iter_mut().flatten() {
            if let Expression::ImmediateString { value, .. } = token {
                value.clear();
            }
        }
        ins
    };
    let after = disassemble(out).instructions;
    let mut after = after.iter().peekable();
    for (at, old) in before.iter().enumerate() {
        let new = after.next().ok_or(TextEditError::VerifyFailed)?;
        let end = old.offset + old.length;
        let mut want = blank(old);
        want.length = new.length;
        check(blank(new) == want)?;
        if new.length == old.length {
            continue;
        }
        check(work.contains_key(&at))?;
        let skip = after.next().ok_or(TextEditError::VerifyFailed)?;
        check(skip.opcode == GPL_JUMP && skip.length == SKIP_LEN)?;
        check(out[skip.offset + 1..skip.offset + 3] == (end as u16).to_be_bytes())?;
        while after.next_if(|i| i.offset < end).is_some() {}
        check(after.peek().map_or(out.len(), |i| i.offset) == end)?;
    }
    check(after.next().is_none())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `gpl print string 115, TEXT` then `gpl endif`.
    fn synth_chunk(text: &str) -> Vec<u8> {
        let mut chunk = vec![0x4F, 0x8F, 115, 0x92, 0x05];
        chunk.extend(darksun_tools_codec::pack(text).unwrap());
        chunk.push(0x67);
        chunk
    }

    fn spans(chunk: &[u8]) -> Vec<StringSpan> {
        let (spans, warning) = collect_spans(chunk);
        assert_eq!(warning, None);
        spans
    }

    #[test]
    fn collect_and_edit_round_trip() {
        let chunk = synth_chunk("Hi");
        assert_eq!(spans(&chunk)[0].text, "Hi");
        let patched = replace_strings(&chunk, &[(0, "Jo")]).unwrap();
        assert_eq!(patched, synth_chunk("Jo"));
    }

    #[test]
    fn a_string_before_the_last_operand_is_edited_in_place() {
        // The string is operand 0, a number follows it.
        let build = |a: &str, b: &str| {
            let mut chunk = vec![0x4F, 0x92, 0x05];
            chunk.extend(darksun_tools_codec::pack(a).unwrap());
            chunk.extend([0x00, 0x07]);
            chunk.extend(synth_chunk(b));
            chunk
        };
        let chunk = build("Hello", "seven77");
        let patched = replace_strings(&chunk, &[(1, "SEVEN88"), (0, "Howdy")]).unwrap();
        assert_eq!(patched, build("Howdy", "SEVEN88"));
    }

    #[test]
    fn edits_are_all_or_none() {
        let chunk = synth_chunk("Hi");
        let err = replace_strings(&chunk, &[(0, "Jo"), (1, "Jo")]).unwrap_err();
        assert!(matches!(
            err,
            TextEditError::IndexOutOfRange { index: 1, count: 1 }
        ));
        let err = replace_strings(&chunk, &[(0, "Jo"), (0, "Al")]).unwrap_err();
        assert!(matches!(err, TextEditError::EditedTwice { index: 0 }));
    }

    #[test]
    fn a_span_that_does_not_fit_the_packing_is_refused() {
        let mut span = spans(&synth_chunk("Hi")).remove(0);
        span.packed_len += 1;
        assert!(matches!(
            validate_replacement(&span, "Jo"),
            Err(TextEditError::VerifyFailed)
        ));
    }

    #[test]
    fn length_change_is_refused() {
        let chunk = synth_chunk("Hi");
        let spans = spans(&chunk);
        let err = validate_replacement(&spans[0], "Too long").unwrap_err();
        assert!(matches!(
            err,
            TextEditError::LengthMismatch {
                expected: 2,
                got: 8,
                ..
            }
        ));
    }

    #[test]
    fn eight_bit_replacement_is_refused() {
        let chunk = synth_chunk("Hi");
        let spans = spans(&chunk);
        let err = validate_replacement(&spans[0], "Hé").unwrap_err();
        assert!(matches!(err, TextEditError::NonSevenBit { .. }));
    }

    #[test]
    fn terminator_character_is_refused() {
        let chunk = synth_chunk("Hi");
        let spans = spans(&chunk);
        let err = validate_replacement(&spans[0], "\u{3}i").unwrap_err();
        assert!(matches!(err, TextEditError::TerminatorChar { .. }));
    }

    const GPL: FourCC = FourCC(*b"GPL ");

    /// `gpl print string TEXT, 7`: a number follows the string.
    fn before_a_number(text: &str) -> Vec<u8> {
        let mut chunk = vec![0x4F, 0x92, 0x05];
        chunk.extend(darksun_tools_codec::pack(text).unwrap());
        chunk.extend([0x00, 0x07]);
        chunk
    }

    #[test]
    fn a_shorter_string_is_followed_by_a_jump() {
        for (old, new) in [
            (synth_chunk("0123456789"), synth_chunk("Hi")),
            (before_a_number("0123456789"), before_a_number("Hi")),
        ] {
            // The new instruction, the jump to where the old one ended,
            // and filler up to there.
            let next = [0x67, 0x31];
            let old_code = old.strip_suffix(&[0x67]).unwrap_or(&old);
            let end = old_code.len();
            let chunk = [old_code, &next].concat();
            let mut want = new.strip_suffix(&[0x67]).unwrap_or(&new).to_vec();
            want.extend([0x12, 0x00, end as u8]);
            want.resize(end, 0x31);
            want.extend(next);

            assert!(matches!(
                replace_strings(&chunk, &[(0, "Hi")]),
                Err(TextEditError::LengthMismatch { expected: 10, .. })
            ));
            let out = replace_strings_shorter(GPL, &chunk, &[(0, "Hi")]).unwrap();
            assert_eq!(out, want);
            assert_eq!(spans(&out)[0].text, "Hi");
        }
    }

    #[test]
    fn two_strings_of_one_instruction_share_the_jump() {
        // `gpl string copy A, B`, then a print that keeps its length.
        let copy = |a: &str, b: &str| {
            let mut chunk = vec![0x0A];
            for text in [a, b] {
                chunk.extend([0x92, 0x05]);
                chunk.extend(darksun_tools_codec::pack(text).unwrap());
            }
            chunk
        };
        let old = copy("Balkazar", "Magnolia");
        let chunk = [old.clone(), synth_chunk("Hello")].concat();
        let edits = [(2, "Howdy"), (1, "Mag"), (0, "Bal")];
        let out = replace_strings_shorter(GPL, &chunk, &edits).unwrap();
        let mut want = copy("Bal", "Mag");
        want.extend([0x12, 0x00, old.len() as u8]);
        want.resize(old.len(), 0x31);
        want.extend(synth_chunk("Howdy"));
        assert_eq!(out, want);
    }

    #[test]
    fn a_string_that_cannot_be_shortened_is_an_error() {
        let long = synth_chunk("0123456789");
        let shorten = |kind: &[u8; 4], chunk: &[u8], text: &str| {
            replace_strings_shorter(FourCC(*kind), chunk, &[(0, text)])
        };
        // One character fewer frees one byte.
        assert!(matches!(
            shorten(b"GPL ", &long, "012345678"),
            Err(TextEditError::TooLittleFreed {
                freed: 1,
                expected: 10,
                ..
            })
        ));
        assert!(matches!(
            shorten(b"GPL ", &long, "0123456789x"),
            Err(TextEditError::LengthMismatch { .. })
        ));
        assert!(matches!(
            shorten(b"MAS ", &long, "Hi"),
            Err(TextEditError::CannotShorten { .. })
        ));
        assert_eq!(
            shorten(b"MAS ", &long, "9876543210").unwrap(),
            synth_chunk("9876543210")
        );
        // `gpl menu TITLE` with no choices.
        let mut menu = vec![0x48, 0x92, 0x05];
        menu.extend(darksun_tools_codec::pack("0123456789").unwrap());
        menu.push(0x4A);
        assert_eq!(spans(&menu)[0].text, "0123456789");
        assert!(matches!(
            shorten(b"GPL ", &menu, "Hi"),
            Err(TextEditError::CannotShorten { .. })
        ));
        // The last offset a 15-bit jump reaches, and one past it.
        let near = [vec![0x67; 0x7FF0], long.clone()].concat();
        assert!(shorten(b"GPL ", &near, "Hi").is_ok());
        // Nothing follows the instruction, so the jump has no target.
        assert!(matches!(
            shorten(b"GPL ", &near[..0x7FFF], "Hi"),
            Err(TextEditError::CannotShorten { .. })
        ));
        let far = [vec![0x67; 0x7FF1], long].concat();
        assert!(matches!(
            shorten(b"GPL ", &far, "Hi"),
            Err(TextEditError::CannotShorten { .. })
        ));
    }

    #[test]
    fn fewer_characters_in_as_many_bytes_need_no_jump() {
        // Six and seven characters both pack into seven bytes.
        let out = replace_strings_shorter(GPL, &synth_chunk("seven77"), &[(0, "sixsix")]);
        assert_eq!(out.unwrap(), synth_chunk("sixsix"));
    }
}
