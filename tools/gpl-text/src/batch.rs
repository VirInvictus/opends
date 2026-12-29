//! JSON export and import of every string, for translations.
//!
//! The workflow (export to JSON, translate, import) follows
//! `TimQuester/DarkSunTools`; the format here is OpenDS's own.

use crate::{StringSpan, TextEditError, collect_spans, replace_strings, replace_strings_shorter};
use gff_edit::{FourCC, Gff, GffError};
use gpl_disasm::StringSubType;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use thiserror::Error;

/// The only format version there is.
pub const SCHEMA_VERSION: u32 = 1;

/// An exported string table.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct StringTable {
    pub schema_version: u32,
    pub strings: Vec<StringEntry>,
}

/// One string. A translator fills in `replacement`; the other fields
/// say where the string is and are checked on import.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct StringEntry {
    /// `GPL` or `MAS`.
    pub kind: String,
    pub id: i32,
    /// The string's position in its chunk, as `gpl-text list` shows it.
    pub index: usize,
    pub payload_offset: usize,
    pub packed_len: usize,
    pub sub_type: StringSubType,
    pub original: String,
    /// The new text, or null to leave the string alone.
    #[serde(default)]
    pub replacement: Option<String>,
}

#[derive(Debug, Error)]
pub enum BatchError {
    #[error("schema_version {0} is not supported (expected {SCHEMA_VERSION})")]
    SchemaVersion(u32),
    #[error("{kind} is not a script chunk kind (GPL or MAS)")]
    Kind { kind: String },
    #[error("{kind} {id} string {index}: this file does not have that string as it was exported")]
    Stale { kind: String, id: i32, index: usize },
    #[error("{kind} {id}: {source}")]
    Edit {
        kind: String,
        id: i32,
        source: TextEditError,
    },
    #[error(transparent)]
    Gff(#[from] GffError),
}

/// A chunk's bytes, or the error that names it.
pub fn read_chunk(gff: &Gff, kind: FourCC, id: i32) -> Result<&[u8], GffError> {
    gff.read(kind, id)
        .ok_or(GffError::ChunkNotFound { kind, id })
}

/// `GPL` / `MAS` (padded or not) as a chunk kind.
pub fn script_kind(kind: &str) -> Result<FourCC, BatchError> {
    match FourCC::parse_padded(kind) {
        Ok(four) if matches!(&four.0, b"GPL " | b"MAS ") => Ok(four),
        _ => Err(BatchError::Kind {
            kind: kind.to_string(),
        }),
    }
}

impl StringEntry {
    fn new(kind: &str, id: i32, span: StringSpan) -> Self {
        Self {
            kind: kind.to_string(),
            id,
            index: span.index,
            payload_offset: span.payload_offset,
            packed_len: span.packed_len,
            sub_type: span.sub_type,
            original: span.text,
            replacement: None,
        }
    }

    fn describes(&self, span: &StringSpan) -> bool {
        (self.payload_offset, self.packed_len, self.sub_type)
            == (span.payload_offset, span.packed_len, span.sub_type)
            && self.original == span.text
    }
}

/// Export the strings of the given chunks. The second value holds a
/// warning for each chunk whose list is incomplete.
pub fn export(gff: &Gff, chunks: &[(FourCC, i32)]) -> Result<(StringTable, Vec<String>), GffError> {
    let mut strings = Vec::new();
    let mut warnings = Vec::new();
    for &(four, id) in chunks {
        let kind = four.to_string().trim_end().to_string();
        let (spans, warning) = collect_spans(read_chunk(gff, four, id)?);
        warnings.extend(warning.map(|w| format!("{kind} {id}: {w}")));
        strings.extend(spans.into_iter().map(|s| StringEntry::new(&kind, id, s)));
    }
    let table = StringTable {
        schema_version: SCHEMA_VERSION,
        strings,
    };
    Ok((table, warnings))
}

/// Apply a table's replacements to `gff`, all or none. Every entry has
/// to describe a string this file has, also one without a replacement,
/// so a table from another version of the game is refused. With
/// `allow_shorter`, [`replace_strings_shorter`] does the editing.
/// Returns the new file and how many strings changed.
pub fn import(
    gff: &Gff,
    table: &StringTable,
    allow_shorter: bool,
) -> Result<(Vec<u8>, usize), BatchError> {
    if table.schema_version != SCHEMA_VERSION {
        return Err(BatchError::SchemaVersion(table.schema_version));
    }
    let mut by_chunk: BTreeMap<([u8; 4], i32), Vec<&StringEntry>> = BTreeMap::new();
    for entry in &table.strings {
        let four = script_kind(&entry.kind)?;
        by_chunk.entry((four.0, entry.id)).or_default().push(entry);
    }
    let mut patched: Vec<(FourCC, i32, Vec<u8>)> = Vec::new();
    let mut changed = 0;
    for ((four, id), entries) in by_chunk {
        let four = FourCC(four);
        let chunk = read_chunk(gff, four, id)?;
        let (spans, _) = collect_spans(chunk);
        let mut edits = Vec::new();
        for entry in &entries {
            if !spans.get(entry.index).is_some_and(|s| entry.describes(s)) {
                return Err(BatchError::Stale {
                    kind: entry.kind.clone(),
                    id,
                    index: entry.index,
                });
            }
            // A replacement equal to the original is no edit, so it is
            // fine on the forms that cannot be edited too.
            if let Some(text) = entry.replacement.as_deref()
                && text != entry.original
            {
                edits.push((entry.index, text));
            }
        }
        if edits.is_empty() {
            continue;
        }
        changed += edits.len();
        let new_chunk = if allow_shorter {
            replace_strings_shorter(four, chunk, &edits)
        } else {
            replace_strings(chunk, &edits)
        }
        .map_err(|source| BatchError::Edit {
            kind: entries[0].kind.clone(),
            id,
            source,
        })?;
        patched.push((four, id, new_chunk));
    }
    let updates: Vec<_> = patched
        .iter()
        .map(|(kind, id, bytes)| (*kind, *id, bytes.as_slice()))
        .collect();
    Ok((gff.replace_chunks(&updates)?, changed))
}
