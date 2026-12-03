# Rule Curator

A skill that audits the behavioral rules an agent operates under and helps you
keep, drop, or rewrite them.

## At a glance

- **Does:** gathers every rule an agent runs under, flags the stale, duplicated, conflicting and low-value ones, lets you decide keep, drop or rewrite for each in a browser page, then applies your decisions.
- **Install:** `/plugin marketplace add bwdurst/claude-plugins` then `/plugin install rule-curator@bwdurst`, or `npx skills add bwdurst/rule-curator`.
- **Start it:** say "audit my rules" or "clean up my CLAUDE.md and memory", or run `/rule-curator`.
- **Needs:** Python 3 (standard library only) and a web browser.
- **Reads:** `CLAUDE.md` files, the memory directory, `AGENTS.md`, ADRs and similar rule sources, the list of installed skills, and the git history of those files when they are under version control.
- **Writes:** a self-contained HTML page and a `rules.json` file in the current folder; the page saves your decisions to the browser's download folder. Edits your rule files only after you review and confirm the edit plan. No network calls; the page works offline.

Agents accumulate rules across many files: global and project `CLAUDE.md`, a
memory system, project docs like `AGENTS.md`, ADRs, conventions. Nobody prunes
them. Rules go stale, contradict each other, duplicate installed skills, or
restate things the model already does by default. Every rule also costs context
tokens each session, and the more rules there are, the less attention each one
gets.

Rule Curator gathers the rules, analyzes each one against the whole set, and
builds a page in your browser where you mark each rule keep, drop, or modify.
It then turns your decisions into a reviewable edit plan and, once you confirm,
applies the edits to the source files.

## What it does

Every rule gets two separate write-ups:

1. A **behavioral impact** statement: what following the rule actually changes
   about the agent's behavior, and what it costs. Every rule gets one.
2. An **audit note**, only when something is wrong, from a fixed set of
   categories: redundant, stale or superseded, misfiled, low-yield ritual, not
   actionable, brittle, or conflicting.

The skill checks the categories that audits usually skip (brittle rules,
misfiled entries), and it does not invent problems on healthy rules to look
thorough.

The curation page shows each rule's exact text from its source file next to the
analysis, so you judge what the rule says rather than a paraphrase. For each
rule you choose one of:

- **Reviewed:** you looked and it stays.
- **Drop:** remove it.
- **Modify:** rewrite it. The text box starts with the rule's own text, and
  where the audit suggests a rewrite, "Use suggestion" fills it in.
- **Move:** put it somewhere else unchanged, for a rule in the wrong file.
- **Merge:** fold it into another rule, for a duplicate.

Every rule also shows its approximate cost in tokens and whether it is loaded
every session or only when relevant. A running tally shows how much context
your Drop and Modify decisions save per session. The page also has search,
filters by source, audit category and decision status, a sort by cost, a panel
of patterns that recur across the corpus, links between related rules, and
keyboard shortcuts (press `?` on the page for the list).

Your decisions save in the browser as you go and survive rebuilding the page.
When you are done, "Export decisions.json" downloads them (to your browser's
download folder, as `decisions-<date>.json`) and "Copy decisions" copies the
same JSON so you can paste it into the chat. "Import decisions" loads an
earlier export back into the page.

If your rule files live in git, the audit records the commit it ran against
(`meta.commits` in rules.json, shown in the UI header and included in both
exports). When you come back to your decisions days later, that record shows
exactly which files changed in the meantime. If your rule files are not in git,
the skill says so up front and warns you before applying anything that a
deleted rule cannot be recovered.

## Repo contents

- `SKILL.md`: the workflow, the rules.json schema, and the disciplines
- `references/analysis-contract.md`: the full rubric with worked examples
- `references/apply-plan-format.md`: the edit-plan format and per-verdict rules
- `build_curator.py`: standard-library script that validates rules.json and
  builds the self-contained page
- `curator-template.html`: the page template (data is injected at build time)
- `tests/`: unit tests for the build script (`python -m unittest discover -s tests`)
- `evals/`: a synthetic test corpus with planted issues, its answer key, a
  `baseline-rules.json` fixture for building the page, and recorded test runs.
  `evals/make_history.py` rebuilds the corpus with a reproducible git history
  for the version-history test cases (one run with the skill, recorded in
  `evals/HISTORY-verification-findings.md`)
- `docs/specs/`: the design spec

## Install

In Claude Code, from the plugin marketplace:

```
/plugin marketplace add bwdurst/claude-plugins
/plugin install rule-curator@bwdurst
```

Or with the [skills](https://skills.sh) installer, which works for Claude Code, Codex and other agents:

```bash
npx skills add bwdurst/rule-curator
```

Or clone into your Claude Code skills directory:

```bash
git clone https://github.com/bwdurst/rule-curator.git ~/.claude/skills/rule-curator
```

or copy the folder there manually. Then ask Claude to audit, prune, or clean up
your rules, or run `/rule-curator`.

One thing worth doing first: if your rule files are not under version control,
run `git init` in the directory that holds them (your memory directory, for
example). With history, the audit can pin exact commits, detect edits made
while you were deciding, and revert a bad prune. Without it, a deleted rule is
gone for good.

## Build the curation UI directly

You can also run the build step yourself once you have a `rules.json`:

```bash
python build_curator.py rules.json -o rule-curator.html
```

This checks `rules.json` against the schema in `SKILL.md` (it stops with a
message naming the rule and the problem), injects the data into
`curator-template.html`, and writes one self-contained file you can open
offline. It uses the standard library only, so there is nothing to install. To
try it without running an audit, build the bundled fixture:

```bash
python build_curator.py evals/baseline-rules.json -o rule-curator.html
```

`python build_curator.py rules.json --audit-id` prints the id that ties a
decisions export to the audit it came from.

## How it was built

This skill was developed test-first. The `evals/` directory holds a synthetic
rule corpus with planted issues across every audit category, an answer key, and
the recorded baseline (without the skill) and verification (with the skill) runs
on both a strong and a weak model. See `evals/RED-baseline-findings.md` and
`evals/GREEN-verification-findings.md`. The version-history cases were run once
with the skill on a mid-tier model; see `evals/HISTORY-verification-findings.md`.
