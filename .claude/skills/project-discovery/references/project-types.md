# What to find out for each project type

This table is for the profile. What to test for each type is in `references/types/`, one guide per type; `discover guides` lists them.

Look for the answer in the documents and manifests first. Ask only for what is missing. A project can have several types; treat each component separately.

| Type | Needed | Usual suites |
|---|---|---|
| Any | how to install and start it, test command, coverage tool, test environment, which checks run per PR and which at milestones | static, unit, regression |
| Web | browsers and versions, screen widths, sign-in for tests, accessibility level (for example WCAG 2.2 AA), languages | ui-e2e, integration, security, performance |
| API | contract file (OpenAPI, GraphQL, proto), authentication, roles, error format, rate limits, versioning | api, integration, security, performance |
| Mobile | platforms, minimum OS, devices or emulators, native or cross-platform, offline behavior, permissions | ui-e2e, integration, non-functional |
| Desktop | operating systems, installer and update path, file access, offline use | ui-e2e, integration, non-functional |
| CLI | shells and operating systems, exit codes, output format, stdin and pipes, config files | unit, integration |
| Library | supported language versions, public API, compatibility promise | unit, integration |
| Data | sources, volumes, freshness, schema contracts, re-run behavior, expected totals to reconcile | database, integration, performance |
| Infrastructure | plan-only or disposable account, policy checks | static, security |

**Database, when there is one:** engine and version, migration tool, whether migrations must be reversible, how to get a disposable copy.

**Not built yet:** projects arrive one PR at a time. If the documents describe a component that has no files, list it as `planned`. It is not an error, and its suites are not missing.

## Reading the detection output

- File names are hints. A `Dockerfile` does not mean tests use Docker; a `migrations/` folder does not name the engine.
- Two tools for one purpose (Jest and Vitest, Cypress and Playwright): ask which is current, and whether the other is being phased out.
- A test script like `echo "no test specified" && exit 1` means there is no test command.
- No manifest at all is common early on. Take the stack from the architecture document and mark it `doc`.
- If the framework is one you do not recognize, say so and ask for its test documentation. Do not map it to a similar one.
