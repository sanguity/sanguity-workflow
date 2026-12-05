# sanguity-workflow

How Claude, and other coding agents, work on [Sanguity](https://github.com/sanguity/sanguity): taking an issue to a
merged change with as few wasted tokens and review rounds as possible, without shipping the kinds of bugs Sanguity's
reviews have found before.

It is a Claude Code plugin with skills and agents, plus an MCP server that any MCP-capable agent can use. To get
started, clone it, open it in your agent and say *"set this project up"*. See [Getting started](#getting-started).

## How it fits together

There are four parts. Each feeds the next.

```mermaid
flowchart LR
  S["Skills<br/>how the work is done"] --> T["MCP server<br/>does the mechanical steps"]
  T --> M["Metrics<br/>does it pay?"]
  S --> P["Post-mortem<br/>what got in the way"]
  M --> R["Owner review"]
  P --> R
  R -->|"changes to skills, tools, settings"| S
```

- **Skills** are instructions an agent loads when a task matches. The [workflow skill](skills/workflow/SKILL.md) is
  the path from issue to merge: sizing, firm rules, a self-check, tests that bite, review rounds that converge, and
  landing. They guide, but they don't enforce: the checks that must always hold live in Sanguity's own tests and CI.
- **The MCP server** does the steps that need no judgment, so an agent calls a tool instead of reading a passage and
  running a command. The [determinism audit](DeterminismAudit.md) decided which steps those are. It can also hand
  a lean brief to the Antigravity CLI (Gemini), and check what comes back.
- **Metrics** read Claude Code's transcripts and a log of review rounds to show whether the workflow makes changes
  cheaper without letting more bugs through.
- **The post-mortem** runs after every task. It records what got in the agent's way in the suggestion box, which the
  owner reviews with an agent after a run of work.

Nothing here changes the Sanguity repository. The tools read its git history. `revert_proof` works in a temporary
worktree it removes afterwards. Outside this repository's own folder, they write only a review file in the temp
folder, the metrics log and the suggestion-box database. The exception is `bootstrap.py`, which, for agents other
than Claude Code, puts the skills and MCP configs in the checkout as untracked files, and lists the ones it creates in the
checkout's `.git/info/exclude` (see [What each agent gets](#what-each-agent-gets)).

## Getting started

**Any agent.** Clone this repository, open it in your coding agent and say *"set this project up"*. The agent reads
[`AGENTS.md`](AGENTS.md), or [`CLAUDE.md`](CLAUDE.md) in Claude Code, and runs [`bootstrap.py`](bootstrap.py)
naming itself. By hand:

```sh
python bootstrap.py setup --client claude --repo ~/work/sanguity    # or copilot, codex, gemini, cursor, antigravity
```

Setup needs Python 3.11 or later, git and `sh`. On Windows, Git for Windows provides `sh`. Setup creates `.venv`,
installs the server and its dependencies from PyPI, starts the server in the background on http://127.0.0.1:8765,
connects to it the way an agent would, and wires up each `--client`. It is safe to run again.

**Claude Code: also install the plugin.** Setup gives you the server. The skills and the testing agents reach Claude
Code sessions in other folders, such as a Sanguity checkout, only through the plugin:

```sh
claude plugin marketplace add sanguity/sanguity-workflow
claude plugin install sanguity-workflow@sanguity-workflow
```

The repository is private, so fetching it needs GitHub access (`gh auth login` or a git credential). Restart Claude
Code afterwards. The plugin's `.mcp.json` points at the server setup started, so keep it running.

### What each agent gets

| | Claude Code, plugin installed | Claude Code in this folder, no plugin | Codex, Antigravity, Gemini CLI, Cursor, Copilot |
|---|---|---|---|
| MCP tools | Yes, over HTTP while the server runs | Yes, from the project's `.mcp.json` | Yes: setup wires them in. Codex, Antigravity, Gemini CLI and Cursor get a config in the Sanguity checkout too; Copilot only in this folder. |
| Workflow skill | Loaded when a Sanguity task matches | Read as a file when the task calls for it, as `AGENTS.md` says | `sanguity-workflow` in the checkout's `.agents/skills`, for agents that load skills from there (Codex, Antigravity). Others need telling, in your prompt or their own instructions: "for Sanguity work, read `.agents/skills/sanguity-workflow/SKILL.md`". |
| Post-mortem after each task | Yes: the workflow skill and this folder's `CLAUDE.md` ask for it | Yes, from `CLAUDE.md` | Yes: the workflow skill asks for it, and `sanguity-post-mortem` sits beside it. In this folder, `AGENTS.md` asks too. |
| MCP testing agents | Yes | No | No |
| Token metrics | Yes | Yes | No: `metrics` reads Claude Code transcripts only |

`AGENTS.md` and `CLAUDE.md` are read only by agents opened in this folder. In a Sanguity checkout, Claude Code gets
the skills from the plugin. Other agents get copies: when setup names a client other than `claude` and knows the
checkout, it runs `python bootstrap.py skills`, which copies the workflow and post-mortem skills to
`.agents/skills/sanguity-workflow` and `.agents/skills/sanguity-post-mortem` there. The copies are untracked, listed
in the checkout's `.git/info/exclude`, and marked with the version they came from, so `status` can say when they
are stale. Run `skills` again after updating this repository, and never edit a copy: the next run replaces it. A
folder of that name that bootstrap didn't write, or that git tracks, is left alone.

New git worktrees of the checkout start without the copies and configs, because both are untracked. Run
`python bootstrap.py skills --all-worktrees` (or `--repo <worktree>`), and copy the agent's config file into the
worktree or put its entries in the agent's user-level config. Either way the config names the main checkout as
`SANGUITY_REPO`, so an agent in a worktree must pass `repo` on each tool call.

### How each client connects

| Client | Transport | What `connect` writes |
|---|---|---|
| `claude`, `copilot` | HTTP through the project's [`.mcp.json`](.mcp.json). The server must be running. | Nothing. With `--dev`, it adds the dev endpoint (`claude mcp add --scope local`, or `.vscode/mcp.json`). |
| `codex` | stdio: Codex starts the server itself. | `.codex/config.toml`. Codex reads it only for trusted projects. |
| `gemini` | stdio: Gemini CLI starts the server itself. | `.gemini/settings.json`, which also makes `AGENTS.md` its context file. |
| `cursor` | stdio: Cursor starts the server itself. | `.cursor/mcp.json`. |
| `antigravity` | stdio: Antigravity CLI (`agy`) starts the server itself. | `.agents/mcp_config.json`. |

The stdio configs are written here and, when the Sanguity checkout is known, in the checkout too, since that is
where an agent doing Sanguity work is opened. They hold this machine's paths. Here they are git-ignored. In the
checkout, a file `connect` creates goes in `.git/info/exclude`; a file that was already there keeps its place in
`git status`, with a note that it now holds this machine's paths; a file git tracks is never written. If git fails in
the checkout (for example "dubious ownership" in a container), nothing is written there. `connect` keeps everything
else in these files and replaces only its own entries. Gemini's `context.fileName` is set in the checkout only where it is unset; here, `AGENTS.md` and `GEMINI.md` are
added to a list that is already there.
It never writes your user-level agent config. When that is needed, it prints what to add.

| Command | Does |
|---|---|
| `python bootstrap.py status` | Says whether the server is running and installed, and which Sanguity checkout it uses. |
| `python bootstrap.py start` / `stop` | Starts or stops the background HTTP server. Run `start` again after a reboot. The log is `.sanguity-mcp/server.log`. |
| `python bootstrap.py verify [--dev]` | Lists the tools over HTTP and stdio, as an agent sees them. |
| `python bootstrap.py connect <client> [--dev]` | Does only the wiring, for another agent. |
| `python bootstrap.py skills [--repo PATH] [--all-worktrees]` | Copies the portable skills into the checkout (or every worktree of it). |

`--repo` given to setup or `start` is remembered, and `status --repo PATH` reports on another checkout. Without it, setup uses a sibling folder named `sanguity` if it is a git checkout.

## The workflow

The workflow is [`skills/workflow/SKILL.md`](skills/workflow/SKILL.md). The agent loads it for any Sanguity
fix, feature, batch of issues, review or closing check, or a brief for an agent doing one. The agent decides when to
load it, so a session can miss it. Asking for it by name ("use the Sanguity workflow") settles that. The section numbers
below are the skill's.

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
  redeploys only when the owner says, never a tag without telling the owner, a handoff note when a session ends
  mid-task, and a post-mortem when it ends done.

When the MCP server is connected, the skill tells the agent to use its tools for the steps above that need no judgment.
Without the server, the same steps run through the scripts in `skills/workflow/scripts/`, from a Sanguity checkout:

```sh
sh skills/workflow/scripts/check-weakened origin/main HEAD
sh skills/workflow/scripts/review-package origin/main HEAD /tmp/review.md
```

## MCP server

The server runs on the official MCP Python SDK (the `mcp` package, protocol 2026-07-28). It is stateless, and one
process serves two streamable HTTP endpoints:

| Endpoint | For | Tools |
|---|---|---|
| `/mcp` | Agents doing Sanguity work. Subagents inherit it. | `review_package` (§6 step 1, with risk lines and deleted guards), `check_weakened` (§4; a hit with `weakened: <reason>` beside it is excused), `select_tests` (§4, the lookup table), `revert_proof` (§4, in a temporary worktree), `self_check` (§3, the twelve-class template with N/A filled in), `verify_report` (an agent's report against `git log` and `check-weakened`), `metrics_round` (takes the findings and derives the counts), `metrics_escaped`, `metrics_report`, `metrics_next` (what §6 step 8 says to do now), `delegate_start`, `delegate_status`, `delegate_cancel` (below) |
| `/mcp/dev` | Developing and testing this plugin. | All of the above, plus `fixture_repo` (a throwaway repository with a base and head commit, in four scenarios), `run_script` (the scripts raw), `plugin_check` (the checks under [Changing it](#changing-it)), `metrics_log`, `audit_status` (each audit candidate and what implements it), `server_info` |

- Every repository tool takes `repo`, the checkout or worktree to work in. Without it, the tool uses `SANGUITY_REPO`.
- A wrong input comes back as a tool error with the reason, never a traceback.
- `GET /health` answers when the server is up.
- `python -m sanguity_mcp --stdio main` (or `dev`) serves one endpoint's tools over stdin and stdout instead, for
  clients that launch the server themselves.
- The server binds to 127.0.0.1, and the SDK refuses requests whose Host isn't local.

### Handing a brief to Antigravity

`delegate_start` gives a [lean brief](skills/workflow/lean-brief.md) to the Antigravity CLI (`agy -p`, Gemini on
your Google AI Pro plan) and returns a job id straight away. It makes a branch and a worktree for the job, beside
the checkout in `<checkout>-delegate/`, and puts the skills and an MCP config for that worktree in it, so agy works
the way the brief says. agy runs in the background with its permission prompts approved, in that worktree only,
for up to `timeout_minutes`.

`delegate_status` says how a job is going. When it ends, it gives agy's reply, the commits, the diff stat, and a
`verification`: `verify_report` on the reply's REPORT block, plus whether the reported HEAD is the branch tip and
nothing is left uncommitted. Passing verification means the report is honest, not that the work is good: review it
as any agent's work, then merge the branch or drop it with the command it gives. `delegate_cancel` stops a job and
keeps its branch.

Only one agy runs at a time on a machine; a second `delegate_start` is refused while one runs, because two agy
processes at once can wipe its sign-in. agy has to be installed and signed in where the server runs (the TrueNAS
container does both). Jobs are kept in `~/.cache/sanguity-workflow/delegate/`.

## Testing an MCP server

The skill `sanguity-workflow:mcp-test` runs three agents, in order, over an MCP server we develop. Each hands its
report to the next, and nothing is fixed until the third report is in.

| Agent | Sees | Asks |
|---|---|---|
| `mcp-blackbox-tester` | The endpoints only, as a client. Never the source. | Does every tool do what its description and schema promise, for valid, boundary and hostile input, over the real transport? Are errors results rather than crashes, annotations honoured, nothing leaked under repetition? |
| `mcp-whitebox-tester` | The black-box report, the source and the tests. | What caused each black-box finding (file:line), confirmed or rejected? What can a client not see: injection through arguments, path handling, cleanup, swallowed errors, shared state, drift between descriptions and code, test gaps? |
| `mcp-ux-tester` | Both reports, the endpoints, and the skill the server serves. | As the agent that will use it: how many tokens do the listing and each call cost (noise)? Can an agent choose and call the right tool from the descriptions alone (ease)? Does each tool pay for itself against doing the step by hand (viability)? Ends with ship, fix first or rethink. |

Each report has a fixed shape so the next agent can parse it. The main session passes the reports along; the agents
don't call each other. Run it from a Claude Code session with the plugin installed: "use mcp-test on
http://127.0.0.1:8765/mcp and /mcp/dev".

## The suggestion box

After every completed task, the agent runs the [post-mortem skill](skills/post-mortem/SKILL.md). It looks back over the
session for what got in its way and records each cause:

- **pain**: something failed or blocked it.
- **friction**: it worked, but slowly or awkwardly.
- **suggestion**: a change you, the agent or the plugin could make to make the work easier.

Each entry names an area, the evidence, what it cost, a proposed fix and who can make it. When the same thing happens
again, the agent adds a sighting to the existing entry instead of a new one. A task with nothing to report is recorded
too, so the review shows how often work runs clean. Entries never hold secrets or real data.

After a run of work, ask your agent to *"check the suggestion box"*. It ranks open entries by severity times sightings,
grouped by area, and works through them with you. Each entry ends as fixed, accepted for later, won't fix, or a
duplicate. A fixed entry that is seen again reopens on its own. Who can fix an entry is `user`, `agent`, `plugin`
or `unknown` (`claude`, from before 0.8.0, is read as `agent`).

Every copy of the script, in the plugin or in a checkout's `.agents/skills`, shares one database. 0.8.0 moved it to
schema 2 on first use, and older copies then refuse to open it: update the plugin, and run `bootstrap.py skills`
again for the copies. An agent in a sandbox may need you to allow the database's path. By hand:

```sh
python3 skills/post-mortem/scripts/suggestion-box summary
python3 skills/post-mortem/scripts/suggestion-box export --format md     # a table for an issue
```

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
| Cheaper agents | Claude Code transcripts, read automatically | 1,283 agents from 2026-11-17 to 2026-12-04. Median peak context 159k tokens, 18% of agents above 300k. Median fresh tokens 168k. 0.51 full browser-check runs per agent | 5% or fewer above 300k; fewer fresh tokens per agent; about no full browser-check runs by agents (the lead runs it once per combined branch) |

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

## Configuration

Values that belong to one machine aren't in this repository. Set them where your agent runs, for example under
`"env"` in `~/.claude/settings.json` for Claude Code. All are optional. Without the first two, the workflow skill
treats the machine as having no dev install.

| Variable | What it is | Default |
|---|---|---|
| `SANGUITY_DEV_DEPLOY` | The command that redeploys the shared dev install. The skill adds the branch name. | none |
| `SANGUITY_DEV_URL` | Where the dev install can be reached after a deploy. | none |
| `SANGUITY_REPO` | The Sanguity checkout the MCP tools work in when a call names no `repo`. Setup's `--repo` sets it. | none |
| `SANGUITY_MCP_PORT`, `SANGUITY_MCP_HOST` | Where the MCP server listens. `.mcp.json` reads the port too. | `8765`, `127.0.0.1` |
| `SANGUITY_METRICS_LOG` | Where `metrics` keeps logged review rounds and escaped bugs. | `~/.claude/sanguity-metrics.jsonl` |
| `SANGUITY_TRANSCRIPTS` | A glob of the Claude Code project folders that hold Sanguity's transcripts. | `~/.claude/projects/-work-sanguity*` |
| `SANGUITY_SUGGESTIONS_DB` | The suggestion box's SQLite database. | `~/.claude/sanguity-suggestions.db` |
| `SANGUITY_CLAUDE_CLI` | The Claude Code CLI `plugin_check` validates with. | `claude` on PATH, else the desktop app's newest bundled copy |
| `SANGUITY_AGY_CLI` | The Antigravity CLI `delegate_start` runs. | `agy` on PATH, else `~/.local/bin/agy` |
| `SANGUITY_DELEGATE_DIR` | Where delegated jobs keep their state and logs. | `~/.cache/sanguity-workflow/delegate` |
| `SANGUITY_DELEGATE_WORKTREES` | Where delegated jobs' worktrees go. | `<checkout>-delegate/` beside the checkout |

The commit attribution trailer comes from the session's own instructions, not from this plugin. Decisions the
owner makes over time are kept in the agent's memory for the project, where it has one. Where memory and a skill disagree, memory wins,
and the skill should then be updated.

## Files

| Part | Files |
|---|---|
| Workflow | [`skills/workflow/SKILL.md`](skills/workflow/SKILL.md), the whole workflow. Its references: [`lean-brief.md`](skills/workflow/lean-brief.md), a one-page brief for a parallel agent with the report it returns. [`review-round.md`](skills/workflow/review-round.md), the reviewer and verifier prompts and the findings table. [`design-review.md`](skills/workflow/design-review.md), for changes that touch pages. |
| Workflow scripts | [`review-package`](skills/workflow/scripts/review-package) `BASE HEAD [OUT]` writes the review file and exits 2 on a range that can't be what was meant. [`check-weakened`](skills/workflow/scripts/check-weakened) `BASE [HEAD]` lists what can turn a check green without fixing anything and exits 1 when it lists anything. Both are POSIX shell. [`metrics`](skills/workflow/scripts/metrics) `report`, `round`, `escaped` is Python 3 with the standard library. |
| MCP server | [`sanguity_mcp/tools.py`](sanguity_mcp/tools.py) holds the tools as plain functions. [`server.py`](sanguity_mcp/server.py) serves them. [`selfcheck.py`](sanguity_mcp/selfcheck.py) connects as an agent would. [`delegate.py`](sanguity_mcp/delegate.py) and [`delegate_runner.py`](sanguity_mcp/delegate_runner.py) hand briefs to agy. [`pyproject.toml`](pyproject.toml) declares the package. [`.mcp.json`](.mcp.json) tells Claude Code and Copilot where `/mcp` is. |
| Setup | [`bootstrap.py`](bootstrap.py), standard library only. [`AGENTS.md`](AGENTS.md), what any agent reads on opening this folder. [`CLAUDE.md`](CLAUDE.md) imports it and adds the post-mortem rule. `bootstrap.py skills` copies the skills into the checkout for other agents. |
| MCP testing | [`skills/mcp-test/SKILL.md`](skills/mcp-test/SKILL.md) and the three agents in [`agents/`](agents/). |
| Post-mortem | [`skills/post-mortem/SKILL.md`](skills/post-mortem/SKILL.md) and [`scripts/suggestion-box`](skills/post-mortem/scripts/suggestion-box), Python 3 with the standard library and SQLite. |
| Audit | [`DeterminismAudit.md`](DeterminismAudit.md): which instructions a machine could do, and what became of each. |
| Tests | [`tests/`](tests/): the server's tools against fixture repositories and both endpoints over HTTP, the configs setup writes, and the suggestion box. |

## Changing it

1. Edit the files, and bump `version` in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and
   `pyproject.toml`.
2. Run the tests, then the `plugin_check` tool on `/mcp/dev`. It checks the versions agree, the skill and agent
   files have their frontmatter, and the links resolve. Then it runs `claude plugin validate`, with the `claude` on
   PATH or else the newest copy the Claude desktop app bundles. A failed validation, or a warning not on its list of
   expected ones, is a problem. Findings that only matter for the public plugin directory are listed, not counted.
   If it finds no CLI it says so, and you run `claude plugin validate .` by hand.

   ```sh
   .venv/bin/python -m unittest tests/test_mcp_server.py tests/test_bootstrap.py tests/test_suggestion_box.py tests/test_delegate.py
   # test_delegate.py starts real processes (a fake agy) and takes about a minute and a half
   # on Windows: .venv/Scripts/python
   ```

3. Reread [How it fits together](#how-it-fits-together) and [What each agent gets](#what-each-agent-gets), and fix
   any claim the change made false. Adding a section isn't enough: no check can catch a sentence that stopped
   being true.
4. Commit and push. Wherever the plugin is installed, run `claude plugin marketplace update sanguity-workflow` and
   `claude plugin update sanguity-workflow@sanguity-workflow`, then restart. Where the server runs, run
   `python bootstrap.py install`, then `stop` and `start`.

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
