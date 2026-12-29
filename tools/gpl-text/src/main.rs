//! `gpl-text`: fixed-length GPL string editing, one string at a time
//! or as a JSON table. The editing rules are GPLDocument's
//! (DarkSunTools, Apache-2.0): same character count implies the same
//! packed byte count, 7-bit symbols only. `--allow-shorter` also
//! takes shorter text; longer text is gpl-asm detour territory, see
//! docs/reference/detour-repairs.md.

use anyhow::{Context, Result, bail};
use clap::{Args, Parser};
use gff_edit::{FourCC, Gff, install_pipe_exit_hook, write_atomic};
use gpl_text::batch::{self, StringTable, read_chunk, script_kind};
use gpl_text::{collect_spans, replace_strings, replace_strings_shorter};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

#[derive(Parser)]
#[command(version, about = "Fixed-length GPL string editing for Dark Sun chunks")]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Args)]
struct ChunkArgs {
    /// Chunk kind (GPL or MAS).
    #[arg(long, default_value = "GPL")]
    kind: String,
    /// Chunk id.
    #[arg(long)]
    id: i32,
}

#[derive(Args)]
struct ShorterArgs {
    /// Also take text shorter than the original, and skip the freed
    /// bytes with a jump. For `gpl print string` and `gpl string copy`
    /// in GPL chunks. Not yet tried in the running game.
    #[arg(long)]
    allow_shorter: bool,
}

#[derive(clap::Subcommand)]
enum Command {
    /// List every string operand with its packed span.
    List {
        /// GFF file (typically GPLDATA.GFF).
        gff: PathBuf,
        #[command(flatten)]
        chunk: ChunkArgs,
    },
    /// Validate and apply a replacement for one string.
    Edit {
        /// GFF file to modify.
        gff: PathBuf,
        #[command(flatten)]
        chunk: ChunkArgs,
        /// The string operand's index (from `list`).
        #[arg(long)]
        index: usize,
        /// The replacement text: exactly the original's character
        /// count, 7-bit symbols, no 0x03.
        #[arg(long)]
        text: String,
        #[command(flatten)]
        shorter: ShorterArgs,
        /// Write the edited file here instead of over the input.
        #[arg(short, long)]
        output: Option<PathBuf>,
    },
    /// Export strings to a JSON table to translate.
    Export {
        /// GFF file (typically GPLDATA.GFF).
        gff: PathBuf,
        /// Chunk kind (GPL or MAS); used with --id.
        #[arg(long, default_value = "GPL", conflicts_with = "all")]
        kind: String,
        /// Chunk id.
        #[arg(long, required_unless_present = "all", conflicts_with = "all")]
        id: Option<i32>,
        /// Every GPL and MAS chunk in the file.
        #[arg(long)]
        all: bool,
        /// New JSON file. An existing file is never overwritten.
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Apply the replacements in a JSON table, all or none.
    Import {
        /// The GFF file the table was exported from.
        gff: PathBuf,
        /// The JSON table.
        strings: PathBuf,
        /// GFF file to write.
        #[arg(short, long, required_unless_present = "dry_run")]
        output: Option<PathBuf>,
        /// Check everything and write nothing.
        #[arg(long)]
        dry_run: bool,
        #[command(flatten)]
        shorter: ShorterArgs,
    },
}

fn load(gff: &Path) -> Result<Gff> {
    let bytes = fs::read(gff).with_context(|| format!("reading {}", gff.display()))?;
    Gff::from_bytes(bytes).with_context(|| format!("parsing {}", gff.display()))
}

fn save(path: &Path, bytes: &[u8]) -> Result<()> {
    write_atomic(path, bytes).with_context(|| format!("writing {}", path.display()))
}

fn warn(warnings: impl IntoIterator<Item = String>) {
    for w in warnings {
        eprintln!("warning: {w}");
    }
}

fn main() -> Result<()> {
    install_pipe_exit_hook();
    match Cli::parse().command {
        Command::List { gff, chunk } => {
            let parsed = load(&gff)?;
            let (spans, warning) =
                collect_spans(read_chunk(&parsed, script_kind(&chunk.kind)?, chunk.id)?);
            for span in &spans {
                println!(
                    "#{:<4} offset {:#06x} packed {:>3}B chars {:>2} {:?} {:?}",
                    span.index,
                    span.payload_offset,
                    span.packed_len,
                    span.text.chars().count(),
                    span.sub_type,
                    span.text
                );
            }
            warn(warning);
            println!("{} string(s)", spans.len());
        }
        Command::Edit {
            gff,
            chunk: ChunkArgs { kind, id },
            index,
            text,
            shorter: ShorterArgs { allow_shorter },
            output,
        } => {
            let parsed = load(&gff)?;
            let four = script_kind(&kind)?;
            let chunk = read_chunk(&parsed, four, id)?;
            let (spans, warning) = collect_spans(chunk);
            warn(warning);
            let edits = [(index, text.as_str())];
            let patched = if allow_shorter {
                replace_strings_shorter(four, chunk, &edits)?
            } else {
                replace_strings(chunk, &edits)?
            };
            let span = &spans[index]; // in range, or the edit failed
            let output = output.unwrap_or(gff);
            save(&output, &parsed.replace_chunk(four, id, &patched)?)?;
            println!(
                "string #{index} in {kind} {id}: {:?} -> {text:?} (packed {}B at {:#x}); {} written",
                span.text,
                span.packed_len,
                span.payload_offset,
                output.display()
            );
        }
        Command::Export {
            gff,
            kind,
            id,
            all: _,
            output,
        } => {
            let parsed = load(&gff)?;
            let chunks: Vec<(FourCC, i32)> = match id {
                Some(id) => vec![(script_kind(&kind)?, id)],
                None => parsed
                    .chunks()
                    .iter()
                    .filter(|c| matches!(&c.kind.0, b"GPL " | b"MAS "))
                    .map(|c| (c.kind, c.id))
                    .collect(),
            };
            if chunks.is_empty() {
                bail!("{} has no GPL or MAS chunks", gff.display());
            }
            let (table, warnings) = batch::export(&parsed, &chunks)?;
            warn(warnings);
            let mut json = serde_json::to_string_pretty(&table)?;
            json.push('\n');
            // The file may hold someone's translations already.
            fs::File::create_new(&output)
                .and_then(|mut f| f.write_all(json.as_bytes()))
                .with_context(|| format!("creating {}", output.display()))?;
            println!(
                "{} string(s) from {} chunk(s); {} written",
                table.strings.len(),
                chunks.len(),
                output.display()
            );
        }
        Command::Import {
            gff,
            strings,
            output,
            dry_run,
            shorter: ShorterArgs { allow_shorter },
        } => {
            let parsed = load(&gff)?;
            let json = fs::read_to_string(&strings)
                .with_context(|| format!("reading {}", strings.display()))?;
            let table: StringTable = serde_json::from_str(&json)
                .with_context(|| format!("parsing {}", strings.display()))?;
            let (bytes, changed) = batch::import(&parsed, &table, allow_shorter)?;
            match output {
                Some(output) if !dry_run => {
                    save(&output, &bytes)?;
                    println!("{changed} string(s) changed; {} written", output.display());
                }
                _ => println!("dry run: {changed} string(s) would change"),
            }
        }
    }
    Ok(())
}
