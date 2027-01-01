#!/usr/bin/env bash
# publish-release.sh: attach a darkfix player zip to its GitHub release.
#
#   tools/publish-release.sh <tag> <zip>
#   tools/publish-release.sh --selftest
#
# Used by .github/workflows/release.yml. Creates the release when there
# is none, with the annotated tag's message as the notes and its heading
# as the title. A tag with a SemVer prerelease part (v0.2.0-beta.8)
# becomes a prerelease, so GitHub never shows it as the latest release.
# When the release exists but is marked the other way round, nothing is
# uploaded and the exit code is 1. Last, the notes get the zip's sha256,
# in place of an older one. --selftest runs against a stand-in for gh;
# it publishes nothing.

set -euo pipefail

publish() {
    local tag="$1" zip="$2" version want have title hash
    version="${tag#darkfix-ds?-v}"
    if [ "$version" = "$tag" ]; then
        echo "publish-release.sh: not a darkfix tag: $tag" >&2
        return 2
    fi
    # Before anything is created: a release without its zip would be live.
    if [ ! -f "$zip" ]; then
        echo "publish-release.sh: no such zip: $zip" >&2
        return 2
    fi
    want=false
    case "${version%%+*}" in *-*) want=true ;; esac
    # Global, for the trap: it runs when this function is long gone.
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT

    if have="$(gh release view "$tag" --json isPrerelease --jq .isPrerelease 2> "$work/err")"; then
        if [ "$have" != "$want" ]; then
            echo "publish-release.sh: $tag exists with prerelease=$have, but its" \
                 "version means prerelease=$want; correct it with: gh release edit" \
                 "$tag --prerelease=$want" >&2
            return 1
        fi
    elif ! grep -q "release not found" "$work/err"; then
        # No network, no access: that says nothing about the release.
        cat "$work/err" >&2
        echo "publish-release.sh: cannot tell whether $tag has a release" >&2
        return 1
    else
        # The checkout can hold a tag as a bare commit, without its message.
        git fetch --quiet --force origin "refs/tags/$tag:refs/tags/$tag"
        git for-each-ref "refs/tags/$tag" --format="%(contents)" > "$work/notes"
        title="$(head -n 1 "$work/notes")"
        set -- --title "${title#\#\# }" --notes-file "$work/notes" --verify-tag
        if [ "$want" = true ]; then
            set -- "$@" --prerelease
        fi
        gh release create "$tag" "$@"
    fi
    gh release upload "$tag" "$zip" --clobber

    # SECURITY.md promises it: the build is deterministic, so this is the
    # player's check of the download.
    hash="Zip sha256: \`$(sha256sum "$zip" | cut -d' ' -f1)\`"
    gh release view "$tag" --json body --jq .body > "$work/body"
    if ! grep -qxF "$hash" "$work/body"; then
        if grep -q '^Zip sha256: ' "$work/body"; then
            sed -i "s/^Zip sha256: .*/$hash/" "$work/body"
        else
            printf '\n%s\n' "$hash" >> "$work/body"
        fi
        gh release edit "$tag" --notes-file "$work/body"
    fi
}

