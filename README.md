# sanguity-workflow

A Claude Code plugin that teaches Claude how to work on [Sanguity](https://github.com/sanguity/sanguity): how to
take an issue to a merged change with as few wasted tokens and review rounds as possible, and without shipping the
kinds of bugs Sanguity's reviews have found before.

**Quick start, with any agent.** Clone this repository, open it in your coding agent (Claude Code, Codex, Gemini
CLI, Cursor, Copilot, or another that reads `AGENTS.md`), and say *"set this project up"*. The agent runs
[`bootstrap.py`](bootstrap.py), which installs the MCP server, starts it, checks it answers, and wires it into that
agent. By hand, the same thing is `python bootstrap.py setup --client <your agent>`. See [Setup](#setup).

It holds the skill `sanguity-workflow:workflow`, a [post-mortem](#the-suggestion-box) skill, reference files, scripts, an [MCP
server](#mcp-server) that offers the workflow's deterministic steps as tools, and a second skill with three agents
for [testing MCP servers](#testing-an-mcp-server). There's no code that runs by itself:
no hooks, and the server runs only when you start it. Nothing goes over the network, except a GitHub query when
you ask the metrics report for one, and the server's own local HTTP port.

## What it is, and what it isn't

**It is a set of instructions.** A skill is text that Claude loads into its context when the task matches the
skill's description: any Sanguity fix, feature, batch of issues, review or closing check, or a brief for an agent
doing one. From then on, Claude follows it as the way that work is done.

**It isn't enforcement.** Nothing stops Claude from skipping a step. Claude decides when to load the skill, so a
session can miss it; asking for it by name ("use the Sanguity workflow") settles that. The checks that must always hold live in
Sanguity's own tests and CI. This plugin repeats the most important of them as reminders and adds the habits
around them.

**It doesn't change the Sanguity repository.** The scripts and the MCP tools read git history and Claude Code's
transcripts; they write only a review file and a metrics log, both outside it, and `revert_proof` works in a
temporary worktree it removes afterwards. Everything else is guidance for Claude.

## What changes when Claude uses it

The workflow itself is [`SKILL.md`](skills/workflow/SKILL.md). This is its shape; the section numbers are the
skill's.

- **Sizing (§1).** A wording fix or one-file bug is done directly. A feature is cut into slices, each tested and
  committed before the next. Three or more independent issues go to parallel agents in worktrees, combined into
  one branch, then one closing check. Batches and reviews keep a ledger of tasks and of every decision made on the
  owner's behalf, so a compacted session doesn't redo finished work.
- **Building (§3).** Sanguity's firm rules from CONTRIBUTING.md, repeated as reminders. Bugs are proved first: a
  test that fails on the base commit before any fix. A twelve-class self-check (access, encryption, input, output,
  outside requests, settings, failing closed, data safety, accessibility, design, words, tests) is answered class
  by class before anyone reviews.
- **Verifying (§4).** Only the tests the change touches, with exit codes captured. Every fix gets revert proof:
  the fix comes out and its test fails, the fix goes back and the test passes. `check-weakened` runs before any
  combine or merge, and every hit needs a reason.
- **Reviewing (§6).** One review file per round, depth that follows risk, every finding naming its actor, a
  second agent trying to disprove each finding before the lead sees it, one fixer for the whole list, repeated bugs
  turned into tests, and a stop rule: after three rounds cut code, and tell the owner if round five still gates.
- **Landing (§5).** Commits without asking, a changelog entry for user-visible changes, pull requests and dev
  redeploys only when the owner says, never a tag without telling the owner, and a handoff note when a session
  ends mid-task.

## Outcomes, and how they're measured

The plugin should make Sanguity work cheaper per change **without letting more bugs through**. A faster workflow
that misses more safety or privacy bugs has failed, whatever its other numbers say.

| Outcome | Measured by | Before the plugin | Target |
|---|---|---|---|
| Fewer review rounds | `metrics round`, logged after each round | Redesign 6 took 14 rounds and Redesign 7 took 11, against 3 to 7 earlier (from memory; not logged) | Median 3 or fewer; none past 5 without the owner told |
| Fixes don't cause new bugs | `--fix-induced` per round after the first | not recorded | 0.5 or fewer per round |
| Less noise reaching the lead | `--rejected` against all verified findings | one closing check returned 77 gating and 256 other findings, all checked by hand | none set: watch that the verifier rejects false alarms, and that few relayed findings turn out wrong |
| Repeated bugs become tests | `--tests-added` | not recorded | rising while the same classes stop recurring |
| Nothing slips past merge | `metrics escaped`; GitHub `bug` issues as a rough proxy | 370 issues labelled `bug` by 2026-12-04 | falling |
| Cheaper agents | agent transcripts, read automatically | 1,283 agents from 2026-11-17 to 2026-12-04. Median peak context 159k tokens, 18% of agents above 300k. Median fresh tokens 168k. 0.51 full browser-check runs per agent | 5% or fewer above 300k; fewer fresh tokens per agent; about no full browser-check runs by agents (the lead runs it once per combined branch) |

The targets are proposals to test, not facts. They live in `TARGETS` at the top of the `metrics` script, and the
report marks each number against them. After a milestone, or about ten changes, compare the numbers with the
baseline. Keep the steps that paid off and remove the ones that didn't.

```sh
python3 skills/workflow/scripts/metrics report --split 2026-12-05 --github   # before and after the plugin
python3 skills/workflow/scripts/metrics report --since 2026-11-17            # week by week
python3 skills/workflow/scripts/metrics report --json                        # for other tools
```

The token figures:
- **Peak** is the context at its largest, the number an agent's completion notice reports.
- **Fresh** is new input plus output. It's the cost that matters.
- **Processed** adds the cached context that is re-read on every call.

## Files

| File | When Claude reads it |
|---|---|
| [`skills/workflow/SKILL.md`](skills/workflow/SKILL.md) | Whenever the workflow skill loads. This is the whole workflow. |
| [`skills/workflow/lean-brief.md`](skills/workflow/lean-brief.md) | When briefing a parallel agent: a one-page template, with the report format the agent returns. |
| [`skills/workflow/review-round.md`](skills/workflow/review-round.md) | When running a review: the reviewer prompt, the findings table and the verifier prompt. |
| [`skills/workflow/design-review.md`](skills/workflow/design-review.md) | When a change touches pages: what "finished" looks like, defaults to reject, how to fix inconsistencies, and three people to walk each task as. |
| [`skills/workflow/scripts/review-package`](skills/workflow/scripts/review-package) | `BASE HEAD [OUT]`: writes the review file and prints its path. Exits 2 on an unknown commit, a head not built on the base, or an empty range. |
| [`skills/workflow/scripts/check-weakened`](skills/workflow/scripts/check-weakened) | `BASE [HEAD]`: lists added skips and suppressions, `\|\| true` in CI, new broad `except` blocks in `server/`, deleted test files, removed CI lines, and more assertions removed than added. Exits 1 when it lists anything. |
| [`skills/workflow/scripts/metrics`](skills/workflow/scripts/metrics) | `report`, `round`, `escaped`: the measurements above. Reads Claude Code's transcripts and, with `--github`, the `gh` CLI. Writes only its log. Python 3, standard library. |
| [`sanguity_mcp/`](sanguity_mcp/server.py) | The MCP server: [`tools.py`](sanguity_mcp/tools.py) holds the tools as plain functions, [`server.py`](sanguity_mcp/server.py) serves them on two endpoints. See [MCP server](#mcp-server). |
| [`tests/test_mcp_server.py`](tests/test_mcp_server.py) | The server's tests: the tools against fixture repositories, both endpoints over HTTP. |
| [`bootstrap.py`](bootstrap.py), [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md) | Setup for any agent: see [Setup](#setup). `tests/test_bootstrap.py` tests the configs it writes. CLAUDE.md also tells Claude to run the post-mortem after every task. |
| [`skills/post-mortem/SKILL.md`](skills/post-mortem/SKILL.md) | After every completed task, and when you check the suggestion box. See [The suggestion box](#the-suggestion-box). |
| [`skills/post-mortem/scripts/suggestion-box`](skills/post-mortem/scripts/suggestion-box) | Records and reviews the suggestion box, a SQLite database. Python 3, standard library. `tests/test_suggestion_box.py` tests it. |
| [`.mcp.json`](.mcp.json) | Tells Claude Code where the server's `/mcp` endpoint is, so the plugin's tools reach every session and agent once the server runs. |
| [`skills/mcp-test/SKILL.md`](skills/mcp-test/SKILL.md) | When testing an MCP server we develop: how to run the three testers in order and what to do with the verdict. |
| [`agents/`](agents/) | The three testers: [`mcp-blackbox-tester`](agents/mcp-blackbox-tester.md), [`mcp-whitebox-tester`](agents/mcp-whitebox-tester.md), [`mcp-ux-tester`](agents/mcp-ux-tester.md). See [Testing an MCP server](#testing-an-mcp-server). |

The first two are POSIX shell. All three change nothing in the repository and can be run by hand from a Sanguity
checkout:

```sh
sh skills/workflow/scripts/check-weakened origin/main HEAD
sh skills/workflow/scripts/review-package origin/main HEAD /tmp/review.md
```

## MCP server

The [determinism audit](DeterminismAudit.md) lists the instructions a machine could do the same way every time.
The server does them, on the official MCP Python SDK (the `mcp` package, protocol 2026-07-28), over streamable
HTTP, stateless. One process serves two endpoints:

| Endpoint | For | Tools |
|---|---|---|
| `/mcp` | Agents doing Sanguity work. [`.mcp.json`](.mcp.json) points Claude Code here, and subagents inherit it. | `review_package` (§6 step 1, with risk lines and deleted guards), `check_weakened` (§4; a hit with `weakened: <reason>` beside it is excused), `select_tests` (§4, the lookup table), `revert_proof` (§4, in a temporary worktree), `self_check` (§3, the twelve-class template with N/A filled in), `verify_report` (an agent's report against `git log` and `check-weakened`), `metrics_round` (takes the findings and derives the counts), `metrics_escaped`, `metrics_report`, `metrics_next` (what §6 step 8 says to do now) |
| `/mcp/dev` | Developing and testing this plugin. | All of the above, plus `fixture_repo` (a throwaway repository with a base and head commit, in four scenarios), `run_script` (the scripts raw), `plugin_check` (the checks under [Changing it](#changing-it)), `metrics_log`, `audit_status` (each audit candidate and what implements it), `server_info` |

Every repository tool takes `repo`, the checkout or worktree to work in; without it, `SANGUITY_REPO`. A wrong
input comes back as a tool error with the reason, never a traceback. `GET /health` answers when the server is up.

With `--stdio main` or `--stdio dev`, the server instead serves one endpoint's tools over stdin and stdout, for
agents that launch it themselves. The server binds to 127.0.0.1, and the SDK refuses requests whose Host isn't local.

### Setup

[`bootstrap.py`](bootstrap.py) does it all, needs only Python 3.11 or later, and is safe to run again.
[`AGENTS.md`](AGENTS.md) tells agents to run it when asked to set the project up; [`CLAUDE.md`](CLAUDE.md) points
Claude Code at the same file.

```sh
python bootstrap.py setup --client codex --repo ~/work/sanguity
```

It checks for git and `sh`, creates `.venv`, installs the server, starts it in the background on
http://127.0.0.1:8765, connects to every endpoint the way an agent would, and lists the tools. Then it wires each
`--client`:

| Client | How it connects | What `connect` does |
|---|---|---|
| `claude`, `copilot` | HTTP, through the project's [`.mcp.json`](.mcp.json). The server must be running. | Nothing to write. With `--dev`, adds the dev endpoint (`claude mcp add --scope local`, or `.vscode/mcp.json`). |
| `codex` | stdio: Codex starts the server. | Writes `.codex/config.toml`, read for trusted projects. |
| `gemini` | stdio: Gemini CLI starts the server. | Writes `.gemini/settings.json`, and makes `AGENTS.md` its context file. |
| `cursor` | stdio: Cursor starts the server. | Writes `.cursor/mcp.json`. |

The written files hold this machine's paths, so they are git-ignored. `connect` keeps whatever else those files
hold and replaces only its own entries. It never writes your user-level agent config; it prints what to add.

| Command | Does |
|---|---|
| `python bootstrap.py status` | Running or not, installed or not, and the Sanguity checkout in use. |
| `python bootstrap.py start` / `stop` | The background HTTP server. Run `start` again after a reboot. Log: `.sanguity-mcp/server.log`. |
| `python bootstrap.py verify [--dev]` | Lists the tools over HTTP and stdio, as an agent sees them. |
| `python bootstrap.py connect <client> [--dev]` | Only the wiring, for another agent. |

`--repo` is remembered. Without it, a sibling folder named `sanguity` is used if it is a git checkout. Tests:

```sh
.venv/bin/python -m unittest tests/test_mcp_server.py tests/test_bootstrap.py
```

## Testing an MCP server

The skill `sanguity-workflow:mcp-test` runs three agents over an MCP server we develop, in order, each handing its
report to the next. Nothing is fixed until the third report is in.

| Agent | Sees | Asks |
|---|---|---|
| `mcp-blackbox-tester` | The endpoints only, as a client. Never the source. | Does every tool do what its description and schema promise, for valid, boundary and hostile input, over the real transport? Are errors results rather than crashes, annotations honoured, nothing leaked under repetition? |
| `mcp-whitebox-tester` | The black-box report, the source and the tests. | What caused each black-box finding (file:line), confirmed or rejected? What can a client not see: injection through arguments, path handling, cleanup, swallowed errors, shared state, drift between descriptions and code, test gaps? |
| `mcp-ux-tester` | Both reports, the endpoints, and the skill the server serves. | As the agent that will use it: how many tokens does the listing and each call cost (noise)? Can an agent choose and call the right tool from the descriptions alone (ease)? Does each tool pay for itself against doing the step by hand (viability)? Ends with ship, fix first or rethink. |

Each agent's report has a fixed shape so the next can parse it. The main session passes the reports along; the
agents don't call each other. Run it from a session with the plugin installed: "use mcp-test on
http://127.0.0.1:8765/mcp and /mcp/dev".

## The suggestion box

After every completed task, Claude runs the `sanguity-workflow:post-mortem` skill. This repository's
[`CLAUDE.md`](CLAUDE.md) and the workflow skill's §5 both say so. It looks back over the session for what got in its
way and records each cause in the suggestion box:

- **pain**: something failed or blocked it.
- **friction**: it worked, but slowly or awkwardly.
- **suggestion**: a change you, Claude or the plugin could make to make the work easier.

Each entry names an area, the evidence, what it cost, a proposed fix and who can make it. When the same thing happens
again, Claude adds a sighting to the existing entry instead of a new one. A task with nothing to report is recorded
too, so the review shows how often work runs clean.

After a run of work, ask Claude to *"check the suggestion box"*. It runs the summary, which ranks open entries by
severity times sightings and groups them by area, and works through them with you. Each one ends fixed, accepted for
later, won't fix, or a duplicate. A fixed entry that is seen again reopens on its own. By hand:

```sh
python3 skills/post-mortem/scripts/suggestion-box summary
python3 skills/post-mortem/scripts/suggestion-box export --format md     # a table for an issue
```

## Configuration

Values that belong to one machine aren't in this repository. Set them where Claude Code runs, for example under
`"env"` in `~/.claude/settings.json`. All are optional. Without the first two, the skill treats the machine as
having no dev install.

| Variable | What it is | Default |
|---|---|---|
| `SANGUITY_DEV_DEPLOY` | The command that redeploys the shared dev install. The skill adds the branch name. | none |
| `SANGUITY_DEV_URL` | Where the dev install can be reached after a deploy. | none |
| `SANGUITY_METRICS_LOG` | Where `metrics` keeps logged review rounds and escaped bugs. | `~/.claude/sanguity-metrics.jsonl` |
| `SANGUITY_TRANSCRIPTS` | A glob of the Claude Code project folders that hold Sanguity's transcripts. | `~/.claude/projects/-work-sanguity*` |
| `SANGUITY_SUGGESTIONS_DB` | The suggestion box's SQLite database. | `~/.claude/sanguity-suggestions.db` |
| `SANGUITY_REPO` | The Sanguity checkout the MCP tools work in when a call names no `repo`. `--repo` sets it. | none |
| `SANGUITY_MCP_PORT`, `SANGUITY_MCP_HOST` | Where the MCP server listens. `.mcp.json` reads the port too. | `8765`, `127.0.0.1` |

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

1. Edit the files, and bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and
   `pyproject.toml`.
2. Run `claude plugin validate .` and the server's tests (or the `plugin_check` tool on `/mcp/dev`), then commit
   and push.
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
