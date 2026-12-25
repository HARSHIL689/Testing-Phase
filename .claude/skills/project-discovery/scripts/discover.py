#!/usr/bin/env python3
"""Detect project type and stack for the testing phase. Standard library only, Python 3.8+.

  documents [--search]  find requirement.md and architecture.md: in docs/ first, elsewhere only with --search
  guides <types>        copy the test guides for these project types to testing/guides/ (without types: list them)
  names                 look at file NAMES only (opens no project file)
  manifests [paths]     read build/dependency files, only where a read gate allows it
  requirements <files>  list requirement-like lines from .md files, with IDs and warning signs
  fingerprint <files>   hashes to store in the profile
  check                 compare the profile's stored hashes with the files now
"""
import argparse, hashlib, importlib.util, json, os, re, shutil, subprocess, sys
from collections import defaultdict
from pathlib import Path, PurePosixPath

for _s in (sys.stdin, sys.stdout, sys.stderr):      # Windows otherwise uses an old code page
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
if not (ROOT / ".claude/hooks/testflow.py").is_file():
    TF = None
else:
    os.environ["CLAUDE_PROJECT_DIR"] = str(ROOT)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("testflow", ROOT / ".claude/hooks/testflow.py")
    TF = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(TF)
SDIR = TF.SDIR if TF else "testing"
IGNORE = {"node_modules", ".git", "dist", "build", "target", "vendor", ".venv", "venv", "__pycache__", ".next", "Pods", ".gradle", "bin", "obj", ".idea", ".claude", ".agents", SDIR}

# file-name pattern -> (kind, value). Names suggest; manifests and the user confirm.
NAMES = [
    (r"package\.json$", "language", "JavaScript/TypeScript"), (r"tsconfig.*\.json$", "language", "TypeScript"),
    (r"(pyproject\.toml|setup\.py|setup\.cfg|requirements[\w-]*\.txt|Pipfile)$", "language", "Python"),
    (r"(pom\.xml|build\.gradle(\.kts)?)$", "language", "Java/Kotlin"), (r"\.(csproj|fsproj|sln)$", "language", ".NET"),
    (r"go\.mod$", "language", "Go"), (r"Cargo\.toml$", "language", "Rust"), (r"composer\.json$", "language", "PHP"),
    (r"Gemfile$", "language", "Ruby"), (r"pubspec\.yaml$", "language", "Dart/Flutter"), (r"Package\.swift$", "language", "Swift"),
    (r"CMakeLists\.txt$", "language", "C/C++"), (r"mix\.exs$", "language", "Elixir"),
    (r"package-lock\.json$", "package manager", "npm"), (r"pnpm-lock\.yaml$", "package manager", "pnpm"), (r"yarn\.lock$", "package manager", "yarn"),
    (r"bun\.lockb?$", "package manager", "bun"), (r"poetry\.lock$", "package manager", "poetry"), (r"uv\.lock$", "package manager", "uv"),
    (r"(^|/)(next|nuxt|vite|angular|svelte|astro)(\.config\.\w+|\.json)$", "project type", "web"), (r"index\.html$", "project type", "web"),
    (r"AndroidManifest\.xml$|\.xcodeproj/|(^|/)Podfile$|pubspec\.yaml$", "project type", "mobile"),
    (r"(openapi|swagger)[\w.-]*\.(ya?ml|json)$|\.proto$|\.graphqls?$", "project type", "API"),
    (r"(tauri\.conf\.json|electron-builder\.\w+|electron\.vite\.config\.\w+|\.xaml)$", "project type", "desktop"),
    (r"(dbt_project\.yml|(^|/)dags/.*\.py|\.ipynb)$", "project type", "data"), (r"(\.tf|Chart\.yaml)$", "project type", "infrastructure"),
    (r"jest\.config\.\w+$", "test tool", "Jest"), (r"vitest\.config\.\w+$", "test tool", "Vitest"), (r"playwright\.config\.\w+$", "test tool", "Playwright"),
    (r"cypress\.config\.\w+$", "test tool", "Cypress"), (r"(pytest\.ini|conftest\.py)$", "test tool", "pytest"), (r"phpunit\.xml(\.dist)?$", "test tool", "PHPUnit"),
    (r"(^|/)(\.maestro|maestro)/", "test tool", "Maestro"), (r"karma\.conf\.\w+$", "test tool", "Karma"),
    (r"(^|/)(migrations?|db/migrate|alembic|flyway|liquibase)/|schema\.prisma$|(^|/)V\d+__\w+\.sql$", "database", "migrations present"),
    (r"(docker-)?compose[\w.-]*\.ya?ml$", "environment", "Docker Compose"), (r"Dockerfile$", "environment", "Docker"),
    (r"\.github/workflows/.*\.ya?ml$", "CI", "GitHub Actions"), (r"\.gitlab-ci\.yml$", "CI", "GitLab CI"), (r"azure-pipelines\.yml$", "CI", "Azure Pipelines"),
    (r"Jenkinsfile$", "CI", "Jenkins"), (r"bitbucket-pipelines\.yml$", "CI", "Bitbucket Pipelines"),
]
EXT = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".go": "Go", ".rs": "Rust", ".php": "PHP",
       ".rb": "Ruby", ".dart": "Dart", ".swift": "Swift", ".c": "C", ".cpp": "C++", ".ex": "Elixir", ".scala": "Scala", ".vue": "Vue", ".svelte": "Svelte", ".sql": "SQL", ".sh": "Shell", ".ps1": "PowerShell"}
