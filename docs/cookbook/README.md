# Cookbook

End-to-end modding walkthroughs. Each entry is a real, runnable
workflow against the OpenDS toolkit: concrete commands,
expected output, roll-back instructions.

## Current entries

| Entry                                       | What it does                                        |
|---------------------------------------------|-----------------------------------------------------|
| [`edit-pc-hp.md`](edit-pc-hp.md)            | Edit a DS2 PC's HP / stats / XP via `save-inspect edit-pc` (CHARSAVE-based; works for DS2 active party + DS1 inactive char templates). |
| [`bootstrap-items.md`](bootstrap-items.md)  | Discover what an item id represents by tagging your CHARSAVE save and observing in DOSBox. Builds `syms/items.toml`. |
| [`edit-ds1-party.md`](edit-ds1-party.md)    | Edit your **DS1 active party** (HP / stats / weapon damage) via `ds1-party-edit.py` (DARKRUN-based; the right altitude for DS1). |
| [`author-first-darkfix.md`](author-first-darkfix.md) | The eight-step fix-authoring pipeline (pick, fixture, characterize, locate, author, prove, package, release); skeleton with the real tool commands. |
| [`patch-gpl-bytecode.md`](patch-gpl-bytecode.md) | Change one number in a game script with `gpl-asm --patch`, on a copy, and check the result. |
| [`capture-sessions.md`](capture-sessions.md) | The three play-session cards: played-save pairs, the mines-elevator runtime capture, the Phase 7-10 ladder. |

## Workflow conventions across entries

- Always preview with `--dry-run` before applying.
- Every edit takes an automatic `.bak.<...>` snapshot so roll
  back is a copy.
- Every entry's "Roll back" section shows the explicit command.
- The cookbook references the **`docs/reference/file-formats.md`** entry
  that documents the on-disk layout the edit touches, and the
  **`docs/reference/engine-quirks.md`** entry that flags any "obvious
  thing that doesn't work the obvious way."

## Covered in the tool READMEs

- Replace a sprite: [`image-extract`](../../tools/image-extract/README.md),
  "Packing".
- Add a test fixture: [`repro`](../../tools/repro/README.md), "Adding a new
  bug fixture".
- Build the HTML atlas of a game: [`atlas`](../../tools/atlas/README.md).

## What's missing

- **`add-inventory-slot.md`**: `save-inspect give-item`, for a PC with no
  empty slot left.

If you do this and write it up, send it in.
