#!/usr/bin/env python3
"""Prepare and clean up test environments. Standard library only, Python 3.8+.

  doctor <tool>... [--suite S]  which tools are here; installs and downloads nothing
  target <url>... [--env NAME]  is this address safe to test against? never prints passwords
  scan-data <file>...           look for real personal data or secrets in test data
  do --gate G "command"         run one command that is written in the approved environment plan
  start NAME --gate G ...       same, for something that keeps running; waits until it is ready
  stop NAME | --all             stop what was started here
  list                          what was started and whether it is reachable
"""
import argparse, importlib.util, json, os, re, shlex, shutil, signal, socket, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

for _s in (sys.stdin, sys.stdout, sys.stderr):      # Windows otherwise uses an old code page
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
if not (ROOT / ".claude/hooks/testflow.py").is_file():
    sys.exit("testflow.py is not installed. Run /test-orchestrator first; it offers the setup.")
os.environ["CLAUDE_PROJECT_DIR"] = str(ROOT)
sys.dont_write_bytecode = True
_s = importlib.util.spec_from_file_location("testflow", ROOT / ".claude/hooks/testflow.py")
TF = importlib.util.module_from_spec(_s)
_s.loader.exec_module(TF)
ENVD, LEDGER = TF.S / "env", TF.S / "env" / "running.json"
LOCAL = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"}
TESTISH = re.compile(r"(^|[.\-_/])(test|testing|staging|stage|qa|uat|dev|develop|sandbox|preview|ci|e2e|demo)\d*([.\-_/]|$)", re.I)
PRODISH = re.compile(r"(^|[.\-_/=])(prod|production|live|prd)\d*([.\-_/?&;:]|$)", re.I)


def die(m, code=1):
    print(m, file=sys.stderr)
    sys.exit(code)


# ------------------------------------------------------------ doctor
VERSION = {"go": ["version"], "java": ["-version"], "kubectl": ["version", "--client"], "k6": ["version"], "adb": ["version"], "xcodebuild": ["-version"]}


# asking for a suite keeps scanner and load-tool names off the command line, where the guard would stop them
SUITE_TOOLS = {"base": ["git", "docker", "podman", "node", "npm", "python", "python3", "java", "go", "dotnet"],
               "ui-e2e": ["playwright", "cypress", "maestro", "appium", "adb"], "api": ["schemathesis", "newman"],
               "security": ["semgrep", "gitleaks", "trivy", "zap.sh"], "performance": ["k6", "jmeter", "locust", "lighthouse"]}


def local_bins():
    out = []
    for base in [ROOT] + [d for d in ROOT.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name not in ("node_modules",)]:
        out += [base / "node_modules/.bin", base / ".venv/bin", base / ".venv/Scripts", base / "venv/bin", base / "vendor/bin"]
    return out + [ENVD / "venv/bin", ENVD / "venv/Scripts", ENVD / "bin"]


def c_doctor(a):
    dirs = [str(d) for d in local_bins() if d.is_dir()]
    if not a.tools and not a.suite:
        die("Name tools, or use --suite " + "|".join(SUITE_TOOLS))
    for t in a.tools + [t for s in a.suite or [] for t in SUITE_TOOLS[s]]:
        if not re.match(r"^[\w.+-]+$", t):
            print(f"{t}: not a tool name"); continue
        exe = shutil.which(t, path=os.pathsep.join(dirs)) if dirs else None
        where = "project" if exe else "system"
        exe = exe or shutil.which(t)
        if not exe and t.isidentifier():        # a Python module such as unittest or venv
            for py in [Path(d) / n for d in dirs for n in ("python", "python.exe")] + [Path(sys.executable)]:
                if py.is_file() and subprocess.run([str(py), "-c", f"import importlib.util,sys;sys.exit(importlib.util.find_spec('{t}') is None)"], capture_output=True).returncode == 0:
                    exe = str(py); break
            if exe:
                print(f"{t}: Python module, run with `python -m {t}` [{'project' if exe in [str(Path(d) / 'python') for d in dirs] else 'system'}]"); continue
        if not exe:
            print(f"{t}: MISSING"); continue
        try:
            r = subprocess.run([exe, *VERSION.get(t, ["--version"])], capture_output=True, text=True, timeout=20, errors="replace", stdin=subprocess.DEVNULL)
            line = next((l.strip() for l in (r.stdout + "\n" + r.stderr).splitlines() if re.search(r"\d+\.\d+", l)), "version unknown")
        except (OSError, subprocess.TimeoutExpired):
            line = "found, but it does not start"
        note = ""
        if t in ("docker", "podman"):
            try:
                up = subprocess.run([exe, "info"], capture_output=True, timeout=20).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                up = False
            note = "" if up else "  ENGINE NOT RUNNING"
        print(f"{t}: {line[:90]} [{where}]{note}")


