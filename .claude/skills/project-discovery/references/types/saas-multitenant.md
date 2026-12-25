# SaaS for several customers

Matches the architecture skill: sysdesign-type-saas-multitenant. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- One customer sees or changes another customer's data
- A limit or feature of the wrong plan applies
- Deleting a customer leaves data behind or removes too much

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | plan limits exactly at, below and above; role rules |
| database | every table has the customer ID; row rules refuse other customers; unique rules are per customer |
| api | customer A asks for each object of customer B by ID: 404, not 403, unless the documents say otherwise; lists, search, export and counts too |
| integration | customer ID travels through background jobs, cache keys, files, events and webhooks |
| ui-e2e | switching between two organizations; invite, change and remove a member |
| security | customer ID changed in token, URL, body and header |
| performance | one heavy customer does not slow down the others |

## Ask if the documents do not say

- How are customers separated: shared tables, schemas or databases?
- What happens at a limit: refuse, warn or charge?
- What is deleted when a customer leaves, and when?

## Tools that fit

Suggestion: two test customers with the same kind of data in every suite; k6 or Locust for the noisy customer.

## Easy to get wrong

- Tests with only one customer can never find a leak.
- Cache and search index are the usual places where separation is forgotten.
