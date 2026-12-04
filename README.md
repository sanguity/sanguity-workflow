# sanguity-workflow

A Claude Code plugin with one skill, `sanguity-workflow:workflow`. It describes how work on
[Sanguity](https://github.com/sanguity/sanguity) goes from issue to merge:

- sizing the task, and the lead's ledger
- the firm rules
- a twelve-class self-check
- targeted tests with revert proof
- review rounds that converge: a review package, a named actor per finding, a verifier that tries to disprove
  each finding, one fixer, and repeated findings turned into tests
- lean briefs for parallel agents
- landing and handoff

Values that belong to one machine aren't in the repository. They come from environment variables (see
[Configuration](#configuration)).

## Files

| File | What it holds |
|---|---|
| `skills/workflow/SKILL.md` | The workflow. |
| `skills/workflow/lean-brief.md` | The one-page brief for a parallel agent. |
| `skills/workflow/review-round.md` | The reviewer and verifier prompts, and the findings table. |
| `skills/workflow/design-review.md` | Checking a page against the settled design: mode, minimum quality, drift, cognitive load. |
| `skills/workflow/scripts/review-package` | `BASE HEAD [OUT]`: one file with the commits, files and diff. Refuses a range on the wrong branch or an empty one. |
| `skills/workflow/scripts/check-weakened` | `BASE [HEAD]`: lists added skips and suppressions, `\|\| true` in CI, new broad excepts, deleted tests, removed CI lines, and net-removed assertions. |

Both scripts are local shell: no network, no hooks.

## Where the ideas come from

Only ideas are taken from these sources. The plugin installs no hooks and no code from any of them.

| Source | What was taken |
|---|---|
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | Prove-it tests, fresh-context doubt |
| [ChiefGyk3D/department-of-internal-arguments](https://github.com/ChiefGyk3D/department-of-internal-arguments) | Class sweep, revert proof, stop rule |
| [obra/superpowers](https://github.com/obra/superpowers) | Ledger and rulings, review package, cannot-verify list, one fixer, verify before claiming |
| [mattpocock/skills](https://github.com/mattpocock/skills) | Hard bugs start with a feedback loop, turn findings into checks, handoff, lean wording |
| [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | Confidence and pre-existing fields, risk-scaled depth, silent-pass checks |
| [trailofbits/skills](https://github.com/trailofbits/skills) | fp-check and triage brocards (the actor rule), variant analysis, insecure defaults, property-based tests |
| [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) | The claude-security verifier and settings-interaction audit, frontend-design's list of generated-looking defaults |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | Operate mode, minimum quality bar, drift triage, cognitive load, findings format |

## Configuration

Set these where Claude Code runs, for example in `~/.claude/settings.json` under `"env"`. Both are optional; without
them the skill treats the machine as having no dev install.

| Variable | What it is |
|---|---|
| `SANGUITY_DEV_DEPLOY` | The command that redeploys the shared dev install; the skill appends the branch name. |
| `SANGUITY_DEV_URL` | Where that dev install is reached after a deploy. |

The commit attribution trailer comes from the session's own instructions, not from this plugin.

## Install

```sh
claude plugin marketplace add sanguity/sanguity-workflow
claude plugin install sanguity-workflow@sanguity-workflow
```

Fetching it needs GitHub access to this private repository (`gh auth login` or a git credential).

## Changing it

Edit, commit and push, bump `version` in both `.claude-plugin` files, then run
`claude plugin marketplace update sanguity-workflow` and `claude plugin update sanguity-workflow@sanguity-workflow`
where it's installed.
