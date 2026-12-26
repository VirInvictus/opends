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
//! changes are refused by design; a length-changing edit is a
//! gpl-asm job (see `docs/reference/detour-repairs.md`), not a string edit.
//!
//! [`batch`] adds the JSON export/import used for translations.

use gpl_disasm::{StringSubType, darksun_tools_codec, disassemble, parse_string_operand_spans};
use std::collections::BTreeMap;
use std::io::{self, Write};
use std::path::Path;
use thiserror::Error;

pub mod batch;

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
    if got != expected {
        return Err(TextEditError::LengthMismatch {
            index: span.index,
            expected,
            packed_len: span.packed_len,
            got,
        });
    }
    let packed = darksun_tools_codec::pack(replacement).ok_or(TextEditError::VerifyFailed)?;
    if packed.len() != span.packed_len {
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

/// Write `bytes` to `path` through a temporary file beside it, so an
/// interrupted write leaves the old file whole. A symlink's target is
/// replaced, not the link, and the file keeps its permissions.
pub fn write_atomic(path: &Path, bytes: &[u8]) -> io::Result<()> {
    let target = std::fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    let name = target
        .file_name()
        .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "not a file path"))?;
    let mut temp_name = std::ffi::OsString::from(".");
    temp_name.push(name);
    temp_name.push(format!(".{}.tmp", std::process::id()));
    let temp = target.with_file_name(temp_name);
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&temp)?;
    let result = (|| {
        file.write_all(bytes)?;
        if let Ok(meta) = std::fs::metadata(&target) {
            file.set_permissions(meta.permissions())?;
        }
        file.sync_all()?;
        std::fs::rename(&temp, &target)
    })();
    if result.is_err() {
        let _ = std::fs::remove_file(&temp);
    }
    result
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
}
