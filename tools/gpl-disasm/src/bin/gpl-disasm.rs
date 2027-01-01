use std::io::Write;
use std::path::PathBuf;

use anyhow::{Context, Result, anyhow};
use clap::{CommandFactory, Parser, error::ErrorKind};
use gff_edit::{FourCC, Gff, install_pipe_exit_hook, write_atomic};
use gpl_disasm::{
    ChunkSummary, DisasmResult, OPCODES, Symbols, build_global_cfg, disassemble, render_text,
    write_dot, write_global_cfg_dot,
};

#[derive(Parser)]
#[command(
    name = "gpl-disasm",
    version,
    about = "Disassemble SSI's GPL bytecode from a GFF file."
)]
struct Cli {
    /// Path to a GFF file (typically GPLDATA.GFF).
    file: Option<PathBuf>,
    /// Chunk kind to disassemble. Accepts 3- or 4-character
    /// FOURCC; common values: `GPL`, `MAS`. Required unless
    /// `--all` or `--opcodes` is set.
    #[arg(long)]
    kind: Option<String>,
    /// Resource id of the chunk. Required unless `--all` or
    /// `--opcodes` is set.
    #[arg(long)]
    id: Option<i32>,
    /// Disassemble every `GPL ` and `MAS ` chunk in the file
    /// and write each as `<kind>-<id>.asm` (or `.json` with
    /// `--json`) under `<output>`.
    #[arg(long, requires = "output")]
    all: bool,
    /// Output path. For single-chunk mode: file or `-` for
    /// stdout (default stdout). For `--all` mode: required
    /// output directory.
    #[arg(short = 'o', long = "output")]
    output: Option<PathBuf>,
    /// Print the embedded opcode catalogue (one row per byte
    /// 0x00..0x80) and exit.
    #[arg(long)]
    opcodes: bool,
    /// Emit the disassembly as JSON instead of the text listing.
    /// Same shape for single-chunk and `--all` mode.
    #[arg(long)]
    json: bool,
    /// List discovered entry points (one per line). In `--all`
    /// mode each chunk's entries are written to
    /// `<output>/<kind>-<id>.entries`. In single-chunk mode the
    /// list goes to stdout (or `-o <file>` when set).
    #[arg(long)]
    entries: bool,
    /// Emit a Graphviz DOT control-flow graph. In single-chunk
    /// mode the argument is the output path (or `-` for stdout).
    /// In `--all` mode it must be a directory; one
    /// `<kind>-<id>.dot` per chunk is written there.
    #[arg(long)]
    cfg: Option<PathBuf>,
    /// Disable label rendering in the text listing; jump targets
    /// remain as integer offsets. JSON output is unaffected (the
    /// `cfg` field is always present).
    #[arg(long = "no-labels")]
    no_labels: bool,
    /// Directory containing hand-curated `opcodes.toml` /
    /// `functions.toml`. When provided, function-entry labels in
    /// both text and JSON output are decorated with the matching
    /// symbol name (`entry_0x0001 (iniya_dialog_start)`). Default:
    /// `tools/gpl-disasm/syms/` next to the binary if present,
    /// else no symbols are loaded.
    #[arg(long)]
    syms: Option<PathBuf>,
    /// Disable the default `tools/gpl-disasm/syms/` lookup. Useful
    /// for diff-friendly output when the curation catalogue is in
    /// flux.
    #[arg(long = "no-syms")]
    no_syms: bool,
    /// Emit a whole-file inter-chunk control-flow graph: nodes
    /// are GPL/MAS chunks, edges are `gpl global sub` (0x14) call
    /// sites. Argument is the output path (or `-` for stdout).
    /// Output format follows `--json`: DOT by default, JSON when
    /// `--json` is set. It is the only output, so it takes none of
    /// the options that select a chunk or another output.
    #[arg(
        long = "global-cfg",
        conflicts_with_all = ["all", "kind", "id", "cfg", "entries", "output"]
    )]
    global_cfg: Option<PathBuf>,
    /// Disassemble a bare GPL/MAS payload instead of a chunk inside
    /// a GFF file: pass a file path, or `-` for stdin. Built for
    /// darkfix repair verification (opends #61) -- pipe a repair's
    /// emitted chunk bytes straight in. `--kind` selects GPL (the
    /// default) or MAS; `--id` labels output (default 0). The same
    /// `--json` / `--cfg` / `--entries` / `--output` options apply.
    #[arg(
        long = "raw-chunk",
        conflicts_with_all = ["file", "all", "global_cfg"]
    )]
    raw_chunk: Option<String>,
}

