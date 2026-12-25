#!/usr/bin/env python3
"""Run the testing phase by itself on `git push`. Standard library only, Python 3.8+.

  autotest.py setup      once per project: check tools, turn on the push hook, make a practice remote if there is none
  autotest.py pre-push   called by .githooks/pre-push; ends with 0 to let the push go on, 1 to stop it

The user's rules are in .claude/testing-guard.json (`auto_approve`). What they do not cover stays open and stops the push.
Skip the tests for one push with: git push --no-verify
"""
import datetime, json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path

for _s in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[2]
os.environ["CLAUDE_PROJECT_DIR"] = str(ROOT)
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import testflow as TF                       # noqa: E402

ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in ("GIT_SSH", "GIT_SSH_COMMAND", "GIT_ASKPASS")}
TOOLS = "Read,Grep,Glob,Write,Edit,Bash,PowerShell,Skill"
MIN_CLAUDE = (2, 1, 295)
OWN = (".claude/", ".githooks/", ".gitignore", ".gitattributes")


def say(t=""):
    print(t, flush=True)


def git(*a, check=False):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    if check and r.returncode:
        sys.exit(f"git {' '.join(a)} failed:\n{r.stderr.strip()}")
    return r.stdout.rstrip() if r.returncode == 0 else ""


def claude():
    exe = shutil.which("claude")
    if not exe:
        for p in (Path.home() / ".local/bin/claude.exe", Path.home() / ".local/bin/claude"):
            if p.is_file():
                exe = str(p)
    return exe


def claude_ok():
    exe = claude()
    if not exe:
        return None, "Claude Code is not installed, or this terminal was open before you installed it."
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, env=ENV, stdin=subprocess.DEVNULL).stdout
    v = tuple(int(x) for x in re.findall(r"\d+", out)[:3])
    if v < MIN_CLAUDE:
        return None, f"Claude Code {out.strip() or '(unknown version)'} is too old. Run: claude update"
    return exe, out.strip()


# ------------------------------------------------------------ setup
def setup():
    if sys.version_info < (3, 8):
        sys.exit("Python 3.8 or later is needed.")
    say(f"Python {sys.version.split()[0]}: ok")
    if not shutil.which("python"):
        sys.exit("The command `python` was not found. The guard needs it. Install Python with 'Add python.exe to PATH'.")
    if not shutil.which("git"):
        sys.exit("Git was not found. Install it from https://git-scm.com and open a new terminal.")
    exe, info = claude_ok()
    if not exe:
        sys.exit(info)
    say(f"Claude Code {info}: ok")
    if not (ROOT / ".git").exists():
        git("init", "-b", "main", check=True)
    for k, v in (("user.name", "Practice User"), ("user.email", "practice@example.com")):
        if not git("config", k):
            git("config", k, v, check=True)
    git("config", "core.hooksPath", ".githooks", check=True)
    say("Tests on every push: on")
    if not git("remote"):
        srv = ROOT.parent / f"{ROOT.name}-server.git"
        if not srv.exists():
            subprocess.run(["git", "init", "--bare", "-b", "main", str(srv)], check=True, capture_output=True, env=ENV)
        git("remote", "add", "origin", str(srv), check=True)
        say(f"Practice server: {srv}")
    if not git("rev-parse", "HEAD"):
        git("add", ".", check=True)
        git("commit", "-m", "Project start", check=True)
        git("push", "--no-verify", "-u", "origin", "HEAD", check=True)
        say("First version committed and pushed.")
    say("\nReady. From now on, `git push` tests your work.")


# ------------------------------------------------------------ pre-push
def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s)


def find_base(remote_sha):
    if remote_sha.strip("0") and git("cat-file", "-t", remote_sha) == "commit":
        return remote_sha
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        if git("rev-parse", "--verify", "-q", ref):
            return git("merge-base", ref, "HEAD")
    return ""


def progress(stop):
    seen, last = set(), ""
    try:                                    # do not show results of the previous run as new
        old = TF.load(TF.S / "state.json", {}) or {}
        last = old.get("step")
        seen = {(s, r["status"], str(r.get("evidence"))) for s, r in (old.get("results") or {}).items()}
    except (ValueError, OSError):
        pass
    while not stop.wait(2):
        try:
            st = TF.load(TF.S / "state.json", {}) or {}
        except (ValueError, OSError):
            continue
        if st.get("step") and st.get("step") != last:
            last = st.get("step")
            say(f"  {time.strftime('%H:%M:%S')}  {last}")
        for s, r in (st.get("results") or {}).items():
            k = (s, r["status"], str(r.get("evidence")))
            if k not in seen and r["status"] != "not_run":
                seen.add(k)
                say(f"  {time.strftime('%H:%M:%S')}    {s}: {r['status']}")


def ask_claude(exe, prompt, env, log):
    cmd = [exe, "-p", prompt, "--allowedTools", TOOLS, "--disallowedTools", "WebFetch,WebSearch", "--permission-prompts", "none",
           "--output-format", "json"]
    limit = (TF.CFG.get("auto") or {}).get("max_budget_usd")
    if limit:
        cmd += ["--max-budget-usd", str(limit)]
    stop = threading.Event()
    t = threading.Thread(target=progress, args=(stop,), daemon=True)
    t.start()
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60 * int((TF.CFG.get("auto") or {}).get("max_minutes", 45)))
        out, err = r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        out, err = "", "Stopped: the time limit in testing-guard.json was reached."
    finally:
        stop.set()
        t.join()
    with log.open("a", encoding="utf-8") as f:
        f.write(TF.redact(f"--- {prompt}\n{out}\n{err}\n"))
    try:
        j = json.loads(out)
        return bool(j.get("is_error")), str(j.get("result", ""))
    except ValueError:
        return True, (err or out).strip()[-800:]


