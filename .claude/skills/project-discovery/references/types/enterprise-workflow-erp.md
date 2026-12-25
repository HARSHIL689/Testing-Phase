# Business processes, approvals and ERP

Matches the architecture skill: sysdesign-type-enterprise-workflow-erp. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Someone approves their own request
- A process hangs or skips a step
- Imported old data is wrong or incomplete

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | every allowed and every refused change of state; amounts that decide who approves, exactly at the limit; working days and holidays |
| database | history of each step; closed periods cannot change; migrated totals equal the old system |
| api | each role with each action; two approvers at the same moment; import with errors in some rows |
| integration | approver absent, delegate, rejected and sent again, recalled; time limit reached; other system unavailable |
| ui-e2e | one complete process with every role involved |
| security | one person cannot hold two conflicting duties, also not through a delegate |
| performance | month end, large imports and exports |

## Ask if the documents do not say

- Which duties must never be with one person?
- What happens when an approver is away?
- Which old data must be taken over, and which totals must match?

## Tools that fit

Suggestion: decision tables and state diagrams from L4, one test account per role.

## Easy to get wrong

- Test with real sequences of steps, not only single steps.
