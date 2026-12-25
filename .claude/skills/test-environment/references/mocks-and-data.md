# Mocks and test data

## Two different cases

| Case | Example | Approval | Ends when |
|---|---|---|---|
| A part of this project that is not built yet | tax service planned for the next PR | own `mock` gate, always | the real part passes its unit tests |
| An outside system | payment provider, email, maps | in the environment plan | usually never; prefer the provider's own test mode |

Do not mock what you are testing, and do not mock something that is available just because it is slower. Integration tests with a mock in the middle do not count as integration of that pair.

## Making a mock

1. Take its behavior from a source: API contract, architecture document or requirement. Write the source next to it. If there is none, open a `question` gate, because an invented mock only proves that the code agrees with your guess.
2. Include failures: error responses, timeouts, empty and slow replies. A mock that always succeeds hides the most common problems.
3. Put it with the test code, proposed as a diff. Never put it into production code paths.
4. After approval, add the dependency's registry ID to `mocks` of the functionality in `testing/registry.json`. `testflow integration-due` then lists it for replacement.

Gate text example: *"Mock `tax-service` for `cart-total` until it is built. Based on docs/architecture.md section 4. Not covered: real rounding, timeouts of the real service."*

Tools: WireMock, MSW, Prism (from an OpenAPI file), LocalStack for AWS, Mailpit for email, or a small stub in the project's language.

## Test data

- **Synthetic only.** Use a generator with a fixed seed, so a failure can be repeated. Write the seed into the output.
- Reserved values that can never reach a real person: `example.com`, `example.org`, `.test` and `.invalid` addresses; the payment provider's published test cards; phone numbers from ranges reserved for fiction in the country.
- Cover the edges the test plan asks for: empty, longest allowed, other scripts and emoji, apostrophes, time zones and daylight saving, leap day, zero and negative amounts.
- Keep it small and named for its purpose (`customer_with_expired_card`), so a reader sees why it exists. Volume data belongs to performance-testing and is generated, not stored.

**Copies of production data are not test data**, even without names: people can often be recognized from combinations such as birth date and postcode. If the user offers an export, do not open or load it. Ask for the column names and rules, and generate data in the same shape. If only masked data will do, the person responsible for that data has to approve it, and the masking has to happen before it reaches this project.

If `testenv scan-data` finds something in existing fixtures, report the file and line without the value, and ask. Do not delete it yourself.
