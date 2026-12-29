# Security policy

## Supported artifacts

Only the latest tagged release of each artifact is supported: the
`darkfix-dsN` player zips and the tools under `tools/` (each with
its own `VERSION`, per `docs/reference/versioning.md`). Older releases get
no backported fixes; the fix is the next tag.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting: the **Security** tab
of this repository, then "Report a vulnerability". That keeps the
report private until a fix ships. Please do not open a public
issue for anything that describes how to corrupt a player's
install, sneak a hostile patch manifest past the applier, or
defeat the refusals described below.

Include: the artifact and version (`darkfix-ds1 v0.1.0`,
`gpl-asm 0.9.1`, ...), the affected game and install variant
(GOG 1.10 unless you know otherwise), and what a hostile manifest,
zip, or fix script could do. You will get a response on best
effort timing; this is a volunteer project.

## Verifying a player zip

The release notes quote the sha256 of the zip. Compare your download
with it:

```sh
sha256sum darkfix-dsN-vX.Y.Z.zip
```

If the hash does not match the release notes, do not run
`apply.py` from that zip. This check works for every release that
quotes a hash.

You can also rebuild a zip from its tag and get the same bytes. Use
Python 3.11 with the usual zlib, as the release workflow does:

```sh
git checkout darkfix-ds1-v0.2.0-beta.8
tools/build-release.sh ds1
```

Some newer systems build Python with zlib-ng, which compresses
differently: the zip then has another hash, but the files in it are the
same.

The rebuild matches from darkfix-ds1 0.2.0-beta.8 and darkfix-ds2 0.3.0
on. It does not match older zips, which stay as published:

- darkfix-ds1 0.1.1 to 0.2.0-beta.7 and darkfix-ds2 0.1.0 to 0.2.0 also
  contain Python cache files (`.pyc`) from the build machine. A rebuild
  leaves them out, so its hash differs. For darkfix-ds2 0.2.0 the
  published zip is `c78e12cc8789c178ed67ebed50746bd2bbcaf9dba23aabd6aea43116eab5dae7`
  and a rebuild is `748882a18b59bbe2aa5cb13d31984f221f36948f34c095d8075d4f7339916ce3`;
  all other files in it are the same.
- darkfix-ds1 0.1.0 is older than the build script and carries one later
  fix to `apply.py`, so its tag does not rebuild it.

## What the applier promises

The darkfix applier refuses to touch an install whose files do
not hash to the canonical values in `manifest.toml`; refuses any
edit whose original bytes do not match the fix's fingerprint;
refuses byte edits that change file length; refuses enabled fixes
whose edits overlap; and backs
up everything it writes to `darkfix-backup/` with a journal that
supports `--unapply`. Reports about ways around those guarantees
are exactly the reports we want above.