def commit_tests(pr):
    """Commit exactly the files of approved and applied diffs. Claude never commits in automatic mode."""
    files = []
    for g in TF.gates():
        if g.get("pr") == pr and g.get("applied") and TF.gate_status(g) == "approved":
            files += [f["path"] for f in g["files"] or [] if TF.sha(ROOT / f["path"]) == f["after"]]
    changed = [f for f in dict.fromkeys(files) if git("status", "--porcelain", "--", f)]
    if changed:
        git("add", "--", *changed, check=True)
        git("commit", "-m", TF.subject(f"generated tests for {pr}"), "--", *changed, check=True)
    return changed


def pre_push():
    lines = [l.split() for l in sys.stdin.read().splitlines() if l.strip()]
    head = git("rev-parse", "HEAD")
    todo = [l for l in lines if len(l) == 4 and l[1] == head and l[0].startswith("refs/heads/")]
    if not todo:
        say("autotest: only the branch you are on is tested; nothing to do for this push.")
        return 0
    branch, base = todo[0][0][len("refs/heads/"):], find_base(todo[0][3])
    if not base:
        say("autotest: first version on the server, so there is nothing to compare with yet. Not tested.")
        return 0
    changed = [f for f in git("diff", "--name-only", base, "HEAD").splitlines() if not f.startswith(OWN)]
    if not changed:
        return 0
    passed = TF.load(TF.S / "env" / "last-pass.json", {}) or {}
    if passed.get("tree") == TF.tree_state():
        say("autotest: exactly this version has already passed.")
        return 0
    loose = git("status", "--porcelain", "--", ".", f":!{TF.SDIR}")
    if loose:
        say("autotest: commit these files first, so that the tested version is the pushed version:\n" + loose)
        return 1
    exe, info = claude_ok()
    if not exe:
        say("autotest: NOT TESTED. " + info)
        return 1
    pr = f"{slug(branch)}-{base[:7]}"
    run = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    env = dict(ENV, TESTFLOW_AUTO=run, CLAUDE_PROJECT_DIR=str(ROOT))
    os.environ["TESTFLOW_AUTO"] = run
    log = TF.S / "env" / "auto" / f"{run}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    report = TF.S / "reports" / f"{slug(pr)}.md"
    before = report.stat().st_mtime if report.is_file() else 0
    say(f"autotest: testing {len(changed)} changed file(s) in {pr}. This takes several minutes.")
    prompt = f"/test-orchestrator --auto Test {pr} against base commit {base}. Nobody is present."
    failed, answer = False, ""
    for n in range(3):
        failed, answer = ask_claude(exe, prompt if n == 0 else prompt + " Continue from the saved state.", env, log)
        st = TF.load(TF.S / "state.json", {}) or {}
        finished = report.is_file() and report.stat().st_mtime > before and st.get("pr") == pr
        if finished or failed or not TF.heartbeat().exists():
            break
    if not TF.heartbeat().exists():
        say(f"autotest: NOT TESTED. The guard did not run.\n{answer}\nLog: {log}")
        return 1
    TF.heartbeat().unlink()
    st = TF.load(TF.S / "state.json", {}) or {}
    if st.get("pr") != pr:
        say(f"autotest: NOT TESTED. Claude did not start the run.\n{answer}\nLog: {log}")
        return 1
    odd = TF.unexplained(TF.load(TF.S / "baseline.json"))[0]
    verdict, fails, blocks = TF.verdict(st)
    say("\n" + "=" * 60)
    for s in st.get("suites") or []:
        say(f"  {s:<16}{st['results'].get(s, {}).get('status', 'not_run')}")
    say(f"  {'RESULT':<16}{verdict.upper()}")
    say("=" * 60)
    if odd:
        say("WARNING: files changed without an approved diff: " + ", ".join(odd))
    if failed:
        say("Claude stopped early: " + answer[:500])
    d = TF.S / "defects.md"
    if d.is_file():
        for m in re.finditer(r"^#+ *(DEF-\d+[^\n]*)\n+Status: *open", d.read_text(encoding="utf-8"), re.M | re.I):
            say("  " + m[1])
    for b in blocks:
        say("  waiting: " + b)
    new = [] if odd else commit_tests(pr)
    if new:
        say(f"Committed {len(new)} test file(s): " + ", ".join(new))
    if report.is_file():
        say(f"Report: {report.relative_to(ROOT)}")
    if verdict == "pass" and not odd and not failed:
        TF.save(TF.S / "env" / "last-pass.json", {"tree": TF.tree_state(), "commit": git("rev-parse", "HEAD"), "pr": pr})
        say("Pushing." + (" The new tests stay on your computer until the next push." if new else ""))
        return 0
    say("Push stopped. Fix the problem, commit, and push again." if verdict == "fail" else
        "Push stopped. Run `claude`, type `/test-orchestrator status`, answer what is open, and push again.")
    say("To push anyway: git push --no-verify")
    return 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "setup":
        setup()
    elif cmd == "pre-push":
        try:
            sys.exit(pre_push())
        except KeyboardInterrupt:
            sys.exit("autotest: stopped. Nothing was pushed.")
    else:
        sys.exit(__doc__)
