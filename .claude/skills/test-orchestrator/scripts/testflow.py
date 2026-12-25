#!/usr/bin/env python3
"""testflow - state, approval gates, evidence and guard hooks for the testing phase.

Standard library only, Python 3.8+. Run `testflow.py --help` for commands.
The user's approvals are recorded by hooks (hook-prompt) or by a trusted CI step
(ci-sync), never by the model. See references/gates.md.
"""
import argparse, datetime, difflib, fnmatch, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile, time
from pathlib import Path

for _s in (sys.stdin, sys.stdout, sys.stderr):      # Windows otherwise uses an old code page
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def native(p):
    """Git Bash on Windows writes C:\\x as /c/x."""
    m = re.match(r"^/([a-zA-Z])(/.*|)$", str(p))
    return f"{m[1]}:{m[2] or '/'}" if m and os.name == "nt" else str(p)


ROOT = Path(native(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())).resolve()
CONFIG = ROOT / ".claude" / "testing-guard.json"


def load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


CFG = load(CONFIG, {}) or {}
SDIR = CFG.get("state_dir", "testing").strip("/\\")
S = ROOT / SDIR
ACTIONS = ("folder", "read", "plan", "edit", "commit", "push", "pr-comment", "jira", "install",
           "db", "mock", "skip", "accept-gap", "load-test", "security-scan", "external", "question")
STATUSES = ("passed", "failed", "blocked", "skipped", "not_run")
SUITES = ("static", "unit", "database", "api", "integration", "ui-e2e", "regression",
          "security", "performance", "non-functional")
