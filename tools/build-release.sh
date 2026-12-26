#!/usr/bin/env bash
# build-release.sh: assemble a darkfix player zip (spec.md section 4).
#
#   tools/build-release.sh <game> [version] [--out DIR]
#   tools/build-release.sh --selftest
#
#   game     ds1 or ds2; the dsN-patch/ directory must exist
#   version  optional; must match the patch's VERSION file (the
#            single source of truth per docs/reference/versioning.md);
#            defaults to it
#   --out    output directory (default: scratch/releases/, gitignored)
#
# Writes darkfix-<game>-v<version>.zip holding the flattened tree
# spec.md section 4 defines, so the player can run
# `python3 apply.py <game folder>` from the unzipped root:
#
#   manifest.toml   VERSION   apply.py   README.md   LICENSE   darkfix/   fixes/
#
# Gates before anything is zipped, run against the staged tree:
# every manifest fix is loaded through the real contract checker
# (plus the same two-enabled-fixes-one-target refusal cmd_apply
# enforces, so a manifest the applier rejects can never ship), the
# tree byte-compiles, and the staged applier passes --selftest.
# Zip entries carry fixed timestamps, so rebuilding an unchanged
# tree yields a byte-identical zip. --selftest exercises the gate
# logic against synthetic manifests whose enabled fixes overlap (as
# EDITS and as REPAIRS), which must refuse, and disjoint ones, which
# must pass.

set -euo pipefail

usage() {
    sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
}

# Gate 1 of the zip build: load every manifest fix (enabled or not;
# a player can flip any of them on) through apply.py's real contract
# checker, then replicate cmd_apply's composition refusal for the
# enabled set.
gate1_contracts() {
    python3 - "$1" <<'PY'
import importlib.util
import sys
from pathlib import Path

stage = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("staged_apply", stage / "apply.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
manifest = mod.P.load_manifest(stage / "manifest.toml")
targets = manifest["target"]["files"]
# spec 5 composition (2026-10-07 amendment): enabled fixes may share
# a target when their edit ranges are disjoint (the applier composes
# them into one write); overlapping ranges refuse, and gate 1 must
# refuse them too because every player's apply would.
# REPAIRS address a chunk, not the file, so they are compared per
# (target, kind, chunk id); no gff-cat or game data is needed.
ranges = {}
repairs = {}
for entry in manifest["fixes"]:
    fix = mod.load_fix_module(stage / entry["path"])
    target_rel = mod.check_fix_contract(fix, entry, targets)
    if entry.get("enabled", True):
        for i, d in enumerate(getattr(fix, "EDITS", [])):
            e = mod.P.Edit.from_dict(d, what=f"{fix.ID} edit {i}")
            start, end = e.offset, e.offset + len(e.replace)
            for r0, r1, other in ranges.get(target_rel, []):
                if start < r1 and r0 < end:
                    sys.exit(
                        f"gate 1: {fix.ID} edit at {start:#x} overlaps"
                        f" {other} edit at {r0:#x} in {target_rel}:"
                        " composed fixes must touch disjoint ranges;"
                        " every player's apply would refuse this manifest"
                    )
            ranges.setdefault(target_rel, []).append((start, end, fix.ID))
        for i, d in enumerate(getattr(fix, "REPAIRS", [])):
            r = mod.P.GplRepair.from_dict(d, what=f"{fix.ID} repair {i}")
            repairs.setdefault(target_rel, []).append((fix.ID, r))
        try:
            mod.P.check_repair_overlaps(repairs.get(target_rel, []))
        except mod.P.PatchError as e:
            sys.exit(f"gate 1: {target_rel}: {e}")
    print(f"  contract OK: {entry['id']}")
PY
}

game=""
version=""
out=""
selftest=""
while [ $# -gt 0 ]; do
    case "$1" in
        --out)
            [ $# -ge 2 ] || { echo "build-release.sh: --out needs a directory" >&2; exit 2; }
            out="$2"; shift 2 ;;
        --selftest)
            selftest=1; shift ;;
        -h|--help)
            usage; exit 0 ;;
        -*)
            echo "build-release.sh: unknown option: $1" >&2; exit 2 ;;
        *)
            if [ -z "$game" ]; then game="$1"
            elif [ -z "$version" ]; then version="$1"
            else
                echo "build-release.sh: unexpected argument: $1" >&2
                exit 2
            fi
            shift ;;
    esac
