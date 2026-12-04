# sanguity-workflow

A Claude Code plugin that teaches Claude how to work on [Sanguity](https://github.com/sanguity/sanguity): how to
take an issue to a merged change with as few wasted tokens and review rounds as possible, and without shipping the
kinds of bugs Sanguity's reviews have found before.

It holds one skill, `sanguity-workflow:workflow`, plus three reference files and two shell scripts. There's no
code that runs by itself: no hooks, no background service, no network access.

## What it is, and what it isn't

**It is a set of instructions.** A skill is text that Claude loads into its context when the task matches the
skill's description: any Sanguity fix, feature, batch of issues, review or closing check, or a brief for an agent
doing one. From then on, Claude follows it as the way that work is done.

**It isn't enforcement.** Nothing stops Claude from skipping a step. Claude decides when to load the skill, so a
session can miss it; asking for it by name ("use the Sanguity workflow") settles that. The checks that must always hold live in
Sanguity's own tests and CI. This plugin repeats the most important of them as reminders and adds the habits
around them.

**It doesn't change the Sanguity repository.** The two scripts read git history, and `review-package` writes one
review file outside it. Everything else is guidance for Claude.

## What changes when Claude uses it

### Before writing code

- **Sizes the task first.** A wording fix or a one-file bug is done directly, without agents or a plan. A feature
  is cut into slices (schema, server, UI, docs), each tested and committed before the next. Three or more
  independent issues go to parallel agents in separate worktrees, combined into one branch, then one closing check.
  Agents are used only for really parallel work or wide searches, never for a lookup that takes three tool calls.
- **Keeps a ledger** in its scratchpad for batches and reviews: one line per task (branch, head commit, status) and
  a line for each decision it makes on the owner's behalf, with the reason and what it costs if wrong. After its
  context is compacted it trusts the ledger and `git log`, so it doesn't redo finished work. Every decision goes
  into the final report.
- **Writes issues** as *Problem / Proposal / Done when*. *Done when* is what review checks against.

### While building

- **Follows Sanguity's firm rules:** fictional data only, health data encrypted, every route role-checked, no
  markup built from strings, outside requests only through the gateway, numbered schema steps, locked
  dependencies, no medical advice.
- **Proves bugs first:** a test that fails on the base commit comes before any fix. For a hard bug it first builds
  a fast, repeatable pass/fail check (a test, a replayed fictional file, a loop of malformed inputs, `git bisect`)
  and only then looks for the cause.
- **Runs a twelve-part self-check** before anyone reviews the change. For each part that applies, it records where
  it checked, what it fixed, or why the part doesn't apply.

  | Part | What it covers |
  |---|---|
  | ACC | Who can reach the code: roles, shared profiles, share links, phone secrets |
  | ENC | Health data encrypted on disk, kept out of logs, errors and URLs |
  | IN | Uploads and imports: size limits, unsafe files refused, clear warnings instead of crashes |
  | OUT | Output escaped for HTML, CSV, PDF and logs |
  | NET | Outside requests: opt-in, through the gateway, no credentials sent to a redirected host, nothing re-sent after a timeout |
  | CFG | Two settings that together switch a check off; a missing setting refuses rather than opens |
  | FAIL | Errors end in refusal; no silent `except` that carries on |
  | DATA | Deletes and undos reach every copy; interrupted jobs leave nothing behind |
  | A11Y | Focus, spoken names, announcements, small screens |
  | DESIGN | Pages checked against the settled design ([design-review.md](skills/workflow/design-review.md)) |
  | DOC | Docs and the changelog say what the code does today |
  | TEST | Tests that fail when the fix is removed |

### Before calling it done

- **Runs only the tests the change touches,** plus the few cross-cutting ones that apply. CI runs the full suite.
- **Proves each test works** by reverting the fix and watching the test fail, then restoring it and watching it
  pass.
- **Runs `check-weakened`** before combining or merging, and gives a reason for every skip, ignored failure, broad
  `except`, deleted test or removed assertion it lists.
- **Reports in about 40 lines:** what ran with exit codes, each check as pass, fail, not run or blocked, and no
  "should work". The lead compares each agent's report with `git log` and `git diff --stat` before trusting it. UI
  reports say what was actually tested (browser emulation, keyboard, axe) and what wasn't (real touch, a screen
  reader).

### Reviewing

Review rounds are where most of Sanguity's time and tokens have gone, so this is the largest part of the skill:

1. **One review file per round.** `review-package` writes the commits and the diff to one file and refuses a range
   on the wrong branch. Reviewers read that file instead of exploring the repository.
2. **Depth follows risk, not size.** Access control, share links, the phone receiver, importers, data changes,
   deleted checks and changes to CI or test helpers get the deep pass.
3. **Every finding names its attacker** (anonymous visitor, share-link holder, viewer, admin, author of an imported
   file…). A finding is dropped when that person could already do what the "exploit" achieves.