MANIFEST = re.compile(r"(^|/)(package\.json|pyproject\.toml|setup\.py|setup\.cfg|requirements[\w-]*\.txt|Pipfile|pom\.xml|build\.gradle(\.kts)?|[^/]+\.(csproj|fsproj)|go\.mod|Cargo\.toml|composer\.json|Gemfile|pubspec\.yaml|(docker-)?compose[\w.-]*\.ya?ml)$")
TESTS = re.compile(r"(^|/)(tests?|specs?|__tests__|e2e)/.+\.\w+$|[._-](test|spec)\.\w+$|(^|/)test_[^/]+\.py$|Tests?\.(java|kt|cs|swift|php)$|_test\.(go|py|dart)$")
SENSITIVE = re.compile(r"(^|/)(\.env(\.[^/]*)?|[^/]*\.(pem|key|p12|pfx|jks|keystore)|[^/]*(credential|secret)s?[^/]*\.(json|ya?ml|txt|ini|toml))$", re.I)
# dependency or image name -> (kind, value)
DEPS = {
    "web": ["react", "vue", "svelte", "@angular/core", "next", "nuxt", "astro", "solid-js"],
    "API": ["express", "fastify", "@nestjs/core", "koa", "hono", "fastapi", "flask", "django", "djangorestframework", "spring-boot-starter-web", "Microsoft.AspNetCore.OpenApi", "gin-gonic/gin", "labstack/echo", "actix-web", "axum", "laravel/framework", "rails", "graphql"],
    "mobile": ["react-native", "expo", "flutter", "@capacitor/core"], "desktop": ["electron", "@tauri-apps/api", "PyQt6", "PySide6", "wxPython"],
    "CLI": ["commander", "yargs", "oclif", "click", "typer", "clap", "spf13/cobra", "picocli"], "data": ["pandas", "pyspark", "dbt-core", "apache-airflow", "dagster", "prefect"],
}
TOOLS = ["jest", "vitest", "mocha", "@playwright/test", "playwright", "cypress", "@testing-library/react", "supertest", "pytest", "pytest-cov", "coverage", "hypothesis", "schemathesis", "testcontainers",
         "junit-jupiter", "junit", "mockito", "rest-assured", "jacoco", "xunit", "NUnit", "MSTest", "coverlet", "stretchr/testify", "rspec", "phpunit", "flutter_test", "appium", "k6", "locust", "eslint", "ruff", "mypy", "detox"]
DBS = {"PostgreSQL": ["postgres", "postgresql", "psycopg", "psycopg2", "psycopg2-binary", "asyncpg", "pg", "npgsql"], "MySQL": ["mysql", "mysql2", "pymysql", "mysqlclient", "mysql-connector-j"], "MariaDB": ["mariadb"],
       "MongoDB": ["mongo", "mongodb", "mongoose", "pymongo"], "SQLite": ["sqlite3", "better-sqlite3", "aiosqlite"], "SQL Server": ["mssql", "pyodbc", "microsoft.data.sqlclient"], "Redis": ["redis", "ioredis"]}