# ------------------------------------------------------------ targets
def classify(url):
    """(class, reason). Classes: local, test-like, unknown, production-like."""
    if re.match(r"^(sqlite|file):", url) or url in (":memory:",):
        return ("production-like" if PRODISH.search(url) else "local"), "file database"
    m = re.match(r"^jdbc:(?:sqlserver|oracle[^/]*)?:?(.*)$", url)
    u = m[1] if m else url
    u = u if "://" in u else ("x:" + u if u.startswith("//") else "x://" + u)
    try:
        p = urlsplit(u)
        host = (p.hostname or "").lower()
    except ValueError:
        return "unknown", "cannot be parsed"
    if "," in p.netloc:                     # replica sets: judge by the worst host
        order = ["local", "test-like", "unknown", "production-like"]
        hosts = p.netloc.rsplit("@", 1)[-1].split(",")
        return max(((classify("x://" + h + p.path)) for h in hosts), key=lambda r: order.index(r[0]))
    where = host + unquote(p.path) + "?" + unquote(p.query)
    for pat in TF.CFG.get("production_patterns", []):
        if re.search(pat, where, re.I):
            return "production-like", "matches production_patterns"
    if PRODISH.search(where):
        return "production-like", "name says production"
    if not host:
        return "unknown", "no host found"
    if host in LOCAL or host.endswith((".localhost", ".test")):
        return "local", host
    if "." not in host and ":" not in host:
        return "local", f"{host} (container or machine name on this network)"
    if TESTISH.search(host) or TESTISH.search(p.path):
        return "test-like", host
    return "unknown", host


ADVICE = {"local": "ok, unless it is a tunnel or port-forward to a real system", "test-like": "ask the user to confirm that this is a test environment",
          "unknown": "nothing shows this is a test system: ask the user, do not connect", "production-like": "REFUSED: never test against this, even with approval"}


def c_target(a):
    items = [(u, u) for u in a.urls]
    for n in a.env or []:
        v = os.environ.get(n)
        if v is None:
            print(f"{n}: not set")
        else:
            items.append((n, v))
    worst = 0
    for label, v in items:
        c, why = classify(v)
        name = TF.redact(label) if label == v else label
        print(f"{name}: {c} ({why}). {ADVICE[c]}")
        worst = max(worst, {"local": 0, "test-like": 0, "unknown": 1, "production-like": 2}[c])
    sys.exit(worst)


# ------------------------------------------------------------ data
MAIL = re.compile(r"\b[\w.+-]+@((?:[\w-]+\.)+[a-z]{2,})\b", re.I)
SAFE_MAIL = re.compile(r"(^|\.)(example\.(com|org|net)|example|test|invalid|localhost)$", re.I)
CARDS = {"4242424242424242", "4111111111111111", "5555555555554444", "378282246310005", "4000000000000002", "6011111111111117"}


def luhn(d):
    s = 0
    for i, c in enumerate(reversed(d)):
        n = int(c) * (1 + i % 2)
        s += n - 9 if n > 9 else n
    return s % 10 == 0


def c_scan(a):
    bad = 0
    for f in a.files:
        r = TF.rel(f)
        p = ROOT / r if r else None
        if not p or not p.is_file():
            print(f"{f}: not a file in this project"); bad += 1; continue
        if not TF.in_state(r) and not TF.allowed("read", r):
            print(f"{r}: NOT READ, no approved read gate covers it"); bad += 1; continue
        hits = {}
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in MAIL.finditer(line):
                if not SAFE_MAIL.search(m[1]):
                    hits.setdefault("email outside example/test domains", []).append(n)
            for m in re.finditer(r"(?<![\w.])(?:\d[ -]?){13,19}(?![\w.])", line):
                d = re.sub(r"\D", "", m[0])
                if 13 <= len(d) <= 19 and luhn(d) and d not in CARDS and len(set(d)) > 1:
                    hits.setdefault("possible payment card number", []).append(n)
            for m in re.finditer(r"(?<![\w-])\+\d[\d ()-]{8,16}\d", line):
                if "555" not in m[0]:
                    hits.setdefault("phone number", []).append(n)
            if TF.SECRET.search(line) or TF.URLPW.search(line):
                hits.setdefault("secret", []).append(n)
        for k, ls in hits.items():
            bad += 1
            print(f"{r}: {k}, {len(ls)} on line(s) {', '.join(map(str, sorted(set(ls))[:8]))}{' ...' if len(set(ls)) > 8 else ''}")
        if not hits:
            print(f"{r}: nothing found")
    print("Values are not shown. This finds common patterns only: names, addresses and health data need a person's look.")
    sys.exit(1 if bad else 0)


