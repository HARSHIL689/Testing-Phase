#!/usr/bin/env python3
"""Put the testing phase into a project. Standard library only, Python 3.8+. Nothing existing is overwritten or lost.

  setup_project.py <project folder> [--yes] [--skills <folder with the 15 skills>]

Run again to update. Questions are asked only in a terminal; --yes answers them with yes.
"""
import argparse, datetime, json, os, shutil, subprocess, sys
from pathlib import Path

for _s in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent.parent           # the test-orchestrator skill
SKILLS = ("test-orchestrator", "project-discovery", "test-environment", "pr-analysis", "test-design", "unit-testing", "database-testing", "api-testing", "integration-testing",
          "ui-e2e-testing", "regression-testing", "security-testing", "performance-testing", "non-functional-testing", "test-reporting")
START, END = "<!-- testing-phase:start -->", "<!-- testing-phase:end -->"


def text(p):
    return p.read_text(encoding="utf-8-sig") if p.is_file() else ""


def put(p, new, note=""):
    old = text(p)
    if old == new:
        return print(f"  unchanged  {p.name}")
    if old and p.suffix in (".json", ".md", ""):
        p.with_name(p.name + ".before-testing").write_text(old, encoding="utf-8") if not p.with_name(p.name + ".before-testing").exists() else None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(new, encoding="utf-8", newline="\n") if sys.version_info >= (3, 10) else p.write_bytes(new.encode("utf-8"))
    print(f"  {'updated' if old else 'added'}  {p.name}{note}")


def ask(q, yes):
    if yes:
        return True
    if not sys.stdin.isatty():
        return False
    return input(f"{q} [y/n] ").strip().lower() in ("y", "yes")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("project")
    a.add_argument("--yes", action="store_true")
    a.add_argument("--skills")
    a = a.parse_args()
    P = Path(a.project).resolve()
    if not P.is_dir():
        sys.exit(f"Folder not found: {P}")
    if not (P / ".git").exists():
        sys.exit(f"{P} is not a Git project (no .git folder inside). Give the main folder of the project.")
    C, A = P / ".claude", HERE / "assets"
    try:                                    # check first, so that a broken file stops everything before any change
        cur = json.loads(text(C / "settings.json") or "{}")
        guard = json.loads(text(C / "testing-guard.json") or "null")
    except ValueError as e:
        sys.exit(f"A settings file in {C} is not valid JSON, so nothing was changed. Repair it first: {e}")
    print(f"Project: {P}")

    if a.skills:
        src = Path(a.skills).resolve()
        missing = [s for s in SKILLS if not (src / s / "SKILL.md").is_file()]
        if missing:
            sys.exit(f"Skills not found in {src}: {', '.join(missing)}")
        for s in SKILLS if src != (C / "skills").resolve() else ():
            if (C / "skills" / s).exists():
                shutil.rmtree(C / "skills" / s)
            shutil.copytree(src / s, C / "skills" / s, ignore=shutil.ignore_patterns("evals", "__pycache__"))
        print(f"  added  {len(SKILLS)} skills")

    for f in ("testflow.py", "prtool.py", "autotest.py"):
        put(C / "hooks" / f, text(HERE / "scripts" / f))
    for f in sorted((A / "agents").glob("*.md")):
        put(C / "agents" / f.name, text(f))

    py = "python" if shutil.which("python") else "python3" if shutil.which("python3") else "py"
    new = json.loads(text(A / "settings-hooks.json").replace('"command": "python"', f'"command": "{py}"'))
    hooks = cur.setdefault("hooks", {})
    for event, entries in new["hooks"].items():
        keep = [e for e in hooks.get(event, []) if "testflow.py" not in json.dumps(e)]
        hooks[event] = keep + entries
    put(C / "settings.json", json.dumps(cur, indent=2, ensure_ascii=False) + "\n")

    if guard is None:
        guard = json.loads(text(A / "testing-guard.json"))
        folder = ask("May the testing phase use a folder 'testing' in this project for its notes and reports?", a.yes)
        read = ask("May it read the code of this project? (Files with passwords, such as .env, stay closed.)", a.yes)
        guard["standing_approvals"] = {"folder": folder, "read": ["**"] if read else []}
        put(C / "testing-guard.json", json.dumps(guard, indent=2) + "\n")
    else:
        print("  unchanged  testing-guard.json (your rules)")

    block = f"{START}\n{text(A / 'CLAUDE-testing.md').strip()}\n{END}"
    old = text(P / "CLAUDE.md")
    if START in old and END in old:
        md = old[:old.index(START)] + block + old[old.index(END) + len(END):]
    else:
        md = (old.rstrip() + "\n\n" if old.strip() else "") + block + "\n"
    put(P / "CLAUDE.md", md, " (your own text is kept)" if old.strip() else "")

    ign = text(P / ".gitignore")
    sdir = guard.get("state_dir", "testing")
    if not any(l.strip().strip("/") == sdir for l in ign.splitlines()):
        put(P / ".gitignore", (ign.rstrip() + "\n" if ign.strip() else "") + f"\n# notes and reports of the testing phase\n/{sdir}/\n*.before-testing\n")

    print("\nCheck of this computer:")
    for name, why in ((py, "runs the rules"), ("git", "needed"), ("gh", "reads and answers pull requests: https://cli.github.com, then `gh auth login`"), ("claude", "Claude Code")):
        print(f"  {'ok      ' if shutil.which(name) else 'MISSING '} {name}  ({why})")
    docs = {f.name.lower() for f in (P / "docs").glob("*.md")} if (P / "docs").is_dir() else set()
    for want in ("requirement", "architecture"):
        print(f"  {'ok      ' if any(want in d for d in docs) else 'not in docs'}  {want}.md" + ("" if any(want in d for d in docs) else "  (Claude will ask you where it is)"))
    tracked = subprocess.run(["git", "-C", str(P), "ls-files", "--", sdir], capture_output=True, text=True).stdout.strip()
    if tracked:
        print(f"  PROBLEM   the folder '{sdir}' already exists in Git. Choose another name: \"state_dir\" in .claude/testing-guard.json")
    print("\nNext:\n  1. Save the setup on the main branch:\n       git add .claude CLAUDE.md .gitignore\n       git commit -m \"chore: add testing phase\"\n       git push\n"
          "  2. Start Claude Code in this folder:  claude\n  3. Type:  /test-orchestrator")


if __name__ == "__main__":
    main()