def die(m):
    sys.exit(m)


def files():
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode == 0:
        out = [f for f in r.stdout.split("\0") if f]
    else:
        out = []
        for d, sub, fs in os.walk(ROOT):
            sub[:] = [s for s in sub if s not in IGNORE]
            out += [(Path(d) / f).relative_to(ROOT).as_posix() for f in fs]
    return sorted(f for f in out if not IGNORE & set(PurePosixPath(f).parts[:-1]))


def show(title, rows):
    print(f"\n{title}")
    for r in rows or ["(none)"]:
        print("  " + r)


def c_names(a):
    fs = files()
    found = defaultdict(list)
    for f in fs:
        for pat, kind, val in NAMES:
            if re.search(pat, f):
                found[(kind, val)].append(f)
    print(f"{len(fs)} files. Names only: no project file was opened.")
    show("Signals", [f"{k}: {v}  <- {', '.join(fl[:3])}{f' (+{len(fl) - 3})' if len(fl) > 3 else ''}" for (k, v), fl in sorted(found.items())])
    ext = defaultdict(int)
    for f in fs:
        if PurePosixPath(f).suffix.lower() in EXT:
            ext[EXT[PurePosixPath(f).suffix.lower()]] += 1
    show("Source files by extension", [f"{k}: {v}" for k, v in sorted(ext.items(), key=lambda x: -x[1])])
    if len(fs) <= 30:
        show("All files", fs)
    man = [f for f in fs if MANIFEST.search(f)]
    show("Manifests worth reading (need a read gate)", man)
    comps = sorted({str(PurePosixPath(f).parent) for f in man if not re.search(r"compose|requirements-", f)})
    if len(comps) > 1:
        show("Possible separate components", comps)
    tests = [f for f in fs if TESTS.search(f)]
    show(f"Existing test files: {len(tests)}", sorted({str(PurePosixPath(f).parent) for f in tests})[:15])
    show("Documents (.md)", [f for f in fs if f.lower().endswith(".md")][:40])
    show("Sensitive by name: never open", [f for f in fs if SENSITIVE.search(f)])


DOCS = {
    "requirements": re.compile(r"^(?:\w+[-_ ])?(?:requirements?|srs|prd)(?:[-_ ]?(?:spec\w*|doc\w*|v?\d[\d.]*))?\.(md|json|docx?|pdf)$", re.I),
    "architecture": re.compile(r"^(?:\w+[-_ ])?(?:architecture|hld|lld|(?:system|technical|solution|high[-_ ]level|low[-_ ]level)[-_ ]design|design[-_ ](?:pack|doc\w*)|system[-_ ]architecture)(?:[-_ ]?(?:spec\w*|doc\w*|v?\d[\d.]*))?\.(md|docx?|pdf)$", re.I),
}
STORIES = re.compile(r"^(?:\w+[-_ ])?user[-_ ]?stor(?:y|ies)[\w.-]*\.(md|json)$", re.I)      # a breakdown of the requirements, not a replacement


def sniff(f):
    """What a design document contains, from its IDs and headings."""
    t = (ROOT / f).read_text(encoding="utf-8", errors="replace")
    n = {k: len(set(re.findall(rf"\b{k}-\d+", t))) for k in ("FR", "NFR", "BR", "AC", "A", "Q")}
    n = {k: v for k, v in n.items() if v}
    parts = [w for w, p in (("overall design", r"^#+.*\b(high[- ]level design|HLD|H\d+\b)"), ("detailed design", r"^#+.*\b(low[- ]level design|LLD|L\d+\b)"),
                            ("traceability", r"^#+.*traceab"), ("test mapping (L10)", r"^#+.*(\bL10\b|acceptance criteri\w+ .*test)")) if re.search(p, t, re.I | re.M)]
    return ", ".join([f"{v} {k}" for k, v in n.items()] + parts) or "no requirement IDs"