# ------------------------------------------------------------ approved commands
def norm(s):
    return " ".join(s.split())


def approved(gid, *cmds):
    """The gate must be approved, point at a plan, and the plan must contain each command word for word."""
    g = TF.load(TF.gate_path(gid)) or die(f"No gate {gid}")
    st = TF.gate_status(g)
    if st != "approved":
        die(f"{gid} is {st}. Nothing was run.")
    if not g.get("standing") and g.get("pr") != TF.current_pr():
        die(f"{gid} was approved for {g.get('pr')}, not for the current run.")
    if not g.get("artifact"):
        die(f"{gid} has no plan attached. Open the gate with --artifact pointing at the environment plan.")
    text = "\n".join((ROOT / f).read_text(encoding="utf-8") for f in [g["artifact"], *(g.get("attach") or {})])
    known = {norm(c) for c in re.findall(r"`([^`\n]+)`", text)} | {norm(l) for b in re.findall(r"```[^\n]*\n(.*?)```", text, re.S) for l in b.splitlines()}
    for c in cmds:
        if norm(c) not in known:
            die(f"Not in the approved plan ({g['artifact']}): {TF.redact(c)}\nChange the plan and ask again; do not adapt an approved command.")
    return g


def parse(cmd):
    """Return (argv, cwd). Only an optional leading `cd dir &&`; no other shell features, so what is approved is what runs."""
    cwd = ROOT
    m = re.match(r"^\s*cd\s+(\S+)\s*&&\s*(.+)$", cmd)
    if m:
        r = TF.rel(m[1])
        if r is None or not (ROOT / r).is_dir():
            die(f"Not a folder in this project: {m[1]}")
        cwd, cmd = ROOT / r, m[2]
    try:
        argv = shlex.split(re.sub(r"\\(?![\"'])", "/", cmd) if os.name == "nt" else cmd)
    except ValueError as e:
        die(f"Cannot parse the command: {e}")
    if any(re.fullmatch(r"&&|\|\|?|;|&|\d?>{1,2}|<", x) for x in argv):
        die("One command at a time, without pipes, redirects or chaining.")
    for pat in TF.PROD_DEFAULT + TF.CFG.get("production_patterns", []):
        if re.search(pat, cmd, re.I):
            die("The command points at something that looks like production. Refused.", 2)
    for u in re.findall(r"[a-z][a-z0-9+.]*://[^\s\"']+", cmd):
        if classify(u)[0] == "production-like":
            die(f"{TF.redact(u)} looks like production. Refused.", 2)
    exe = argv[0]
    path = (cwd / exe) if ("/" in exe or "\\" in exe) else None
    found = (str(path) if path and path.is_file() else shutil.which(str(path) if path else exe))
    if not found:
        die(f"Tool not found: {exe}. Report it as missing; dependent suites are not_run.")
    return [found, *argv[1:]], cwd


def watch(before):
    after = TF.snapshot()
    ch = [f for f in sorted(set(before) | set(after)) if before.get(f) != after.get(f)]
    if ch:
        print("WARNING: this command changed repository files: " + ", ".join(ch[:20]) + "\nTell the user now. `testflow audit` will report these unless an approved diff covers them.")


def logfile(name):
    d = ENVD / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{re.sub(r'[^A-Za-z0-9_-]+', '-', name)[:50]}.log"


def execute(cmd, name, timeout):
    argv, cwd = parse(cmd)
    before = TF.snapshot()
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
        code, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        code, out = "timeout", f"Stopped after {timeout}s"
    except OSError as e:
        code, out = "error", str(e)
    out = TF.redact(out)
    log = logfile(name)
    with log.open("a", encoding="utf-8") as f:
        f.write(f"$ {TF.redact(cmd)}\n{out}\n[exit {code}]\n")
    print(out[-2500:].strip())
    print(f"[exit {code}] log: {TF.rel(log)}")
    watch(before)
    return code == 0


def c_do(a):
    approved(a.gate, a.command)
    sys.exit(0 if execute(a.command, a.command, a.timeout) else 1)


def reachable(ready):
    if not ready:
        return True
    try:
        if ready.startswith("tcp:"):
            h, p = ready[4:].rsplit(":", 1) if ready.count(":") > 1 else ("127.0.0.1", ready[4:])
            socket.create_connection((h, int(p)), 2).close()
            return True
        with urllib.request.urlopen(ready, timeout=3) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except (OSError, ValueError):
        return False


