#!/usr/bin/env python3
"""Set up the sanguity-workflow MCP server on this machine and wire it into a coding agent. Standard library only, so
it runs before anything is installed. Every step is safe to run again.

  python bootstrap.py setup [--client NAME ...] [--repo PATH] [--dev] [--port N]
      check, install, start, verify, then connect each client named. The one command an agent needs.
  python bootstrap.py check                prerequisites: Python 3.11+, git, sh, and which agent CLIs are on PATH
  python bootstrap.py install              create .venv and install the server into it
  python bootstrap.py start | stop | status   the HTTP server in the background (http://127.0.0.1:8765/mcp, /mcp/dev)
  python bootstrap.py verify [--dev]       connect as an agent would, over HTTP and stdio, and list the tools
  python bootstrap.py connect NAME [--dev] write NAME's MCP config for this project, or print it

Clients (NAME): claude, copilot (both read .mcp.json and use the HTTP server, so it must be running), codex, gemini,
cursor (each gets a project config that launches the server over stdio itself; nothing needs to keep running).
Config files written for codex, gemini and cursor hold this machine's paths and are git-ignored.

--repo is the Sanguity checkout the tools work in when a call names none. It is remembered in .sanguity-mcp/state.json.
Without it, a sibling folder named `sanguity` that is a git checkout is used, if there is one.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
STATE_DIR = ROOT / ".sanguity-mcp"
STATE = STATE_DIR / "state.json"
PIDFILE = STATE_DIR / "server.pid"
LOG = STATE_DIR / "server.log"
NAME = "sanguity-workflow"
DEV_NAME = "sanguity-workflow-dev"
DEFAULT_PORT = 8765
CLIENTS = ("claude", "copilot", "codex", "gemini", "cursor")
CLIENT_CLIS = {"claude": "claude", "codex": "codex", "gemini": "gemini", "cursor": "cursor", "copilot (VS Code)": "code"}
WINDOWS = os.name == "nt"


# A console on a legacy code page (cp1252 on Windows) must not crash setup over one character.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass


def say(msg: str = "") -> None:
    print(msg, flush=True)


def fail(msg: str, code: int = 1) -> None:
    print(f"bootstrap: {msg}", file=sys.stderr, flush=True)
    sys.exit(code)


# ------------------------------------------------------------------------------------------------------------ state

def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(**kw) -> dict:
    s = {**load_state(), **{k: v for k, v in kw.items() if v is not None}}
    STATE_DIR.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(s, indent=1) + "\n", encoding="utf-8")
    return s


def port(a=None) -> int:
    if a is not None and getattr(a, "port", None):
        return a.port
    return int(os.environ.get("SANGUITY_MCP_PORT") or load_state().get("port") or DEFAULT_PORT)


def base_url(p: int) -> str:
    return f"http://127.0.0.1:{p}"


def resolve_repo(given: str | None) -> str | None:
    """The Sanguity checkout: --repo, then $SANGUITY_REPO, then what was saved, then a sibling `sanguity` checkout."""
    for cand, why in ((given, "--repo"), (os.environ.get("SANGUITY_REPO"), "SANGUITY_REPO"),
                      (load_state().get("repo"), "saved"), (str(ROOT.parent / "sanguity"), "sibling folder")):
        if not cand:
            continue
        p = Path(os.path.expanduser(cand)).resolve()
        if (p / ".git").exists():
            return str(p)
        if why == "--repo":
            fail(f"--repo {cand} isn't a git checkout")
    return None


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")


# ------------------------------------------------------------------------------------------------------------ check

def cmd_check(a=None) -> bool:
    ok = True
    v = sys.version_info
    if v < (3, 11):
        say(f"  FAIL python {v.major}.{v.minor}: 3.11 or later is needed (run this script with a newer python)")
        ok = False
    else:
        say(f"  ok   python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    for tool, why in (("git", "the tools read git history"),
                      ("sh", "check-weakened and review-package are POSIX shell; on Windows, Git for Windows has it")):
        path = shutil.which(tool)
        say(f"  {'ok  ' if path else 'FAIL'} {tool}: {path or 'not on PATH, ' + why}")
        ok = ok and bool(path)
    found = [c for c, exe in CLIENT_CLIS.items() if shutil.which(exe)]
    say(f"  info agent CLIs on PATH: {', '.join(found) or 'none'} (any agent works; this only decides what `connect` can run)")
    repo = resolve_repo(getattr(a, "repo", None) if a else None)
    say(f"  info Sanguity checkout: {repo or 'none found; tools then need `repo` on each call (pass --repo to set one)'}")
    return ok


# ---------------------------------------------------------------------------------------------------------- install

def cmd_install(a=None) -> None:
    if sys.version_info < (3, 11):
        fail("python 3.11 or later is needed to create the environment")
    py = venv_python()
    if not py.exists():
        say(f"  creating {VENV.name} with {sys.executable}")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    say("  installing the server and its dependencies (mcp, uvicorn) into .venv")
    r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-e", str(ROOT)],
                       capture_output=True, text=True)
    if r.returncode:
        fail(f"pip install failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    r = subprocess.run([str(py), "-c", "import importlib.metadata as m; print(m.version('mcp'))"], capture_output=True,
                       text=True)
    say(f"  ok   installed; mcp SDK {r.stdout.strip()}")


def need_install() -> Path:
    py = venv_python()
    if not py.exists():
        fail("not installed yet: run `python bootstrap.py install` (or `setup`)")
    return py


# ------------------------------------------------------------------------------------------------- start / stop

def health(p: int) -> dict | None:
    try:
        with urllib.request.urlopen(f"{base_url(p)}/health", timeout=2) as r:
            body = json.loads(r.read())
            return body if body.get("name") == NAME else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


def port_busy(p: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", p)) == 0


def cmd_start(a=None) -> None:
    py = need_install()
    p = port(a)
    repo = resolve_repo(getattr(a, "repo", None) if a else None)
    running = health(p)
    if running:
        say(f"  ok   already running: {base_url(p)}/mcp (version {running.get('version')})")
        if repo and load_state().get("repo") not in (None, repo):
            say("  note the saved checkout changed; run `python bootstrap.py stop` then `start` to use it")
        save_state(port=p, repo=repo)
        return
    if port_busy(p):
        fail(f"port {p} is taken by something else; pass --port N and set SANGUITY_MCP_PORT=N where your agent runs "
             f"(.mcp.json reads it)")
    STATE_DIR.mkdir(exist_ok=True)
    cmd = [str(py), "-m", "sanguity_mcp", "--port", str(p), "--log-level", "warning"] + (["--repo", repo] if repo else [])
    log = open(LOG, "ab")
    kw: dict = {"cwd": str(ROOT), "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL}
    if WINDOWS:
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kw)
    PIDFILE.write_text(str(proc.pid), encoding="utf-8")
    save_state(port=p, repo=repo)
    for _ in range(60):
        if health(p):
            say(f"  ok   started (pid {proc.pid}): {base_url(p)}/mcp for agents, {base_url(p)}/mcp/dev for development")
            say(f"       log: {LOG}")
            return
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    fail(f"the server didn't answer on {base_url(p)}/health; see {LOG}")


def cmd_stop(a=None) -> None:
    p = port(a)
    pid = None
    try:
        pid = int(PIDFILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    if pid is None:
        say("  ok   nothing started by bootstrap" + (" (but a server answers; stop it where it was started)" if health(p) else ""))
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, 15)
        except (ProcessLookupError, PermissionError):
            pass
    PIDFILE.unlink(missing_ok=True)
    for _ in range(20):
        if not health(p):
            break
        time.sleep(0.25)
    say(f"  ok   stopped (pid {pid})" if not health(p) else f"  FAIL pid {pid} stopped but {base_url(p)} still answers")


def cmd_status(a=None) -> None:
    p = port(a)
    h = health(p)
    s = load_state()
    say(f"  server: {'running ' + base_url(p) + ' (version ' + str(h.get('version')) + ')' if h else 'not running'}")
    say(f"  installed: {'yes' if venv_python().exists() else 'no'}   checkout: {s.get('repo') or 'none'}")


# ------------------------------------------------------------------------------------------------------- verify

def cmd_verify(a=None) -> bool:
    py = need_install()
    dev = bool(getattr(a, "dev", False))
    args = [str(py), "-m", "sanguity_mcp.selfcheck", "--stdio"] + (["--dev"] if dev else [])
    p = port(a)
    if health(p):
        args += ["--http", base_url(p)]
    else:
        say(f"  note no HTTP server on {base_url(p)}; checking stdio only (`python bootstrap.py start` for HTTP)")
    r = subprocess.run(args, capture_output=True, text=True, cwd=str(ROOT), timeout=180)
    try:
        res = json.loads(r.stdout)
    except ValueError:
        fail(f"selfcheck printed no JSON:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
    for k, v in res.items():
        say(f"  {'ok  ' if v['ok'] else 'FAIL'} {k}: " + (f"{v['tools']} tools, protocol {v['protocol']}" if v["ok"] else v["error"]))
    return r.returncode == 0


# ------------------------------------------------------------------------------------------------------ connect

def stdio_entry(dev: bool, repo: str | None) -> dict:
    py = str(venv_python())
    e: dict = {"command": py, "args": ["-m", "sanguity_mcp", "--stdio", "dev" if dev else "main"], "cwd": str(ROOT)}
    if repo:
        e["env"] = {"SANGUITY_REPO": repo}
    return e


def merge_json(path: Path, key: str, entries: dict, extra: dict | None = None) -> None:
    data: dict = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except ValueError:
            fail(f"{path} isn't valid JSON; fix it first, then run connect again")
    data.setdefault(key, {}).update(entries)
    for k, v in (extra or {}).items():
        if isinstance(v, dict):
            data.setdefault(k, {}).update(v)
        else:
            data[k] = v
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def toml_str(s: str) -> str:
    return json.dumps(s)  # a JSON string is a valid TOML basic string


def codex_block(dev: bool, repo: str | None) -> str:
    lines = ["# >>> sanguity-workflow (written by bootstrap.py; run it again to update) >>>"]
    for name, d in ((NAME, False), (DEV_NAME, True)) if dev else ((NAME, False),):
        e = stdio_entry(d, repo)
        lines += [f"[mcp_servers.{toml_str(name)}]", f"command = {toml_str(e['command'])}",
                  f"args = [{', '.join(toml_str(x) for x in e['args'])}]", f"cwd = {toml_str(e['cwd'])}"]
        if repo:
            lines += [f"[mcp_servers.{toml_str(name)}.env]", f"SANGUITY_REPO = {toml_str(repo)}"]
        lines.append("")
    lines.append("# <<< sanguity-workflow <<<")
    return "\n".join(lines) + "\n"


def write_codex(path: Path, dev: bool, repo: str | None) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = codex_block(dev, repo)
    pat = re.compile(r"# >>> sanguity-workflow .*?# <<< sanguity-workflow <<<\n?", re.S)
    text = pat.sub(lambda _: block, text) if pat.search(text) else (text.rstrip() + "\n\n" if text.strip() else "") + block
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def connect(client: str, dev: bool, repo: str | None, root: Path = ROOT) -> list[str]:
    """Wire one client to the server. Returns the lines to show. `root` is where project config goes (tests use a
    temporary folder)."""
    out: list[str] = []
    names = {NAME: stdio_entry(False, repo)}
    if dev:
        names[DEV_NAME] = stdio_entry(True, repo)
    if client in ("claude", "copilot"):
        p = port()
        out.append(f"{client} reads {root / '.mcp.json'}, which points at {base_url(p)}/mcp. Keep the server running "
                   f"(`python bootstrap.py start`; run it again after a reboot).")
        if p != DEFAULT_PORT:
            out.append(f"The port isn't {DEFAULT_PORT}: set SANGUITY_MCP_PORT={p} in the environment {client} starts in, "
                       f"or .mcp.json will look on {DEFAULT_PORT}.")
        if client == "claude":
            out.append("In Claude Code, approve the project's `sanguity-workflow` server when asked, or run /mcp.")
            if dev:
                cmd = ["claude", "mcp", "add", "--scope", "local", "--transport", "http", DEV_NAME, f"{base_url(p)}/mcp/dev"]
                if shutil.which("claude"):
                    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(root))
                    out.append(f"added {DEV_NAME} for this project (local scope)" if r.returncode == 0 else
                               f"`{' '.join(cmd)}` failed: {(r.stderr or r.stdout).strip()[:200]}")
                else:
                    out.append(f"for the dev endpoint, run: {' '.join(cmd)}")
        else:
            out.append("In VS Code, open the Chat view's MCP servers list and start `sanguity-workflow` if it is stopped.")
            if dev:
                merge_json(root / ".vscode" / "mcp.json", "servers",
                           {DEV_NAME: {"type": "http", "url": f"{base_url(p)}/mcp/dev"}})
                out.append(f"wrote {root / '.vscode' / 'mcp.json'} with {DEV_NAME}")
    elif client == "codex":
        path = root / ".codex" / "config.toml"
        write_codex(path, dev, repo)
        out.append(f"wrote {path} ({', '.join(names)}, over stdio). Codex reads project config only for trusted "
                   f"projects: trust this folder when Codex asks, or copy the block into ~/.codex/config.toml.")
    elif client == "gemini":
        path = root / ".gemini" / "settings.json"
        merge_json(path, "mcpServers", names, {"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}})
        out.append(f"wrote {path} ({', '.join(names)}, over stdio; AGENTS.md set as context). Restart Gemini CLI.")
    elif client == "cursor":
        path = root / ".cursor" / "mcp.json"
        merge_json(path, "mcpServers", names)
        out.append(f"wrote {path} ({', '.join(names)}, over stdio). Enable them under Cursor Settings, MCP.")
    else:
        fail(f"unknown client {client!r}; one of {', '.join(CLIENTS)}")
    return out


def cmd_connect(a) -> None:
    need_install()
    repo = resolve_repo(a.repo)
    for client in a.clients:
        for line in connect(client, a.dev, repo):
            say(f"  {line}")


# -------------------------------------------------------------------------------------------------------- setup

def cmd_setup(a) -> None:
    say("1. Checking prerequisites")
    if not cmd_check(a):
        fail("fix the FAIL lines above, then run setup again")
    say("2. Installing")
    cmd_install(a)
    say("3. Starting the HTTP server")
    cmd_start(a)
    say("4. Verifying, as an agent would connect")
    if not cmd_verify(a):
        fail("verification failed; see above and .sanguity-mcp/server.log")
    clients = a.clients or []
    if clients:
        say("5. Connecting " + ", ".join(clients))
        repo = resolve_repo(a.repo)
        for c in clients:
            for line in connect(c, a.dev, repo):
                say(f"  {line}")
    else:
        say("5. No --client given. Claude Code and Copilot already read .mcp.json; for others run "
            "`python bootstrap.py connect codex|gemini|cursor`.")
    say("")
    say(f"Done. Tools: {base_url(port(a))}/mcp (agents) and /mcp/dev (development). "
        f"Load the skill `sanguity-workflow:workflow` for Sanguity work, `sanguity-workflow:mcp-test` to test the server.")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="bootstrap.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, client_arg: str | None = None):
        p.add_argument("--repo", help="the Sanguity checkout the tools default to")
        p.add_argument("--port", type=int, help=f"HTTP port (default $SANGUITY_MCP_PORT or {DEFAULT_PORT})")
        p.add_argument("--dev", action="store_true", help="also wire the development endpoint")
        if client_arg == "option":
            p.add_argument("--client", dest="clients", action="append", choices=CLIENTS, help="repeatable")
        elif client_arg == "positional":
            p.add_argument("clients", nargs="+", choices=CLIENTS)
        return p

    common(sub.add_parser("setup", help="check, install, start, verify, connect"), "option")
    common(sub.add_parser("check"))
    common(sub.add_parser("install"))
    common(sub.add_parser("start"))
    common(sub.add_parser("stop"))
    common(sub.add_parser("status"))
    common(sub.add_parser("verify"))
    common(sub.add_parser("connect"), "positional")
    a = ap.parse_args(argv)
    {"setup": cmd_setup, "install": cmd_install, "start": cmd_start, "stop": cmd_stop, "status": cmd_status,
     "connect": cmd_connect}.get(a.cmd, lambda _a: None)(a)
    if a.cmd == "check" and not cmd_check(a):
        sys.exit(1)
    if a.cmd == "verify" and not cmd_verify(a):
        sys.exit(1)


if __name__ == "__main__":
    main()
