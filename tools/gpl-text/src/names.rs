//! JSON export and import of names that are not in scripts: creatures
//! and other objects (`RDFF` chunks) and the DS2 spells (`DATA`
//! chunks). Each sits in a fixed-size field, padded with NUL bytes.
//!
//! Translating these the same way as the strings follows
//! `TimQuester/DarkSunTools` (Apache-2.0); the code and the format are
//! OpenDS's own. The field positions are in
//! `docs/reference/object-formats.md`.

use crate::batch::SCHEMA_VERSION;
use gff_edit::{FourCC, Gff, GffError};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use thiserror::Error;

const RDFF: FourCC = FourCC(*b"RDFF");
const DATA: FourCC = FourCC(*b"DATA");
/// The size of a DS2 spell record. Other `DATA` chunks are no spells.
const SPELL_LEN: usize = 73;

/// An exported name table.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct NameTable {
    pub schema_version: u32,
    pub names: Vec<NameEntry>,
}

/// One name. A translator fills in `replacement`; the other fields say
/// where the name is and are checked on import.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct NameEntry {
    /// `RDFF` or `DATA`.
    pub kind: String,
    pub id: i32,
    pub field: Field,
    /// Where the field starts in its chunk.
    pub offset: usize,
    /// The most characters a replacement can have.
    pub max_len: usize,
    pub original: String,
    /// The new name, or null to leave the name alone.
    #[serde(default)]
    pub replacement: Option<String>,
}

/// What a name belongs to.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Field {
    /// A creature (the combat block).
    Creature,
    /// A named DS2 object that does not fight (the mini block).
    Object,
    Spell,
    /// The short form of a spell's name.
    SpellShort,
}