fn main() -> Result<()> {
    install_pipe_exit_hook();
    let cli = Cli::parse();
    // One chunk has one output; with --all each kind has its own file.
    if !cli.all && cli.global_cfg.is_none() {
        let entries = cli.entries.then_some("--entries");
        let cfg = cli.cfg.as_ref().map(|_| "--cfg");
        let json = cli.json.then_some("--json");
        let output = cli.output.as_ref().and(cfg).map(|_| "--output");
        let used: Vec<&str> = [entries, cfg, json, output].into_iter().flatten().collect();
        if let [first, second, ..] = used[..] {
            let message = format!("{first} cannot be used with {second} for a single chunk");
            Cli::command()
                .error(ErrorKind::ArgumentConflict, message)
                .exit();
        }
    }

    if cli.opcodes {
        for (i, name) in OPCODES.iter().enumerate() {
            println!("0x{:02x}  {name}", i);
        }
        return Ok(());
    }

    if let Some(ref raw) = cli.raw_chunk {
        let bytes = read_raw_chunk(raw)?;
        let kind = cli.kind.clone().unwrap_or_else(|| "GPL".to_string());
        let fourcc = FourCC::parse_padded(&kind)?;
        if fourcc != FourCC(*b"GPL ") && fourcc != FourCC(*b"MAS ") {
            return Err(anyhow!(
                "--raw-chunk needs a GPL or MAS chunk kind (got {})",
                kind
            ));
        }
        let id = cli.id.unwrap_or(0);
        let basename = if raw == "-" {
            "<stdin>".to_string()
        } else {
            PathBuf::from(raw)
                .file_name()
                .and_then(|n| n.to_str())
                .unwrap_or(raw)
                .to_string()
        };
        let symbols = load_symbols(cli.syms.as_deref(), cli.no_syms)?;
        return render_single_chunk(&bytes, &fourcc, id, &basename, symbols.as_ref(), &cli);
    }

    let file = cli
        .file
        .clone()
        .ok_or_else(|| anyhow!("file path is required (or pass --opcodes)"))?;
    let gff = Gff::open(&file).with_context(|| format!("opening {}", file.display()))?;
    let file_basename = file
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("")
        .to_string();
    let symbols = load_symbols(cli.syms.as_deref(), cli.no_syms)?;

    if let Some(ref out_path) = cli.global_cfg {
        // Whole-file inter-chunk callgraph mode. Disassemble every
        // GPL/MAS chunk, collect cross-chunk calls, build the
        // GlobalCfg, render DOT (or JSON).
        let mut chunks: Vec<(String, i32, DisasmResult)> = Vec::new();
        for c in gff.chunks() {
            if c.kind != FourCC(*b"GPL ") && c.kind != FourCC(*b"MAS ") {
                continue;
            }
            let bytes = gff.read_chunk(c);
            let mut result = disassemble(bytes);
            let kind_str_padded = String::from_utf8_lossy(c.kind.as_bytes()).into_owned();
            if let Some(syms) = symbols.as_ref() {
                syms.decorate(&mut result, &file_basename, &kind_str_padded, c.id);
            }
            chunks.push((kind_str_padded, c.id, result));
        }
        let summaries: Vec<ChunkSummary> = chunks
            .iter()
            .filter_map(|(kind, id, res)| {
                res.cfg.as_ref().map(|cfg| ChunkSummary {
                    kind: kind.clone(),
                    chunk_id: *id,
                    cfg,
                    cross_chunk_calls: &res.cross_chunk_calls,
                })
            })
            .collect();
        let gcfg = build_global_cfg(&file_basename, &summaries, symbols.as_ref());
        let body = if cli.json {
            serde_json::to_string_pretty(&gcfg)? + "\n"
        } else {
            let mut buf: Vec<u8> = Vec::new();
            write_global_cfg_dot(&gcfg, &mut buf).context("rendering global CFG DOT")?;
            String::from_utf8(buf).context("DOT bytes not utf-8")?
        };
        if out_path.as_os_str() == "-" {
            std::io::stdout()
                .write_all(body.as_bytes())
                .context("writing global CFG to stdout")?;
        } else {
            write_atomic(out_path, body.as_bytes())
                .with_context(|| format!("writing global CFG to {}", out_path.display()))?;
        }
        eprintln!(
            "global CFG: {} chunks, {} cross-chunk edges from {}",
            gcfg.nodes.len(),
            gcfg.edges.len(),
            file_basename
        );
        return Ok(());
    }

    if cli.all {
        let out_dir = cli
            .output
            .ok_or_else(|| anyhow!("--all requires -o <dir>"))?;
        std::fs::create_dir_all(&out_dir)
            .with_context(|| format!("creating {}", out_dir.display()))?;
        if let Some(ref cfg_dir) = cli.cfg {
            std::fs::create_dir_all(cfg_dir)
                .with_context(|| format!("creating {}", cfg_dir.display()))?;
        }
        let ext = if cli.json { "json" } else { "asm" };
        let mut count = 0usize;
        let mut aligned_count = 0usize;
        for c in gff.chunks() {
            if c.kind != FourCC(*b"GPL ") && c.kind != FourCC(*b"MAS ") {
                continue;
            }
            let bytes = gff.read_chunk(c);
            let mut result = disassemble(bytes);
            if let Some(syms) = symbols.as_ref() {
                let kind_str_padded = String::from_utf8_lossy(c.kind.as_bytes()).into_owned();
                syms.decorate(&mut result, &file_basename, &kind_str_padded, c.id);
            }
            if result.aligned {
                aligned_count += 1;
            }
            let body = if cli.json {
                serde_json::to_string_pretty(&result)? + "\n"
            } else {
                render_text(&result, !cli.no_labels)
            };
            let kind_str = String::from_utf8_lossy(c.kind.as_bytes())
                .trim_end()
                .to_string();
            let name = format!("{}-{}.{}", kind_str, c.id, ext);
            let path = out_dir.join(&name);
            std::fs::write(&path, body).with_context(|| format!("writing {}", path.display()))?;
            if let Some(ref cfg_dir) = cli.cfg
                && let Some(ref cfg) = result.cfg
            {
                let dot_name = format!("{}-{}.dot", kind_str, c.id);
                let dot_path = cfg_dir.join(&dot_name);
                let mut f = std::fs::File::create(&dot_path)
                    .with_context(|| format!("creating {}", dot_path.display()))?;
                write_dot(cfg, &result.instructions, &mut f)
                    .with_context(|| format!("writing {}", dot_path.display()))?;
            }
            if cli.entries {
                let entries_name = format!("{}-{}.entries", kind_str, c.id);
                let entries_path = out_dir.join(&entries_name);
                let entries_body = if let Some(ref cfg) = result.cfg {
                    cfg.entry_points
                        .iter()
                        .map(|o| format!("{:#06x}\n", o))
                        .collect::<String>()
                } else {
                    String::new()
                };
                std::fs::write(&entries_path, entries_body)
                    .with_context(|| format!("writing {}", entries_path.display()))?;
            }
            count += 1;
        }
        eprintln!(
            "disassembled {count} GPL/MAS chunks ({aligned_count} aligned) into {}",
            out_dir.display()
        );
        return Ok(());
    }

    let kind = cli
        .kind
        .clone()
        .ok_or_else(|| anyhow!("--kind is required (or pass --all / --opcodes)"))?;
    let id = cli.id.ok_or_else(|| anyhow!("--id is required"))?;
    let fourcc = FourCC::parse_padded(&kind)?;
    let bytes = gff
        .read(fourcc, id)
        .ok_or_else(|| anyhow!("no chunk '{}' id={} in {}", fourcc, id, file.display()))?;
    render_single_chunk(bytes, &fourcc, id, &file_basename, symbols.as_ref(), &cli)
}

