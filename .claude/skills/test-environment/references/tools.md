# Runners and tools by stack

Prefer the runner the project already has. Suggest a new one only if there is none, and give one recommendation with a reason. These are starting points: check the official documentation for current versions and flags before writing a command into a plan, and pin the version.

| Stack | Unit runner | Coverage | Show that it works, without running tests |
|---|---|---|---|
| JS/TS with Vite | Vitest | `@vitest/coverage-v8` | `vitest list` |
| JS/TS, other | Jest | built in | `jest --listTests` |
| Python | pytest | pytest-cov | `pytest --collect-only -q` |
| Python, standard library | unittest | coverage.py: `coverage run --branch -m unittest`, then `coverage report` | `python -m unittest discover`; exit code 5 and "0 tests" are fine before tests exist. It has no option to list tests |
| Java, Kotlin | JUnit 5 | JaCoCo | compile tests only: `mvn test-compile`, `gradle testClasses` |
| .NET | xUnit, NUnit or MSTest | coverlet | `dotnet test --list-tests` |
| Go | `go test` | built in (statements only) | `go test -list . ./...` |
| Rust | `cargo test` | cargo-llvm-cov | `cargo test -- --list` |
| PHP | PHPUnit | needs Xdebug or PCOV | `phpunit --list-tests` |
| Ruby | RSpec or Minitest | SimpleCov | `rspec --dry-run` |
| Flutter | `flutter test` | `--coverage` (lines only) | `flutter analyze` |
| Swift | XCTest or Swift Testing | Xcode coverage | `swift build --build-tests` |

If a tool cannot measure branch coverage, tell the user, because the target is 100% line and branch.

| Purpose | Usual choice | Note |
|---|---|---|
| Static checks, JS/TS | `tsc --noEmit`, ESLint | use the project's configuration |
| Static checks, Python | mypy or Pyright, Ruff | give cache folders with `--cache-dir testing/env/...` |
| Static checks, other | the compiler, plus Checkstyle or SpotBugs, `go vet`, Clippy, PHPStan, RuboCop, .NET analyzers | |
| Browser tests | Playwright | browser downloads are large; list only the browsers in the profile |
| Mobile | Maestro or Appium | needs an emulator, simulator or device; iOS needs a Mac |
| API contracts | Schemathesis, Pact | Schemathesis needs an OpenAPI or GraphQL schema |
| Accessibility | axe-core | automated checks find only part of the problems |
| Security | Semgrep, gitleaks, Trivy, OWASP ZAP | running them needs security-testing's own gate |
| Load | k6, JMeter, Locust | running them needs performance-testing's own gate |

If it is not in these tables, look for the tool's official documentation, or ask the user for it.

## Where to install

1. **Into the project** as a development dependency, when the team and CI need it. This changes the manifest and lockfile.
2. **Into `testing/env/`**, when the user does not want project changes. Example: `python3 -m venv testing/env/venv`, then `testing/env/venv/bin/pip install pytest==<version>` (Windows: `testing\env\venv\Scripts\pip`).
3. **On the whole computer**, only if there is no other way. The user should do it, or approve it explicitly.

## Adding a development dependency with a diff first

A normal install edits files before anyone has seen the change. Do it on a copy instead:

1. Copy the manifest and lockfile to `testing/drafts/deps/`, keeping their paths.
2. In that copy, add the dependency and update only the lockfile, as a command in the approved environment plan:

| Tool | Command, in the draft folder |
|---|---|
| npm | `npm install --save-dev --package-lock-only --ignore-scripts <pkg>@<version>` |
| pnpm | `pnpm add -D --lockfile-only <pkg>@<version>` |
| Yarn 2 or later | `yarn add -D --mode=update-lockfile <pkg>@<version>` |
| uv | `uv add --dev --no-sync <pkg>==<version>` |
| Poetry | `poetry add --group dev --lock <pkg>==<version>` |
| Composer | `composer require --dev --no-install <pkg>:<version>` |
| Maven, Gradle, .NET, `requirements*.txt` | edit the draft by hand |

3. Check that the draft folder holds only the manifest and lockfile, then `testflow propose testing/drafts/deps --summary "Add <tool> as a development dependency"`.
4. After approval, `testflow apply`, then install from the lockfile: `npm ci`, `pnpm install --frozen-lockfile`, `uv sync --frozen`, and so on.

A workspace or monorepo may need more files in the copy (the root manifest, workspace file, `.npmrc`). `.npmrc` can contain tokens: do not open or copy it; ask the user to run the step.

Tools installed this way run their own code. Check the package name letter by letter, and prefer packages named in the tool's official documentation.