4. **A second agent tries to disprove each finding** before the lead sees it. It confirms a finding only when it
   can point to where the input comes in, the harmful operation, and the missing defence.
5. **Sorting:** regressions, data safety, privacy, security and accessibility blockers must be fixed. Everything
   else becomes a backlog issue.
6. **One agent fixes the whole list,** followed by one re-review of the fixes and the code they added.
7. **Repeated bugs become tests,** so the same kind of mistake can't come back.
8. **A stop rule:** the loop ends when a round finds nothing that must be fixed. After three rounds Claude cuts code
   rather than adding more checks, and tells the owner if round five still finds something.

### Landing

Claude commits finished work without asking, writes a changelog entry for user-visible changes, and opens a pull
request only when the owner asks. It asks before redeploying the shared dev install, never tags a release without
telling the owner first, and leaves a handoff note when a session ends mid-task.

## Files

| File | When Claude reads it |
|---|---|
| [`skills/workflow/SKILL.md`](skills/workflow/SKILL.md) | Whenever the skill loads. This is the whole workflow, about 150 lines. |
| [`skills/workflow/lean-brief.md`](skills/workflow/lean-brief.md) | When briefing a parallel agent: a one-page template, with the report format the agent returns. |
| [`skills/workflow/review-round.md`](skills/workflow/review-round.md) | When running a review: the reviewer prompt, the findings table and the verifier prompt. |
| [`skills/workflow/design-review.md`](skills/workflow/design-review.md) | When a change touches pages: what "finished" looks like, defaults to reject, how to fix inconsistencies, and three people to walk each task as. |
| [`skills/workflow/scripts/review-package`](skills/workflow/scripts/review-package) | `BASE HEAD [OUT]`: writes the review file and prints its path. Exits 2 on an unknown commit, a head not built on the base, or an empty range. |
| [`skills/workflow/scripts/check-weakened`](skills/workflow/scripts/check-weakened) | `BASE [HEAD]`: lists added skips and suppressions, `\|\| true` in CI, new broad `except` blocks in `server/`, deleted test files, removed CI lines, and more assertions removed than added. Exits 1 when it lists anything. |

Both are POSIX shell, change nothing in the repository, and can be run by hand from a Sanguity checkout:

```sh
sh skills/workflow/scripts/check-weakened origin/main HEAD
sh skills/workflow/scripts/review-package origin/main HEAD /tmp/review.md
```

## Configuration

Values that belong to one machine aren't in this repository. Set them where Claude Code runs, for example under
`"env"` in `~/.claude/settings.json`. Both are optional. Without them, the skill treats the machine as having no
dev install.

| Variable | What it is |
|---|---|
| `SANGUITY_DEV_DEPLOY` | The command that redeploys the shared dev install. The skill adds the branch name. |
| `SANGUITY_DEV_URL` | Where the dev install can be reached after a deploy. |

The commit attribution trailer comes from the session's own instructions, not from this plugin. Decisions the
owner makes over time are kept in Claude's memory for the project. Where memory and this skill disagree, memory
wins, and the skill should then be updated.

## Install

```sh
claude plugin marketplace add sanguity/sanguity-workflow
claude plugin install sanguity-workflow@sanguity-workflow
```

The repository is private, so fetching it needs GitHub access (`gh auth login` or a git credential). Restart Claude
Code to load it.

## Changing it

1. Edit the files, and bump `version` in both `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.
2. Run `claude plugin validate .`, then commit and push.
3. Wherever it's installed, run `claude plugin marketplace update sanguity-workflow` and
   `claude plugin update sanguity-workflow@sanguity-workflow`, then restart.

Keep machine-specific values out: add a variable to [Configuration](#configuration) instead.

## Where the ideas come from

This plugin takes ideas, not code. It installs nothing from these sources, several of which use hooks or send data
to outside services.

| Source | What was taken |
|---|---|
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | Prove-it tests; reviewing with a fresh context |
| [ChiefGyk3D/department-of-internal-arguments](https://github.com/ChiefGyk3D/department-of-internal-arguments) | Checking every class in round one, revert proof, a stop rule |
| [obra/superpowers](https://github.com/obra/superpowers) | The ledger and its recorded decisions, the review file, the "can't verify from the diff" list, one fixer, verifying before claiming success |
| [mattpocock/skills](https://github.com/mattpocock/skills) | Hard bugs start with a feedback loop, findings become checks, handoff notes, lean wording |
| [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | Confidence and pre-existing fields on findings, depth that follows risk, catching checks that pass silently |
| [trailofbits/skills](https://github.com/trailofbits/skills) | Disproving findings and naming the attacker, turning a bug into a pattern search, insecure defaults, property-based tests |
| [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) | The security verifier, checking how settings combine, a list of generated-looking design defaults |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Treating the app as a quiet tool, a minimum quality bar, sorting inconsistencies by cause, cognitive load, numbered design findings |
