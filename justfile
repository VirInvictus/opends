# The full pre-push gate (what CI runs), one command. Ruff is pinned
# by the root ruff.toml; the uvx calls honor the pin regardless of
# the system ruff version. CI fails when its selftest list and the
# one below differ.

gate: rust python
    @echo "gate: all green"

rust:
    cargo fmt --all --check
    cargo clippy --workspace --all-targets -- -D warnings
    cargo test --workspace

python:
    uvx ruff@0.15.20 check tools ds1-patch ds2-patch
    uvx ruff@0.15.20 format --check tools ds1-patch ds2-patch
    python3 -m compileall -q tools ds1-patch ds2-patch
    diff -r --exclude=__pycache__ ds1-patch/scripts ds2-patch/scripts
    python3 tools/ovr-map/ovr-map.py --selftest
    python3 tools/ovr-map/scripts/diff-official.py --selftest
    python3 tools/ovr-map/scripts/gpl-xref.py --selftest
    python3 tools/ovr-map/scripts/propose-exe-symbols.py --selftest
    python3 tools/ovr-map/scripts/xref-string.py --selftest
    python3 tools/exe-patch/exe-patch.py --selftest
    python3 tools/repro/repro.py --selftest
    python3 tools/atlas/atlas.py --selftest
    python3 tools/gff-edit/scripts/format-coverage.py --selftest
    python3 tools/gff-edit/scripts/extract-catalogue.py --selftest
    python3 ds1-patch/scripts/apply.py --selftest
    python3 ds2-patch/scripts/apply.py --selftest
    tools/build-release.sh --selftest
    tools/publish-release.sh --selftest
    python3 tools/gpl-disasm/scripts/global-state-sweep.py --selftest
    python3 tools/gpl-disasm/scripts/dead-trigger-sweep.py --selftest
    python3 tools/verify-install/verify-install.py --selftest
    python3 tools/audio-extract/audio-extract.py --selftest
    python3 tools/audio-extract/scripts/audio-cue-sweep.py --selftest
    python3 tools/xmi2mid/xmi2mid.py --selftest
    python3 tools/save-inspect/scripts/save-inspect-selftest.py
    python3 tools/dialog-extract/dialog-extract.py --selftest
    python3 tools/opcode-fuzz/opcode-fuzz.py --selftest
