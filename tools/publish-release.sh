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
# uploaded and the exit code is 1. --selftest runs against a stand-in
# for gh; it publishes nothing.

set -euo pipefail

publish() {
    local tag="$1" zip="$2" version want have notes title
    version="${tag##*-v}"
    want=false
    case "${version%%+*}" in *-*) want=true ;; esac

    if have="$(gh release view "$tag" --json isPrerelease --jq .isPrerelease 2> /dev/null)"; then
        if [ "$have" != "$want" ]; then
            echo "publish-release.sh: $tag exists with prerelease=$have, but its" \
                 "version means prerelease=$want; correct it with: gh release edit" \
                 "$tag --prerelease=$want" >&2
            return 1
        fi
    else
        # The checkout can hold a tag as a bare commit, without its message.
        git fetch --quiet --force origin "refs/tags/$tag:refs/tags/$tag"
        notes="$(mktemp)"
        git for-each-ref "refs/tags/$tag" --format="%(contents)" > "$notes"
        title="$(head -n 1 "$notes")"
        set -- --title "${title#\#\# }" --notes-file "$notes" --verify-tag
        if [ "$want" = true ]; then
            set -- "$@" --prerelease
        fi
        gh release create "$tag" "$@"
        rm -f "$notes"
    fi
    gh release upload "$tag" "$zip" --clobber
}

selftest() {
    local s failures=0
    s="$(mktemp -d)"
    trap 'rm -rf "$s"' RETURN
    # The stand-ins log their arguments. $s/state holds what the
    # existing release says about itself; no file means no release.
    cat > "$s/gh" <<'EOF'
#!/usr/bin/env bash
here="$(dirname "$0")"
if [ "$2" = view ]; then cat "$here/state" 2> /dev/null; exit; fi
printf '%s\n' "$*" | sed 's/--notes-file [^ ]*/--notes-file N/' >> "$here/log"
EOF
    cat > "$s/git" <<'EOF'
#!/usr/bin/env bash
[ "$1" = fetch ] || echo "## darkfix-ds1 v9 (2026-01-01): Title"
EOF
    chmod +x "$s/gh" "$s/git"

    # check <label> <tag> <existing state or ""> <exit code> <expected log>
    check() {
        local rc=0
        rm -f "$s/state" "$s/log"
        : > "$s/log"
        if [ -n "$3" ]; then echo "$3" > "$s/state"; fi
        (PATH="$s:$PATH" publish "$2" z.zip) 2> /dev/null || rc=$?
        if [ "$rc" = "$4" ] && [ "$(cat "$s/log")" = "$5" ]; then
            echo "  PASS: $1"
        else
            echo "  FAIL: $1 (exit $rc)"; cat "$s/log"
            failures=$((failures + 1))
        fi
    }
    local beta=darkfix-ds1-v0.2.0-beta.9 stable=darkfix-ds2-v0.3.0
    local new="--title darkfix-ds1 v9 (2026-01-01): Title --notes-file N --verify-tag"
    check "a new beta is created as a prerelease" "$beta" "" 0 \
        "release create $beta $new --prerelease
release upload $beta z.zip --clobber"
    check "a new stable release is created as before" "$stable" "" 0 \
        "release create $stable $new
release upload $stable z.zip --clobber"
    check "build metadata alone is no prerelease" "$stable+a-b" "" 0 \
        "release create $stable+a-b $new
release upload $stable+a-b z.zip --clobber"
    check "an existing beta only gets the zip" "$beta" true 0 \
        "release upload $beta z.zip --clobber"
    check "an existing stable release only gets the zip" "$stable" false 0 \
        "release upload $stable z.zip --clobber"
    check "a beta marked as a full release stops" "$beta" false 1 ""
    check "a stable release marked as a prerelease stops" "$stable" true 1 ""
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
