# Web application or website

Matches the architecture skill: any type with a screen (section 4 of the design pack, F1-F8). This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A form loses what the user typed
- A screen shows old or wrong data after a change
- The app is unusable by keyboard or on a phone
- Double click creates two records

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | validation, formatting, state logic, single components with loading, empty, error and no-permission states |
| api | each screen's endpoints as listed in F5a |
| integration | screen state after save, after an error and after the session expires |
| ui-e2e | main journeys from F8 on each browser and width in F7; reload, back button, two tabs, double submit |
| non-functional | accessibility level, languages, supported browsers |
| performance | page budgets from F7 |

## Ask if the documents do not say

- Browsers, versions and screen widths?
- Accessibility level, for example WCAG 2.2 AA?
- How long does a session last, and what happens to unsaved work?

## Tools that fit

Suggestion: Playwright, axe-core, Testing Library, Lighthouse, MSW for outside APIs.

## Easy to get wrong

- A test that finds elements by CSS class breaks with each design change.
- A screenshot comparison on another operating system fails because of fonts.
