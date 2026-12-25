# Any project

Matches the architecture skill: all of them. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A rule in the requirements is not built, or built differently
- An earlier functionality breaks when a new one is added
- Something fails halfway and leaves half-saved data
- Someone sees or changes what they are not allowed to

## What to look at, by suite

| Suite | Look at |
|---|---|
| static | compiles, type check, linter, no secrets in the code |
| unit | every rule, limit and error of each new or changed function |
| database | constraints, migrations forward and back, rollback after a failure, if data is stored |
| api | contract, error format, roles, repeated requests, if there is an API |
| integration | the new functionality with each earlier one it uses or shares data with |
| ui-e2e | the main journey, if there is a screen |
| regression | everything that already existed |
| non-functional | targets from NFR requirements |

## Ask if the documents do not say

- Which roles exist, and who may do what?
- Which error message or code is expected?
- What are the measurable targets for speed, load and availability?

## Tools that fit

Suggestion: the project's own test runner first; add only what a suite needs.

## Easy to get wrong

- Expected results come from the requirements. This guide only says where problems usually hide..