#[derive(Debug, Error)]
pub enum NameError {
    #[error("schema_version {0} is not supported (expected {SCHEMA_VERSION})")]
    SchemaVersion(u32),
    #[error("{kind} is not a chunk kind with names (RDFF or DATA)")]
    Kind { kind: String },
    #[error("{kind} {id} offset {offset}: this file does not have that name as it was exported")]
    Stale {
        kind: String,
        id: i32,
        offset: usize,
    },
    #[error("{kind} {id} offset {offset}: this name is in the table twice")]
    Twice {
        kind: String,
        id: i32,
        offset: usize,
    },
    #[error("{kind} {id} {text:?}: {reason}")]
    Text {
        kind: String,
        id: i32,
        text: String,
        reason: String,
    },
    #[error(transparent)]
    Gff(#[from] GffError),
}

/// A name's place in its chunk. The last of the `width` bytes stays NUL.
struct Slot {
    field: Field,
    offset: usize,
    width: usize,
}

impl Slot {
    /// The name as the file has it: up to the first NUL. A few shipped
    /// names fill the field to the last byte.
    fn text(&self, chunk: &[u8]) -> String {
        let bytes = &chunk[self.offset..self.offset + self.width];
        let bytes = bytes.iter().take_while(|&&b| b != 0);
        bytes.map(|&b| b as char).collect()
    }
}

/// The names of one chunk. The second value says where an `RDFF` chain
/// breaks off, if it does.
fn slots(kind: FourCC, chunk: &[u8]) -> (Vec<Slot>, Option<String>) {
    let slot = |field, offset, width| Slot {
        field,
        offset,
        width,
    };
    if kind == DATA {
        let spell = chunk.len() == SPELL_LEN;
        let both = [slot(Field::Spell, 32, 32), slot(Field::SpellShort, 64, 9)];
        return (both.into_iter().filter(|_| spell).collect(), None);
    }
    // A chain of blocks: a 10-byte header, then its payload. A header
    // that starts with -1 ends it, whatever follows.
    let mut found = Vec::new();
    let mut at = 0;
    while let Some(header) = chunk.get(at..at + 10) {
        if header[0] == 0xFF {
            return (found, None);
        }
        let word = |i| i16::from_le_bytes([header[i], header[i + 1]]);
        let start = at + 10;
        let end = usize::try_from(word(8)).map_or(usize::MAX, |len| start + len);
        if end > chunk.len() {
            break;
        }
        match (word(2), end - start) {
            (2, 58) => found.push(slot(Field::Creature, start + 40, 16)),
            (2, 49) => found.push(slot(Field::Creature, start + 33, 16)),
            (5, 23) => found.push(slot(Field::Object, start + 5, 16)),
            _ => {}
        }
        at = end;
    }
    let warning = format!("the record is damaged at byte {at:#x}; names after it are missing");
    (found, Some(warning))
}

/// Export every name in the file. The second value holds a warning for
/// each damaged chunk.
pub fn export(gff: &Gff) -> (NameTable, Vec<String>) {
    let mut names = Vec::new();
    let mut warnings = Vec::new();
    for c in gff.chunks() {
        if c.kind != RDFF && c.kind != DATA {
            continue;
        }
        let chunk = gff.read_chunk(c);
        let (found, warning) = slots(c.kind, chunk);
        warnings.extend(warning.map(|w| format!("{} {}: {w}", c.kind, c.id)));
        names.extend(found.iter().map(|slot| NameEntry {
            kind: c.kind.to_string(),
            id: c.id,
            field: slot.field,
            offset: slot.offset,
            max_len: slot.width - 1,
            original: slot.text(chunk),
            replacement: None,
        }));
    }
    let table = NameTable {
        schema_version: SCHEMA_VERSION,
        names,
    };
    (table, warnings)
}

/// Apply a table's replacements to `gff`, all or none. As with
/// [`crate::batch::import`], every entry has to describe a name this
/// file has. Only the bytes of changed fields differ. Returns the new
/// file and how many names changed.
pub fn import(gff: &Gff, table: &NameTable) -> Result<(Vec<u8>, usize), NameError> {
    if table.schema_version != SCHEMA_VERSION {
        return Err(NameError::SchemaVersion(table.schema_version));
    }
    let mut by_chunk: BTreeMap<([u8; 4], i32), BTreeMap<usize, &NameEntry>> = BTreeMap::new();
    for entry in &table.names {
        let kind = match FourCC::parse_padded(&entry.kind) {
            Ok(kind) if kind == RDFF || kind == DATA => kind,
            _ => {
                return Err(NameError::Kind {
                    kind: entry.kind.clone(),
                });
            }
        };
        let entries = by_chunk.entry((kind.0, entry.id)).or_default();
        if entries.insert(entry.offset, entry).is_some() {
            return Err(NameError::Twice {
                kind: entry.kind.clone(),
                id: entry.id,
                offset: entry.offset,
            });
        }
    }
    let mut patched: Vec<(FourCC, i32, Vec<u8>)> = Vec::new();
    let mut changed = 0;
    for ((kind, id), entries) in by_chunk {
        let kind = FourCC(kind);
        let old = crate::batch::read_chunk(gff, kind, id)?;
        let (found, _) = slots(kind, old);
        let mut chunk = old.to_vec();
        for (offset, entry) in entries {
            let slot = found
                .iter()
                .find(|s| {
                    (s.offset, s.field, s.width - 1) == (offset, entry.field, entry.max_len)
                        && s.text(old) == entry.original
                })
                .ok_or_else(|| NameError::Stale {
                    kind: entry.kind.clone(),
                    id,
                    offset,
                })?;
            let Some(text) = entry.replacement.as_deref() else {
                continue;
            };
            if text == entry.original {
                continue;
            }
            check_text(text, entry.max_len).map_err(|reason| NameError::Text {
                kind: entry.kind.clone(),
                id,
                text: text.to_string(),
                reason,
            })?;
            let field = &mut chunk[offset..offset + slot.width];
            field.fill(0);
            field[..text.len()].copy_from_slice(text.as_bytes());
            changed += 1;
        }
        if chunk != old {
            patched.push((kind, id, chunk));
        }
    }
    let updates: Vec<_> = patched
        .iter()
        .map(|(kind, id, bytes)| (*kind, *id, bytes.as_slice()))
        .collect();
    Ok((gff.replace_chunks(&updates)?, changed))
}

fn check_text(text: &str, max_len: usize) -> Result<(), String> {
    if text.is_empty() {
        return Err("a name cannot be empty; use null to keep the old one".into());
    }
    if let Some(bad) = text.chars().find(|c| !c.is_ascii() || c.is_ascii_control()) {
        return Err(format!("{bad:?} is not a printable 7-bit character"));
    }
    if text.len() > max_len {
        let len = text.len();
        return Err(format!("{len} characters, but only {max_len} fit"));
    }
    Ok(())
}