PROTECTED = ("approvals.json", "gates", "evidence", "baseline.json")
TESTFILE = re.compile(r"(^|/)(tests?|specs?|__tests__|e2e|cypress)/|(^|[/_.-])(test|spec)s?[_.-]|[_.-](test|spec)s?\.|Tests?\.\w+$")
SKIP = re.compile(r"@(?:pytest\.mark\.)?(?:skip|skipif|xfail|Ignore|Disabled)\b|\b(?:it|test|describe)\.(?:skip|todo|fixme)\b|\b(?:xit|xdescribe|xtest)\(|\.skip\(|pytest\.skip|t\.Skip\(|\[Ignore\]|#\[ignore\]|Skip\s*=")
ASSERT = re.compile(r"\bassert\w*\b|\bexpect\(|\bshould\b|\bAssert\.|\brequire\.\w+\(|\bverify\(", re.I)
COUNT = re.compile(r"\b[1-9]\d*\s+(?:\w+\s+)?(?:pass(?:ed|ing)?|tests?|specs?|examples?|assertions?|ok)\b|\b(?:tests?(?: run)?|passed|total)\s*[:=]?\s*[1-9]|^ok\s+\S+|--- PASS", re.I | re.M)
SECRET = re.compile(r"(gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
KV = re.compile(r"(?i)((?:password|passwd|secret|api[_-]?key|token)[\"']?\s*[=:]\s*[\"']?)([^\s\"',;]{6,})")
URLPW = re.compile(r"(\w+://[^/\s:@]+:)[^@\s]+@")


def redact(t):
    return URLPW.sub(r"\1[REDACTED]@", KV.sub(r"\1[REDACTED]", SECRET.sub("[REDACTED]", t)))


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for n in range(40):                     # Windows refuses while another program reads the file
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if n == 39:
                raise
            time.sleep(0.05)


def sha(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def git(*a):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip() if r.returncode == 0 else ""


def head():
    return git("rev-parse", "HEAD")


def rel(p):
    """Project-relative posix path, or None when outside the project. Symlinks are resolved."""
    p = Path(os.path.expanduser(native(p)))
    p = Path(os.path.realpath(p if p.is_absolute() else ROOT / p))
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return None


def in_state(r):
    return r == SDIR or r.startswith(SDIR + "/")


def matches(path, globs):
    for g in globs:
        g = g.rstrip("/")
        if g in ("**", ".") or path == g or path.startswith(g + "/") or fnmatch.fnmatch(path, g):
            return True
    return False


# ---------------------------------------------------------------- gates
def gate_path(gid):
    return S / "gates" / f"{gid}.json"


def digest(g):
    keys = ["id", "pr", "actions", "summary", "paths", "artifact", "artifact_sha", "files", "standing", "warnings"]
    keys += [k for k in ("replaces", "attach", "jira", "also") if g.get(k)]
    return hashlib.sha256(json.dumps({k: g.get(k) for k in keys}, sort_keys=True).encode()).hexdigest()[:10]


def gates():
    d = S / "gates"
    return [load(p) for p in sorted(d.glob("G-*.json"))] if d.is_dir() else []


def approvals():
    return load(S / "approvals.json", {}) or {}


def current_pr():
    return (load(S / "state.json", {}) or {}).get("pr")


def stale(g):
    """Has a file that the user was shown for this gate changed since?"""
    if g.get("artifact") and sha(ROOT / g["artifact"]) != g["artifact_sha"]:
        return True
    return any(sha(ROOT / f) != h for f, h in (g.get("attach") or {}).items())


def gate_status(g, appr=None):
    a = (approvals() if appr is None else appr).get(g["id"])
    if not a:
        return "void" if stale(g) and not g.get("applied") else "open"      # never invite approval of something that has changed
    if a["decision"] != "approved":
        return a["decision"]
    if a["digest"] != digest(g):
        return "void"      # the gate was altered after the decision
    if stale(g):
        return "void"      # what the user looked at has changed
    return "approved"


def replaced_ids():
    return {g["replaces"] for g in gates() if g.get("replaces")}


def allowed(action, path=None):
    st = CFG.get("standing_approvals", {})
    if action == "folder" and st.get("folder"):
        return True
    if action == "read" and matches(path or "", st.get("read", [])):
        return True
    ap, pr = approvals(), current_pr()
    for g in gates():
        if action not in g["actions"] or gate_status(g, ap) != "approved":
            continue
        if not g.get("standing") and g.get("pr") != pr:
            continue
        if path is None or matches(path, g.get("paths") or []):
            return True
    return False


def need_folder():
    if not allowed("folder"):
        die(f"The state folder '{SDIR}/' is not approved yet. Run `testflow.py init` and ask the user to approve the gate it prints.")


def new_gate(actions, summary, paths=(), artifact=None, files=None, standing=False, warnings=(), replaces=None, **extra):
    bad = [a for a in actions if a not in ACTIONS]
    if bad:
        die(f"Unknown action(s) {bad}. Use: {', '.join(ACTIONS)}")
    if replaces:
        old = load(gate_path(replaces)) or die(f"No gate {replaces}")
        if gate_status(old) not in ("open", "void"):
            die(f"{replaces} is {gate_status(old)}; only an open or void gate can be replaced.")
        if not set(old["actions"]) <= set(actions) or (old.get("pr") != current_pr() and not old.get("standing")):
            die(f"The new gate must ask for the same things as {replaces}, for the same PR (standing gates: any PR).")
    n = max([int(g["id"][2:]) for g in gates()] + [0]) + 1
    if artifact:
        r = rel(artifact)
        if not r or not (ROOT / r).is_file():
            die(f"Artifact not found inside the project: {artifact}")
        artifact = r
    g = {"id": f"G-{n:03d}", "created": now(), "pr": current_pr(), "actions": list(actions), "summary": summary,
         "paths": list(paths), "artifact": artifact, "artifact_sha": sha(ROOT / artifact) if artifact else None,
         "files": files, "standing": standing, "warnings": list(warnings), "applied": None}
    if replaces:
        g["replaces"] = replaces
    g.update({k: v for k, v in extra.items() if v})
    save(gate_path(g["id"]), g)
    apply_policy(g)
    print(describe(g))
    return g


def policy_covers(g):
    """Does a rule the user wrote in testing-guard.json (`auto_approve`) decide this gate? Anything unusual stays open."""
    p = CFG.get("auto_approve") or {}
    if not p or g["warnings"] or not g["actions"]:
        return False
    for a in g["actions"]:
        if a in ("folder", "plan"):
            ok = p.get(a) is True
        elif a == "read":
            ok = bool(g["paths"]) and all(matches(x, p.get("read", [])) for x in g["paths"])
        elif a == "edit":
            ok = bool(g["files"]) and all(f["after"] and matches(f["path"], p.get("edit", [])) for f in g["files"])
        elif a in ("install", "db"):
            ok = p.get(a) is True and stays_local(g)
        else:                               # mocks, skips, gaps, scans, load, commits, messages, questions: always the user
            ok = False
        if not ok:
            return False
    return True


def pr_approval(pr, ap=None):
    """The approved one-time go-ahead for a pull request (`pr-gate`), if there is one."""
    ap = approvals() if ap is None else ap
    return next((g for g in reversed(gates()) if pr and g.get("pr") == pr and {"plan", "edit"} <= set(g["actions"]) and not g["files"]
                 and gate_status(g, ap) == "approved"), None)


def pr_covers(g, ap=None):
    """Does the go-ahead for this pull request already include this gate? Then the user is not asked a second time."""
    p = pr_approval(g.get("pr"), ap)
    if not p or p["id"] == g["id"] or g["warnings"] or g["standing"] or not g["actions"]:
        return None
    for a in g["actions"]:
        ok = a in p["actions"]
        if a == "edit":
            ok = bool(g["files"]) and all(f["after"] and matches(f["path"], p["paths"]) for f in g["files"])
        elif a == "commit":
            ok = ok and bool(g["paths"]) and all(matches(x, p["paths"]) for x in g["paths"])
        elif a in ("install", "db"):
            ok = ok and stays_local(g)
        elif a not in ("push", "pr-comment"):       # everything else is the user's decision each time
            ok = False
        if not ok:
            return None
    return p


def stays_local(g):
    """Every command in the attached plan that installs something must install below the state folder."""
    if not g["artifact"]:
        return False
    text = (ROOT / g["artifact"]).read_text(encoding="utf-8")
    pat = next(x for x, act, _ in GATED if act == "install")
    for c in re.findall(r"`([^`\n]+)`", text):
        c = c.replace("\\", "/")
        if any(re.search(x, c, re.I) for x in PROD_DEFAULT) or re.search(r"\bsudo\b|\bdocker\b", c):
            return False
        if re.search(pat, c) and f"{SDIR}/env" not in c:
            return False
    return True


def apply_policy(g, ap=None):
    rule = policy_covers(g)
    parent = None if rule else pr_covers(g, ap)
    if rule or parent:
        ap2 = approvals() if ap is None else ap
        ap2[g["id"]] = {"decision": "approved", "digest": digest(g), "by": "your rule" if rule else f"your approval of {parent['id']}",
                        "source": ".claude/testing-guard.json" if rule else parent["id"], "at": now(), "note": ""}
        if ap is None:
            save(S / "approvals.json", ap2)


def describe(g, st=None):
    st = st or gate_status(g)
    out = [f"{g['id']} [{st}] {', '.join(g['actions'])} (code {digest(g)})", f"  {g['summary']}"]
    if g["paths"]:
        out.append("  Scope: " + ", ".join(g["paths"]))
    if g["artifact"]:
        out.append("  Review: " + g["artifact"])
    if g.get("attach"):
        out.append("  Also review: " + ", ".join(g["attach"]))
    if {"plan", "edit"} <= set(g["actions"]) and not g["files"]:
        out += ["  With one yes, all of this happens without further questions:"] + ["   - " + x for x in promises(g)]
    if g.get("replaces"):
        out.append(f"  Replaces: {g['replaces']}")
    if g["standing"]:
        out.append("  Applies to: this and later PRs")
    out += ["  WARNING: " + w for w in g["warnings"]]
    if st == "void":
        out.append(f"  {g['artifact'] or 'Its content'} changed after this gate was opened. Open a new one with --replaces {g['id']}")
    if st == "open":
        out.append(f"  Reply: answer {g['id']} <text>" if "question" in g["actions"] else f"  Reply: approve {g['id']}  |  reject {g['id']} <reason>")
    return "\n".join(out)


def promises(g):
    """What a pull request go-ahead covers, in plain words."""
    out = [f"new tests are added in {', '.join(g['paths'])}, run, and saved to the branch of this pull request"]
    if "install" in g["actions"]:
        out.append("the tools and test services in the environment plan are installed and started")
    out.append("the result is posted on the pull request. If tests fail, it is sent back to the author; if it was already merged, a pull request that undoes it is opened")
    if g.get("jira"):
        out.append(f"Jira is updated: {', '.join(g['jira'])} gets a comment and the matching status, and each defect becomes a linked bug for the author")
    out += [f"{a}: {t}" for a, t in (g.get("also") or {}).items()]
    return out + ["you are still asked if something is unclear, if an existing test must change, or if more is needed than listed here"]


LINE = re.compile(r"^\s*(?:/testing\s+)?(approve|reject|answer)\s+(.+)$", re.I)
IDLIST = re.compile(r"G-\d+(?:\s+[0-9a-f]{10})?(?:(?:\s*,\s*|\s+and\s+|\s*,\s*and\s+|\s+)G-\d+(?:\s+[0-9a-f]{10})?)*\s*[.!]?\s*$", re.I)


def parse_decisions(text):
    """Return ([(verb, id, code, note)], [problem lines]). Pasted blocks are data, so they cannot decide anything."""
    text = re.sub(r"<pasted_content.*?</pasted_content[^>]*>", "", text, flags=re.S)
    text = re.sub(r"^\s*>.*$", "", text, flags=re.M)          # quoted lines
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    out, problems = [], []
    for line in text.splitlines():
        m = LINE.match(line)
        if not m or not re.match(r"G-\d+", m[2], re.I):
            continue
        verb, rest = m[1].lower(), m[2].strip()
        if verb == "approve":
            if not IDLIST.match(rest):
                problems.append(line.strip())   # "approve G-003 but ..." is not a clean yes
                continue
            for gid, code in re.findall(r"(G-\d+)(?:\s+([0-9a-f]{10})\b)?", rest, re.I):
                out.append((verb, gid.upper(), (code or "").lower(), ""))
        else:
            gid, note = re.match(r"(G-\d+)\s*[:,-]?\s*(.*)$", rest, re.I).groups()
            out.append((verb, gid.upper(), "", note.strip()))
    return out, problems


def record(decisions, by, source, need_code=False, base=None):
    ap = approvals() if base is None else base
    msgs = []
    for verb, gid, code, note in decisions:
        g = load(gate_path(gid))
        if not g:
            msgs.append(f"{gid}: no such gate, nothing recorded.")
            continue
        d = digest(g)
        if verb == "approve":
            if "question" in g["actions"]:
                msgs.append(f"{gid} is a question; it needs `answer {gid} <text>`, so nothing was recorded.")
                continue
            if stale(g):
                msgs.append(f"{gid}: {g['artifact']} or an attached file changed since the gate was opened. Open a new gate.")
                continue
            if (need_code and not code) or (code and code != d):
                msgs.append(f"{gid}: approval code missing or out of date, nothing recorded.")
                continue
        if verb == "answer" and not note:
            msgs.append(f"{gid}: empty answer, nothing recorded.")
            continue
        ap[gid] = {"decision": {"approve": "approved", "reject": "rejected", "answer": "answered"}[verb],
                   "digest": d, "by": by, "source": source, "at": now(), "note": redact(note)}
        msgs.append(f"{gid}: {ap[gid]['decision']} by {by}. {g['summary']}" + (f" Note: {redact(note)}" if note else ""))
    save(S / "approvals.json", ap)
    return msgs


# ---------------------------------------------------------------- commands
def c_init(a):
    if allowed("folder"):
        print(f"'{SDIR}/' is already approved.")
        return
    for g in gates():
        if "folder" in g["actions"] and gate_status(g) == "open":
            print(describe(g))
            return
    if S.exists() and not (S / "gates").is_dir() and any(S.iterdir()):
        die(f"'{SDIR}/' already exists and is not a testing state folder. Ask the user for another name and set "
            f"state_dir in .claude/testing-guard.json.")
    new_gate(["folder"], f"Create and use '{SDIR}/' for the testing phase's own state, reports and evidence", [SDIR], standing=True)


def snapshot():
    files = git("ls-files", "-co", "--exclude-standard", "-z").split("\0")
    return {f: sha(ROOT / f) for f in files if f and not in_state(f)}


def unexplained(b):
    """Files that differ from the snapshot without an applied, approved diff, and how many differ in total."""
    cur, ok = snapshot(), {}
    for g in gates():
        if g.get("applied") and g["applied"] >= b["at"] and gate_status(g) == "approved":
            for f in g["files"]:
                ok.setdefault(f["path"], set()).add(f["after"])
    changed = [f for f in sorted(set(cur) | set(b["files"])) if cur.get(f) != b["files"].get(f)]
    if os.environ.get("TESTFLOW_ENFORCE") == "1":       # CI takes .claude/ from the base branch, so it may differ
        changed = [f for f in changed if not f.startswith(".claude/")]
    return [f for f in changed if cur.get(f) not in ok.get(f, set())], len(changed)


def c_start(a):
    if os.environ.get("TESTFLOW_AUTO") and not heartbeat().exists():
        die("STOP: the guard hook is not running in this unattended session. Do nothing else and report this.")
    need_folder()
    st = load(S / "state.json", {}) or {}
    h, base = head(), load(S / "baseline.json")
    odd = unexplained(base)[0] if base else []
    if odd and base["head"] != h:           # what the user committed in the meantime is theirs
        dirty = set(git("diff", "--name-only", "HEAD").splitlines()) | set(git("ls-files", "-o", "--exclude-standard").splitlines())
        odd = [f for f in odd if f in dirty]
    if odd:
        print("CHANGED without an approved diff since the last snapshot: " + ", ".join(odd))
        if not a.accept_changes:
            die("Ask the user whether these changes are theirs. If yes: start again with --accept-changes.")
        print("Accepted as the user's own changes.")
    if base and base["head"] and base["head"] != h:
        new = git("diff", "--name-only", base["head"], h).splitlines()
        rules = [f for f in new if f.startswith((".claude/", ".github/"))]
        print(f"Committed since the last snapshot: {len(new)} file(s): " + ", ".join(new[:15]) + (" ..." if len(new) > 15 else ""))
        if rules:
            print("ATTENTION: these commits change testing rules, skills or CI. Tell the user: " + ", ".join(rules[:15]))
        if ".claude/testing-guard.json" in rules:
            print("ATTENTION: testing-guard.json grants standing permissions. Now: " + json.dumps(CFG.get("standing_approvals", {})) + ". Ask the user to confirm them.")
    dfile = S / "defects.md"
    if dfile.is_file():
        opened = re.findall(r"^#+ *(DEF-\d+)[^\n]*\n+Status: *open", dfile.read_text(encoding="utf-8"), re.M | re.I)
        if opened:
            print("Open defects to re-check or carry over: " + ", ".join(opened))
    if st.get("pr") == a.pr and st.get("status") not in (None, "closed"):
        old = st.get("head")
        st.update(head=h, status="active", updated=now())
        print(f"Resuming {a.pr} at step '{st.get('step')}'.")
        if old != h:
            print(f"HEAD moved {old and old[:8]} -> {h[:8]}: re-run pr-analysis; results from the old commit are stale.")
    else:
        if st.get("pr"):
            save(S / "history" / f"{re.sub(r'[^A-Za-z0-9]+', '-', st['pr'])}.json", st)
        back = load(S / "history" / f"{re.sub(r'[^A-Za-z0-9]+', '-', a.pr)}.json")
        if back and back.get("pr") == a.pr and back.get("status") != "closed":      # several pull requests in turn
            old = back.get("head")
            st = dict(back, head=h, status="active", updated=now(), base=a.base or back.get("base", ""))
            print(f"Back to {a.pr} at step '{st.get('step')}'." + ("" if old == h else " It has new commits: re-run pr-analysis; older results are stale."))
        else:
            st = {"schema": 1, "pr": a.pr, "base": a.base, "head": h, "mode": a.mode, "status": "active",
                  "step": "load-state", "results": {}, "started": now(), "updated": now()}
            print(f"Started {a.pr} at {h[:8] or 'no commit'}.")
    save(S / "state.json", st)
    save(S / "baseline.json", {"pr": a.pr, "head": h, "branch": git("branch", "--show-current"), "at": now(), "files": snapshot()})


def st_required():
    need_folder()
    st = load(S / "state.json")
    if not st:
        die("No run started. Use `testflow.py start --pr <id>`.")
    return st


def c_step(a):
    st = st_required()
    st.update(step=a.name, status=a.status, updated=now(), note=redact(a.note or ""))
    st.setdefault("steps", {})[a.name] = a.status + (f": {redact(a.note)}" if a.note else "")
    save(S / "state.json", st)
    print(f"{st['pr']}: {a.name} / {a.status}")


def c_gate(a):
    need_folder()
    if "commit" in a.action and not a.path:
        die("A commit gate needs --path for every file that will be committed.")
    if "edit" in a.action:
        die("Use `propose` for file changes so the user sees a diff and exactly that content is applied.")
    new_gate(a.action, a.summary, a.path or [], a.artifact, standing=a.standing, replaces=a.replaces)


def c_pr_gate(a):
    """One approval for everything a pull request needs."""
    st = st_required()
    for p in a.tests:
        if not (TESTFILE.search(p.rstrip("/") + "/x") or TESTFILE.search(p)):
            die(f"'{p}' does not look like a place for tests. Name test folders, or a pattern such as 'src/**/*.test.ts', so that source code stays out.")
    also = {}
    for x in a.also or []:
        act, _, text = x.partition(":")
        if act not in ("mock", "load-test", "security-scan") or len(text.strip()) < 10:
            die("--also needs 'mock|load-test|security-scan: what exactly, with target and limits'")
        also[act] = (also[act] + "; " if act in also else "") + text.strip()
    keys = [k.upper() for k in a.jira or []]
    if any(not re.fullmatch(r"[A-Z][A-Z0-9_]+-\d+", k) for k in keys):
        die("--jira takes issue keys such as SHOP-12")
    attach = {}
    if a.env:
        r = rel(a.env)
        if not r or not (ROOT / r).is_file():
            die(f"Environment plan not found: {a.env}")
        attach[r] = sha(ROOT / r)
    acts = ["plan", "edit", "commit", "push", "pr-comment"] + (["install", "db"] if attach else []) + (["jira"] if keys else []) + list(also)
    new_gate(acts, a.summary or f"Test {st['pr']} as described in the plan", [t.rstrip("/") for t in a.tests], a.artifact,
             replaces=a.replaces, attach=attach, jira=keys, also=also)


def render(files):
    """Diff text and warnings for a set of drafts against the current repository."""
    diff, warn = [], []
    for f in files:
        r, t = f["path"], ROOT / f["path"]
        before = t.read_bytes() if t.is_file() else None
        after = (ROOT / f["draft"]).read_bytes() if f["draft"] else None
        if (b"\0" in (before or b"")) or (b"\0" in (after or b"")):
            diff.append(f"Binary file {r} changes\n")
            continue
        bt, at = ((b or b"").decode("utf-8", "replace") for b in (before, after))
        lines = list(difflib.unified_diff(bt.splitlines(), at.splitlines(), f"a/{r}" if before is not None else "/dev/null",
                                          f"b/{r}" if after is not None else "/dev/null", lineterm=""))
        diff.append("\n".join(lines or [f"{r}: new empty file" if before is None else f"{r}: empty file deleted" if after is None else f"{r}: only line endings change"]) + "\n")
        if TESTFILE.search(r):
            removed = sum(1 for l in lines[2:] if l.startswith("-"))
            if before is not None and removed:
                warn.append(f"{r}: changes or removes {removed} existing line(s) in a test file")
            if len(SKIP.findall(at)) > len(SKIP.findall(bt)):
                warn.append(f"{r}: adds a skip/ignore marker")
            if before is not None and len(ASSERT.findall(at)) < len(ASSERT.findall(bt)):
                warn.append(f"{r}: has fewer assertions than before")
    return "\n".join(diff), warn


def changes(diff):
    """Only what a diff changes, so that a newer tool with other wording does not void an approval."""
    return [l for l in diff.split("\n") if l[:1] in ("+", "-", "@") or l.startswith("Binary file ")]


def c_propose(a):
    """Drafts mirror repository paths under <draft>/; the gate binds before/after hashes of every file."""
    need_folder()
    base = (ROOT / a.draft).resolve()
    if not base.is_dir() or not in_state(rel(base) or ""):
        die(f"Put drafts in a folder under {SDIR}/drafts/ that mirrors the repository paths.")
    files = []
    todo = [(p.relative_to(base).as_posix(), p) for p in sorted(base.rglob("*"))
            if p.is_file() and not {"__pycache__", "node_modules", ".pytest_cache", ".DS_Store"} & set(p.relative_to(base).parts)] + [(d, None) for d in a.delete or []]
    if not todo:
        die("Nothing to propose.")
    for name, draft in todo:
        r = rel(ROOT / name)
        if r is None or in_state(r) or r.split("/")[0] == ".git":
            die(f"Not a repository file: {name}")
        f = {"path": r, "before": sha(ROOT / r), "after": sha(draft) if draft else None, "draft": rel(draft) if draft else None}
        if f["before"] != f["after"]:
            files.append(f)
    diff, warn = render(files)
    if not files:
        die("Drafts are identical to the repository.")
    art = S / "diffs" / f"{hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]}-{len(gates()) + 1}.diff"
    art.parent.mkdir(parents=True, exist_ok=True)
    art.write_bytes(diff.encode("utf-8"))
    new_gate(["edit"], a.summary, [f["path"] for f in files], str(art), files, warnings=warn, replaces=a.replaces)


def c_apply(a):
    g = load(gate_path(a.gate)) or die(f"No gate {a.gate}")
    if "edit" not in g["actions"] or not g["files"] or gate_status(g) != "approved":
        die(f"{a.gate} is {gate_status(g)}; only an approved edit gate can be applied.")
    if g["pr"] != current_pr() and not g["standing"]:
        die(f"{a.gate} was approved for {g['pr']}, not the current run.")
    for f in g["files"]:
        if rel(ROOT / f["path"]) != f["path"] or in_state(f["path"]) or f["path"].split("/")[0] == ".git" or \
                (f["draft"] and not (rel(ROOT / f["draft"]) or "").startswith(f"{SDIR}/drafts/")):
            die(f"{a.gate}: unexpected path {f['path']}")
    for f in g["files"]:       # check everything first, so an apply is all or nothing
        if sha(ROOT / f["path"]) not in (f["before"], f["after"]):
            die(f"{f['path']} changed since the diff was shown. Propose it again.")
        if f["draft"] and sha(ROOT / f["draft"]) != f["after"]:
            die(f"Draft {f['draft']} changed since the diff was shown. Propose it again.")
    if all(sha(ROOT / f["path"]) == f["before"] for f in g["files"]) and \
            changes(render(g["files"])[0]) != changes((ROOT / g["artifact"]).read_bytes().decode("utf-8")):
        die(f"{a.gate}: the files do not match the diff that was shown.")
    for f in g["files"]:
        t = ROOT / f["path"]
        if f["draft"]:
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f["draft"], t)
        elif t.exists():
            t.unlink()
    g["applied"] = now()
    save(gate_path(a.gate), g)
    print(f"Applied {a.gate}: " + ", ".join(f["path"] for f in g["files"]))


def tree_state():
    """Identifies the code a result belongs to: commit plus any uncommitted content."""
    code = {f: h for f, h in snapshot().items() if not f.startswith((".claude/", ".agents/"))}    # skills and hooks are not the product
    return hashlib.sha256(json.dumps(code, sort_keys=True).encode()).hexdigest()[:16]


def c_run(a):
    st = st_required()
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        die("Give the command after --")
    exe = shutil.which(cmd[0], path=os.environ.get("PATH"))
    n = len(list((S / "evidence").glob("E-*.json"))) + 1 if (S / "evidence").is_dir() else 1
    ev = {"id": f"E-{n:04d}", "suite": a.suite, "command": redact(" ".join(cmd)), "head": head(), "tree": tree_state(), "started": now()}
    code, text = None, ""
    if not exe:
        ev["status"], text = "not_run", f"Tool not found: {cmd[0]}"
    else:
        try:
            r = subprocess.run([exe, *cmd[1:]], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=a.timeout)
            code, text = r.returncode, r.stdout + ("\n--- stderr ---\n" + r.stderr if r.stderr else "")
            ev["status"] = "passed" if code == 0 else "failed"
            if a.suite != "static" and re.search(r"\b(no tests? (ran|found|to run|files)|collected 0 items|ran 0 tests|0 passing|tests run: 0)\b", text, re.I):
                ev["status"] = "not_run"
                text += "\n[testflow] No tests were executed, so this is not a pass."
        except subprocess.TimeoutExpired:
            ev["status"], text = "blocked", f"Timed out after {a.timeout}s"
    text = redact(text)
    log = S / "evidence" / f"{ev['id']}-{a.suite}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(text, encoding="utf-8")
    ev.update(exit_code=code, ended=now(), log=rel(log), log_sha=sha(log))
    save(S / "evidence" / f"{ev['id']}.json", ev)
    prev = st["results"].get(a.suite)
    st["results"][a.suite] = {"status": ev["status"], "evidence": [ev["id"]]}
    if prev and a.add:          # several commands make up one suite: the worst outcome stands
        order = ["failed", "blocked", "not_run", "skipped", "passed"]
        st["results"][a.suite] = {"status": min(prev["status"], ev["status"], key=order.index), "evidence": prev["evidence"] + [ev["id"]]}
    save(S / "state.json", st)
    print(text[-4000:])
    if a.suite not in st.get("suites", []):
        print(f"Note: {a.suite} is not in the agreed list of suites. Add it with `suites` if its result should be required.")
    print(f"\n{ev['id']} {a.suite}: {ev['status']} (exit {code}) log {ev['log']}")
    if ev["status"] == "failed" and a.suite not in ("static", "security", "performance") and not re.search(r"[1-9]\d*\s+\w*\s*(tests?|passed|failed|failing|failures?|specs?|examples?)|(tests?|failures|failed)\b\D{0,12}[1-9]", text, re.I):
        print("The log shows no tests that ran, so this may be a setup problem and not a test failure. Read it before classifying.")
    sys.exit(0 if ev["status"] == "passed" else 1)


def c_result(a):
    """Record a suite that did not run. A pass or fail can only come from `run`."""
    st = st_required()
    if a.status in ("passed", "failed"):
        die("passed/failed are recorded only by `testflow.py run`, which keeps the evidence.")
    if not a.reason:
        die("--reason is required")
    st["results"][a.suite] = {"status": a.status, "reason": redact(a.reason), "gate": a.gate}
    save(S / "state.json", st)
    print(f"{a.suite}: {a.status}")


def c_decide(a):
    """For projects without the hooks. Records the user's literal reply, marked as not verified by a hook."""
    if (load(ROOT / ".claude" / "settings.json", {}) or {}).get("hooks") and "hook-prompt" in (ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"):
        die("The approval hook is installed: the user's own message records the decision.")
    dec, problems = parse_decisions(a.reply)
    if not dec:
        die("Not a plain decision. Ask the user to reply like: approve G-001")
    print("\n".join(record(dec, "user (relayed)", "unverified") + [f"Not recorded: {x}" for x in problems]))


def verdict(st):
    need = list(st.get("suites") or [])
    need += [s for s, r in st["results"].items() if s not in need and r["status"] == "failed"]     # extra runs cannot fail unnoticed
    fails, blocks = [], []
    if not need:
        blocks.append("no suites selected (use `suites`)")
    tree = tree_state()
    for s in need:
        r = st["results"].get(s, {"status": "not_run", "reason": "no result recorded"})
        if r["status"] == "failed":
            fails.append(s)
        elif r["status"] == "passed":
            for e in r["evidence"]:
                ev = load(S / "evidence" / f"{e}.json")
                if not ev or sha(ROOT / ev["log"]) != ev["log_sha"]:
                    blocks.append(f"{s}: evidence {e} missing or altered")
                elif ev["tree"] != tree:
                    blocks.append(f"{s}: passed on older code, re-run")
        else:
            g = load(gate_path(r.get("gate") or "")) if r.get("gate") else None
            if not (g and gate_status(g) == "approved" and {"skip", "accept-gap"} & set(g["actions"]) and s in g["paths"]):
                blocks.append(f"{s}: {r['status']} ({r.get('reason', '')})")
    gone = replaced_ids()
    for g in gates():
        if set(g["actions"]) <= {"pr-comment", "jira", "commit", "push"} or g["id"] in gone or (g.get("artifact") or "").endswith("final-test-summary.md"):
            continue                        # these only publish the result, or a newer gate took over
        if g.get("pr") == st["pr"] and gate_status(g) in ("open", "void"):
            blocks.append(f"{g['id']} {gate_status(g)}: {g['summary']}")
    if "integration" in need:
        blocks += [f"integration of {i} with {d} is due" for i, d, why in pairs() if why == "due"]
    blocks = list(dict.fromkeys(blocks))
    return ("fail" if fails else "blocked" if blocks else "pass"), fails, blocks


def c_suites(a):
    st = st_required()
    bad = [s for s in a.names if s not in SUITES]
    if bad:
        die(f"Unknown suites {bad}. Use: {', '.join(SUITES)}")
    dropped = [s for s in st.get("suites", []) if s not in a.names]
    if dropped and not all(allowed("skip", s) for s in dropped):
        die(f"Dropping {dropped} needs an approved `skip` gate with those suites as --path.")
    st["suites"] = [s for s in SUITES if s in a.names]
    save(S / "state.json", st)
    print("Suites for this run: " + ", ".join(st["suites"]))


def c_verdict(a):
    v, f, b = verdict(st_required())
    print(f"VERDICT: {v}")
    for x in f:
        print(f"  failed: {x}")
    for x in b:
        print(f"  blocked: {x}")
    for s, x in st_required()["results"].items():
        for e in x.get("evidence", []) if x["status"] == "passed" and s not in ("static", "security", "performance") else []:
            log = ROOT / (load(S / "evidence" / f"{e}.json") or {}).get("log", "-")
            if log.is_file() and not COUNT.search(log.read_text(encoding="utf-8", errors="replace")):
                print(f"  check by hand: {e} ({s}) passed, but its log shows no number of tests")
    print("The user decides whether to merge.")


def c_status(a):
    if not allowed("folder"):
        print(f"'{SDIR}/' not approved yet.")
    st = load(S / "state.json")
    if st:
        print(f"{st['pr']} | mode {st['mode']} | step {st['step']} | {st['status']} | head {st['head'][:8]}" + (f" | {st['note']}" if st.get("note") else ""))
        if st["head"] != head():
            print("  HEAD has moved since this state was saved: run `start` again.")
        for s in st.get("suites", []):
            print(f"  {s}: {st['results'].get(s, {}).get('status', 'not_run')}")
    elif allowed("folder"):
        print("No run started yet: use `start --pr <id>`.")
    ap, gone = approvals(), replaced_ids()
    for g in gates():
        s = gate_status(g, ap)
        if g["id"] in gone and not a.all:
            continue
        if s in ("open", "void") or a.all:
            print(describe(g, s))
        elif g["pr"] == current_pr() or g["standing"]:
            note = ap[g["id"]].get("note")
            print(f"{g['id']} [{s}]{' (applied)' if g['applied'] else ''} {g['summary']}" + (f" -> {note}" if note else ""))


def c_audit(a):
    """Compare the repository with the snapshot taken at start and explain every difference by an applied gate."""
    b = load(S / "baseline.json") or die("No baseline: run `start` first.")
    odd, n = unexplained(b)
    bad = [f"unapproved change: {f}" for f in odd]
    h = head()
    if h != b["head"] and not allowed("commit"):
        bad.append(f"HEAD moved {b['head'][:8]} -> {h[:8]} without a commit approval")
    print(f"AUDIT: {'FAILED' if bad else 'clean'} - {n} repository file(s) changed since start")
    for x in bad:
        print("  " + x)
    sys.exit(1 if bad else 0)


# ---------------------------------------------------------------- registry
def reg_items():
    return {x["id"]: x for x in (load(S / "registry.json", {}) or {}).get("functionalities", [])}


def c_affected(a):
    items = reg_items()
    files = [f.replace("\\", "/") for f in a.files]
    direct = [i for i, x in items.items() if any(matches(f, x.get("files", [])) for f in files)]
    seen, queue = {i: "changed" for i in direct}, list(direct)
    while queue:
        c = queue.pop(0)
        for i, x in items.items():
            if c in x.get("depends_on", []) and i not in seen:
                seen[i] = f"depends on {c}"
                queue.append(i)
    for i, why in seen.items():
        print(f"{i}\t{why}\ttests: {', '.join(items[i].get('tests', [])) or 'NONE'}")
    unknown = [f for f in files if not any(matches(f, x.get("files", [])) for x in items.values())]
    if unknown:
        print("Not in the registry: " + ", ".join(unknown))


def present(x):
    """Is this functionality part of the code that is checked out now?"""
    fs = x.get("files") or []
    return not fs or any((ROOT / f).exists() or ("*" in f and next(ROOT.glob(f), None)) for f in fs)


def pairs():
    """[(functionality, dependency, state)]. States: missing, absent, waiting, due, done."""
    items, out = reg_items(), []
    for i, x in items.items():
        if not present(x):
            continue
        for d in x.get("depends_on", []):
            y = items.get(d)
            it = (x.get("integration") or {}).get(d, {})
            if not y:
                s = "missing"
            elif not present(y):
                s = "absent"
            elif not x.get("unit_status") == y.get("unit_status") == "passed":
                s = "waiting"
            else:
                s = "done" if it.get("status") == "passed" and it.get("commits") == [x.get("last_tested_commit"), y.get("last_tested_commit")] else "due"
            out.append((i, d, s))
    return out


def c_integration_due(a):
    items, ps = reg_items(), pairs()
    for i, d, s in ps:
        x, y = items[i], items.get(d, {})
        if s == "missing":
            print(f"{i} -> {d}: dependency not built or not registered; a mock needs an approved `mock` gate")
        elif s == "absent":
            print(f"{i} -> {d}: {d} is not in this branch (its pull request may not be merged yet); ask whether to wait, or use an approved mock")
        elif s == "due":
            print(f"{i} <-> {d}: integration test due" + (" (replace the mock)" if d in x.get("mocks", []) else ""))
        elif s == "waiting":
            print(f"{i} <-> {d}: held back, because the unit tests of {i if x.get('unit_status') != 'passed' else d} have not passed (in automatic mode, test the pair anyway)")
    print(f"{sum(s == 'due' for _, _, s in ps)} integration pair(s) due")


def c_loop(a):
    """One functionality at a time, dependencies first: unit tests, then integration with the earlier ones."""
    items = {i: x for i, x in reg_items().items() if present(x)}
    if not items:
        print("No functionality of this branch is registered yet: pr-analysis adds them.")
        return
    order, todo = [], list(items)
    while todo:
        n = next((i for i in todo if not set(items[i].get("depends_on", [])) & set(todo) - {i}), todo[0])   # a cycle: take the first
        order.append(n)
        todo.remove(n)
    ps, nxt = pairs(), None
    for k, i in enumerate(order, 1):
        x, mine = items[i], [(d, s) for a_, d, s in ps if a_ == i]
        unit = x.get("unit_status", "not_run")
        due = [d for d, s in mine if s == "due"]
        step = f"unit tests ({unit})" if unit != "passed" else f"integration with {', '.join(due)}" if due else None
        print(f"{k}. {i}: unit {unit}" + "".join(f", with {d} {s}" for d, s in mine) + ("" if mine or k == 1 else ", linked to no earlier functionality (check that this is right)"))
        nxt = nxt or (f"NEXT: {i}: {step}" if step else None)
    print(nxt or "DONE: every functionality is unit tested and integrated with the ones it uses. Run the regression suite now.")


# ---------------------------------------------------------------- hooks
TESTING_SKILLS = ("test-orchestrator", "project-discovery", "test-environment", "pr-analysis", "test-design", "unit-testing",
                  "integration-testing", "database-testing", "api-testing", "ui-e2e-testing", "regression-testing",
                  "security-testing", "performance-testing", "non-functional-testing", "test-reporting")


def marker(session):
    key = hashlib.sha256(f"{ROOT}|{session}".encode()).hexdigest()[:24]
    return Path(tempfile.gettempdir()) / "testflow" / key


def arm(session):
    m = marker(session)
    m.parent.mkdir(parents=True, exist_ok=True)
    m.touch()


def heartbeat():
    """Proof that the guard hook is alive in an unattended run."""
    return Path(tempfile.gettempdir()) / "testflow" / ("auto-" + re.sub(r"\W", "", os.environ.get("TESTFLOW_AUTO", "")))


def armed(session):
    return bool(os.environ.get("TESTFLOW_AUTO")) or os.environ.get("TESTFLOW_ENFORCE") == "1" or marker(session).exists()


def hook_prompt():
    d = json.load(sys.stdin)
    p, sess = d.get("prompt", ""), d.get("session_id", "")
    m = re.match(r"\s*/([\w-]+)", p)
    if m and m[1] in TESTING_SKILLS:
        arm(sess)
    dec, problems = parse_decisions(p)
    lines = record(dec, "user", "prompt") if dec else []
    lines += [f"Not recorded because it is not a plain approval; ask the user what they want: {x}" for x in problems]
    if lines:
        print("testflow decisions:\n" + "\n".join(lines))


def deny(msg):
    die("testflow guard: " + msg, 2)


PROD_DEFAULT = [r"https?://[^\s\"']*\b(prod|production|live)\b", r"\b(prod|production)[\w-]*\.[\w.-]+\.\w+",
                r"--(?:env|environment|stage|context|profile)[= ](?:prod|production|live)\b",
                r"\b(?!NODE_)(?:\w*ENV|\w*ENVIRONMENT|STAGE)=(?:prod|production|live)\b"]


def check_prod(text):
    for pat in PROD_DEFAULT + CFG.get("production_patterns", []):
        m = re.search(pat, text, re.I)
        if m:
            deny(f"'{redact(m[0])}' looks like production. Tests never run against production, and no approval can lift this. "
                 "Use a test environment, or ask the user if the match is wrong.")


GATED = [  # (pattern, action, what)
    (r"\bgit\s+(?:-[cC]\s+\S+\s+|-\S+\s+)*commit\b", "commit", "Committing"),
    (r"\bgit\s+(?:-[cC]\s+\S+\s+|-\S+\s+)*push\b", "push", "Pushing"),
    (r"\bgh\s+(?:pr|issue)\s+(?:comment|review|edit|close|reopen|create|ready)\b|\bgh\s+api\b.*(?:-X|--method|-f|-F|--field|--input)\b", "pr-comment", "Writing to the Git host"),
    (r"\b(?:npm|pnpm|yarn|bun)\s+(?:i|install|ci|add|remove|uninstall|update)\b|\bnpx\s+playwright\s+install\b|\b(?:pip3?|uv|poetry|pipx|conda)\s+(?:pip\s+)?(?:install|add|remove|uninstall|sync)\b|\b(?:brew|apt|apt-get|choco|winget|scoop|cargo|gem|go|composer|dotnet)\s+(?:install|add|get|require|tool\s+install)\b|\bdocker\s+pull\b|\bclaude\s+(?:mcp|plugin)\s+(?:add|install)\b", "install", "Installing"),
    (r"\bterraform\s+(?:apply|destroy|import)\b|\bkubectl\s+(?:apply|delete|create|replace|patch|scale|rollout|exec|edit)\b|\bhelm\s+(?:install|upgrade|uninstall|rollback)\b|\b(?:npm|yarn|pnpm|cargo|poetry)\s+publish\b|\bdocker\s+push\b", "external", "Deploying or publishing"),
    (r"\b(?:k6\s+run|jmeter|locust|artillery|gatling)\b|^(?:vegeta|wrk|hey)\s", "load-test", "Load testing"),
    (r"\b(?:semgrep|gitleaks|trivy|zap(?:-\w+)*(?:\.py|\.sh)?|nuclei|sqlmap|nikto|nmap|snyk|bandit)\b", "security-scan", "Security scanning"),
    (r"\b(?:psql|mysql|mongosh?|sqlcmd|redis-cli|alembic|flyway|liquibase)\b|\bprisma\s+(?:migrate|db)\b|\b(?:migrate|db:migrate|db:rollback)\b|\bef\s+database\b", "db", "Touching a database"),
]
WRITERS = {"rm", "rmdir", "mv", "cp", "tee", "touch", "mkdir", "truncate", "patch", "ln", "chmod", "del", "remove-item",
           "move-item", "copy-item", "set-content", "add-content", "out-file", "new-item"}
READERS = {"cat", "head", "tail", "less", "more", "grep", "rg", "awk", "bat", "nl", "get-content", "select-string", "type"}


def shell_parts(cmd):
    """Split into simple commands: [(words, redirect targets)]."""
    try:
        if os.name == "nt":                 # C:\\x\\y -> C:/x/y, but keep \\" as an escaped quote
            cmd = re.sub(r"\\(?![\"'])", "/", cmd)
        lx = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lx.whitespace_split = True
        lx.commenters = ""
        toks = list(lx)
    except ValueError:
        toks = cmd.split()
    parts, words, redir, want = [], [], [], False
    for t in toks:
        if t and set(t) <= set("();|&"):
            parts.append((words, redir)); words, redir, want = [], [], False
        elif t in (">", ">>", ">|", "&>", "&>>"):
            want = True
            if words and words[-1].isdigit():
                words.pop()
        elif t in ("<", "<<", "<<<", ">&", "<&"):
            want = False
        elif want:
            redir.append(t); want = False
        else:
            words.append(t)
    parts.append((words, redir))
    return [p for p in parts if p[0] or p[1]]


def check_write(p):
    if p in ("/dev/null", "/dev/stdout", "/dev/stderr", "$null", "NUL"):
        return
    r = rel(p)
    if r is None:
        tmp = Path(tempfile.gettempdir()).resolve()
        full = Path(os.path.realpath(os.path.expanduser(native(p))))
        if (tmp in full.parents or full == tmp) and "testflow" not in full.parts:
            return
        deny(f"{p} is outside the project and the testing folder.")
    if in_state(r):
        if not allowed("folder"):
            deny(f"'{SDIR}/' is not approved yet. Run `testflow.py init` and ask the user.")
        sub = r[len(SDIR) + 1:].split("/")[0]
        if sub in PROTECTED:
            deny(f"{r} is written only by testflow.py, so approvals and evidence stay trustworthy.")
        return
    deny(f"'{r}' may only change through an approved diff. Put the new version in {SDIR}/drafts/<name>/{r}, run "
         f"`testflow.py propose`, show the user the diff, then `testflow.py apply <gate>` once approved.")


SENSITIVE = re.compile(r"(^|/)(\.env(\.(?!example$|sample$|template$|dist$)[^/]*)?|\.npmrc|\.pypirc|\.netrc|id_(rsa|ed25519|ecdsa)|[^/]*\.(pem|key|p12|pfx|jks|keystore))$", re.I)


def check_read(p, what="Reading"):
    r = rel(p)
    if r and SENSITIVE.search(r):
        deny(f"'{r}' can hold secrets, so it is never opened. Ask the user for the variable names you need, not the values.")
    if r is None or in_state(r) or r.lower().endswith(".md") or r.startswith(".claude/") or r.split("/")[-1] == ".gitignore":
        return
    if not allowed("read", "" if r == "." else r):
        deny(f"{what} '{r}' needs an approved `read` gate covering it. Tell the user what you want to read and why, "
             f"then `testflow.py gate --action read --path <path> --summary <why>`.")


def check_shell(cmd):
    check_prod(cmd)
    if re.search(r"testflow(?:\.py)?[\"']?\s+(?:hook-|ci-|decide)", cmd) or re.search(r"TESTFLOW_(?:ENFORCE|AUTO)|autotest\.py", cmd):
        deny("hook and CI commands are not for Claude; only the user can decide a gate.")
    if re.search(r"\bgh\s+pr\s+merge\b|\bgit\s+push\b.*(?:\s-f\b|--force)", cmd):
        deny("merging and force-pushing are never done by the testing phase. The user decides.")
    if re.search(r"\bgh\s+pr\s+(?:checkout|revert)\b", cmd):
        deny("use `python .claude/hooks/prtool.py checkout <number>`, and `prtool.py finish` for the result; they check what this command does not.")
    if re.search(r"\bgit\b.*--no-verify\b", cmd):
        deny("--no-verify bypasses the project's own checks.")
    if re.search(r"\bgit\s+(?:-[cC]\s+\S+\s+|-\S+\s+)*(?:apply|am|checkout|switch|restore|reset|stash|clean|rebase|merge(?!-base)|cherry-pick|revert|rm|mv|config(?!\s+(?:--get|--list|-l)\b|\s+[\w.]+\s*(?:$|[;&|)])))\b", cmd):
        deny("this git command changes the working tree or history. Use an approved diff, or ask the user to run it.")
    if re.search(r"\bgit\s+(?:-[cC]\s+\S+\s+|-\S+\s+)*(?:diff|show|blame|grep)\b|\bgit\s+log\b.*\s-p\b|\bgh\s+pr\s+diff\b", cmd) \
            and not re.search(r"--(?:stat|name-only|name-status|shortstat)\b", cmd):
        if not any("read" in g["actions"] and gate_status(g) == "approved" for g in gates()) \
                and not CFG.get("standing_approvals", {}).get("read"):
            deny("reading code changes needs an approved `read` gate. File names only (`--name-only`) are fine.")
    if re.search(r"\b(?:docker|podman)\b.*\bprune\b", cmd):
        deny("prune deletes other people's containers, images and data. Stop only what the testing phase started.")
    parts = shell_parts(cmd)
    check_commit(parts)
    check_push(parts)
    for words, redir in parts:
        for t in redir:
            check_write(t)
        check_words(words)


def check_push(parts):
    """Tests go to the branch of the pull request, never straight to the main line."""
    main = {"main", "master", "HEAD:main", "HEAD:master"} | {re.sub(r"^(origin/|refs/heads/)", "", (load(S / "state.json", {}) or {}).get("base") or "main")}
    for words, _ in parts:
        if words[:1] != ["git"] or "push" not in words:
            continue
        refs = [w for w in words[words.index("push") + 1:] if not w.startswith("-")][1:]
        if any(w in ("--all", "--mirror", "--delete", "-d", "--tags") for w in words) or any(x.startswith((":", "+")) for x in refs):
            deny("push only the branch of the pull request.")
        dst = [re.sub(r"^refs/heads/", "", x.split(":")[-1]) for x in refs]
        dst = [git("branch", "--show-current") if x == "HEAD" else x for x in dst] or [git("branch", "--show-current")]
        if set(dst) & main:
            deny(f"'{dst[0]}' is the main branch. Tests are pushed to the branch of the pull request only.")


JIRA_READ = re.compile(r"^(get|search|lookup|list|fetch|find|discover|executeread|atlassianuserinfo)", re.I)


def check_jira(tool, i):
    """Only the stories named in the approval and the bugs created from them may change. Nothing is ever deleted."""
    verb = tool.split("__")[-1]
    if JIRA_READ.match(verb):
        return
    if re.search(r"destructive|delete|remove|archive", verb, re.I):
        deny("the testing phase never deletes anything in Jira.")
    ap, lists = approvals(), []
    for g in gates():
        if "jira" in g["actions"] and gate_status(g, ap) == "approved" and (g["standing"] or g["pr"] == current_pr()):
            lists.append(g.get("jira"))
    if not lists:
        deny(f"{tool} changes Jira and needs an approved `jira` gate for this pull request.")
    if None in lists:
        return                              # a gate for one exact text, without a list of issues
    keys = {k for l in lists for k in l}
    projects = {k.rsplit("-", 1)[0] for k in keys}
    keys |= {k for k in ((load(S / "jira.json", {}) or {}).get("bugs") or {}).values() if str(k).rsplit("-", 1)[0] in projects}

    def walk(x, name=""):
        if isinstance(x, str) and x.lstrip()[:1] == "{":
            try:
                x = json.loads(x)
            except ValueError:
                pass
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k if not (name.lower() in ("parent", "inwardissue", "outwardissue", "issue") and k.lower() in ("key", "id")) else name)
        elif isinstance(x, list):
            for v in x:
                walk(v, name)
        elif re.fullmatch(r"(issue(id|key|idorkey)?|parent(key)?|inwardissue(key)?|outwardissue(key)?)", name, re.I) and x and str(x).upper() not in keys:
            deny(f"Jira issue '{x}' is not in the approval ({', '.join(sorted(keys))}). Use the issue key; for a new bug, write its key into {SDIR}/jira.json first.")
        elif re.fullmatch(r"project(id|key|idorkey)?", name, re.I) and x and str(x).upper() not in projects:
            deny(f"Jira project '{x}' is not in the approval ({', '.join(sorted(projects))}).")
    walk(i)


def check_commit(parts):
    """A commit gate covers named files. Everything staged or added must be among them."""
    files, commits = [], False
    for words, _ in parts:
        if words[:1] != ["git"]:
            continue
        rest = words[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[2:] if rest[0] in ("-C", "-c") else rest[1:]
        if rest[:1] == ["add"]:
            commits = True
            if any(w in ("-A", "--all", "-u", "--update", ".", "*") for w in rest[1:]):
                deny("name each file in `git add`, so only approved files are committed.")
            files += [w for w in rest[1:] if not w.startswith("-")]
        elif rest[:1] == ["commit"]:
            commits = True
            if any(w in ("--all", "--include", "--amend") or re.match(r"^-[a-z]*[ai]", w) for w in rest[1:]):
                deny("`git commit` with -a, -i or --amend can include or change more than what was approved. Add the approved files by name.")
            files += git("diff", "--cached", "--name-only").splitlines() + (rest[rest.index("--") + 1:] if "--" in rest else [])
    for f in files if commits else []:
        r = rel(f)
        if not r or not allowed("commit", r):
            deny(f"'{f}' is not covered by an approved `commit` gate. List every file with --path; if it is staged already, ask the user to unstage it.")


OWN = {"testenv.py": {"doctor", "target", "scan-data", "list"}, "discover.py": {"names", "manifests", "requirements", "fingerprint", "check", "documents", "guides"},
       "prtool.py": {"doctor", "list", "show", "checkout", "pending", "finish"}}
DOCKER_READ = {"ps", "info", "version", "images", "logs", "inspect", "port", "stats", "top", "context", "--version", "-v", "help", "--help"}


LOOKERS = {"git", "sed", "echo", "ls", "find", "wc", "diff", "ruff", "mypy", "sort", "cut", "which", "where", "printf", "test", "stat"}


def check_words(words):
    while words and (re.match(r"^\w+=", words[0]) or words[0] in ("env", "sudo", "time", "nohup", "command", "exec")):
        if words[0] == "sudo":
            deny("sudo changes the computer itself. Ask the user to run it.")
        words = words[1:]
    if not words:
        return
    for i, w in enumerate(words[:3]):
        tool = os.path.basename(w.replace("\\", "/"))
        if tool == "testflow.py":
            if "run" in words[i + 1:i + 2] and "--" in words:
                return check_words(words[words.index("--") + 1:])
            return                          # gate summaries may mention any command
        if tool in OWN and words[i + 1:i + 2] and words[i + 1] in OWN[tool]:
            return                          # these only look, and check read gates themselves
    name = re.sub(r"\.exe$", "", os.path.basename(words[0].replace("\\", "/")).lower())
    args = [w for w in words[1:] if not w.startswith("-")]
    line = " ".join(words)
    looks = name in READERS or name in LOOKERS or re.search(r"\bpip3?\s+(?:index|show|list|search)\b", line)
    for pat, action, what in GATED:
        if looks and action in ("db", "load-test", "security-scan"):
            continue                        # the word appears, but nothing is run against a target
        if re.search(pat, line) and not allowed(action):
            if action in ("load-test", "security-scan"):
                what += " (target and limits must be in the gate)"
            deny(f"{what} needs an approved `{action}` gate for this PR.")
    if name in ("docker", "podman", "docker-compose"):
        sub = words[1:]
        if sub[:1] == ["compose"] or name == "docker-compose":
            sub = [w for w in (sub[1:] if name != "docker-compose" else sub)]
            while sub and sub[0].startswith("-"):
                sub = sub[2:] if sub[0] in ("-p", "-f", "--project-name", "--file", "--profile", "--env-file") else sub[1:]
            look = sub[:1] in (["ps"], ["logs"], ["config"], ["version"], ["ls"], ["images"], ["port"], ["top"])
        else:
            look = not sub or sub[0] in DOCKER_READ or sub[1:2] in (["ls"], ["inspect"])
        if not look and not (allowed("db") or allowed("install")):
            deny("Starting, changing or removing containers needs an approved `db` or `install` gate with an environment plan.")
    if name in ("npx", "bunx", "uvx") and args:
        pkg = args[0].split("@")[0] or args[0]
        here = any((d / "node_modules" / ".bin" / pkg).exists() for d in [ROOT, *[x for x in ROOT.iterdir() if x.is_dir()]])
        if not here and not allowed("install"):
            deny(f"`{name} {args[0]}` would download it, because it is not installed in the project. That needs an approved `install` gate.")
    if name in WRITERS or (name in ("sed", "perl") and any(re.match(r"-\w*i", w) for w in words[1:])):
        if name in ("sed", "perl"):         # drop the expressions, keep the files
            scripts = [i + 1 for i, w in enumerate(words) if w in ("-e", "-f", "--expression", "--file")]
            args = [w for i, w in enumerate(words) if i and i not in scripts and not w.startswith("-")]
            args = args if scripts else args[1:]
            args = ["-"] + args
        targets = args[-1:] if name in ("cp", "copy-item", "ln") else args[1:] if name in ("sed", "perl", "chmod") else args
        for t in targets:
            check_write(t)
    if name in READERS or name in ("sed", "perl", "cp", "copy-item", "source", "."):
        if name in ("grep", "rg", "select-string", "awk") and not re.search(r"\s(?:-e|-f|--regexp|--file)\b", line):
            args = args[1:]                 # the first one is the search pattern, not a file
        for t in (args[:-1] if name in ("cp", "copy-item") else args):
            if (ROOT / t).exists():
                check_read(t)
        if name in ("rg", "grep") and not any((ROOT / t).exists() for t in args) and (name == "rg" or re.search(r"\s-\w*r", line)):
            check_read(".", "Searching")


def hook_guard():
    d = json.load(sys.stdin)
    tool, i, sess = d.get("tool_name", ""), d.get("tool_input") or {}, d.get("session_id", "")
    if os.environ.get("TESTFLOW_AUTO"):
        heartbeat().parent.mkdir(parents=True, exist_ok=True)
        heartbeat().touch()
    if tool == "Skill" and str(i.get("skill", "")).split(":")[-1] in TESTING_SKILLS:
        arm(sess)
    if not armed(sess):
        return                              # other phases in the same repository are not affected
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        check_write(i.get("file_path") or i.get("notebook_path") or "")
    elif tool == "Read":
        check_read(i.get("file_path", ""))
    elif tool in ("Grep", "Glob"):
        if tool == "Glob" and str(i.get("pattern", "")).lower().endswith(".md"):
            return
        check_read(i.get("path") or ".", "Searching")
    elif tool in ("Bash", "PowerShell", "Monitor"):
        check_shell(i.get("command", ""))
    elif tool.startswith("mcp__"):
        check_prod(json.dumps(i))
        name = tool.lower()
        verb = name.split("__")[-1]
        if re.search(r"playwright|chrome|browser", name):
            return
        if re.search(r"jira|atlassian", name):
            return check_jira(tool, i)
        if re.search(r"(^|_|-)(create|add|edit|update|delete|transition|merge|push|comment|write|execute|run|remove|assign|link|set)", verb) \
                or re.search(r"(create|add|edit|update|delete|transition)[A-Z]", tool.split("__")[-1]):
            if "merge" in verb:
                deny("merging is the user's decision.")
            act = "pr-comment" if re.search(r"github|gitlab|bitbucket", name) \
                else "db" if re.search(r"sql|postgres|mongo|database|db", name) else "external"
            if not allowed(act):
                deny(f"{tool} writes to an outside system and needs an approved `{act}` gate for this PR.")


# ---------------------------------------------------------------- CI (trusted workflow steps, run from the base branch)
def c_ci_sync(a):
    """Rebuild approvals only from PR comments by people with write access. Anything in the restored state is discarded."""
    if a.from_file:
        comments = load(a.from_file)
    else:
        raw = subprocess.run(["gh", "api", "--paginate", f"repos/{a.repo}/issues/{a.pr}/comments", "--jq", ".[] | {user: .user.login, type: .user.type, body: .body}"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        comments = [json.loads(l) for l in raw.splitlines() if l.strip()]
    perms, base = {}, {}
    for c in comments:
        dec, _ = parse_decisions("\n".join(l for l in (c.get("body") or "").splitlines() if l.lstrip().lower().startswith("/testing")))
        if not dec or c.get("type") == "Bot":
            continue
        u = c["user"]
        if u not in perms:
            perms[u] = c.get("permission") or subprocess.run(["gh", "api", f"repos/{a.repo}/collaborators/{u}/permission", "--jq", ".permission"],
                                                             capture_output=True, text=True).stdout.strip()
        if perms[u] not in ("admin", "maintain", "write") or (a.approvers and u not in a.approvers.split(",")):
            print(f"Ignored a decision from {u}: not an authorized reviewer.")
            continue
        for m in record(dec, u, "pr-comment", need_code=True, base=base):
            print(m)
    for g in gates():
        if g["id"] not in base:
            apply_policy(g, base)
    save(S / "approvals.json", base)
    for g in gates():                       # a fresh checkout has none of the earlier applies
        if g.get("applied"):
            g["applied"] = None
            save(gate_path(g["id"]), g)


def c_ci_comment(a):
    """PR comment: open gates and, when present, the report. Written to a file for a separate posting job."""
    st = load(S / "state.json", {}) or {}
    out = ["<!-- testflow -->", f"## Testing: {st.get('pr', '')}", f"Step **{st.get('step', '?')}**, commit `{(st.get('head') or '')[:8]}`", ""]
    op = [g for g in gates() if gate_status(g) == "open" and g["id"] not in replaced_ids() and g["pr"] in (st.get("pr"), None)]
    if op:
        out.append("**Waiting for an authorized reviewer.** Nothing continues without a reply.\n")
    for g in op:
        out += [f"### {g['id']}: {g['summary']}", f"Action: {', '.join(g['actions'])}" + (f". Scope: `{'`, `'.join(g['paths'])}`" if g["paths"] else "")]
        out += [f"> ⚠️ {w}" for w in g["warnings"]]
        if g["artifact"]:
            body = (ROOT / g["artifact"]).read_text(encoding="utf-8", errors="replace")
            cut = body[:12000].replace("```", "'''")
            out += [f"<details><summary>{g['artifact']}</summary>\n", "```diff" if g["artifact"].endswith(".diff") else "```", cut, "```",
                    "**Truncated: read the full file in the run's artifact before approving.**" if len(body) > 12000 else "", "</details>"]
        for f in g.get("attach") or {}:
            out += [f"<details><summary>{f}</summary>\n", "```", (ROOT / f).read_text(encoding="utf-8", errors="replace")[:12000].replace("```", "'''"), "```", "</details>"]
        out += ["- " + x for x in promises(g)] if {"plan", "edit"} <= set(g["actions"]) and not g["files"] else []
        out.append(f"\nReply: `/testing answer {g['id']} <text>`\n" if "question" in g["actions"] else
                   f"\nReply: `/testing approve {g['id']} {digest(g)}` or `/testing reject {g['id']} <reason>`\n")
    for g in gates():
        if gate_status(g) == "void" and g["id"] not in replaced_ids():
            out.append(f"⚠️ {g['id']} no longer counts, because what it covers has changed since.")
    rep = S / "reports" / f"{re.sub(r'[^A-Za-z0-9]+', '-', st.get('pr') or 'none')}.md"
    if rep.is_file():
        out += ["### Report", rep.read_text(encoding="utf-8")[:20000]]
    text = redact("\n".join(out))
    Path(a.out).write_text(text[:64000], encoding="utf-8")


def subject(text):
    """Commit subject in the form that the implementation phase checks: `KEY test(area): summary`."""
    m = re.search(r"(?:^|/)([A-Z][A-Z0-9_]*-\d+)-", git("branch", "--show-current"))
    return (f"{m[1]} " if m else "") + "test(testing): add " + " ".join(text.split())


def c_ci_apply(a):
    """List files of approved, applied-in-CI edit gates that also have an approved commit gate. Used by the commit job."""
    pr, n = current_pr(), 0
    if not allowed("commit") or not allowed("push"):
        print("No approved commit and push gates.")
        return
    paths = []
    for g in gates():
        if "edit" in g["actions"] and g["files"] and g["pr"] == pr and gate_status(g) == "approved":
            if f"Testing-Gate: {g['id']} {digest(g)}" in git("log", "-50", "--format=%B"):
                continue
            if any(f["path"].startswith((".github/", ".claude/")) for f in g["files"]):
                print(f"{g['id']} touches CI or guard files; commit it by hand.")
                continue
            c_apply(argparse.Namespace(gate=g["id"]))
            for f in g["files"]:
                subprocess.run(["git", "-C", str(ROOT), "add", "--", f["path"]], check=True)
            subprocess.run(["git", "-C", str(ROOT), "commit", "-m", f"{subject(g['summary'])}\n\nTesting-Gate: {g['id']} {digest(g)}"], check=True)
            n += 1
    print(f"{n} commit(s) made")


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("hook-guard", "hook-prompt"):
        try:
            hook_guard() if sys.argv[1] == "hook-guard" else hook_prompt()
        except SystemExit:
            raise
        except Exception as e:              # fail closed: a broken guard must not mean no guard
            die(f"testflow guard error, blocked to be safe: {type(e).__name__}: {e}", 2)
        return
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args, help=""):
        q = sp.add_parser(name, help=help)
        for x, kw in args:
            q.add_argument(x, **kw)
        q.set_defaults(fn=fn)
    A = lambda x, **kw: (x, kw)
    add("init", c_init, help="open the gate for the state folder")
    add("start", c_start, A("--pr", required=True), A("--base", default=""), A("--mode", choices=["interactive", "ci", "auto"], default="interactive"), A("--accept-changes", action="store_true"), help="start or resume a run")
    add("status", c_status, A("--all", action="store_true"), help="where the run is, open gates, answers")
    add("step", c_step, A("name"), A("status", choices=["active", "waiting", "done", "skipped", "closed"]), A("--note"), help="record progress")
    add("suites", c_suites, A("names", nargs="+"), help="choose the suites this run must have")
    add("gate", c_gate, A("--action", action="append", required=True), A("--summary", required=True), A("--path", action="append"), A("--artifact"), A("--standing", action="store_true"), A("--replaces"), help="ask for a decision")
    add("pr-gate", c_pr_gate, A("--artifact", required=True), A("--tests", action="append", required=True), A("--env"), A("--jira", action="append"), A("--also", action="append"), A("--summary"), A("--replaces"), help="one approval for everything this pull request needs")
    add("propose", c_propose, A("draft"), A("--summary", required=True), A("--delete", action="append"), A("--replaces"), help="turn drafts into a diff and open an edit gate")
    add("apply", c_apply, A("gate"), help="apply exactly the approved diff")
    add("run", c_run, A("--suite", required=True, choices=SUITES), A("--timeout", type=int, default=1800), A("--add", action="store_true"), A("command", nargs=argparse.REMAINDER), help="run tests and keep evidence")
    add("result", c_result, A("suite", choices=SUITES), A("status", choices=STATUSES), A("--reason"), A("--gate"), help="record a suite that did not run")
    add("decide", c_decide, A("reply"), help="record the user's literal reply when hooks are not installed")
    add("verdict", c_verdict, help="pass, fail or blocked, computed from evidence")
    add("audit", c_audit, help="prove nothing changed without approval")
    add("affected", c_affected, A("files", nargs="+"), help="functionalities touched by files, with dependents")
    add("integration-due", c_integration_due, help="pairs ready for integration testing")
    add("loop", c_loop, help="which functionality is next: unit tests, then integration")
    add("ci-sync", c_ci_sync, A("--repo"), A("--pr"), A("--approvers", default=""), A("--from-file"))
    add("ci-comment", c_ci_comment, A("--out", required=True))
    add("ci-apply", c_ci_apply)
    a = p.parse_args()
    try:
        a.fn(a)
        sys.stdout.flush()
    except BrokenPipeError:                 # output cut short, for example by `head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)


if __name__ == "__main__":
    main()