def alive(pid):
    if os.name == "nt":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    try:
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return False
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def halt(name, x):
    if x.get("stop"):
        return execute(x["stop"], name, 120)
    pid = x["pid"]
    if alive(pid):
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(pid, sig)
                except OSError:
                    break
                for _ in range(20):
                    if not alive(pid):
                        break
                    time.sleep(0.1)
                if not alive(pid):
                    break
    return not alive(pid)


def c_start(a):
    run = TF.load(LEDGER, {}) or {}
    if a.name in run:
        die(f"{a.name} is already recorded as started. Use `list` or `stop {a.name}`.")
    if not a.background and not a.stop:
        die("Give --stop with the command that removes it, or --background for a process.")
    if a.ready:
        c, _ = classify(a.ready[4:] if a.ready.startswith("tcp:") and a.ready.count(":") > 1 else "localhost" if a.ready.startswith("tcp:") else a.ready)
        if c != "local":
            die("--ready must be a local address")
        if reachable(a.ready):
            die(f"Something already answers at {a.ready}. Do not test against it; pick another port or ask the user.")
    approved(a.gate, a.command, *([a.stop] if a.stop else []))
    entry = {"gate": a.gate, "command": TF.redact(a.command), "ready": a.ready, "started": TF.now(), "pr": TF.current_pr()}
    if a.background:
        argv, cwd = parse(a.command)
        with logfile(a.name).open("a", encoding="utf-8") as f:
            kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}
            entry["pid"] = subprocess.Popen(argv, cwd=cwd, stdout=f, stderr=f, stdin=subprocess.DEVNULL, **kw).pid
    else:
        entry["stop"] = a.stop
    run[a.name] = entry
    TF.save(LEDGER, run)                    # recorded first, so a half-started resource can still be stopped
    ok = a.background or execute(a.command, a.name, a.timeout)
    end = time.time() + a.wait
    while ok and not reachable(a.ready) and time.time() < end and (not a.background or alive(entry["pid"])):
        time.sleep(0.5)
    if a.background:
        time.sleep(0.3)
        ok = alive(entry["pid"])
    if ok and reachable(a.ready):
        print(f"READY: {a.name}" + (f" at {a.ready}" if a.ready else " (no readiness check given)"))
        return
    log = logfile(a.name)
    print(f"NOT READY: {a.name}. Last output:\n" + TF.redact(log.read_text(encoding="utf-8", errors="replace")[-1500:] if log.is_file() else ""))
    print(f"Run `stop {a.name}` before trying again.")
    sys.exit(1)


def c_stop(a):
    run = TF.load(LEDGER, {}) or {}
    names = list(run)[::-1] if a.all else [a.name] if a.name else die("Name something, or use --all")
    bad = 0
    for n in names:
        if n not in run:
            print(f"{n}: was not started here, so it is left alone"); bad = 1; continue
        if halt(n, run[n]):
            del run[n]
            print(f"{n}: stopped")
        else:
            bad = 1
            print(f"{n}: could NOT be stopped, still recorded. Tell the user.")
        TF.save(LEDGER, run)
    sys.exit(bad)


def c_list(a):
    run = TF.load(LEDGER, {}) or {}
    for n, x in run.items():
        up = reachable(x["ready"]) and ("pid" not in x or alive(x["pid"]))
        print(f"{n}: {'up' if up else 'DOWN'}  {x['ready'] or ''}  {x['gate']}  {x['pr']}  since {x['started']}")
    print(f"{len(run)} started by the testing phase")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="c", required=True)
    q = s.add_parser("doctor"); q.add_argument("tools", nargs="*"); q.add_argument("--suite", action="append", choices=list(SUITE_TOOLS)); q.set_defaults(fn=c_doctor)
    q = s.add_parser("target"); q.add_argument("urls", nargs="*"); q.add_argument("--env", action="append"); q.set_defaults(fn=c_target)
    q = s.add_parser("scan-data"); q.add_argument("files", nargs="+"); q.set_defaults(fn=c_scan)
    q = s.add_parser("do"); q.add_argument("--gate", required=True); q.add_argument("--timeout", type=int, default=900); q.add_argument("command"); q.set_defaults(fn=c_do)
    q = s.add_parser("start"); q.add_argument("name"); q.add_argument("--gate", required=True); q.add_argument("--background", action="store_true"); q.add_argument("--stop")
    q.add_argument("--ready", help="tcp:PORT or a local http URL"); q.add_argument("--wait", type=int, default=60); q.add_argument("--timeout", type=int, default=600); q.add_argument("command"); q.set_defaults(fn=c_start)
    q = s.add_parser("stop"); q.add_argument("name", nargs="?"); q.add_argument("--all", action="store_true"); q.set_defaults(fn=c_stop)
    s.add_parser("list").set_defaults(fn=c_list)
    a = p.parse_args(); a.fn(a)
