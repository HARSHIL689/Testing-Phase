# Infrastructure as code and CI/CD

Matches the architecture skill: none; use sysdesign-security and sysdesign-reliability-availability with it. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A change deletes data or opens access to everyone
- The setup cannot be repeated
- A pipeline publishes something untested

## What to look at, by suite

| Suite | Look at |
|---|---|
| static | format, validation, policy rules, secrets |
| unit | modules with example input; what the plan would create, change and delete |
| integration | only in a throwaway account that the user approved: create, check, run again without changes, remove |
| security | open ports, public storage, rights that are too wide, unencrypted data, pinned pipeline actions |
| non-functional | restore, failover and rollback, as documented |

## Ask if the documents do not say

- Is there a throwaway account, and what may it cost?
- Which resources must never be replaced?

## Tools that fit

Suggestion: terraform validate, plan and test, tflint, Checkov or Trivy, kubeconform, actionlint.

## Easy to get wrong

- A plan that shows 'replace' for a database means data loss: report it at once.
- Applying anything for real needs the user's own decision; without a throwaway account, those cases are 'not run'.