def c_documents(a):
    fs = files()
    out, here = {}, [f for f in fs if a.search or f.lower().startswith("docs/")]
    for kind, pat in DOCS.items():
        out[kind] = sorted([f for f in here if pat.search(PurePosixPath(f).name)], key=lambda f: (not f.lower().startswith("docs/"), f.count("/"), f))
    for kind, fl in out.items():
        show(kind, [f + (f"  ({sniff(f)})" if f.lower().endswith((".md", ".json")) else "  (not a .md file: ask the user for the .md version)") for f in fl])
    stories = [f for f in here if STORIES.search(PurePosixPath(f).name)]
    if stories:
        show("User stories (extra detail, not the requirements)", [f"{f}  ({sniff(f)})" for f in stories])
    if a.search:
        listed = {f for fl in [*out.values(), stories] for f in fl}
        other = [f for f in fs if f.lower().endswith(".md") and f not in listed and re.search(r"\b(FR|NFR|BR)-\d+", (ROOT / f).read_text(encoding="utf-8", errors="replace"))]
        show("Other .md files that contain requirement IDs", [f"{f}  ({sniff(f)})" for f in other])
    miss = [k for k, fl in out.items() if not fl]
    if len(miss) == 0:
        print("\nBoth found." + (" More than one candidate: ask the user which one counts." if any(len(x) > 1 for x in out.values()) else ""))
    elif not a.search:
        print(f"\nNot in docs/: {', '.join(miss)}. ASK THE USER: A) search the whole project (`documents --search`)  B) the user gives the path  C) it does not exist yet")
    else:
        print(f"\nNot found by name: {', '.join(miss)}. One file can hold both; look at the lists above. Otherwise ASK THE USER for the path.")


def c_guides(a):
    src = Path(__file__).resolve().parent.parent / "references" / "types"
    have = {p.stem: p for p in sorted(src.glob("*.md"))}
    if not a.types:
        for k, p in have.items():
            print(f"{k}: {p.read_text(encoding='utf-8').splitlines()[0].lstrip('# ')}")
        return
    bad = [t for t in a.types if t not in have]
    if bad:
        die(f"No guide {bad}. Available: {', '.join(have)}")
    if not (TF and TF.allowed("folder")):
        die("The state folder is not approved yet: testflow init")
    dst = ROOT / SDIR / "guides"
    dst.mkdir(parents=True, exist_ok=True)
    for t in dict.fromkeys(["general", *a.types]):
        shutil.copyfile(have[t], dst / f"{t}.md")
        print(f"{SDIR}/guides/{t}.md")


def dep_names(name, text):
    """Dependency and image names declared in a manifest; lower-case."""
    if name.endswith(("package.json", "composer.json")):
        j = json.loads(text)
        return {d.lower() for k, v in j.items() if "ependencies" in k or k.startswith("require") for d in (v if isinstance(v, dict) else {})}
    out = set()
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for line in text.splitlines():
        line = re.sub(r"(^|\s)(#|//).*$", "", line)
        m = re.search(r"image:\s*[\"']?([^\s\"']+)", line)
        if m:
            out.add(re.sub(r"[:@].*$", "", m[1].split("/")[-1]).lower())
        elif "compose" not in name:
            out |= {w.lower() for w in re.findall(r"[@A-Za-z][\w@./-]*[\w]", line)}
    return out | {p for w in out for p in (w.split("/")[-1], "/".join(w.split("/")[-2:]), "/".join(w.split("/")[-3:-1]))}


def c_manifests(a):
    fs = files()
    want = [f for f in fs if MANIFEST.search(f)] if not a.paths else [p.replace("\\", "/") for p in a.paths]
    for f in want:
        print(f"\n{f}")
        p = Path(os.path.realpath(ROOT / f))
        if ROOT not in p.parents or not p.is_file():
            print("  not a file in this project"); continue
        f = p.relative_to(ROOT).as_posix()
        if SENSITIVE.search(f) or not MANIFEST.search(f):
            print("  SKIPPED: not a manifest"); continue
        if not (TF and TF.allowed("read", f)):
            print("  NOT READ: no approved read gate covers it"); continue
        text = p.read_text(encoding="utf-8", errors="replace")
        try:
            deps = dep_names(f, text)
        except ValueError as e:
            print(f"  could not parse: {e}"); continue
        hit = lambda names: [n for n in names if n.lower() in deps]
        for k, v in DEPS.items():
            if hit(v):
                print(f"  project type {k}: {', '.join(hit(v))}")
        if hit(TOOLS):
            print("  test and quality tools: " + ", ".join(hit(TOOLS)))
        for db, v in DBS.items():
            if hit(v):
                print(f"  database {db}: {', '.join(hit(v))}")
        if f.endswith("package.json"):
            for k, v in (json.loads(text).get("scripts") or {}).items():
                if re.search(r"test|lint|type|e2e|cover|check|build|start|dev", k):
                    print(f"  script {k}: {TF.redact(v)}")


