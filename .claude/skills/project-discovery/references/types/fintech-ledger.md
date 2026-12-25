# Money, wallet or ledger

Matches the architecture skill: sysdesign-type-fintech-ledger, sysdesign-payments. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Money appears or disappears
- The same money is spent twice
- The books and the bank do not match and nobody notices
- A posted entry is changed afterwards

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | amounts in the smallest unit or decimals, never floating point; rounding rule; fees, interest, currency conversion |
| database | debits equal credits for each transaction; entries cannot be updated or deleted; two withdrawals at the same time |
| api | same idempotency key: one booking; same key with another amount: refused |
| integration | webhook twice, late, in the wrong order or never; timeout during a payment; reversal; reconciliation finds a planted difference |
| security | approval by a second person; limits; audit entry for each action; no card numbers stored or logged |
| non-functional | restore a backup: balances still add up |

## Ask if the documents do not say

- Rounding rule, and who gets the remainder?
- Can a balance be negative?
- Which differences in reconciliation raise an alarm?

## Tools that fit

Suggestion: provider's test mode, property-based tests (Hypothesis, fast-check) for 'the total never changes'.

## Easy to get wrong

- A test that only checks the balance misses a wrong pair of entries that cancel out.
- Never use real accounts or card numbers.