done

root="$(cd "$(dirname "$0")/.." && pwd)"

if [ -n "$selftest" ]; then
    # Regression for gate 1, not the zip: enabled fixes that OVERLAP
    # on one target must be refused and disjoint ones must compose
    # (2026-10-07 spec 5 amendment), for byte EDITS and for chunk
    # REPAIRS alike. Runs against a synthetic tree; touches nothing.
    s="$(mktemp -d)"
    trap 'command rm -rf "$s"' EXIT
    mkdir -p "$s/patch/fixes"
    cp "$root/ds1-patch/scripts/apply.py" "$s/patch/"
    cp -R "$root/ds1-patch/scripts/darkfix" "$s/patch/darkfix"
    hash64="0000000000000000000000000000000000000000000000000000000000000000"

    # write_fix <name> <EDITS list> <REPAIRS list>
    write_fix() {
        cat > "$s/patch/fixes/$1.py" <<EOF
"""Selftest fix."""
ID = "fix.selftest.$1"
TARGET = "TEST.DAT"
SOURCE_SHA256 = "$hash64"
EDITS = $2
REPAIRS = $3
def apply(source_path, dest_path):
    raise NotImplementedError
EOF
    }
    # expect <pass|refuse> <label> <fix> <fix>
    expect() {
        {
            printf '[meta]\nschema_version = 1\ngame = "ds1"\n'
            printf 'name = "selftest"\nlicense = "MIT"\n\n'
            printf '[target]\nsource = "GOG"\nengine_version = "1.10"\n\n'
            printf '[target.files]\n"TEST.DAT" = "%s"\n' "$hash64"
            for f in "$3" "$4"; do
                printf '\n[[fixes]]\nid = "fix.selftest.%s"\n' "$f"
                printf 'path = "fixes/%s.py"\nenabled = true\n' "$f"
            done
        } > "$s/patch/manifest.toml"
        got=pass
        gate1_contracts "$s/patch" > "$s/log" 2>&1 || got=refuse
        # A refusal must be the overlap, not some other breakage.
        if [ "$got" = refuse ] && ! grep -q overlaps "$s/log"; then
            got=broken
        fi
        if [ "$got" != "$1" ]; then
            echo "build-release.sh --selftest: FAIL: $2: wanted $1, got $got" >&2
            cat "$s/log" >&2
            exit 1
        fi
    }
    edit() { echo "[{\"offset\": $1, \"expect\": \"aabb\", \"replace\": \"1122\"}]"; }
    repair() {
        echo "[{\"kind\": \"GPL\", \"chunk_id\": $1, \"offset\": $2," \
             "\"expect\": \"aabbcc\", \"replace\": \"11223344\"}]"
    }
    write_fix edit-a "$(edit 16)" "[]"
    write_fix edit-b "$(edit 17)" "[]"
    write_fix edit-c "$(edit 1000)" "[]"
    write_fix repair-a "[]" "$(repair 1 16)"
    write_fix repair-b "[]" "$(repair 1 18)"
    write_fix repair-c "[]" "$(repair 1 19)"
    write_fix repair-d "[]" "$(repair 2 16)"
    expect refuse "overlapping EDITS" edit-a edit-b
    expect pass "disjoint EDITS" edit-a edit-c
    expect refuse "overlapping REPAIRS" repair-a repair-b
    expect pass "adjacent REPAIRS" repair-a repair-c
    expect pass "same offset in another chunk" repair-a repair-d
    echo "build-release.sh --selftest: PASS (overlaps refused, disjoint fixes compose)"
    exit 0