/// The single-chunk rendering tail shared by the GFF path and
/// `--raw-chunk`: symbols decoration, then entries / DOT / listing.
fn render_single_chunk(
    bytes: &[u8],
    fourcc: &FourCC,
    id: i32,
    basename: &str,
    symbols: Option<&Symbols>,
    cli: &Cli,
) -> Result<()> {
    let mut result = disassemble(bytes);
    if let Some(syms) = symbols {
        let kind_str_padded = String::from_utf8_lossy(fourcc.as_bytes()).into_owned();
        syms.decorate(&mut result, basename, &kind_str_padded, id);
    }

    if cli.entries {
        let body = result
            .cfg
            .as_ref()
            .map(|c| {
                c.entry_points
                    .iter()
                    .map(|o| format!("{:#06x}\n", o))
                    .collect::<String>()
            })
            .unwrap_or_default();
        write_or_stdout(cli.output.as_deref(), body.as_bytes(), "entries")?;
        return Ok(());
    }

    if let Some(ref cfg_path) = cli.cfg {
        let cfg = result
            .cfg
            .as_ref()
            .ok_or_else(|| anyhow!("--cfg requires an aligned disassembly (got best_effort)"))?;
        let mut buf: Vec<u8> = Vec::new();
        write_dot(cfg, &result.instructions, &mut buf).context("rendering DOT")?;
        if cfg_path.as_os_str() == "-" {
            std::io::stdout()
                .write_all(&buf)
                .context("writing DOT to stdout")?;
        } else {
            write_atomic(cfg_path, &buf)
                .with_context(|| format!("writing DOT to {}", cfg_path.display()))?;
        }
        return Ok(());
    }

    let body = if cli.json {
        serde_json::to_string_pretty(&result)? + "\n"
    } else {
        render_text(&result, !cli.no_labels)
    };

    write_or_stdout(cli.output.as_deref(), body.as_bytes(), "listing")?;
    Ok(())
}