VAGUE = re.compile(r"\b(suitable|appropriate|adequate|reasonable|fast|quick(?:ly)?|slow|user[- ]friendly|intuitive|easy|easily|simple|robust|secure(?:ly)?|scalable|efficient(?:ly)?|flexible|modern|as needed|if possible|when necessary|etc|and so on|some|several|many|few|large|small|soon|TBD|TBC|TODO|to be (?:defined|decided|confirmed)|normally|usually|sometimes)\b|\?\?", re.I)
OTHER = {"A": "assumption", "ASM": "assumption", "Q": "open question", "OQ": "open question", "ADR": "decision"}
NOISE = {"SCR", "ROLE", "WAVE", "UTF", "ISO", "SHA", "RFC", "HTTP", "TLS", "AES", "WCAG", "CWE", "CVE", "TC", "DEF", "H", "L", "F", "P", "S", "M", "E"}
RID = re.compile(r"\b(AC-[A-Z]+-\d+(?:[-.]\d+)+|[A-Z][A-Z0-9]{0,9}(?:-[A-Z]{1,6})?-\d+(?:\.\d+)*)\b")
MODAL = re.compile(r"\b(must|shall|should|can|will|may|needs? to|has to|have to|is able to|are able to|cannot|only)\b", re.I)


def md(p):
    q = Path(os.path.realpath(ROOT / p))
    ok = q.suffix.lower() == ".md" or is_json_doc(p)
    if ROOT not in q.parents or not ok or not q.is_file():
        die(f"Not a .md file, requirements.json or user-stories.json in this project: {p}")
    t = q.read_text(encoding="utf-8-sig", errors="replace")
    return t if q.suffix.lower() == ".md" else json_lines(t, p)


def is_json_doc(p):
    n = PurePosixPath(str(p).replace("\\", "/")).name
    return n.lower().endswith(".json") and bool(DOCS["requirements"].search(n) or STORIES.search(n))


def json_lines(t, p):
    """Requirements stored as JSON, turned into one line per entry, so they are read like a Markdown list."""
    try:
        data = json.loads(t)
    except ValueError as e:
        die(f"{p} is not valid JSON, so it cannot be used: {e}")
    out = []

    def flat(x):
        if isinstance(x, dict):
            return "; ".join(f"{k}: {flat(v)}" for k, v in x.items() if v not in (None, "", [], {}))
        return ", ".join(flat(v) for v in x) if isinstance(x, list) else " ".join(str(x).split())

    def walk(x, head):
        if isinstance(x, dict):
            key = next((k for k in x if k.lower() in ("id", "key", "ref", "code") and isinstance(x[k], str)), None)
            if key:
                out.append(f"- {x[key]}: " + flat({k: v for k, v in x.items() if k != key}))
                return
            for k, v in x.items():
                if RID.fullmatch(k):
                    out.append(f"- {k}: {flat(v)}")
                elif isinstance(v, (dict, list)):
                    out.append(f"## {k}")
                    walk(v, k)
                elif v not in (None, ""):
                    out.append(f"- {k}: {flat(v)}")
        elif isinstance(x, list):
            for v in x:
                walk(v, head) if isinstance(v, (dict, list)) else out.append(f"- {head}: {flat(v)}")
    walk(data, "")
    return "\n".join(out)