selftest() {
    local s self failures=0
    self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
    s="$(mktemp -d)"
    trap 'rm -rf "$s"' RETURN
    # The stand-ins log their arguments, quoted. $s/state holds what the
    # existing release says about itself; no file means no release, and
    # $s/down makes every call fail. $s/body holds the release notes.
    cat > "$s/gh" <<'EOF'
#!/usr/bin/env bash
here="$(dirname "$0")"
if [ -f "$here/down" ]; then echo "error connecting to api.github.com" >&2; exit 1; fi
if [ "$2 $5" = "view isPrerelease" ]; then
    [ ! -f "$here/state" ] || exec cat "$here/state"
    echo "release not found" >&2
    exit 1
fi
if [ "$2" = view ]; then exec cat "$here/body"; fi
line="" last=""
for arg in "$@"; do
    if [ "$last" = --notes-file ]; then
        [ "$2" != edit ] || cat "$arg" > "$here/body"
        arg=N
    fi
    line+="$(printf '%q' "$arg") "
    last="$arg"
done
echo "${line% }" >> "$here/log"
[ ! -f "$here/refuse-$2" ]
EOF
    cat > "$s/git" <<'EOF'
#!/usr/bin/env bash
[ "$1" = fetch ] || echo "## darkfix-ds1 v9 (2026-01-01): Title"
EOF
    chmod +x "$s/gh" "$s/git"
    mkdir "$s/tmp"
    echo zip > "$s/a b.zip"
    local sum quoted="$s/a\\ b.zip"
    sum="Zip sha256: \`$(sha256sum "$s/a b.zip" | cut -d' ' -f1)\`"

    # check <label> <tag> <existing state or ""> <exit code> <expected log>
    # In its own process, as the workflow runs it: `set -e` is off inside
    # anything that `||` follows.
    check() {
        local rc=0
        rm -f "$s/state" "$s/log"
        : > "$s/log"
        if [ -n "$3" ]; then echo "$3" > "$s/state"; fi
        PATH="$s:$PATH" TMPDIR="$s/tmp" bash "$self" "$2" "${zip:-$s/a b.zip}" 2> /dev/null || rc=$?
        if [ "$rc" = "$4" ] && [ "$(cat "$s/log")" = "$5" ] && [ -z "$(ls -A "$s/tmp")" ]; then
            echo "  PASS: $1"
        else
            echo "  FAIL: $1 (exit $rc)"; cat "$s/log"; ls -A "$s/tmp"
            failures=$((failures + 1))
        fi
    }
    notes() {
        if [ "$(cat "$s/body")" = "$2" ]; then echo "  PASS: $1"; else
            echo "  FAIL: $1"; cat "$s/body"; failures=$((failures + 1))
        fi
    }
    local beta=darkfix-ds1-v0.2.0-beta.9 stable=darkfix-ds2-v0.3.0
    local new="--title darkfix-ds1\\ v9\\ \\(2026-01-01\\):\\ Title --notes-file N --verify-tag"
    echo "Notes." > "$s/body"
    check "a new beta is created as a prerelease" "$beta" "" 0 \
        "release create $beta $new --prerelease
release upload $beta $quoted --clobber
release edit $beta --notes-file N"
    notes "the notes end with the hash of the zip" "Notes.

$sum"
    check "a new stable release is created as before" "$stable" "" 0 \
        "release create $stable $new
release upload $stable $quoted --clobber"
    check "build metadata alone is no prerelease" "$stable+a-b" "" 0 \
        "release create $stable+a-b $new
release upload $stable+a-b $quoted --clobber"
    check "an existing beta only gets the zip" "$beta" true 0 \
        "release upload $beta $quoted --clobber"
    check "a prerelease part may hold -v" "darkfix-ds1-v1.0.0-v2" true 0 \
        "release upload darkfix-ds1-v1.0.0-v2 $quoted --clobber"
    printf 'Notes.\n\nZip sha256: `00`\nMore.\n' > "$s/body"
    check "an existing stable release gets the zip and the hash" "$stable" false 0 \
        "release upload $stable $quoted --clobber
release edit $stable --notes-file N"
    notes "an older hash is replaced" "Notes.

$sum
More."
    check "a beta marked as a full release stops" "$beta" false 1 ""
    check "a stable release marked as a prerelease stops" "$stable" true 1 ""
    check "another kind of tag stops" "gff-edit-v0.9.0" "" 2 ""
    zip="$s/none.zip" check "a missing zip stops before a release exists" "$beta" "" 2 ""
    touch "$s/refuse-create"
    check "a failed create stops and cleans up" "$beta" "" 1 \
        "release create $beta $new --prerelease"
    touch "$s/down"
    check "no network is not taken for no release" "$beta" "" 1 ""
    if [ "$failures" -gt 0 ]; then
        echo "publish-release.sh --selftest: FAIL ($failures)"
        return 1
    fi
    echo "publish-release.sh --selftest: PASS"
}

case "${1:-}" in
    --selftest) selftest ;;
    -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "$0" ;;
    *)
        if [ $# -ne 2 ]; then
            sed -n '2,/^$/s/^# \{0,1\}//p' "$0" >&2
            exit 2
        fi
        publish "$1" "$2" ;;
esac
