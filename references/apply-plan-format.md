# Apply-plan format

Steps 8-9 of the workflow: turn `decisions.json` (exported from the curation UI)
into an auditable plan, then apply it behind one confirmation.

## Contents

- Input: decisions.json
- Checking the audit id
- Per-verdict edits
- Drift and staleness handling
- The apply-plan document
- The apply gate and execution

## Input: decisions.json

The curation UI exports one decision per rule, either as a downloaded
`decisions-<YYYY-MM-DD>.json` or as the same JSON pasted into the chat:

```json
{
  "meta": { "title": "...", "auditId": "3df7714db44a990e", "exported": "...",
            "commits": [ { "root": "~/.claude", "hash": "abc1234", "branch": "main", "dirty": false } ] },
  "decisions": [
    { "id": "G1", "category": "global-claudemd", "title": "...",
      "source": "CLAUDE.md > Workflow", "loaded": "always",
      "verdict": "drop", "original": "the rule's verbatim text",
      "modifiedText": "", "target": "", "notes": "" }
  ]
}
```

`verdict` is `reviewed`, `drop`, `modify`, `move`, `merge`, or `unreviewed`.
`original` is the rule's verbatim source text (`text` in rules.json).
`modifiedText` is set only for `modify`; `target` only for `move` (a free-text
destination, file and section) and `merge` (the id of the rule to merge into).
Keep is the default outcome: only `drop`, `modify`, `move` and `merge` change
files.

## Checking the audit id

Before anything else, compare `meta.auditId` with
`python build_curator.py rules.json --audit-id` for the `rules.json` the page
was built from. A mismatch means the decisions belong to another audit or
another build of the corpus: stop and ask, do not plan against them. An export
with no `auditId` predates this check; confirm with the user which audit it
came from.

## Per-verdict edits

- **reviewed** — no-op. The human examined the rule and kept it. Do not touch the file.
- **unreviewed** — no-op. Kept by default (not examined). Do not touch the file,
  but report the count of unreviewed rules so the human knows what was left
  unexamined.
- **drop** — remove the rule from its source. For a memory entry, this means
  **both** deleting the entry file **and** removing its pointer line in
  `MEMORY.md`. One change set, both halves; a dangling pointer is a broken state.
- **modify** — replace the rule's text with `modifiedText`. If `modifiedText` is
  empty for a modify verdict, flag it and skip rather than guess the rewrite.
  If it equals `original` the human changed nothing: report it as a no-op keep.
- **move** — remove the rule from its source and add `original`, unchanged, at
  `target`. Both halves in one change set, like a memory drop: a rule removed
  but not added is lost, and one added but not removed is a duplicate. For a
  memory entry, moving the entry also moves or removes its `MEMORY.md` pointer;
  frontmatter belongs to the old home and moves only if the destination is also
  a memory entry.
  If `target` is empty or ambiguous, flag and skip. A destination file that
  does not exist yet is created, and the plan says so.
- **merge** — fold any content of this rule that `target` (another rule id in
  the same export) does not already carry into the target rule, then drop this
  rule as for **drop**. The plan shows the target's before and after, and the
  removal. If the target is itself dropped, merged, or missing, or nothing in
  this rule is unique, say so: the merge reduces to a plain drop, and the plan
  names it as one. Never merge into a rule the human did not name.

Treat any other verdict as a no-op keep.

**Orphaned structure.** When dropping a rule empties the structure around it (a
section heading whose last rule you just removed, a now-empty list), remove that
orphaned structure in the same edit. Remove only the orphan your own drop
created; leave unrelated nearby structure alone.

## Drift and staleness handling

Compute every edit against the **current** contents of the source files at apply
time, not against the snapshot captured during curation.

Where `meta.commits` carries pins, resolve them first — per pinned repo,
`git log --oneline <hash>..HEAD -- <sources>` names committed drift and
`git status --porcelain -- <sources>` names uncommitted drift. Only a file
absent from **both** is unchanged; `git log` alone is not enough, because
uncommitted edits never appear in it. Any file dirty now, or belonging to a pin
recorded `dirty: true`, gets the textual `original` comparison below instead —
the commit range proves nothing about content that was never committed. The
textual comparison is also the fallback when pins are absent or a source is
untracked.

- **Drifted rule:** the file no longer contains `original` as written. Compare
  the verbatim text after normalizing line endings and trailing whitespace only;
  anything more lenient risks editing a rule the human never saw. The file
  changed since curation. Flag it, skip it, do not blind-edit. `source` (path
  and section) says where to look; `original` is what to find.
- **Stale decision:** the `id` / rule no longer exists in the sources. Flag and
  skip.
- **Missing file:** the source file is gone. Flag and skip.

Skipped items go in the apply-plan so nothing fails silently.

## The apply-plan document

Markdown, one entry per non-keep verdict, exact before/after so a human can
review it as a diff:

```markdown
# Apply plan — <title>

## Edits (N)

### DROP · G1 · CLAUDE.md
- File: CLAUDE.md
- Remove:
  > Never commit directly to main. Every change goes through a PR.

### MODIFY · S3 · CLAUDE.md
- File: CLAUDE.md
- Before:
  > Run `npm run lint` and `npm test` before every commit.
- After:
  > Run `pnpm lint` and `pnpm test` before every commit.

### DROP · M1 · memory
- Delete file: memory/feedback_pr_template.md
- Remove pointer line in memory/MEMORY.md:
  > - [PR description template](feedback_pr_template.md) — ...

### MOVE · G7 · ~/.claude/CLAUDE.md → CLAUDE.md > Workflow
- Remove from ~/.claude/CLAUDE.md:
  > - Run `pnpm lint` before every commit.
- Add to CLAUDE.md under "Workflow":
  > - Run `pnpm lint` before every commit.

### MERGE · M2 → C3 · memory
- C3 before:
  > Run `npm run lint` and `npm test` before every commit.
- C3 after:
  > Run `pnpm lint` and `pnpm test` before every commit (pnpm for all package operations).
- Then drop M2: delete memory/feedback_prefer_pnpm.md and its MEMORY.md pointer.

## Skipped (M)
- D4 (drifted: file text no longer matches the curated original)

## Sources without history
- memory/ is not version-controlled — the drops above are unrecoverable once applied.

## Not reviewed (K) — kept unchanged
- 12 rules were left unreviewed and remain as-is.
```

Omit the "Sources without history" section when every touched source is
tracked; when present, it must name each untracked source that a drop or modify
touches.

## The apply gate and execution

Present the plan, then ask once: "apply these N edits?" **If any touched source
is untracked, the gate line says so before asking** ("these sources have no
version history — drops are unrecoverable"), and recommending `git init` on the
rule directory afterward is usually the highest-value follow-up. On
confirmation, make the edits exactly as listed. Where the sources live in a git
repo, recommend committing or stashing first so the apply lands as one
reviewable diff. This is a lightweight confirm-then-edit; it does not need a
multi-checkpoint execution framework.

Running unattended, do **not** auto-apply: writing back to source-of-truth rule
files is the one place the skill always stops for a human.