fi

[ -n "$game" ] || { usage >&2; exit 2; }
case "$game" in
    ds[0-9]) ;;
    *) echo "build-release.sh: game must be dsN (ds1, ds2), got: $game" >&2; exit 2 ;;
esac

patch_dir="$root/$game-patch"
[ -d "$patch_dir" ] || { echo "build-release.sh: no $game-patch/ directory" >&2; exit 2; }
# Friendly refusal while a patch has no applier (ds2 today): the
# alternative is a raw cp error after usage promised the game.
[ -f "$patch_dir/scripts/apply.py" ] || {
    echo "build-release.sh: $patch_dir has no applier yet (scripts/apply.py);" \
         "the release pipeline ships with that game's first fix" >&2
    exit 2
}

want="$(head -n 1 "$patch_dir/VERSION" | tr -d '[:space:]')"
[ -n "$want" ] || { echo "build-release.sh: $patch_dir/VERSION is empty" >&2; exit 2; }
if [ -n "$version" ] && [ "$version" != "$want" ]; then
    echo "build-release.sh: requested version $version does not match" \
         "$patch_dir/VERSION ($want); VERSION is the single source of truth" >&2
    exit 2
fi
version="$want"

stage="$(mktemp -d)"
trap 'command rm -rf "$stage"' EXIT

mkdir -p "$stage/fixes"
cp "$patch_dir/manifest.toml" "$patch_dir/VERSION" "$patch_dir/README.md" "$patch_dir/LICENSE" "$stage/"
cp "$patch_dir/scripts/apply.py" "$stage/"
cp -R "$patch_dir/scripts/darkfix" "$stage/darkfix"
# fixes/: scripts and writeups ship; caches and dir placeholders do not.
(cd "$patch_dir" && find fixes -type f \
    ! -path '*__pycache__*' ! -name '*.pyc' ! -name '.gitkeep' \
    -exec cp --parents {} "$stage/" \;)
find "$stage" -name '__pycache__' -type d -prune -exec rm -rf {} +

echo "staging $game-patch at $version:"

# Gate 1: the real contract checker plus the enabled-set
# composition refusal (see gate1_contracts).
gate1_contracts "$stage"

# Gate 2: the tree byte-compiles.
python3 -m compileall -q "$stage"

# Gate 3: the staged applier passes its own apply/verify/unapply
# selftest (synthetic cycle everywhere; the real-install cycles ride
# along when .games/ is present on the build machine).
python3 "$stage/apply.py" --selftest

# Gate 4: the direct CLI path finds its manifest in the flattened
# tree. --selftest always passes an explicit patch root, so without
# this a layout regression (manifest discovery) ships unseen.
python3 "$stage/apply.py" --status "$stage" > /dev/null

# The gates byte-compile the tree, so sweep the caches they wrote
# before anything is zipped.
find "$stage" -name '__pycache__' -type d -prune -exec rm -rf {} +
if [ -n "$(find "$stage" -name '*.pyc' -print -quit)" ]; then
    echo "build-release.sh: compiled Python files left in the staged tree" >&2
    exit 1
fi

out="${out:-$root/scratch/releases}"
mkdir -p "$out"
zip_path="$out/darkfix-$game-v$version.zip"
python3 - "$stage" "$zip_path" <<'PY'
import sys
import zipfile
from pathlib import Path

stage, out = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(p for p in stage.rglob("*") if p.is_file())
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for p in files:
        arc = p.relative_to(stage).as_posix()
        info = zipfile.ZipInfo(arc, date_time=(1980, 1, 1, 0, 0, 0))
        info.create_system = 3  # Unix, so the exec bit below survives
        mode = 0o100755 if arc == "apply.py" else 0o100644
        info.external_attr = mode << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, p.read_bytes())
PY

echo
echo "built: $zip_path ($(find "$stage" -type f | wc -l) files)"
sha256sum "$zip_path"