/// Read a `--raw-chunk` source: `-` is stdin, anything else a path.
fn read_raw_chunk(raw: &str) -> Result<Vec<u8>> {
    if raw == "-" {
        let mut buf = Vec::new();
        std::io::Read::read_to_end(&mut std::io::stdin(), &mut buf)
            .context("reading raw chunk from stdin")?;
        Ok(buf)
    } else {
        std::fs::read(raw).with_context(|| format!("reading raw chunk from {raw}"))
    }
}

fn write_or_stdout(target: Option<&std::path::Path>, body: &[u8], label: &str) -> Result<()> {
    match target {
        Some(path) if path.as_os_str() != "-" => write_atomic(path, body)
            .with_context(|| format!("writing {label} to {}", path.display())),
        _ => std::io::stdout()
            .write_all(body)
            .with_context(|| format!("writing {label} to stdout")),
    }
}

// Text rendering moved into the gpl-disasm library (see
// `render_text`). The binary just calls it; both the binary
// output and the gpl-asm round-trip test go through the same
// path.

/// `--no-syms`, else [`Symbols::discover`].
fn load_symbols(explicit: Option<&std::path::Path>, no_syms: bool) -> Result<Option<Symbols>> {
    if no_syms {
        return Ok(None);
    }
    Symbols::discover(explicit).context("loading symbols")
}