def c_requirements(a):
    """A first pass for the reader, not a substitute for reading the document."""
    seen, n, noid, other = {}, 0, 0, defaultdict(list)
    for f in a.files:
        head, code = "", False
        print(f"\n{f}")
        for i, line in enumerate(md(f).splitlines(), 1):
            if line.lstrip().startswith("```"):
                code = not code
            if code or not line.strip() or re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line):
                continue
            if line.startswith("#"):
                head = line.strip("# ").strip()
                if not RID.search(head):
                    continue
            rid = next((m for m in RID.finditer(line) if m[1].split("-")[0] not in NOISE), None)
            if rid and rid[1].split("-")[0] in OTHER:
                other[OTHER[rid[1].split("-")[0]]].append((rid[1], f"{f}:{i}", line.strip()[:140]))
                continue
            item = re.match(r"^\s*([-*+]|\d+[.)]|\|)\s*", line)
            if not (rid or MODAL.search(line) or f.lower().endswith(".json")):
                continue
            n += 1
            flags = []
            if rid:
                if rid[1] in seen and seen[rid[1]] != f"{f}:{i}":
                    flags.append(f"{rid[1]} also at {seen[rid[1]]}")
                seen.setdefault(rid[1], f"{f}:{i}")
            else:
                noid += 1
                flags.append("no ID")
            v = sorted({m[0].lower() for m in VAGUE.finditer(line)})
            if v:
                flags.append("vague: " + ", ".join(v))
            print(f"  {i}: [{head[:40]}] {line.strip()[:160]}" + (f"  <<{'; '.join(flags)}>>" if flags else ""))
    for kind, rows in other.items():
        first = {}
        for x, where, text in rows:
            first.setdefault(x, f"{x}  {where}  {text}")
        show(f"{kind.capitalize()}s: {len(first)}. NOT requirements" + (". Ask the user to confirm the ones that a test depends on" if kind != "decision" else ""), list(first.values()))
    spell = defaultdict(set)
    for x in seen:
        m = re.fullmatch(r"([A-Z]+)-0*(\d+)", x)
        if m:
            spell[m[1], m[2]].add(x)
    for xs in spell.values():
        if len(xs) > 1:
            print(f"\nSAME NUMBER, DIFFERENT SPELLING: {' / '.join(sorted(xs))}. ASK THE USER once whether these are the same requirements, then use the spelling of the requirements document.")
    print(f"\n{n} candidate lines, {len(seen)} distinct IDs, {noid} without an ID. Read the documents too: wording this pass does not know is missed.")


def fp(f):
    p = ROOT / f
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12] if p.is_file() else "missing"


def c_fingerprint(a):
    for f in a.files:
        f = f.replace("\\", "/")
        if not (f.lower().endswith(".md") or is_json_doc(f) or (MANIFEST.search(f) and TF and TF.allowed("read", f))):
            die(f"{f}: only .md files, requirements.json, user-stories.json, and manifests covered by a read gate")
        print(f"| `{f}` | {fp(f)} |")


def c_check(a):
    prof = ROOT / SDIR / "project-profile.md"
    if not prof.is_file():
        print("NO PROFILE: run the full discovery."); return
    text = prof.read_text(encoding="utf-8")
    rows = re.findall(r"^\|\s*`([^`]+)`\s*\|\s*([0-9a-f]{12}|missing)\s*\|", text, re.M)
    if not rows:
        print("The profile has no fingerprints: treat it as unverified."); return
    ch = [f"{f}: {'deleted' if fp(f) == 'missing' else 'changed'}" for f, h in rows if fp(f) != h]
    known = {f for f, _ in rows}
    ch += [f"{f}: new manifest" for f in files() if MANIFEST.search(f) and f not in known and f"`{f}`" not in text]
    g = [x for x in (TF.gates() if TF else []) if x.get("artifact") == f"{SDIR}/project-profile.md"]
    st = TF.gate_status(g[-1]) if g else "never opened"
    print(f"Profile gate: {st}" + (f" ({g[-1]['id']})" if g else ""))
    print("CHANGED since the profile was written:\n  " + "\n  ".join(ch) if ch else "Sources unchanged.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="c", required=True)
    q = s.add_parser("documents"); q.add_argument("--search", action="store_true"); q.set_defaults(fn=c_documents)
    q = s.add_parser("guides"); q.add_argument("types", nargs="*"); q.set_defaults(fn=c_guides)
    s.add_parser("names").set_defaults(fn=c_names)
    q = s.add_parser("manifests"); q.add_argument("paths", nargs="*"); q.set_defaults(fn=c_manifests)
    q = s.add_parser("requirements"); q.add_argument("files", nargs="+"); q.set_defaults(fn=c_requirements)
    q = s.add_parser("fingerprint"); q.add_argument("files", nargs="+"); q.set_defaults(fn=c_fingerprint)
    s.add_parser("check").set_defaults(fn=c_check)
    a = p.parse_args(); a.fn(a)
