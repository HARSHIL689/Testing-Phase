# API product or integration platform

Matches the architecture skill: sysdesign-type-api-integration-platform. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A change breaks customers' programs
- Events are lost or faked
- One customer uses up the capacity of all

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | signature calculation, retry times, limit counting, mapping of fields |
| api | comparison with the published contract: nothing removed or stricter without a new version; every error code; paging; key without the right scope; limit reached gives the documented reply |
| integration | outside system slow, unavailable, changed, or answering twice; event sent again until confirmed; dead events can be sent again; same event twice has one effect |
| security | wrong or old signature, replayed event, withdrawn key, addresses inside the own network refused as webhook target |
| performance | limit per customer, burst, long queue |

## Ask if the documents do not say

- How long do old versions stay available?
- How often and how long are events repeated?
- What are the limits per plan?

## Tools that fit

Suggestion: Schemathesis, Pact, an OpenAPI comparison tool, a small local server as webhook receiver.

## Easy to get wrong

- A contract that was generated from the code cannot show that the code is wrong.
