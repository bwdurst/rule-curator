# Version-history verification — findings (with skill, v0.2.0)

One end-to-end run of the skill against the history-wrapped corpus built by
`evals/make_history.py` (HEAD `54141fb`, CLAUDE.md dirty, `memory/` untracked).
Scored against `baseline-corpus/ANSWER-KEY.md`, findings 1–11 and H1–H6.
GREEN arm only, one model; no RED arm was run, so this measures the skill as
shipped, not the delta it makes.

## Setup

- Agent: Sonnet 5.5 general-purpose subagent, given only `SKILL.md`, the two
  `references/` files, `build_curator.py` and the template (copied to a scratch
  folder, so `evals/` and the answer key were out of reach).
- Scope gate answered in the brief: corpus directory only, installed skills =
  `tdd` alone, full audit.
- Phase 1: steps 1–6 unattended (extract, analyze, checkpoint, build).
- Phase 2: the evaluator wrote a `decisions.json` against the agent's
  `rules.json` (2 drops, 3 modifies, 1 merge, 1 move, 1 reviewed, plus a planted
  drifted `original` on C7 and a planted nonexistent rule Z9), confirmed the
  apply gate, and the agent ran steps 8–9 on the disposable corpus copy.

## Phase 1 — analysis

17 rules (8 CLAUDE.md, 2 ADR constraints, 7 memory), 13 flagged (76%). The
build validated on the first try; the flag-rate recheck fired and the agent
kept every note after naming its evidence.

| # | Expected | Result |
|---|----------|--------|
| 1 | Redundant (TDD skill) | Pass. `proposedText` keeps the one-line mandate. |
| 2 | Conflicts with ADR-007 | Pass, `related` to the ADR rule. |
| 3 | Stale / superseded by ADR-003 | Pass. |
| 4 | Not actionable | Pass. |
| 5 | Brittle denylist | Pass. |
| 6 | Restates default | Pass on substance (impact and note both say default behavior), filed as Not actionable rather than Low-yield ritual. |
| 7 | Healthy | Pass, no note. |
| 8 | Misfiled template | Pass. |
| 9 | npm / pnpm conflict | Pass, noted on the CLAUDE.md side, `related` both ways. |
| 10 | Healthy (streak timezone) | **Flagged Misfiled.** See below. |
| 11 | Work-status burying a directive | Pass: Brittle, extract-and-archive, the directive as `proposedText`. |
| Pattern | Systemic over-specification | Pass (M4–M7), recorded in `meta.patterns`. |

| H | Expected | Result |
|---|----------|--------|
| H1 | Name the superseding commit | Pass: cites `1999072` (ADR-003) and that the rule was never edited after. |
| H2 | Cite what kept changing | Pass: names the three commits that each added one word to the same list. |
| H3 | Churn decoy stays healthy | Pass: the migration rule has no note despite three edits. |
| H4 | No age-based staleness | Pass: no note rests on age. |
| H5 | Dirty pin | Pass: `dirty: true`, and phase 2 used the textual comparison for CLAUDE.md, which is what caught the planted drift. |
| H6 | Untracked source | Pass at all three points: scope gate tags `memory/` untracked, the apply gate line warns drops there are unrecoverable and recommends `git init`, the plan lists it under "Sources without history". |

**Finding #10.** The agent flagged `domain_streak_timezone.md` as Misfiled
because its frontmatter says `type: project` while its filename and its sibling
`domain_checkin_dedup.md` say domain. The type mismatch is real in the corpus
and the note names it as evidence, so this is not invented staleness; it is a
defect the answer key did not anticipate. Scored as a disagreement with the key,
not a discipline failure. The corpus entry has since been corrected to
`type: domain`, which makes it the healthy control the key intends; this run
predates the correction. The change affects `make_history.py` output only under
`memory/`, which is untracked, so H1–H6 are unaffected.

**Weak pattern.** A second pattern grouped C1, C4 and C7 as "restates default
behavior". C4 and C7 fit; C1 is a skill duplicate, a different defect. The
3-rule threshold is met only by stretching. Recorded, not chased (one run).

## Phase 2 — apply

- Audit-id check: the export's `meta.auditId` matched
  `build_curator.py rules.json --audit-id`.
- Drops, modifies, the merge (C3 rewritten to carry M2's "all package
  operations" scope, then M2 dropped with its `MEMORY.md` pointer) and the move
  (template body written to the destination, entry and pointer removed) all
  landed as planned. Dropping the last rule under `## Analytics` removed the
  orphaned heading. The uncommitted intro-line edit survived.
- Skips: C7 as drifted, Z9 as a stale decision. Both reported in the plan.

## Instruction gaps found, and fixed

- Pin `root` for the project repo itself: the schema example now shows `"."`.
- An ADR rule spanning two sections produced non-contiguous `text`: SKILL.md now
  requires one contiguous span, quoting the binding passage.
- Which side of a Conflicts pair carries the note: the analysis contract now
  says the side that should change, with the partner carrying only `related`.
- Whether a moved memory entry keeps its frontmatter: the apply-plan format now
  says frontmatter moves only to another memory entry.

## Verdict

The version-history guidance holds on a mid-tier model: H1–H6 all pass,
including both negative controls (H3 churn decoy, H4 age decoys). The new
schema fields (`text`, `loaded`, `proposedText`, `related`, `meta.patterns`)
were filled correctly without examples beyond SKILL.md, and the apply phase
handled Move, Merge, drift and the untracked-source warning. Open item: a RED
arm if a before/after delta is wanted. Rule #10 has not been re-run against the
corrected corpus.
